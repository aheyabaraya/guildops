"""Lift a number written inside a stored formula into an input cell (a person approves, the proof stays 0).

A split ratio that lives inside a formula (`E2*1.6*0.7`) cannot be adjusted without editing the formula. After an
approval this module gives that number its own service input cell on the same tab (a free cell beyond the used
range), makes every formula of the family read that cell (`E2*$Q$1*$R$1`), and keeps the change only when a full
engine recompute from exactly the new rows equals every stored result (chain check, 0 differences). Otherwise
nothing is written. The sheet's own file is never touched; the lift is service data with an input-log entry.

The numbers are the ones multiplied directly into the formula's main product, through TRUNC/ROUND wrappers: the
same ones `ax-agent/pipeline/policy.py` lists as `formula_literal`, in the same order (`position`, 1-based).
"""

from __future__ import annotations

import json
from pathlib import Path

from product.service.calc_runtime import CalcRuntimeError, _load_json, verify_rows
from product.service.calc_store import (
    connect,
    current_definition,
    list_formulas,
    list_inputs,
    list_results,
    list_rules,
    log_input_change,
)
from product.service.formula.parser import BinOp, Call, Number, Ref, UnaryOp, parse_formula
from product.service.formula.values import a1, parse_a1
from product.service.formula.workbook import encode_value, expand_rule, render_a1_formula

WRAPPERS = {"TRUNC", "ROUNDDOWN", "ROUND", "ROUNDUP", "INT", "FLOOR"}
MAX_TARGETS = 12


def literal_nodes(ast) -> list[Number]:
    """The Number nodes multiplied into the main product, in reading order."""
    node = ast
    while isinstance(node, Call) and node.name.upper() in WRAPPERS and node.args:
        node = node.args[0]
    if isinstance(node, UnaryOp):
        node = node.expr
    out: list[Number] = []

    def flat(n):
        if isinstance(n, BinOp) and n.op == "*":
            flat(n.left)
            flat(n.right)
        elif isinstance(n, Number):
            out.append(n)

    if isinstance(node, BinOp) and node.op == "*":
        flat(node)
    return out


def _replace(text: str, position: int, cell: tuple[int, int]) -> tuple[str, float]:
    ast = parse_formula(text)
    nodes = literal_nodes(ast)
    if position < 1 or position > len(nodes):
        raise CalcRuntimeError("no_such_literal")
    node = nodes[position - 1]
    value = float(node.value)
    col, row = cell
    ref = Ref(None, col, row, col, row, True, True, True, True)
    # swap the node in place: the AST object is shared, so mutate the Number into the Ref's fields
    node.__class__ = Ref
    node.__dict__.clear()
    node.__dict__.update(ref.__dict__)
    return render_a1_formula(ast), value


def cmd_lift(
    guild: str,
    db_path: Path,
    targets: list[dict],
    *,
    actor: str,
    approved_by: str,
    dry_run: bool = False,
) -> dict:
    """targets: [{"family": "f2", "position": 1}]. Returns {lifted:[{family, position, tab, cell, value}], proof, ...}.

    D95 (min, 2026-12-01): ratios, lifts included, are applied by the operator alone, so `approved_by` may be the
    `actor`. Both are still required and recorded (`lifted_by`); the proof below still has to pass."""
    if not actor or not approved_by:
        raise CalcRuntimeError("actor_missing")
    if not targets or len(targets) > MAX_TARGETS:
        raise CalcRuntimeError("bad_targets")
    conn = connect(db_path)
    try:
        current = current_definition(conn, guild)
        if current is None:
            raise CalcRuntimeError("missing_definition")
        def_id = int(current["id"])
        definition = _load_json(current)
        rules = list_rules(conn, def_id)
        exceptions = [dict(r) for r in conn.execute(
            "SELECT tab, addr, family_id, formula_text, array_ref, kind FROM calc_formulas WHERE definition_id = ?", (def_id,)
        ).fetchall()]
        inputs = list_inputs(conn, def_id)
        results = list_results(conn, def_id)
        by_tab_cols: dict[str, int] = {}
        for item in inputs:
            by_tab_cols[item["tab"]] = max(by_tab_cols.get(item["tab"], 1), int(item["col"]))
        for item in list_formulas(conn, def_id):
            loc = parse_a1(item["addr"])
            if loc:
                by_tab_cols[item["tab"]] = max(by_tab_cols.get(item["tab"], 1), loc[0])
        used = {(item["tab"], int(item["col"]), int(item["row"])) for item in inputs}
        lifted = []
        seen = set()
        new_inputs = []
        # highest position first: lifting a number shortens the list of numbers after it
        for target in sorted(targets, key=lambda t: (str(t.get("family") or ""), -int(t.get("position") or 0))):
            fam, pos = str(target.get("family") or ""), int(target.get("position") or 0)
            if (fam, pos) in seen:
                raise CalcRuntimeError("duplicate_target")
            seen.add((fam, pos))
            rule = next((r for r in rules if r["family_id"] == fam and r["kind"] == "normal"), None)
            fam_rows = [row for row in exceptions if row["family_id"] == fam and row["kind"] == "normal"]
            if rule is None and not fam_rows:
                raise CalcRuntimeError("lift_unsupported")
            tab = rule["tab"] if rule else fam_rows[0]["tab"]
            col = by_tab_cols.get(tab, 1) + 2
            while (tab, col, 1) in used:
                col += 1
            by_tab_cols[tab] = col
            used.add((tab, col, 1))
            if rule is not None:
                new_text, value = _replace(rule["formula_text"], pos, (col, 1))
            else:
                value = None
            # every other formula of the family must carry the same number at that place, else not liftable
            for row in fam_rows:
                other_nodes = literal_nodes(parse_formula(row["formula_text"]))
                if pos < 1 or pos > len(other_nodes):
                    raise CalcRuntimeError("lift_unsupported")
                if value is None:
                    value = float(other_nodes[pos - 1].value)
                elif float(other_nodes[pos - 1].value) != value:
                    raise CalcRuntimeError("lift_unsupported")
                row["formula_text"], _v = _replace(row["formula_text"], pos, (col, 1))
            if rule is not None:
                rule["formula_text"] = new_text
            kind, num, txt = encode_value(value)
            new_inputs.append({"tab": tab, "row": 1, "col": col, "kind": kind, "num": num, "txt": txt})
            lifted.append({"family": fam, "position": pos, "tab": tab, "cell": a1(col, 1), "value": value})
        formulas_all = list(exceptions)
        for rule in rules:
            formulas_all.extend(expand_rule(rule))
        code, text = verify_rows(definition, formulas_all, inputs + new_inputs, results)
        proof = {"pass": code == 0, "text": text.strip().splitlines()[0]}
        if code != 0:
            raise CalcRuntimeError("proof_diff")
        if dry_run:
            return {"dry_run": True, "lifted": lifted, "proof": proof}
        for rule in rules:
            conn.execute(
                "UPDATE calc_rules SET formula_text = ? WHERE definition_id = ? AND tab = ? AND family_id = ? AND kind = ?",
                (rule["formula_text"], def_id, rule["tab"], rule["family_id"], rule["kind"]),
            )
        for row in exceptions:
            conn.execute(
                "UPDATE calc_formulas SET formula_text = ? WHERE definition_id = ? AND tab = ? AND addr = ?",
                (row["formula_text"], def_id, row["tab"], row["addr"]),
            )
        for item in new_inputs:
            conn.execute(
                "INSERT INTO calc_inputs (definition_id, tab, row, col, kind, num, txt) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (def_id, item["tab"], item["row"], item["col"], item["kind"], item["num"], item["txt"]),
            )
            log_input_change(conn, def_id, item["tab"], item["row"], item["col"], "blank", None, None, item["kind"], item["num"], item["txt"], f"lift:{actor}>{approved_by}")
        conn.commit()
        return {"dry_run": False, "lifted": lifted, "proof": proof}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
