"""Load one guild's confirmed sheet results into the local Postgres (B3, 028). Local only.

The rows are built by `build_payload`, which the work server also uses for a confirmed job (SQL 048
`ingest_job_store_binding`, ax-agent/jobserver/worker.py `store_binding`), so both paths write the same rows.

Reads what stream A wrote (packets CURRENT -> confirmed-<hash>.json, calc.sqlite) and writes:
calc_definitions, calc_results, calc_inputs (values as stored), service_bindings and
service_binding_items (decision keep|combine, slot, feature, part, screen, A1 geometry).
Discard and unresolved items are not written. Items with no screen are counted as unplaced.

The target is always a localhost database (GUILDOPS_V07_LOCAL_DSN). Nothing here reaches a remote
project. Synthetic folders in tests; the real folders stay under var/.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

from product.service import binding_view as bv
from product.service.store import local_dsn, run_linked_sql

ROOT = Path(__file__).resolve().parents[2]
CHUNK = 1500
GUILD_RE = re.compile(r"g-[a-z0-9-]{1,40}")


def _q(text) -> str:
    """A SQL string literal (single quotes doubled)."""
    return "'" + str(text).replace("'", "''") + "'"


def _num(value) -> str:
    if value is None:
        return "null"
    return repr(float(value)) if not float(value).is_integer() else str(int(float(value)))


def _values_rows(rows: list[str]) -> str:
    return ",\n".join(rows)


def current_digest(packet_dir: Path) -> str:
    """The confirmed packet's hash named by CURRENT ('' when there is none)."""
    current = packet_dir / "CURRENT"
    digest = current.read_text(encoding="utf-8").strip() if current.exists() else ""
    return digest if re.fullmatch(r"[0-9a-f]{64}", digest) else ""


def build_payload(confirmed: dict, calc_path: Path, binding_hash: str = "", screen_map: dict | None = None) -> dict:
    """The rows of one confirmed binding, shared by the local loader (build_sql) and the work server
    (SQL 048 `ingest_job_store_binding`): calc results and inputs as the run stored them, and the keep|combine items
    with their screen. Discard and unresolved items are dropped; an item with no screen is counted as unplaced.

    binding_hash: the confirmed packet's hash (CURRENT); empty -> the definition hash (the loader before 048)."""
    smap = screen_map or bv.load_screen_map()
    definition_hash = str(confirmed.get("definition_hash") or "")
    if not re.fullmatch(r"[0-9a-f]{64}", definition_hash):
        raise ValueError("bad_hash")
    binding_hash = binding_hash or definition_hash
    if not re.fullmatch(r"[0-9a-f]{64}", binding_hash):
        raise ValueError("bad_hash")
    if not Path(calc_path).exists():
        raise ValueError("no_confirmed_binding")
    calc = sqlite3.connect(f"file:{calc_path}?mode=ro", uri=True)
    try:
        results = calc.execute("select tab, row, col, kind, num, txt, status from calc_results").fetchall()
        inputs = calc.execute("select tab, row, col, kind, num, txt from calc_inputs").fetchall()
    finally:
        calc.close()

    slot_screen, feature_screen = smap["slots"], smap["features"]
    items: list[dict] = []
    unplaced = 0
    for item in confirmed.get("items", []):
        decision = item.get("decision")
        if decision not in ("keep", "combine"):
            continue
        if decision == "keep":
            screen = slot_screen.get(item.get("slot") or "")
        else:
            screen = feature_screen.get(item.get("feature") or "")
        if not screen:
            unplaced += 1
            continue
        geo = bv.parse_range(item.get("cells")) if item.get("type") != "tab" else None
        r1, c1, r2, c2 = geo if geo else (None, None, None, None)
        items.append({
            "id": item.get("id") or "",
            "type": item.get("type") if item.get("type") in ("tab", "input_range", "family", "reference_table") else "input_range",
            "tab": item.get("tab") or "",
            "cells": item.get("cells") or "",
            "r1": r1, "c1": c1, "r2": r2, "c2": c2,
            "decision": decision,
            "slot": item.get("slot") or None,
            "feature": item.get("feature") or None,
            "part": item.get("part") or None,
            "screen": screen,
        })
    return {
        "binding_hash": binding_hash,
        "definition_hash": definition_hash,
        "item_count": len(confirmed.get("items", [])),
        "unplaced": unplaced,
        "results": [[t, int(r), int(c), k, n, s, st or ""] for t, r, c, k, n, s, st in results],
        "inputs": [[t, int(r), int(c), k, n, s] for t, r, c, k, n, s in inputs],
        "items": items,
    }


def payload_counts(payload: dict) -> dict:
    return {"calc_results": len(payload["results"]), "calc_inputs": len(payload["inputs"]), "items": len(payload["items"]), "unplaced": payload["unplaced"]}


def _opt(value) -> str:
    return "null" if value is None else _q(value)


def _int(value) -> str:
    return "null" if value is None else str(int(value))


def build_sql(guild_folder: str, face_slug: str, pipeline_dir: Path, screen_map: dict | None = None) -> tuple[str, dict]:
    """The whole local load as one transaction, from build_payload. Returns (sql, counts)."""
    folder = pipeline_dir / guild_folder
    confirmed = bv._current_confirmed(folder / "packets" / guild_folder)
    calc_path = folder / "calc.sqlite"
    if confirmed is None or not calc_path.exists():
        raise ValueError("no_confirmed_binding")
    payload = build_payload(confirmed, calc_path, screen_map=screen_map)
    binding_hash = payload["binding_hash"]
    lines = [
        "begin;",
        "do $$",
        "declare",
        f"  v_guild uuid := guildops_v07.guild_uuid({_q(face_slug)});",
        "  v_def uuid;",
        "  v_bind uuid;",
        "begin",
        "  if v_guild is null then raise exception 'guild_missing'; end if;",
        f"  delete from guildops_v07.service_bindings where guild_id = v_guild and binding_hash = {_q(binding_hash)};",
        "  insert into guildops_v07.calc_definitions (guild_id, definition_hash, definition_json, confirmed_by, confirmed_at)",
        f"    values (v_guild, {_q(payload['definition_hash'])}, '{{}}', 'loader', now())",
        "    on conflict (guild_id, definition_hash) do update set confirmed_at = excluded.confirmed_at",
        "    returning id into v_def;",
        "  delete from guildops_v07.calc_results where definition_id = v_def;",
        "  delete from guildops_v07.calc_inputs where definition_id = v_def;",
    ]
    results, inputs = payload["results"], payload["inputs"]
    for start in range(0, len(results), CHUNK):
        values = _values_rows(
            [f"(v_guild, v_def, {_q(t)}, {r}, {c}, {_q(k)}, {_num(n)}, {_opt(s)}, {_q(st)})" for t, r, c, k, n, s, st in results[start : start + CHUNK]]
        )
        lines.append(f"  insert into guildops_v07.calc_results (guild_id, definition_id, tab, row, col, kind, num, txt, status) values\n{values};")
    for start in range(0, len(inputs), CHUNK):
        values = _values_rows(
            [f"(v_guild, v_def, {_q(t)}, {r}, {c}, {_q(k)}, {_num(n)}, {_opt(s)})" for t, r, c, k, n, s in inputs[start : start + CHUNK]]
        )
        lines.append(f"  insert into guildops_v07.calc_inputs (guild_id, definition_id, tab, row, col, kind, num, txt) values\n{values};")
    lines.append(
        "  insert into guildops_v07.service_bindings (guild_id, binding_hash, definition_hash, item_count, unplaced, confirmed_by)"
        f" values (v_guild, {_q(binding_hash)}, {_q(payload['definition_hash'])}, {payload['item_count']}, {payload['unplaced']}, 'loader')"
        " returning id into v_bind;"
    )
    items = payload["items"]
    for start in range(0, len(items), CHUNK):
        values = _values_rows([
            "(v_guild, v_bind, {id}, {type}, {tab}, {cells}, {r1}, {c1}, {r2}, {c2}, {dec}, {slot}, {feat}, {part}, {screen})".format(
                id=_q(i["id"]), type=_q(i["type"]), tab=_q(i["tab"]), cells=_q(i["cells"]),
                r1=_int(i["r1"]), c1=_int(i["c1"]), r2=_int(i["r2"]), c2=_int(i["c2"]),
                dec=_q(i["decision"]), slot=_opt(i["slot"]), feat=_opt(i["feature"]), part=_opt(i["part"]), screen=_q(i["screen"]),
            )
            for i in items[start : start + CHUNK]
        ])
        lines.append(
            "  insert into guildops_v07.service_binding_items (guild_id, binding_id, item_id, item_type, tab, cells, r1, c1, r2, c2, decision, slot, feature, part, screen) values\n"
            + values
            + ";"
        )
    lines += ["end $$;", "select 'ok' as probe;", "commit;"]
    return "\n".join(lines) + "\n", payload_counts(payload)


def load(guild_folder: str, face_slug: str, pipeline_dir: Path = bv.PIPELINE_DIR) -> dict:
    if not local_dsn():
        raise ValueError("loader_local_only")
    if not GUILD_RE.fullmatch(face_slug) or not re.fullmatch(r"g-[a-z0-9-]{1,40}", guild_folder):
        raise ValueError("bad_guild")
    sql, counts = build_sql(guild_folder, face_slug, pipeline_dir)
    run_linked_sql(sql)
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load a guild's confirmed sheet results into the local Postgres.")
    parser.add_argument("--folder", required=True, help="stream A folder under var/ax-pipeline, e.g. g-lordsnine")
    parser.add_argument("--face-slug", required=True, help="the face slug in the local database, e.g. g-lords")
    args = parser.parse_args(argv)
    try:
        counts = load(args.folder, args.face_slug)
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    print(json.dumps({"loaded": counts}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
