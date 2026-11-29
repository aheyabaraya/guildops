"""Guild distribution policy (proposal) read from the sheet, and the default template for a guild without one.

What the service needs to know before it can split money: which method the guild uses and with what ratios.
The numbers are read by deterministic code from the confirmed `distribution` formulas (D72: siege, points and
tax stay as the sheet has them and are never offered for adjustment). The words around the cells (header labels,
D86) only name the ratios; they never set a value. A sheet's own text that disagrees with the input cell loses
to the input cell (Zeus-style 60/40 text vs 0.5/0.5 cells) and is kept as a notice.

The output is a proposal: source cells, `unresolved`, human review. Amounts are never computed here.
Ratios that are weights in an input cell are adjustable by the operator (a service input change on that cell:
recalculation, input log, the sheet stays as history). Numbers written inside a formula are listed but not
adjustable until a person approves lifting them into an input cell (`needs_lift`).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from product.service.formula.parser import Ref, collect_refs
from product.service.formula.values import a1, parse_a1
from product.service.formula.workbook import cell_family_map, formula_graph

KIND = "distribution_policy"
VERSION = "1"
METHODS = ("equal_split", "combat_power", "sheet_formula", "custom")  # guild_policies.split_method (001_tenancy.sql)
ROLES = ("participation", "power", "other", "unknown")
ROLE_KEYWORDS = (
    ("participation", ("참여", "참석", "출석", "참가", "participation", "attend")),
    ("power", ("전투력", "투력", "파워", "power")),
)
PARAM_BY_ROLE = {"participation": "w_participation", "power": "w_power"}  # split_sheet_formula (007)
LABEL_MAX = 60
MAX_COEFFICIENTS = 60
EXCLUDED = ("siege_distribution", "points", "tax")  # D72: sheet criteria, never offered for adjustment
SUM_TOLERANCE = 1e-9
TEXT_RATIO_RE = re.compile(r"(\d{1,3})\s*[:/]\s*(\d{1,3})|(\d{1,3})\s*%")


def _abs_cell(ref) -> bool:
    return isinstance(ref, Ref) and ref.c1 == ref.c2 and ref.r1 == ref.r2 and ref.abs_c1 and ref.abs_r1 and not ref.whole_col and not ref.whole_row


def _numeric(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _label_map(tab: dict) -> dict[tuple[int, int], str]:
    labels = {}
    for cell in tab["cells"].values():
        text = cell.get("cache")
        if isinstance(text, str) and text.strip() and not cell.get("has_formula"):
            labels[(cell["col"], cell["row"])] = " ".join(text.split())
    return labels


def label_near(labels: dict, col: int, row: int) -> str:
    """The closest header-like text: left in the same row (up to 3 cells), then above (up to 2 rows)."""
    for step in (1, 2, 3):
        if (col - step, row) in labels:
            return labels[(col - step, row)][:LABEL_MAX]
    for step in (1, 2):
        if (col, row - step) in labels:
            return labels[(col, row - step)][:LABEL_MAX]
    return ""


def role_of(label: str) -> str:
    lowered = (label or "").lower()
    if not lowered:
        return "unknown"
    for role, needles in ROLE_KEYWORDS:
        if any(n in lowered for n in needles):
            return role
    return "other"


def _mul_literals(ast) -> list[float]:
    """Numbers multiplied directly into the formula's main product (the order `calc_lift` lifts them in)."""
    from product.service.calc_lift import literal_nodes

    return [float(n.value) for n in literal_nodes(ast)]


def text_ratio_hints(tab: dict, limit_rows: int = 15) -> list[dict]:
    hints = []
    for cell in sorted(tab["cells"].values(), key=lambda c: (c["row"], c["col"])):
        if cell["row"] > limit_rows or cell.get("has_formula"):
            continue
        text = cell.get("cache")
        if not isinstance(text, str):
            continue
        found = []
        singles = []  # "A 60% ... B 40%": the percentages of one cell are one statement, not two
        for match in TEXT_RATIO_RE.finditer(text):
            nums = [int(x) for x in match.groups() if x is not None]
            if len(nums) == 1 and 0 <= nums[0] <= 100:
                singles.append(nums[0])
            elif nums and all(0 <= n <= 100 for n in nums):
                found.append(nums)
        if singles:
            found.append(singles)
        # words between the numbers ("A 60 / B 40"): two to four whole numbers that add up to 100
        loose = [int(x) for x in re.findall(r"(?<![\d.])\d{1,3}(?![\d.])", text)]
        if 2 <= len(loose) <= 4 and sum(loose) == 100 and not found:
            found.append(loose)
        for nums in found:
            hints.append({"addr": a1(cell["col"], cell["row"]), "pct": nums})
    return hints


def distribution_families(binding: dict) -> set[str]:
    """Rule families whose formulas turn a budget into shares (`distribution`, plus `item_price` calc/result/input)."""
    features = binding.get("features") or {}
    return {
        pid[4:]
        for name, wanted in (("distribution", None), ("item_price", {"calc", "result", "input"}))
        for part, ids in (features.get(name) or {}).items()
        if wanted is None or part in wanted
        for pid in ids
        if str(pid).startswith("fam:")
    }


def extract_policy(definition: dict, binding: dict, prepared: list[dict], *, guild: str = "", game: str = "") -> dict:
    positions = {tab["name"]: int(tab.get("position") or i) for i, tab in enumerate(prepared, start=1)}
    by_name = {tab["name"]: tab for tab in prepared}
    fam_of = cell_family_map(definition)
    features = binding.get("features") or {}
    # The model sometimes labels the same money formulas `item_price` instead of `distribution` (a price factor
    # reads like a price). Either way these are the formulas that turn a budget into shares, so both count; a
    # price lookup table (part `reference`) does not.
    dist_fams = distribution_families(binding)
    any_money_fams = {
        pid[4:]
        for name, parts in features.items()
        if name not in EXCLUDED
        for ids in parts.values()
        for pid in ids
        if str(pid).startswith("fam:")
    }
    work_by_key, _deps, _reverse, _dims = formula_graph(prepared)
    keys = sorted(k for k in work_by_key if fam_of.get((k[0], a1(k[1], k[2]))) in dist_fams)

    # 1. weight cells: absolute single-cell numeric inputs in (0, 1] that sit together in a formula and sum to 1
    groups: list[tuple[tuple, ...]] = []
    readers: dict[tuple, int] = {}
    for key in keys:
        info = work_by_key[key][1]
        ast = info.get("ast")
        if ast is None:
            continue
        found = {}
        for ref in collect_refs(ast):
            if not _abs_cell(ref):
                continue
            tab_name = key[0] if ref.sheet is None else ref.sheet
            tab = by_name.get(tab_name)
            if tab is None:
                continue
            raw = tab["inputs"].get((ref.c1, ref.r1))
            value = _numeric(raw)
            if value is not None and 0 < value <= 1 and (tab_name, ref.c1, ref.r1) not in work_by_key:
                found[(tab_name, ref.c1, ref.r1)] = value
        for cell in found:
            readers[cell] = readers.get(cell, 0) + 1
        cells = tuple(sorted(found))
        if 2 <= len(cells) <= 4 and abs(sum(found[c] for c in cells) - 1.0) <= SUM_TOLERANCE and cells not in groups:
            groups.append(cells)
    weights = []
    if groups:
        best = max(groups, key=lambda g: (readers.get(g[0], 0), len(g)))
        for n, cell in enumerate(best, start=1):
            tab = by_name[cell[0]]
            value = _numeric(tab["inputs"].get((cell[1], cell[2])))
            label = label_near(_label_map(tab), cell[1], cell[2])
            weights.append(
                {
                    "key": f"w{n}",
                    "role": role_of(label),
                    "label": label,
                    "value": value,
                    "pct": round(value * 100, 6),
                    "source": {"kind": "input_cell", "tab_index": positions[cell[0]], "cell": a1(cell[1], cell[2])},
                    "adjustable": True,
                    "group": "weights",
                    "readers": readers.get(cell, 0),
                }
            )

    # 2. numbers written inside the formulas (one per rule family): listed, not adjustable
    coefficients = []
    seen_fam: set[str] = set()
    for key in keys:
        fam = fam_of.get((key[0], a1(key[1], key[2])))
        if fam in seen_fam:
            continue
        seen_fam.add(fam)
        ast = work_by_key[key][1].get("ast")
        literals = _mul_literals(ast) if ast is not None else []
        for pos, value in enumerate(literals, start=1):
            coefficients.append(
                {
                    "key": f"c{len(coefficients) + 1}",
                    "role": "other",
                    "label": "",
                    "value": value,
                    "pct": None,
                    "source": {"kind": "formula_literal", "tab_index": positions[key[0]], "cell": a1(key[1], key[2]), "family": fam, "position": pos},
                    "adjustable": False,
                    "group": "factors",
                    "reason": "needs_lift",
                }
            )
    truncated = max(0, len(coefficients) - MAX_COEFFICIENTS)
    coefficients = coefficients[:MAX_COEFFICIENTS]

    # 3. the sheet's own words about the ratio, kept only to show a disagreement
    conflicts = []
    if weights:
        tab = by_name[next(name for name, pos in positions.items() if pos == weights[0]["source"]["tab_index"])]
        have = sorted(round(w["pct"]) for w in weights)
        for hint in text_ratio_hints(tab):
            if sorted(hint["pct"]) != have:
                conflicts.append({"text_cell": {"tab_index": positions[tab["name"]], "cell": hint["addr"]}, "text_pct": hint["pct"], "adopted": "input_cell"})

    # 4. method and parameters
    unresolved = []
    params: dict = {}
    if weights:
        roles = [w["role"] for w in weights]
        if all(r in PARAM_BY_ROLE for r in roles) and len(set(roles)) == len(roles):
            params = {PARAM_BY_ROLE[w["role"]]: w["value"] for w in weights}
        else:
            unresolved.append({"reason": "weight_roles", "keys": [w["key"] for w in weights if w["role"] not in PARAM_BY_ROLE]})
    method = "sheet_formula" if keys else "equal_split"
    if keys and not weights and not coefficients:
        unresolved.append({"reason": "no_ratio_found"})
    if not keys and any_money_fams:
        # the sheet calculates something, but no formula was recognised as the split: never fall back silently
        method = "sheet_formula"
        unresolved.append({"reason": "no_distribution_found"})
    policy = {
        "kind": KIND,
        "schema_version": VERSION,
        "guild": guild,
        "game": game,
        "origin": "sheet" if (keys or any_money_fams) else "template",
        "method": method,
        "params": params,
        "ratios": weights + coefficients,
        "ratios_truncated": truncated,
        "text_conflicts": conflicts,
        "remainder": {"to": "guild"},
        "scope": {"feature": "distribution", "excluded": list(EXCLUDED)},
        "unresolved": unresolved,
        "requires_human_review": True,
        "amount_effect": "none",
        "proof": {},
    }
    return policy


def attach_cuts(policy: dict, proposal: dict, prepared: list[dict]) -> list[str]:
    """A record layout group whose formula number the sheet derives from a sale total (`derived`) has one more ratio: the
    cut taken off the total before it is shared out. It becomes one ratio of the guild's policy (`group: cut`, key `r<n>`)
    that the existing paths change (`POST /policy/apply`, the platform's approval); groups with the same cut share one key.
    The layout group is given the key, and the formula number it replaces is marked `derived_by` (it is computed from
    each record's total, not adjusted by hand). Returns the keys added. Nothing here computes an amount."""
    groups = [g for g in ((proposal.get("layout") or {}).get("groups") or []) if g.get("derived")]
    by_cut: dict[float, list] = {}
    for group in groups:
        by_cut.setdefault(group["derived"]["cut"], []).append(group)
    by_name = {tab["name"]: tab for tab in prepared}
    added = []
    for number, (cut, members) in enumerate(by_cut.items(), start=1):
        key = f"r{number}"
        first = members[0]
        d0 = first["derived"]
        source_name = d0.get("source_tab") or first["tab"]  # the evidence may sit in another tab (a sibling week, a ledger)
        col, row = parse_a1(d0["distribute_cell"])
        label = label_near(_label_map(by_name[source_name]), col, row)
        for group in members:
            group["derived"]["cut_key"] = key
            for ratio in policy.get("ratios") or []:
                src = ratio.get("source") or {}
                if src.get("kind") == "formula_literal" and (src.get("family"), src.get("position")) == (group["derived"]["family"], group["derived"]["position"]):
                    ratio["derived_by"] = key
        policy.setdefault("ratios", []).append(
            {
                "key": key, "role": "other", "label": label, "value": cut, "pct": round(cut * 100, 6),
                "source": {"kind": "derived", "tab_index": d0.get("source_tab_index") or first["tab_index"], "cell": d0["distribute_cell"], "total_cell": d0.get("total_cell")},
                "adjustable": True, "group": "cut", "readers": len(members), "groups": [g["id"] for g in members],
            }
        )
        added.append(key)
    return added


def add_cut(work_dir, guild: str, group: dict, derived: dict, prepared: list[dict], *, dry_run: bool = False) -> str:
    """One more explained group after the run (a person's named cells, approved by a second person): the group joins the
    cut ratio with the same value, or gets a new key. Same ratio shape as `attach_cuts`. Returns the key."""
    path = current_path(work_dir, guild)
    if not path.is_file():
        raise PolicyError("no_policy")
    policy = json.loads(path.read_text(encoding="utf-8"))
    ratios = policy.setdefault("ratios", [])
    same = next((r for r in ratios if r.get("group") == "cut" and abs(float(r["value"]) - float(derived["cut"])) <= SUM_TOLERANCE), None)
    if same is not None:
        key = same["key"]
        if group["id"] not in same.get("groups", []):
            same["groups"] = [*same.get("groups", []), group["id"]]
            same["readers"] = len(same["groups"])
    else:
        used = [int(r["key"][1:]) for r in ratios if r.get("group") == "cut" and r["key"][1:].isdigit()]
        key = f"r{max(used, default=0) + 1}"
        by_name = {tab["name"]: tab for tab in prepared}
        col, row = parse_a1(derived["distribute_cell"])
        label = label_near(_label_map(by_name[derived["source_tab"]]), col, row)
        ratios.append(
            {
                "key": key, "role": "other", "label": label, "value": derived["cut"], "pct": round(derived["cut"] * 100, 6),
                "source": {"kind": "derived", "tab_index": derived["source_tab_index"], "cell": derived["distribute_cell"], "total_cell": derived.get("total_cell")},
                "adjustable": True, "group": "cut", "readers": 1, "groups": [group["id"]],
            }
        )
    for ratio in ratios:
        src = ratio.get("source") or {}
        if src.get("kind") in {"formula_literal", "input_cell"} and (src.get("family"), src.get("position")) == (derived["family"], derived["position"]):
            ratio["derived_by"] = key
    if not dry_run:
        save(path, policy)
    return key


def carry_cuts(policy: dict, prior: dict | None) -> list[str]:
    """A re-upload derives the cut from the sheet again. A cut a person had changed (a service value, D91) stays, when the
    sheet still shows the same cut at the same cells as before."""
    old = [r for r in (prior or {}).get("ratios") or [] if r.get("group") == "cut"]
    kept = []
    for ratio in policy.get("ratios") or []:
        if ratio.get("group") != "cut":
            continue
        src = ratio["source"]
        prev = next(
            (
                o for o in old
                if (o["source"].get("tab_index"), o["source"].get("cell")) == (src["tab_index"], src["cell"])
                and abs(float(o.get("sheet_value", o["value"])) - float(ratio["value"])) <= SUM_TOLERANCE
            ),
            None,
        )
        if prev is not None and abs(float(prev["value"]) - float(ratio["value"])) > SUM_TOLERANCE:
            ratio["sheet_value"], ratio["value"], ratio["pct"] = ratio["value"], prev["value"], prev["pct"]
            ratio["adjusted_by"] = prev.get("adjusted_by")
            kept.append(ratio["key"])
    return kept


def prove_default(policy: dict, stored_inputs: dict) -> dict:
    """The default policy is the sheet: every adjustable ratio equals the stored input cell it came from. A cut has no
    input cell (the sheet shows it as two typed numbers): its proof is the rate rebuilt from them, made when the layout
    was proposed (`record_layout`), so it is counted apart."""
    rows = [r for r in policy.get("ratios") or [] if r.get("adjustable") and r["source"].get("kind") != "derived"]
    same = 0
    for ratio in rows:
        got = stored_inputs.get((ratio["source"]["tab_index"], ratio["source"]["cell"]))
        if got is not None and abs(got - float(ratio["value"])) <= SUM_TOLERANCE:
            same += 1
    out = {"ratios_checked": len(rows), "equal_to_stored_input": same, "diff": len(rows) - same, "pass": same == len(rows)}
    cuts = sum(1 for r in policy.get("ratios") or [] if r.get("group") == "cut")
    if cuts:
        out["derived_cuts"] = cuts
    return out


def template_policy(basis: dict, *, guild: str = "", game: str = "") -> dict:
    """A guild without a sheet: a default from what the service already holds about it (synthetic counts in tests).

    basis: {"participation_events": int, "members": int, "members_with_power": int}. No data -> equal split;
    attendance recorded -> participation weights; attendance and combat power for most members -> 50/50.
    """
    events = int(basis.get("participation_events") or 0)
    members = int(basis.get("members") or 0)
    with_power = int(basis.get("members_with_power") or 0)
    if events > 0 and members > 0 and with_power * 10 >= members * 8:
        method, params, why = "sheet_formula", {"w_participation": 0.5, "w_power": 0.5}, "participation_and_power"
    elif events > 0:
        method, params, why = "sheet_formula", {"w_participation": 1.0, "w_power": 0.0}, "participation"
    else:
        method, params, why = "equal_split", {}, "no_records"
    ratios = [
        {
            "key": f"w{n}",
            "role": role,
            "label": "",
            "value": params[PARAM_BY_ROLE[role]],
            "pct": round(params[PARAM_BY_ROLE[role]] * 100, 6),
            "source": {"kind": "template", "tab_index": None, "cell": None},
            "adjustable": True,
            "group": "weights",
            "readers": 0,
        }
        for n, role in enumerate(("participation", "power"), start=1)
        if params
    ]
    return {
        "kind": KIND,
        "schema_version": VERSION,
        "guild": guild,
        "game": game,
        "origin": "template",
        "method": method,
        "params": params,
        "ratios": ratios,
        "ratios_truncated": 0,
        "text_conflicts": [],
        "remainder": {"to": "guild"},
        "scope": {"feature": "distribution", "excluded": list(EXCLUDED)},
        "unresolved": [],
        "requires_human_review": True,
        "amount_effect": "none",
        "proof": {"template_basis": why, "participation_events": events, "members": members, "members_with_power": with_power},
    }


def policy_reasons(policy: dict) -> list[str]:
    reasons = []
    if not isinstance(policy, dict) or policy.get("kind") != KIND:
        return ["kind"]
    if policy.get("method") not in METHODS:
        reasons.append("method")
    if policy.get("requires_human_review") is not True:
        reasons.append("review")
    if policy.get("amount_effect") != "none":
        reasons.append("amount_effect")
    if (policy.get("remainder") or {}).get("to") != "guild":
        reasons.append("remainder")
    scope = policy.get("scope") or {}
    if scope.get("feature") != "distribution" or not set(EXCLUDED) <= set(scope.get("excluded") or []):
        reasons.append("scope")
    keys = set()
    adjustable = []
    for ratio in policy.get("ratios") or []:
        if ratio.get("key") in keys:
            reasons.append("duplicate_key")
        keys.add(ratio.get("key"))
        if ratio.get("role") not in ROLES:
            reasons.append("role")
        src = ratio.get("source") or {}
        if src.get("kind") not in {"input_cell", "formula_literal", "template", "derived"}:
            reasons.append("source")
        if ratio.get("group") not in {"weights", "factors", "cut"}:
            reasons.append("group")
        if ratio.get("adjustable"):
            adjustable.append(ratio)
            if ratio.get("group") == "weights":
                ok_range = 0 <= ratio.get("value", -1) <= 1
            elif ratio.get("group") == "cut":
                ok_range = 0 <= ratio.get("value", -1) < 1
            else:
                ok_range = ratio.get("value", 0) > 0
            if not isinstance(ratio.get("value"), (int, float)) or not ok_range:
                reasons.append("value")
            if ratio.get("source", {}).get("kind") == "input_cell" and ratio.get("lifted") and not ratio.get("lifted_by"):
                reasons.append("lift_without_approval")
        elif ratio.get("reason") != "needs_lift":
            reasons.append("not_adjustable_reason")
        if len(str(ratio.get("label") or "")) > LABEL_MAX or "\n" in str(ratio.get("label") or ""):
            reasons.append("label")
    weights = [r for r in adjustable if r.get("group") == "weights"]
    if weights and abs(sum(r["value"] for r in weights) - 1.0) > 1e-6:
        reasons.append("weights_sum")
    if policy.get("params"):
        if any(k not in {"w_participation", "w_power"} for k in policy["params"]):
            reasons.append("params")
    if policy.get("origin") == "sheet" and not policy.get("ratios") and not policy.get("unresolved"):
        reasons.append("silent_empty")
    return list(dict.fromkeys(reasons))


class PolicyError(Exception):
    pass


def validate_adjustment(policy: dict, changes: dict[str, float]) -> dict[str, float]:
    """Operator changes {ratio key: percent} -> new values. Only adjustable ratios. Weights: each 0-100 and the
    group summing to 100. Factors (a lifted number such as x1.6 = 160%): above 0 and at most 100000."""
    adjustable = {r["key"]: r for r in policy.get("ratios") or [] if r.get("adjustable")}
    if not changes:
        raise PolicyError("no_change")
    merged = {key: float(r["value"]) * 100 for key, r in adjustable.items()}
    for key, pct in changes.items():
        ratio = adjustable.get(key)
        if ratio is None:
            raise PolicyError("not_adjustable")
        if not isinstance(pct, (int, float)) or isinstance(pct, bool):
            raise PolicyError("bad_percent")
        if ratio.get("derived_by"):
            raise PolicyError("derived_rate")  # computed from each record's total through the cut `derived_by`
        if ratio.get("group") == "factors":
            if not 0 < float(pct) <= 100000:
                raise PolicyError("bad_percent")
        elif ratio.get("group") == "cut":
            if not 0 <= float(pct) < 100:
                raise PolicyError("bad_percent")
        elif not 0 <= float(pct) <= 100:
            raise PolicyError("bad_percent")
        merged[key] = float(pct)
    weights = [k for k, r in adjustable.items() if r.get("group") == "weights"]
    if weights and abs(sum(merged[k] for k in weights) - 100.0) > 1e-6:
        raise PolicyError("pct_not_100")
    return {key: merged[key] / 100.0 for key in adjustable}


def save(path: Path, policy: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(policy, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def current_path(work_dir, guild: str) -> Path:
    """The policy the guild runs on now (the confirmed proposal, then every operator adjustment)."""
    return Path(work_dir) / guild / "distribution_policy.json"


def apply_adjustment(work_dir, guild: str, changes: dict[str, float], actor: str) -> dict:
    """Set ratio input cells to the operator's percentages as service input changes (recalculation, input log).

    The caller (platform) decides who may ask; money-affecting changes wait for an approver there (D16). Values
    are checked here: adjustable keys only, each 0-100, the group summing to 100. Nothing is hardcoded: the ratio
    lives in the sheet's own input cell, so the formulas stay the sheet's.
    """
    from product.service.calc_runtime import CalcRuntimeError, cmd_set, cmd_verify
    from product.service.calc_store import connect, current_definition

    path = current_path(work_dir, guild)
    if not path.is_file():
        raise PolicyError("no_policy")
    policy = json.loads(path.read_text(encoding="utf-8"))
    new_values = validate_adjustment(policy, changes)
    db = Path(work_dir) / guild / "calc.sqlite"
    tabs: list[str] = []
    if any(r["source"]["kind"] == "input_cell" for r in policy["ratios"] if r.get("adjustable")):
        if not db.is_file():
            raise PolicyError("no_calc_store")
        conn = connect(db)
        try:
            row = current_definition(conn, guild)
            if row is None:
                raise PolicyError("no_calc_store")
            tabs = [t["name"] for t in json.loads(row["definition_json"]).get("tabs") or []]
        finally:
            conn.close()
    recomputed = 0
    changed = []
    for ratio in policy["ratios"]:
        if not ratio.get("adjustable") or ratio["key"] not in new_values:
            continue
        value = new_values[ratio["key"]]
        if abs(value - float(ratio["value"])) <= SUM_TOLERANCE:
            continue
        src = ratio["source"]
        if src["kind"] == "input_cell":
            try:
                text = cmd_set(guild, db, actor, tabs[src["tab_index"] - 1], src["cell"], repr(value))
            except CalcRuntimeError as exc:
                raise PolicyError(str(exc)) from exc
            if text.startswith("recomputed "):
                recomputed += int(text.split()[1])
        if src["kind"] == "derived":
            # the cut lives in the policy (no sheet cell reads it): the next record's rate is worked out with this value
            ratio.setdefault("sheet_value", ratio["value"])
            ratio["adjusted_by"] = actor
        ratio["value"], ratio["pct"] = value, round(value * 100, 6)
        changed.append(ratio["key"])
    policy["params"] = {
        PARAM_BY_ROLE[r["role"]]: r["value"] for r in policy["ratios"] if r.get("adjustable") and r.get("group") == "weights" and r["role"] in PARAM_BY_ROLE
    } or policy["params"]
    policy["origin"] = policy.get("origin") or "sheet"
    policy["adjusted_by"] = actor
    verify_pass = True
    if tabs:
        code, _text = cmd_verify(guild, db)
        verify_pass = code == 0
    save(path, policy)
    return {"changed": changed, "recomputed": recomputed, "verify_pass": verify_pass}


def apply_lift(work_dir, guild: str, keys: list[str], actor: str, approved_by: str, *, dry_run: bool = False) -> dict:
    """Approved: give the numbers written inside formulas their own input cells so they can be adjusted.

    A person proposes (the policy lists them as `needs_lift`), a different person approves (`approved_by`), the
    chain check must stay at 0 differences or nothing is written. AI never lifts. Afterwards the ratios are
    `adjustable` factors with `lifted_by` and the usual adjustment path works on them.
    """
    from product.service.calc_lift import cmd_lift
    from product.service.calc_runtime import CalcRuntimeError

    path = current_path(work_dir, guild)
    if not path.is_file():
        raise PolicyError("no_policy")
    policy = json.loads(path.read_text(encoding="utf-8"))
    by_key = {r["key"]: r for r in policy.get("ratios") or []}
    if not keys:
        raise PolicyError("no_change")
    targets = []
    for key in keys:
        ratio = by_key.get(key)
        if ratio is None or ratio["source"].get("kind") != "formula_literal" or ratio.get("adjustable"):
            raise PolicyError("not_liftable")
        targets.append({"family": ratio["source"]["family"], "position": ratio["source"]["position"]})
    db = Path(work_dir) / guild / "calc.sqlite"
    if not db.is_file():
        raise PolicyError("no_calc_store")
    try:
        out = cmd_lift(guild, db, targets, actor=actor, approved_by=approved_by, dry_run=dry_run)
    except CalcRuntimeError as exc:
        raise PolicyError(str(exc)) from exc
    if not dry_run:
        done_by = {(d["family"], d["position"]): d for d in out["lifted"]}
        for key in keys:
            ratio = by_key[key]
            done = done_by[(ratio["source"]["family"], ratio["source"]["position"])]
            tab_index = ratio["source"]["tab_index"]
            ratio["source"] = {
                "kind": "input_cell", "tab_index": tab_index, "cell": done["cell"],
                "family": done["family"], "position": done["position"], "lifted": True,
            }
            ratio.pop("reason", None)
            ratio.update(
                adjustable=True, lifted=True, lifted_by={"actor": actor, "approved_by": approved_by},
                pct=round(done["value"] * 100, 6), sheet_value=done["value"],
            )
        policy["lifted_count"] = sum(1 for r in policy["ratios"] if r.get("lifted"))
        save(path, policy)
    done_by = {(d["family"], d["position"]): d for d in out["lifted"]}
    return {
        "dry_run": dry_run,
        "lifted": [{"key": k, **done_by[(by_key[k]["source"]["family"], by_key[k]["source"]["position"])]} for k in keys],
        "proof": out["proof"],
    }


def lifted_of(policy: dict | None) -> list[dict]:
    return [r for r in (policy or {}).get("ratios") or [] if r.get("lifted")]


def reapply_lifts(work_dir, guild: str, prior: dict | None) -> list[str]:
    """A re-upload brings the numbers back inside the formulas. Lift again what a person approved before, when
    the sheet still has the same number at the same place (family, position), and keep the service value.
    The new policy must already be saved as the current file. Returns the keys re-lifted."""
    old = {(r["source"].get("family"), r["source"].get("position")): r for r in lifted_of(prior)}
    if not old:
        return []
    path = current_path(work_dir, guild)
    policy = json.loads(path.read_text(encoding="utf-8"))
    match = {}
    for ratio in policy.get("ratios") or []:
        src = ratio.get("source") or {}
        prev = old.get((src.get("family"), src.get("position")))
        if prev is not None and src.get("kind") == "formula_literal" and not ratio.get("adjustable") and abs(float(ratio["value"]) - float(prev["sheet_value"])) <= SUM_TOLERANCE:
            match[ratio["key"]] = prev
    if not match:
        return []
    by = {(p["lifted_by"]["actor"], p["lifted_by"]["approved_by"]) for p in match.values()}
    done: list[str] = []
    for actor, approver in sorted(by):
        keys = [k for k, p in match.items() if (p["lifted_by"]["actor"], p["lifted_by"]["approved_by"]) == (actor, approver)]
        apply_lift(work_dir, guild, keys, actor, approver)
        done += keys
    for key in done:
        prev = match[key]
        if abs(float(prev["value"]) - float(prev["sheet_value"])) > SUM_TOLERANCE:
            apply_adjustment(work_dir, guild, {key: float(prev["value"]) * 100}, prev["lifted_by"]["actor"])
    return done
