"""Rate evidence: where the number a sheet writes inside its formula came from, proven by the sheet's own numbers.

A `rate_rows` group multiplies a typed value by one number written inside the formula (`value x c`). When the sheet shows
how that number was worked out from a sale total, a record can carry the total and the number is computed, not typed
(`product/service/record_layout.py`). This module finds that evidence and proves it. It is deterministic code; a model
may only point at a tab and a column header (never a number), and a pointer counts only when the same proof holds.

What counts as evidence is a list of patterns in a versioned data file
(`ax-agent/feature-context/contracts/rate-evidence.v1.unapproved.json`). Each pattern names a verifier here and its
parameters. The proof is the same for every pattern: the number rebuilt from the total, the cut and the sum of the values
equals the sheet's number exactly (`rate_from_total`). A word near a cell only names a candidate; the numbers decide.

Guards against a lucky match: the proof is exact; `needs_proven_cut` patterns take only a cut this guild already proved
somewhere else; exactly one (total, cut) may fit or the group stays `rate_ambiguous`; searches have a time limit and say
so when they hit it. Nothing found is trusted twice: a later run proves it again against the new workbook (`verify_prior`)
and a relation that no longer holds is `rate_drift`, never replaced quietly.

Reasons a group keeps its number fixed: `rate_literals` (not one number in one formula family), `rate_values_empty`,
`rate_no_evidence`, `rate_ambiguous`, `rate_proof_diff`, `rate_drift`, `rate_search_limit`.
"""

from __future__ import annotations

import json
import time
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

from pipeline import policy as policy_mod
from product.service.calc_lift import literal_nodes
from product.service.formula.values import a1, parse_a1
from product.service.record_layout import rate_from_total

ROOT = Path(__file__).resolve().parents[2]
PATTERNS_FILE = ROOT / "ax-agent" / "feature-context" / "contracts" / "rate-evidence.v1.unapproved.json"
VERIFIERS = ("typed_pair", "ledger_sum")
SEARCH_SECONDS = 60.0


def load_patterns(path: Path = PATTERNS_FILE) -> dict:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    bad = pattern_problems(doc)
    if bad:
        raise ValueError("rate_evidence_patterns:" + ",".join(bad))
    return doc


def pattern_problems(doc: dict) -> list[str]:
    bad = []
    if doc.get("kind") != "rate_evidence_patterns" or not doc.get("version"):
        bad.append("kind")
    ids = set()
    for item in doc.get("patterns") or []:
        if item.get("verifier") not in VERIFIERS:
            bad.append(f"verifier:{item.get('id')}")
        if item.get("scope") not in {"same_tab", "other_tabs"}:
            bad.append(f"scope:{item.get('id')}")
        if not item.get("id") or item["id"] in ids:
            bad.append("id")
        ids.add(item.get("id"))
    shared = doc.get("shared") or {}
    if not shared.get("total_words") or not shared.get("distribute_words") or set(shared.get("rounding_rules") or []) - {"trunc", "round"}:
        bad.append("shared")
    return bad


def _decimals(value: float) -> int:
    return max(0, -Decimal(repr(float(value))).normalize().as_tuple().exponent)


def _number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


class Ctx:
    """One run's view of the workbook: label maps, typed (total, distribution) pairs and ledger sums per tab, computed once."""

    def __init__(self, prepared: list[dict], patterns: dict, *, seconds: float = SEARCH_SECONDS):
        self.prepared = prepared
        self.patterns = patterns
        self.shared = patterns["shared"]
        self.positions = {tab["name"]: int(tab.get("position") or i) for i, tab in enumerate(prepared, start=1)}
        self.by_name = {tab["name"]: tab for tab in prepared}
        self.deadline = time.monotonic() + seconds
        self.limit_hit = False
        self._labels: dict = {}
        self._pairs: dict = {}
        self._ledger: dict = {}

    def tab(self, index: int) -> dict:
        return self.prepared[index - 1]

    def labels(self, index: int) -> dict:
        if index not in self._labels:
            self._labels[index] = policy_mod._label_map(self.tab(index))
        return self._labels[index]

    def expired(self) -> bool:
        if time.monotonic() > self.deadline:
            self.limit_hit = True
        return self.limit_hit

    def pairs(self, index: int) -> list[dict]:
        """Typed numbers near a total word and near a distribution word of one tab, paired when the cut between them is a clean rate."""
        if index in self._pairs:
            return self._pairs[index]
        tab, labels, shared = self.tab(index), self.labels(index), self.shared
        near = [tuple(x) for x in shared["near_cells"]]
        totals: dict[float, list] = {}
        dists: dict[float, list] = {}
        for (col, row), raw in tab["inputs"].items():
            v = _number(raw)
            if v is None or v <= 0:
                continue
            text = " ".join(labels.get((col + dc, row + dr), "") for dc, dr in near)
            if any(word in text for word in shared["total_words"]):
                totals.setdefault(v, []).append(a1(col, row))
            if any(word in text for word in shared["distribute_words"]):
                dists.setdefault(v, []).append(a1(col, row))
        out = []
        for d, d_cells in dists.items():
            for t, t_cells in totals.items():
                cut = clean_cut(d, t, shared)
                if cut is not None:
                    out.append({"d": d, "d_cells": sorted(d_cells), "t": t, "t_cells": sorted(t_cells), "cut": cut})
        self._pairs[index] = out
        return out

    def ledger(self, index: int, params: dict, *, pointed: bool = False) -> list[dict]:
        """Sums of each numeric column of a tab per value of each key column: [{key_col, num_col, key, sum, anchor}].
        A tab the model or a person pointed at is read whatever its size (the time limit still holds)."""
        if (index, pointed) in self._ledger:
            return self._ledger[(index, pointed)]
        tab = self.tab(index)
        rows: dict[int, dict] = defaultdict(dict)
        numeric = 0
        for cell in tab["cells"].values():
            raw = cell.get("cache")
            if raw is None or str(raw) in ("", "BLANK"):
                continue
            rows[cell["row"]][cell["col"]] = (raw, bool(cell.get("has_formula")))
            if not cell.get("has_formula") and _number(raw) is not None:
                numeric += 1
        out: list[dict] = []
        if (numeric > int(params.get("max_numeric_cells_per_tab", 30000)) and not pointed) or len(rows) < 3:
            self._ledger[(index, pointed)] = out
            return out
        counts = Counter(col for r in rows.values() for col in r)
        num_cols = [c for c in counts if sum(1 for r in rows.values() if c in r and not r[c][1] and _number(r[c][0]) is not None) >= 3]
        max_keys = int(params.get("max_key_values", 400))
        key_cols = []
        for c in counts:
            distinct = {str(r[c][0]) for r in rows.values() if c in r}
            if 1 < len(distinct) <= max_keys:
                key_cols.append(c)
        for kc in key_cols:
            for nc in num_cols:
                if nc == kc:
                    continue
                if self.expired():
                    self._ledger[(index, pointed)] = out
                    return out
                sums: dict[str, float] = defaultdict(float)
                first: dict[str, int] = {}
                for row, r in rows.items():
                    if kc in r and nc in r and not r[nc][1] and _number(r[nc][0]) is not None:
                        key = str(r[kc][0])
                        sums[key] += float(r[nc][0])
                        first[key] = min(first.get(key, row), row)
                for key, s in sums.items():
                    if s > 0:
                        out.append({"key_col": kc, "num_col": nc, "key": key, "sum": s, "anchor": a1(nc, first[key])})
        self._ledger[(index, pointed)] = out
        return out


def clean_cut(d: float, t: float, shared: dict) -> float | None:
    """The cut between a typed distribution D and a typed total T, when it is a clean rate (0 <= cut < 1)."""
    if t <= 0 or d <= 0 or d > t:
        return None
    cut = 1 - d / t
    if cut >= 1 or abs(cut - round(cut, int(shared["cut_decimals"]))) > float(shared["cut_slack"]):
        return None
    return round(cut, int(shared["cut_decimals"]))


def group_facts(tab_name: str, tab: dict, members: list, value_col: int, fam_of: dict, work_by_key: dict, shared: dict) -> dict:
    """What a group's number is, before any evidence: one number written once inside one formula family. A few rows of
    another family are fine when their values are blank or 0 (a closing row); anything else is `rate_literals`."""
    families = [fam_of.get((tab_name, a1(k[1], k[2]))) for k in members]
    top, n = Counter(families).most_common(1)[0]
    if top is None or n < len(members) * float(shared["dominant_family_share"]):
        return {"status": "unexplained", "reason": "rate_literals"}
    value_of = lambda key: _number(tab["inputs"].get((value_col, key[2])))  # noqa: E731
    main = [k for k, f in zip(members, families) if f == top]
    if any(value_of(k) for k, f in zip(members, families) if f != top):
        return {"status": "unexplained", "reason": "rate_literals"}
    literals = []
    for key in main:
        ast = work_by_key[key][1].get("ast")
        literals.append([float(x.value) for x in literal_nodes(ast)] if ast is not None else [])
    if any(len(item) != 1 for item in literals) or len({item[0] for item in literals}) != 1:
        return {"status": "unexplained", "reason": "rate_literals"}
    value_sum = sum(value_of(k) or 0.0 for k in members)
    if value_sum <= 0:
        return {"status": "unexplained", "reason": "rate_values_empty"}
    rate = literals[0][0]
    return {"status": "facts", "family": top, "position": 1, "rate": rate, "digits": _decimals(rate), "value_sum": value_sum}


def _rules_for(total: float, cut: float, facts: dict, rules) -> list[str]:
    return [r for r in rules if float(rate_from_total(total, cut, facts["value_sum"], facts["digits"], r)) == facts["rate"]]


def _distribution_rules(d: float, facts: dict, rules) -> list[str]:
    """The rule that turns a typed distribution into the sheet's number (relation one: no cut involved)."""
    return [r for r in rules if float(rate_from_total(d, 0, facts["value_sum"], facts["digits"], r)) == facts["rate"]]


def _typed_candidates(ctx: Ctx, facts: dict, pattern: dict, tab_index: int, proven: set, hint_tab: int | None, only: tuple | None) -> list[dict]:
    scope_tabs = [tab_index] if pattern["scope"] == "same_tab" else [i for i in range(1, len(ctx.prepared) + 1) if i != tab_index]
    if hint_tab is not None:
        scope_tabs = [hint_tab]
    found = []
    for ti in scope_tabs:
        for pair in ctx.pairs(ti):
            if only and not ({only[0]} & set(pair["t_cells"]) and {only[1]} & set(pair["d_cells"])):
                continue
            if pattern.get("needs_proven_cut") and pair["cut"] not in proven:
                continue
            rules = _distribution_rules(pair["d"], facts, ctx.shared["rounding_rules"])
            if not rules:
                continue
            rebuilt = _rules_for(pair["t"], pair["cut"], facts, rules)
            if rebuilt:
                found.append({
                    "total": pair["t"], "cut": pair["cut"], "rules": rebuilt,
                    "evidence": {"pattern": pattern["id"], "verifier": "typed_pair", "source_tab": ctx.tab(ti)["name"], "source_tab_index": ti,
                                 "total_cell": pair["t_cells"][0], "distribute_cell": pair["d_cells"][0]},
                })
    return found


def _ledger_candidates(ctx: Ctx, facts: dict, pattern: dict, tab_index: int, proven: set, hint: dict | None) -> list[dict]:
    if not proven:
        return []
    scope_tabs = [i for i in range(1, len(ctx.prepared) + 1) if i != tab_index]
    if hint and hint.get("tab_index"):
        scope_tabs = [int(hint["tab_index"])]
    c, sv, k = facts["rate"], facts["value_sum"], facts["digits"]
    lo, hi = c * sv, (c + 10 ** -k) * sv
    found = []
    for ti in scope_tabs:
        if ctx.expired():
            break
        labels = ctx.labels(ti)
        for item in ctx.ledger(ti, pattern, pointed=bool(hint)):
            if hint and hint.get("column_label"):
                head = [labels[(item["num_col"], r)] for r in range(1, 12) if (item["num_col"], r) in labels]
                if hint["column_label"] not in head[:3]:
                    continue
            for cut in proven:
                if not lo <= item["sum"] * (1 - cut) <= hi:
                    continue
                rules = _rules_for(item["sum"], cut, facts, ctx.shared["rounding_rules"])
                if rules:
                    found.append({
                        "total": item["sum"], "cut": cut, "rules": rules,
                        "evidence": {"pattern": pattern["id"], "verifier": "ledger_sum", "source_tab": ctx.tab(ti)["name"], "source_tab_index": ti,
                                     "key_col": item["key_col"], "num_col": item["num_col"], "key": item["key"], "anchor_cell": item["anchor"]},
                    })
    return found


def _distinct(found: list[dict]) -> list[dict]:
    seen, out = set(), []
    for item in found:
        key = (round(item["total"], 6), item["cut"])
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def find_by_pattern(ctx: Ctx, facts: dict, pattern: dict, tab_index: int, proven: set, hint: dict | None = None) -> tuple[dict | None, str]:
    """(candidate | None, reason): one pattern, one group. More than one distinct (total, cut) is ambiguous, never a pick."""
    limit = pattern.get("max_relative_resolution")
    if limit is not None and 10 ** -facts["digits"] / facts["rate"] > float(limit):
        return None, "rate_no_evidence"  # too coarse to tell another tab's pair from this one by number alone
    if pattern["verifier"] == "typed_pair":
        found = _typed_candidates(ctx, facts, pattern, tab_index, proven, (hint or {}).get("tab_index"), None)
    else:
        found = _ledger_candidates(ctx, facts, pattern, tab_index, proven, hint)
    found = _distinct(found)
    if not found:
        return None, "rate_no_evidence"
    if len(found) > 1:
        return None, "rate_ambiguous"
    return found[0], ""


def verify_named(ctx: Ctx, facts: dict, tab_index: int, total_cell: str, distribute_cell: str) -> tuple[dict | None, str]:
    """A person named the two cells: the same relation must hold on exactly those cells (no word needed)."""
    tab = ctx.tab(tab_index)
    tc, dc = parse_a1(total_cell), parse_a1(distribute_cell)
    if tc is None or dc is None:
        return None, "rate_no_evidence"
    t, d = _number(tab["inputs"].get(tc)), _number(tab["inputs"].get(dc))
    if t is None or d is None:
        return None, "rate_no_evidence"
    cut = clean_cut(d, t, ctx.shared)
    if cut is None:
        return None, "rate_proof_diff"
    rules = _distribution_rules(d, facts, ctx.shared["rounding_rules"])
    rebuilt = _rules_for(t, cut, facts, rules) if rules else []
    if not rebuilt:
        return None, "rate_proof_diff"
    return {
        "total": t, "cut": cut, "rules": rebuilt,
        "evidence": {"pattern": "named_cells", "verifier": "typed_pair", "source_tab": tab["name"], "source_tab_index": tab_index,
                     "total_cell": total_cell, "distribute_cell": distribute_cell},
    }, ""


def verify_prior(ctx: Ctx, facts: dict, derived: dict) -> tuple[dict | None, str]:
    """Prove again, against this workbook, what an earlier run (or a person) found: the same cells, the same relation."""
    ev = derived.get("evidence") or {}
    ti = ctx.positions.get(ev.get("source_tab"))
    if ti is None:
        return None, "rate_drift"
    if ev.get("verifier") == "typed_pair":
        cand, _reason = verify_named(ctx, facts, ti, ev.get("total_cell", ""), ev.get("distribute_cell", ""))
        if cand is None or cand["cut"] != derived.get("cut"):
            return None, "rate_drift"
        cand["evidence"] = dict(ev, source_tab_index=ti)
        return cand, ""
    if ev.get("verifier") == "ledger_sum":
        pattern = next((p for p in ctx.patterns["patterns"] if p["verifier"] == "ledger_sum"), {})
        for item in ctx.ledger(ti, pattern):
            if (item["key_col"], item["num_col"], item["key"]) == (ev.get("key_col"), ev.get("num_col"), ev.get("key")):
                rules = _rules_for(item["sum"], derived["cut"], facts, ctx.shared["rounding_rules"])
                if rules:
                    return {"total": item["sum"], "cut": derived["cut"], "rules": rules, "evidence": dict(ev, source_tab_index=ti, anchor_cell=item["anchor"])}, ""
        return None, "rate_drift"
    return None, "rate_drift"


def solve(ctx: Ctx, groups: dict, *, prior: dict | None = None, hints: dict | None = None, named: dict | None = None) -> dict:
    """groups: {gid: {"facts": ..., "tab_index": n}}. prior: {gid: earlier derived}. hints: {gid: {"tab_index", "column_label"}}.
    named: {gid: {"tab_index", "total_cell", "distribute_cell"}} (a person's nomination, already approved by a second person).
    Returns {gid: {"candidate": ..., "source": ..., "reason": ...}} where candidate is None when nothing was proven."""
    out: dict = {gid: {"candidate": None, "source": "", "carried": False, "reason": g["facts"]["reason"] if g["facts"]["status"] != "facts" else "rate_no_evidence"} for gid, g in groups.items()}
    live = {gid for gid, g in groups.items() if g["facts"]["status"] == "facts"}
    for gid in sorted(live & set(prior or {})):
        cand, reason = verify_prior(ctx, groups[gid]["facts"], prior[gid])
        if cand is None:
            out[gid].update(reason=reason)
            live.discard(gid)  # drift: nothing replaces it quietly; a person decides
        else:
            out[gid].update(candidate=cand, source=prior[gid].get("source") or "pattern", carried=True)
            live.discard(gid)
    for gid in sorted(live & set(named or {})):
        spec = named[gid]
        cand, reason = verify_named(ctx, groups[gid]["facts"], int(spec["tab_index"]), spec["total_cell"], spec["distribute_cell"])
        if cand is not None:
            out[gid].update(candidate=cand, source="nominated")
            live.discard(gid)
        else:
            out[gid].update(reason="rate_named_" + reason.removeprefix("rate_"))
            live.discard(gid)
    patterns = ctx.patterns["patterns"]
    for _round in range(3):
        proven = {o["candidate"]["cut"] for o in out.values() if o["candidate"]}
        progressed = False
        for gid in sorted(live):
            facts, tab_index = groups[gid]["facts"], groups[gid]["tab_index"]
            reason = "rate_no_evidence"
            for pattern in patterns:
                if pattern.get("needs_proven_cut") and not proven:
                    continue
                if ctx.expired():
                    reason = "rate_search_limit"
                    break
                cand, why = find_by_pattern(ctx, facts, pattern, tab_index, proven)
                if cand is not None:
                    out[gid].update(candidate=cand, source="pattern")
                    progressed = True
                    break
                if why == "rate_ambiguous":
                    reason = why
            out[gid]["reason"] = reason if out[gid]["candidate"] is None else ""
            if out[gid]["candidate"] is not None:
                live.discard(gid)
        if not progressed:
            break
    for gid in sorted(live & set(hints or {})):
        hint = hints[gid]
        for pattern in patterns:
            cand, _why = find_by_pattern(ctx, groups[gid]["facts"], pattern, groups[gid]["tab_index"], {o["candidate"]["cut"] for o in out.values() if o["candidate"]}, hint)
            if cand is not None:
                out[gid].update(candidate=cand, source="model_hypothesis", reason="")
                break
    if ctx.limit_hit:
        for o in out.values():
            if o["candidate"] is None and o["reason"] == "rate_no_evidence":
                o["reason"] = "rate_search_limit"
    return out


def finish(facts: dict, cand: dict, common: set, source: str, carried: bool = False, adopted_by: dict | None = None) -> tuple[dict, dict | None]:
    """One rounding rule for the guild when the sheets agree, then the proof from the total (exact). -> (rate, derived)."""
    pool = common or set(cand["rules"])
    rule = next(r for r in ("trunc", "round") if r in pool)
    rebuilt = float(rate_from_total(cand["total"], cand["cut"], facts["value_sum"], facts["digits"], rule))
    if rebuilt != facts["rate"]:
        return {"mode": "fixed", "reason": "rate_proof_diff"}, None
    ev = cand["evidence"]
    derived = {
        "kind": "per_value_from_total", "status": "proven", "family": facts["family"], "position": facts["position"],
        "digits": facts["digits"], "rounding": rule, "cut": cand["cut"], "cut_key": None,
        "total_cell": ev.get("total_cell"), "distribute_cell": ev.get("distribute_cell") or ev.get("anchor_cell"),
        "source_tab": ev["source_tab"], "source_tab_index": ev["source_tab_index"], "evidence": ev, "source": source, "carried": carried,
    }
    if adopted_by:
        derived["adopted_by"] = adopted_by
    return {"mode": "derived", "reason": ""}, derived


def public_derived(derived: dict | None) -> dict | None:
    """What may be shared: pattern, source tab number, cut, rounding. No tab or member names, no key values."""
    if not derived:
        return None
    ev = derived.get("evidence") or {}
    return {
        "status": derived["status"], "digits": derived["digits"], "rounding": derived["rounding"], "cut": derived["cut"], "cut_key": derived.get("cut_key"),
        "pattern": ev.get("pattern"), "verifier": ev.get("verifier"), "source": derived.get("source"), "carried": derived.get("carried", False), "source_tab_index": derived.get("source_tab_index"),
        "total_cell": derived.get("total_cell"), "distribute_cell": derived.get("distribute_cell"),
    }


class AdoptError(Exception):
    """A person's nomination was refused; `args[0]` is the reason."""


def adopt_named(work_dir, guild: str, workbook_path, group_id: str, tab_index: int, total_cell: str, distribute_cell: str,
                actor: str, approved_by: str, *, dry_run: bool = False) -> dict:
    """A person names the two cells (T and D) the rate came from; a second person approves. The sheet is read again here:
    the same proof as every pattern must hold on exactly those cells, and the workbook must be the one the layout was made
    from. On success the group is `derived` (source `nominated`, `adopted_by` kept), joins the policy's cut ratio, and later
    runs prove it again. Refusals: approver_must_differ, no_layout, no_group, already_derived, no_facts, workbook_changed,
    no_workbook_hash, bad_tab, rate_named_* (the proof did not hold)."""
    import hashlib

    from pipeline.record_layout import LAYOUT_FILE
    from product.service.formula.workbook import load_prepared

    if not approved_by or approved_by == actor:
        raise AdoptError("approver_must_differ")
    path = Path(work_dir) / guild / LAYOUT_FILE
    if not path.is_file():
        raise AdoptError("no_layout")
    layout = json.loads(path.read_text(encoding="utf-8"))
    group = next((g for g in layout.get("groups") or [] if g["id"] == group_id), None)
    if group is None or group["shape"] != "rate_rows":
        raise AdoptError("no_group")
    if group.get("derived"):
        raise AdoptError("already_derived")
    if not group.get("rate_facts"):
        raise AdoptError("no_facts")
    if not layout.get("workbook_sha256"):
        raise AdoptError("no_workbook_hash")
    if hashlib.sha256(Path(workbook_path).read_bytes()).hexdigest() != layout["workbook_sha256"]:
        raise AdoptError("workbook_changed")
    _raw, prepared = load_prepared(Path(workbook_path))
    ctx = Ctx(prepared, load_patterns())
    if not 1 <= int(tab_index) <= len(prepared):
        raise AdoptError("bad_tab")
    facts = dict(group["rate_facts"], status="facts")
    cand, reason = verify_named(ctx, facts, int(tab_index), total_cell, distribute_cell)
    if cand is None:
        raise AdoptError("rate_named_" + reason.removeprefix("rate_"))
    # the guild's rounding rule: keep the one its other proven groups use when this group fits it
    others = [set(["trunc" if g["derived"]["rounding"] == "trunc" else "round"]) for g in layout["groups"] if g.get("derived")]
    common = set.intersection(*others, set(cand["rules"])) if others else set()
    rate, derived = finish(facts, cand, common, "nominated", False, {"actor": actor, "approved_by": approved_by})
    if derived is None:
        raise AdoptError("rate_named_proof_diff")
    out = {"dry_run": dry_run, "group": group_id, "cut": derived["cut"], "rounding": derived["rounding"], "digits": derived["digits"], "pattern": "named_cells"}
    key = policy_mod.add_cut(work_dir, guild, group, derived, prepared, dry_run=dry_run)
    derived["cut_key"] = key
    out["cut_key"] = key
    if not dry_run:
        group["rate"], group["derived"] = rate, derived
        path.write_text(json.dumps(layout, ensure_ascii=False, indent=2), encoding="utf-8")
    return out
