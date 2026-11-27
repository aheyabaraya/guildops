#!/usr/bin/env python3
"""Generate the shared docs from code. Deterministic: same code, same output.

    python3 check/docgen.py --write   # regenerate sources/docs/generated/*
    python3 check/docgen.py --check   # exit 1 if a generated file is stale (CI, PR check)

Outputs (never edit by hand):
- FUNCTIONAL_MAP.md  areas and tabs per role, every route with roles and actions, test index
- USER_FLOWS.md      flows from sources/docs/flows.json, validated against the routes and areas
- DB_SCHEMA.md       final guildops_v07 tables, keys, RLS, functions and grants from schema/v07/*.sql
- CODE_TREE.md       tracked folders with notes from sources/docs/tree-notes.json
- site/*.html        the same, as a shareable HTML site with mermaid diagrams (check/docsite.py)

Reads only tracked repository files. Never reads var/, workbooks, screenshots or env files.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from docsite import render_site  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "sources" / "docs" / "generated"
FLOWS = ROOT / "sources" / "docs" / "flows.json"
TREE_NOTES = ROOT / "sources" / "docs" / "tree-notes.json"
APP = ROOT / "face" / "app"
V07 = ROOT / "schema" / "v07"
HEADER = (
    "<!-- 생성 문서. `python3 check/docgen.py --write`로 만든다. 손으로 고치지 않는다. "
    "CI가 코드와 같은지 검사한다. -->\n\n"
)
GENERATED = (
    "FUNCTIONAL_MAP.md",
    "USER_FLOWS.md",
    "DB_SCHEMA.md",
    "CODE_TREE.md",
    "site/site.css",
    "site/index.html",
    "site/functional.html",
    "site/flows.html",
    "site/db.html",
    "site/tree.html",
)
ROLES = ("member", "operator", "approver")
ROLE_KO = {"member": "구성원", "operator": "총무", "approver": "승인자"}


class DocgenError(Exception):
    pass


# ---------------------------------------------------------------- face: areas and routes


def face_query() -> dict:
    script = (
        "const q = await import(process.argv[1]);"
        "const out = {"
        " areas: Object.entries(q.AREAS).map(([id, m]) => ({ id, label: m.label, roles: m.roles })),"
        " main: q.MAIN_AREAS,"
        " guildTabs: Object.fromEntries(['member','operator','approver'].map((r) => [r, q.guildTabsFor(r)])),"
        " bankTabs: q.BANK_TABS_ALL,"
        " periods: Object.values(q.PERIODS).map((p) => ({ key: p.key, label: p.label }))"
        "};"
        "process.stdout.write(JSON.stringify(out));"
    )
    target = (ROOT / "face" / "lib" / "query.js").as_uri()
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script, target],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        raise DocgenError(f"node query failed: {result.stderr.strip()[:300]}")
    return json.loads(result.stdout)


def _strings(text: str) -> list[str]:
    return re.findall(r'"([^"\\]*)"', text)


def route_path(path: Path) -> str:
    rel = path.relative_to(APP).as_posix()
    rel = re.sub(r"/?(route|page)\.js$", "", rel)
    return "/" + rel if rel else "/"


def scan_route(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    methods = sorted(set(re.findall(r"export\s+(?:async\s+)?function\s+(GET|POST|PUT|PATCH|DELETE)\b", text)))
    kind = "page" if path.name == "page.js" else "route"
    if kind == "page":
        methods = ["GET"]
    actions: dict[str, list[str]] = {}
    match = re.search(r"const\s+ROLES\s*=\s*\{([\s\S]*?)\};", text)
    if match:
        for name, roles in re.findall(r"(\w+)\s*:\s*\[([^\]]*)\]", match.group(1)):
            actions[name] = [r for r in _strings(roles) if r in ROLES]
    for prefix, roles in re.findall(r"const\s+(\w+)_ACTIONS\s*=\s*new\s+Set\(\[([^\]]*)\]\)", text):
        granted = {
            "OPERATOR": ["operator"],
            "STAFF": ["operator", "approver"],
            "APPROVER": ["approver"],
            "MEMBER": list(ROLES),
        }.get(prefix, [])
        for name in _strings(roles):
            actions.setdefault(name, granted)
    for name in re.findall(r'action\s*===\s*"([a-z_]+)"', text):
        actions.setdefault(name, [])
    for name in re.findall(r'get\([^)]*"action"\)\s*\|\|\s*"([a-z_]+)"', text):
        actions.setdefault(name, [])
    route_roles: list[str] = []
    for roles in re.findall(r"gateWrite\(\s*request\s*,\s*guild\s*,\s*\[([^\]]*)\]", text):
        route_roles += [r for r in _strings(roles) if r in ROLES]
    for roles in re.findall(r"roles\s*:\s*\[([^\]]*)\]", text):
        route_roles += [r for r in _strings(roles) if r in ROLES]
    note_lines = []
    head = text.split("export ", 1)[0] if "export " in text else text
    for line in head.splitlines():
        stripped = line.strip()
        if stripped.startswith("//"):
            note_lines.append(stripped.lstrip("/ ").strip())
    return {
        "path": route_path(path),
        "file": path.relative_to(ROOT).as_posix(),
        "kind": kind,
        "methods": methods,
        "roles": sorted(set(route_roles), key=ROLES.index),
        "actions": {k: sorted(set(v), key=ROLES.index) for k, v in sorted(actions.items())},
        "note": " ".join(note_lines),
    }


def scan_routes() -> list[dict]:
    files = sorted(list(APP.rglob("route.js")) + list(APP.rglob("page.js")))
    return [scan_route(path) for path in files]


def scan_tests() -> list[dict]:
    out = []
    for path in sorted((ROOT / "service").glob("test_*face*.py")):
        text = path.read_text(encoding="utf-8")
        names = re.findall(r"^\s+def\s+(test_\w+)\s*\(", text, re.MULTILINE)
        out.append({"file": path.relative_to(ROOT).as_posix(), "names": names})
    for path in sorted((ROOT / "face" / "lib").rglob("*.test.mjs")):
        text = path.read_text(encoding="utf-8")
        names = re.findall(r'^test\(\s*"((?:[^"\\]|\\.)*)"', text, re.MULTILINE)
        out.append({"file": path.relative_to(ROOT).as_posix(), "names": names})
    return out


def _roles_text(roles: list[str]) -> str:
    return ", ".join(ROLE_KO[r] for r in roles) if roles else "—"


def render_functional(query: dict, routes: list[dict], tests: list[dict]) -> str:
    lines = [HEADER, "# 기능 지도 (생성)\n\n"]
    lines.append(
        "지금 코드가 여는 화면·경로·작업을 코드에서 뽑았다. 설명 문장과 이유는 "
        "`sources/docs/FUNCTIONAL_SPEC.md`, 흐름은 `USER_FLOWS.md`, DB는 `DB_SCHEMA.md`.\n\n"
    )
    lines.append("## 영역과 역할\n\n| 영역 | 이름 | 구성원 | 총무 | 승인자 |\n| --- | --- | --- | --- | --- |\n")
    for area in query["areas"]:
        marks = ["○" if r in area["roles"] else "" for r in ROLES]
        lines.append(f"| `{area['id']}` | {area['label']} | {' | '.join(marks)} |\n")
    lines.append("\n주 영역(모든 역할): " + ", ".join(f"`{a}`" for a in query["main"]) + "\n\n")
    lines.append("기간: " + ", ".join(f"`{p['key']}` {p['label']}" for p in query["periods"]) + "\n\n")
    lines.append("## 길드관리 탭(보는 사람에 따라 이름이 다르다)\n\n| 탭 | 구성원 | 총무 | 승인자 |\n| --- | --- | --- | --- |\n")
    ids = [tab[0] for tab in query["guildTabs"]["member"]]
    labels = {role: dict(query["guildTabs"][role]) for role in ROLES}
    for tab in ids:
        lines.append(f"| `{tab}` | {' | '.join(labels[r].get(tab, '') for r in ROLES)} |\n")
    lines.append("\n## 은행관리 탭\n\n| 탭 | 이름 |\n| --- | --- |\n")
    for tab, label in query["bankTabs"]:
        lines.append(f"| `{tab}` | {label} |\n")
    lines.append("\n게임에 따라 `support`(히트2 없음)와 `warehouse`(히트2만)가 빠진다.\n\n")
    lines.append("## 경로\n\n| 경로 | 메서드 | 역할(코드) | 작업 → 역할 | 설명(파일 머리 주석) |\n| --- | --- | --- | --- | --- |\n")
    for route in routes:
        actions = "; ".join(
            f"`{name}`" + (f" → {_roles_text(roles)}" if roles else "") for name, roles in route["actions"].items()
        ) or "—"
        note = route["note"].replace("|", "\\|")[:300] or "—"
        lines.append(
            f"| `{route['path']}` | {', '.join(route['methods']) or '—'} | {_roles_text(route['roles'])} | {actions} | {note} |\n"
        )
    total = sum(len(item["names"]) for item in tests)
    lines.append(f"\n## 테스트 목록 ({total}개 이름)\n\n")
    lines.append("테스트는 출시된 진입점을 부르고 나쁜 경우를 실패시킨다(AGENTS 완료의 정의). 이름이 곧 지키는 동작이다.\n\n")
    for item in tests:
        lines.append(f"<details><summary><code>{item['file']}</code> · {len(item['names'])}</summary>\n\n")
        for name in item["names"]:
            lines.append(f"- {name}\n")
        lines.append("\n</details>\n\n")
    return "".join(lines)


# ---------------------------------------------------------------- flows


def validate_flows(flows: dict, query: dict, routes: list[dict]) -> list[str]:
    errors = []
    areas = {a["id"] for a in query["areas"]}
    area_roles = {a["id"]: set(a["roles"]) for a in query["areas"]}
    guild_tabs = {t[0] for t in query["guildTabs"]["member"]}
    bank_tabs = {t[0] for t in query["bankTabs"]}
    by_path = {r["path"]: r for r in routes}
    seen = set()
    for flow in flows.get("flows", []):
        fid = flow.get("id", "?")
        if fid in seen:
            errors.append(f"{fid}: duplicate flow id")
        seen.add(fid)
        for index, step in enumerate(flow.get("steps", []), start=1):
            where = f"{fid} step {index}"
            actor = step.get("actor")
            if actor not in ROLES:
                errors.append(f"{where}: unknown actor {actor!r}")
            if "screen" in step:
                area = step["screen"].get("area")
                tab = step["screen"].get("tab")
                if area not in areas:
                    errors.append(f"{where}: unknown area {area!r}")
                elif actor in ROLES and actor not in area_roles[area]:
                    errors.append(f"{where}: {actor} cannot open area {area!r}")
                if tab and area == "guild" and tab not in guild_tabs:
                    errors.append(f"{where}: unknown guild tab {tab!r}")
                if tab and area == "bank" and tab not in bank_tabs:
                    errors.append(f"{where}: unknown bank tab {tab!r}")
            elif "call" in step:
                call = step["call"]
                route = by_path.get(call.get("route"))
                method = call.get("method", "POST")
                if not route:
                    errors.append(f"{where}: unknown route {call.get('route')!r}")
                    continue
                if method not in route["methods"]:
                    errors.append(f"{where}: {call.get('route')} has no {method}")
                action = call.get("action")
                if action and action not in route["actions"]:
                    errors.append(f"{where}: {call.get('route')} has no action {action!r}")
                if action and route["actions"].get(action) and actor not in route["actions"][action]:
                    errors.append(f"{where}: {actor} cannot run {action!r} on {call.get('route')}")
            else:
                errors.append(f"{where}: step needs screen or call")
    return errors


def _mermaid_label(text: str) -> str:
    return text.replace('"', "'").replace("|", "/")


def flow_edges(steps: list[dict]) -> list[str]:
    """Solid arrows for the main path. `alt` = alternative to the previous main step
    (dashed from that step's predecessor). `optional` = may be skipped (dashed through, plus a skip arrow)."""
    edges: list[str] = []
    prev_main = None  # last main step index
    before_main = None  # main step before prev_main
    pending_skip = None
    for index, step in enumerate(steps, start=1):
        if step.get("alt"):
            source = before_main if before_main else prev_main
            if source:
                edges.append(f"  s{source} -.->|또는| s{index}\n")
            continue
        if step.get("optional"):
            if prev_main:
                edges.append(f"  s{prev_main} -.-> s{index}\n")
            pending_skip = (prev_main, index)
            continue
        if pending_skip:
            skip_from, optional_index = pending_skip
            edges.append(f"  s{optional_index} -.-> s{index}\n")
            if skip_from:
                edges.append(f"  s{skip_from} --> s{index}\n")
            pending_skip = None
        elif prev_main:
            edges.append(f"  s{prev_main} --> s{index}\n")
        before_main, prev_main = prev_main, index
    return edges


# Short Korean verbs for calls in the one-picture overview. Unknown calls fall back to the path.
CALL_KO = {
    ("/g/[guild]/screenshot", None): "사진 읽기",
    ("/g/[guild]/screenshot/confirm", None): "줄 확인·초안",
    ("/g/[guild]/roster", "record"): "명단만 기록",
    ("/g/[guild]/roster", "set"): "명단 고치기",
    ("/g/[guild]/roster", "confirm"): "명단 확정",
    ("/g/[guild]/roster", "candidate"): "후보 올리기",
    ("/g/[guild]/roster", "approve_candidate"): "명단에 넣기",
    ("/g/[guild]/roster", "reject_candidate"): "후보 빼기",
    ("/g/[guild]/approve", None): "은행 반영",
    ("/g/[guild]/withdrawals", "request"): "출금 요청",
    ("/g/[guild]/withdrawals", "cancel"): "요청 취소",
    ("/g/[guild]/withdrawals", "process"): "출금 처리",
    ("/g/[guild]/withdrawals", "reject"): "출금 거절",
    ("/g/[guild]/withdrawals", "confirm"): "사후 확인",
    ("/g/[guild]/auctions", "open"): "경매 열기",
    ("/g/[guild]/auctions", "close"): "경매 마감",
    ("/g/[guild]/bids", "place"): "입찰",
    ("/g/[guild]/deliveries", "done"): "전달함",
    ("/g/[guild]/deliveries", "confirm"): "전달 확인",
    ("/g/[guild]/opening", "approve"): "시작 잔액 승인",
    ("/g/[guild]/intake", "place"): "탭 자리 정하기",
    ("/g/[guild]/intake", "commit"): "넣기 확정",
    ("/g/[guild]/invites", None): "초대 링크",
    ("/invite/[token]", None): "링크 열기",
    ("/invite", None): "들어가기",
}


def _place(step: dict, labels: dict, tab_labels: dict) -> str:
    if "screen" in step:
        sc = step["screen"]
        name = labels.get(sc["area"], sc["area"])
        if sc.get("tab"):
            name += "/" + tab_labels.get((sc["area"], sc["tab"], step.get("actor")), sc["tab"])
        return name
    call = step["call"]
    known = CALL_KO.get((call["route"], call.get("action")))
    if known:
        return known
    tail = call["route"].rstrip("/").split("/")[-1]
    return f"{tail} {call['action']}" if call.get("action") else tail


def flows_overview(flows: dict, query: dict) -> str:
    """All flows on one picture: each flow is a lane of role hand-offs (consecutive steps by the
    same role fold into one box listing the screens and actions)."""
    labels = {a["id"]: a["label"] for a in query["areas"]}
    tab_labels = {}
    for role in ROLES:
        for tab, label in query["guildTabs"][role]:
            tab_labels[("guild", tab, role)] = label
        for tab, label in query["bankTabs"]:
            tab_labels[("bank", tab, role)] = label
    lines = ["flowchart TB\n"]
    for fi, flow in enumerate(flows.get("flows", [])):
        segments: list[tuple[str, list[str]]] = []
        for step in flow["steps"]:
            if step.get("alt"):
                continue
            # An optional step by another role is a side path, not a hand-off on the main line.
            if step.get("optional") and segments and segments[-1][0] != step["actor"]:
                continue
            place = _place(step, labels, tab_labels)
            if segments and segments[-1][0] == step["actor"]:
                if place not in segments[-1][1]:
                    segments[-1][1].append(place)
            else:
                segments.append((step["actor"], [place]))
        lines.append(f"  subgraph f{fi}[\"{_mermaid_label(flow['title'])}\"]\n    direction LR\n")
        for si, (actor, places) in enumerate(segments):
            body = " → ".join(_mermaid_label(p) for p in places[:5]) + (" …" if len(places) > 5 else "")
            lines.append(f"    f{fi}s{si}[\"<b>{ROLE_KO[actor]}</b><br/>{body}\"]:::{actor}\n")
        for si in range(1, len(segments)):
            lines.append(f"    f{fi}s{si - 1} --> f{fi}s{si}\n")
        lines.append("  end\n")
    lines.append("  classDef member fill:#E6ECF4,stroke:#46678F,color:#1E2229\n")
    lines.append("  classDef operator fill:#F5EDE0,stroke:#87632C,color:#1E2229\n")
    lines.append("  classDef approver fill:#E5F0EA,stroke:#367253,color:#1E2229\n")
    return "".join(lines)


def db_overview(db: dict) -> str:
    """Domains as boxes; an arrow means tables in the target domain reference tables in the source
    domain (parent → child), labelled with the number of foreign keys."""
    tables = db["tables"]
    domain_of = {}
    for di, (title, names) in enumerate(DOMAINS):
        for name in names:
            if name in tables:
                domain_of[name] = di
    other = len(DOMAINS)
    for name in tables:
        domain_of.setdefault(name, other)
    titles = [t for t, _ in DOMAINS] + ["기타"]
    members: dict[int, list[str]] = {}
    for name, di in domain_of.items():
        members.setdefault(di, []).append(name)
    edges: dict[tuple[int, int], int] = {}
    for name in tables:
        for _col, target in tables[name]["fks"]:
            if target in tables:
                a, b = domain_of[target], domain_of[name]
                if a != b:
                    edges[(a, b)] = edges.get((a, b), 0) + 1
    lines = ["flowchart LR\n"]
    for di in sorted(members):
        names = sorted(members[di])
        shown = ", ".join(names[:4]) + (f" 외 {len(names) - 4}" if len(names) > 4 else "")
        lines.append(f"  d{di}[\"<b>{_mermaid_label(titles[di])}</b> · 표 {len(names)}<br/><small>{_mermaid_label(shown)}</small>\"]\n")
    for (a, b), n in sorted(edges.items()):
        lines.append(f"  d{a} -->|{n}| d{b}\n")
    return "".join(lines)


def render_flows(flows: dict, query: dict) -> str:
    labels = {a["id"]: a["label"] for a in query["areas"]}
    lines = [HEADER, "# 유저 플로우 (생성)\n\n"]
    lines.append(
        "정의는 `sources/docs/flows.json`. 단계가 가리키는 영역·탭·경로·작업은 생성할 때 코드와 대조한다"
        "(없으면 CI 실패). 역할별 열은 누가 그 단계를 하는지다.\n\n"
    )
    lines.append("## 한눈에\n\n흐름마다 한 줄. 상자는 같은 역할이 이어서 하는 단계 묶음이고, 화살표는 다음 사람에게 넘어가는 지점이다.\n\n")
    lines.append("```mermaid\n" + flows_overview(flows, query) + "```\n\n")
    for flow in flows.get("flows", []):
        lines.append(f"## {flow['title']}\n\n")
        if flow.get("decisions"):
            lines.append("근거: " + ", ".join(flow["decisions"]) + "\n\n")
        lines.append("```mermaid\n" + flow_mermaid(flow, labels) + "```\n\n| # | 누가 | 화면·호출 | 하는 일 |\n| --- | --- | --- | --- |\n")
        for index, step in enumerate(flow["steps"], start=1):
            if "screen" in step:
                sc = step["screen"]
                where = f"화면 `{sc['area']}`" + (f" / `{sc['tab']}`" if sc.get("tab") else "")
            else:
                call = step["call"]
                where = f"`{call.get('method', 'POST')} {call['route']}`" + (
                    f" `action={call['action']}`" if call.get("action") else ""
                )
            tag = " (또는)" if step.get("alt") else " (선택)" if step.get("optional") else ""
            lines.append(f"| {index}{tag} | {ROLE_KO.get(step.get('actor'), '?')} | {where} | {step['label']} |\n")
        lines.append("\n")
    return "".join(lines)


def flow_mermaid(flow: dict, labels: dict) -> str:
    lines = ["flowchart LR\n"]
    actors = [r for r in ROLES if any(s.get("actor") == r for s in flow["steps"])]
    for role in actors:
        lines.append(f"  subgraph {role}[\"{ROLE_KO[role]}\"]\n")
        for index, step in enumerate(flow["steps"], start=1):
            if step.get("actor") != role:
                continue
            if "screen" in step:
                sc = step["screen"]
                where = labels.get(sc["area"], sc["area"]) + (f" · {sc['tab']}" if sc.get("tab") else "")
            else:
                call = step["call"]
                where = f"{call.get('method', 'POST')} {call['route']}" + (
                    f" {call['action']}" if call.get("action") else ""
                )
            lines.append(f"    s{index}[\"{index}. {_mermaid_label(step['label'])}<br/><small>{_mermaid_label(where)}</small>\"]\n")
        lines.append("  end\n")
    lines += flow_edges(flow["steps"])
    return "".join(lines)


# ---------------------------------------------------------------- DB


def _strip_sql(text: str) -> tuple[str, list[str]]:
    bodies: list[str] = []

    def keep(match: re.Match) -> str:
        bodies.append(match.group(0))
        return f"$BODY{len(bodies) - 1}$"

    text = re.sub(r"\$\$[\s\S]*?\$\$", keep, text)
    text = re.sub(r"--[^\n]*", "", text)
    return text, bodies


def _split_top(body: str) -> list[str]:
    parts, depth, cur = [], 0, []
    for ch in body:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if "".join(cur).strip():
        parts.append("".join(cur).strip())
    return parts


COL_STOP = re.compile(
    r"\s+(not\s+null|null|default|references|check|primary\s+key|unique|generated|constraint)\b",
    re.IGNORECASE,
)
Q = r"(?:guildops_v07\.)?"


def _column(defn: str, file: str) -> dict:
    name, rest = (defn.split(None, 1) + [""])[:2]
    stop = COL_STOP.search(" " + rest)
    ctype = (" " + rest)[: stop.start()].strip() if stop else rest.strip()
    ref = re.search(r"references\s+" + Q + r"(\w+)", rest, re.IGNORECASE)
    return {
        "name": name.strip('"'),
        "type": re.sub(r"\s+", " ", ctype) or "?",
        "pk": bool(re.search(r"primary\s+key", rest, re.IGNORECASE)),
        "ref": ref.group(1) if ref else None,
        "file": file,
    }


def parse_v07() -> dict:
    tables: dict[str, dict] = {}
    functions: dict[str, dict] = {}
    grants: set[str] = set()
    triggers: list[dict] = []
    for path in sorted(V07.glob("*.sql")):
        file = path.name[:3]
        text, _bodies = _strip_sql(path.read_text(encoding="utf-8"))
        for raw in text.split(";"):
            stmt = " ".join(raw.split())
            low = stmt.lower()
            m = re.match(r"create table (?:if not exists )?" + Q + r"(\w+) \((.*)\)$", stmt, re.IGNORECASE)
            if m:
                name = m.group(1)
                table = tables.setdefault(
                    name, {"columns": [], "fks": set(), "rls": False, "policies": {}, "file": file, "added": file}
                )
                for part in _split_top(m.group(2)):
                    plow = part.lower()
                    fk = re.match(r"foreign key \(([^)]*)\) references " + Q + r"(\w+)", part, re.IGNORECASE)
                    if fk:
                        table["fks"].add((fk.group(1).replace(" ", ""), fk.group(2)))
                        continue
                    if plow.startswith(("unique", "check", "primary key", "constraint")):
                        continue
                    col = _column(part, file)
                    if not any(c["name"] == col["name"] for c in table["columns"]):
                        table["columns"].append(col)
                    if col["ref"]:
                        table["fks"].add((col["name"], col["ref"]))
                continue
            m = re.match(r"alter table " + Q + r"(\w+) add column (?:if not exists )?(.*)$", stmt, re.IGNORECASE)
            if m and m.group(1) in tables:
                col = _column(m.group(2), file)
                table = tables[m.group(1)]
                if not any(c["name"] == col["name"] for c in table["columns"]):
                    table["columns"].append(col)
                if col["ref"]:
                    table["fks"].add((col["name"], col["ref"]))
                continue
            m = re.match(r"alter table " + Q + r"(\w+) enable row level security", stmt, re.IGNORECASE)
            if m and m.group(1) in tables:
                tables[m.group(1)]["rls"] = True
                continue
            m = re.match(r"drop policy (?:if exists )?(\w+) on " + Q + r"(\w+)", stmt, re.IGNORECASE)
            if m and m.group(2) in tables:
                tables[m.group(2)]["policies"].pop(m.group(1), None)
                continue
            m = re.match(r"create policy (\w+) on " + Q + r"(\w+)(.*)$", stmt, re.IGNORECASE)
            if m and m.group(2) in tables:
                cmd = re.search(r"for (select|insert|update|delete|all)", m.group(3), re.IGNORECASE)
                role = re.search(r" to (\w+)", m.group(3), re.IGNORECASE)
                tables[m.group(2)]["policies"][m.group(1)] = (
                    f"{m.group(1)} ({cmd.group(1).lower() if cmd else 'all'} → {role.group(1) if role else 'public'})"
                )
                continue
            m = re.match(r"create (?:or replace )?function " + Q + r"(\w+)\s*\((.*?)\) returns (\w+(?:\s*\w+)?)", stmt, re.IGNORECASE)
            if m:
                security = "definer" if "security definer" in low else "invoker"
                args = re.sub(r"\s+default\s+[^,]+", "", m.group(2))
                functions[m.group(1)] = {
                    "args": args.strip(),
                    "returns": m.group(3).split()[0],
                    "security": security,
                    "file": file,
                }
                continue
            m = re.match(r"(grant execute|revoke all) on function " + Q + r"(\w+)\s*\([^)]*\) (to|from) (\w+)", stmt, re.IGNORECASE)
            if m and m.group(4).lower() == "guildops_app":
                if m.group(1).lower().startswith("grant"):
                    grants.add(m.group(2))
                else:
                    grants.discard(m.group(2))
                continue
            m = re.match(r"drop trigger (?:if exists )?(\w+) on " + Q + r"(\w+)", stmt, re.IGNORECASE)
            if m:
                triggers = [t for t in triggers if not (t["name"] == m.group(1) and t["table"] == m.group(2))]
                continue
            m = re.match(
                r"create trigger (\w+) (before|after) (.*?) on " + Q + r"(\w+) .*execute (?:function|procedure) " + Q + r"(\w+)",
                stmt,
                re.IGNORECASE,
            )
            if m:
                triggers = [t for t in triggers if t["name"] != m.group(1)]
                triggers.append(
                    {"name": m.group(1), "when": f"{m.group(2)} {m.group(3)}".lower(), "table": m.group(4), "function": m.group(5), "file": file}
                )
    return {"tables": tables, "functions": functions, "grants": grants, "triggers": triggers}


DOMAINS = (
    ("테넌트·세션", ("games", "guilds", "users", "sessions", "memberships", "invites", "auth_attempts")),
    ("캐릭터·명단", ("characters", "character_links", "combat_power_snapshots", "roster_candidates")),
    ("행사·참여·아이템", ("events", "participations", "loot_records")),
    ("분배·원장·은행", ("settlement_runs", "settlement_lines", "ledger_entries", "withdrawal_requests", "item_deliveries", "opening_balance_batches", "opening_balance_lines", "guild_policies")),
    ("경매", ("auctions", "bids", "draws", "auction_results", "item_category_rules")),
    ("게임 프로필", ("game_grades", "game_item_categories", "game_classes")),
    ("시트 넣기·계산", ("sheet_intakes", "sheet_tabs", "roster_proposals", "calc_definitions", "calc_formulas", "calc_inputs", "calc_results", "calc_input_log")),
    ("읽기 모델", ("rm_guild_version", "rm_character_day", "rm_guild_day", "rm_character_power", "rm_character_bank")),
    ("감사·사용량·검토", ("audit_events", "model_usage_logs", "validation_issues")),
)


def render_db(db: dict) -> str:
    tables = db["tables"]
    lines = [HEADER, "# DB 아키텍처 (생성)\n\n"]
    lines.append(
        "대상: Supabase 프로젝트 `ax-guildops`의 스키마 `guildops_v07`. `schema/v07/*.sql`을 번호 순서로 읽은 **최종 상태**다"
        "(뒤 파일의 `alter`·`create or replace`가 앞을 덮는다). 저장소 SQL 기준이며 원격 적용 여부는 `STATUS.md`. "
        "로컬 SQLite(`schema/draft`, `var/calc.sqlite`)와 public 표는 여기 없다. 설명은 `sources/docs/ARCHITECTURE.md`, "
        "`sources/docs/DB_TENANCY_v0.7.md`.\n\n"
    )
    lines.append(f"표 {len(tables)}개 · 함수 {len(db['functions'])}개(앱 역할 실행 {len(db['grants'])}개) · 트리거 {len(db['triggers'])}개\n\n")
    lines.append("## 한눈에\n\n상자는 영역(표 묶음), 화살표는 아래 영역의 표가 위 영역의 표를 참조한다는 뜻이고 숫자는 외래키 수다.\n\n")
    lines.append("```mermaid\n" + db_overview(db) + "```\n\n")
    lines.append("## 관계\n\n```mermaid\nerDiagram\n")
    for name in sorted(tables):
        for col, target in sorted(tables[name]["fks"]):
            if target in tables and target != name:
                label = col.replace(",", "_")[:30]
                lines.append(f"  {target} ||--o{{ {name} : \"{label}\"\n")
    lines.append("```\n\n")
    placed = set()
    groups = []
    for title, names in DOMAINS:
        present = [n for n in names if n in tables]
        placed.update(present)
        groups.append((title, present))
    rest = sorted(set(tables) - placed)
    if rest:
        groups.append(("기타", rest))
    for title, names in groups:
        if not names:
            continue
        lines.append(f"## {title}\n\n")
        for name in names:
            table = tables[name]
            flags = ["RLS" if table["rls"] else "RLS 없음", f"처음 `{table['file']}`"]
            lines.append(f"### `{name}`\n\n{' · '.join(flags)}\n\n| 열 | 타입 | 참조 | 추가 |\n| --- | --- | --- | --- |\n")
            for col in table["columns"]:
                ref = col["ref"] or ""
                pk = " (PK)" if col["pk"] else ""
                added = "" if col["file"] == table["file"] else f"`{col['file']}`"
                lines.append(f"| `{col['name']}`{pk} | {col['type']} | {ref} | {added} |\n")
            composite = sorted((c, t) for c, t in table["fks"] if "," in c)
            if composite:
                lines.append("\n복합 외래키: " + ", ".join(f"({c}) → {t}" for c, t in composite) + "\n")
            if table["policies"]:
                lines.append("\n정책: " + ", ".join(table["policies"][k] for k in sorted(table["policies"])) + "\n")
            lines.append("\n")
    lines.append("## 함수\n\n| 함수 | 인자 | 반환 | 보안 | 앱 실행 | 마지막 정의 |\n| --- | --- | --- | --- | --- | --- |\n")
    for name in sorted(db["functions"]):
        fn = db["functions"][name]
        args = fn["args"].replace("|", "\\|")
        lines.append(
            f"| `{name}` | {args or '—'} | {fn['returns']} | {fn['security']} | {'○' if name in db['grants'] else ''} | `{fn['file']}` |\n"
        )
    lines.append("\n## 트리거\n\n| 트리거 | 표 | 시점 | 함수 | 파일 |\n| --- | --- | --- | --- | --- |\n")
    for trig in sorted(db["triggers"], key=lambda t: (t["table"], t["name"])):
        lines.append(f"| `{trig['name']}` | `{trig['table']}` | {trig['when']} | `{trig['function']}` | `{trig['file']}` |\n")
    return "".join(lines)


# ---------------------------------------------------------------- code tree


def tracked_files() -> list[str]:
    # Tracked plus new not-ignored files, so a local run before `git add` matches CI after the commit.
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "--deduplicate"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        raise DocgenError("git ls-files failed")
    return sorted(
        {line for line in result.stdout.splitlines() if line and not line.startswith("var/") and (ROOT / line).exists()}
    )


def tree_dirs(files: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for path in files:
        parts = path.split("/")
        for depth in range(1, min(len(parts), 3)):
            key = "/".join(parts[:depth])
            counts[key] = counts.get(key, 0) + 1
    return counts


def _subs(counts: dict[str, int], top: str) -> list[str]:
    return sorted(d for d in counts if d.startswith(top + "/") and d.count("/") == 1)


def group_tree(counts: dict[str, int], notes: dict[str, str], groups: list[dict]) -> tuple[list[dict], list[str]]:
    """Human grouping of the tree. Returns (groups of nodes, placement errors)."""
    placed: dict[str, str] = {}
    errors: list[str] = []

    def place(folder: str, where: str) -> None:
        if folder in placed:
            errors.append(f"tree folder placed twice: {folder} ({placed[folder]}, {where})")
        placed[folder] = where

    explicit = set()
    for group in groups:
        for item in group.get("items", []):
            explicit.add(item["path"])
            explicit.update(item.get("children", []))
            explicit.update(item.get("only", []))

    def node(path: str, where: str, only: list[str] | None = None) -> dict:
        place(path, where)
        if "/" in path:
            return {"label": path + "/", "count": counts.get(path, 0), "note": notes.get(path, ""), "children": []}
        subs = only if only is not None else [d for d in _subs(counts, path) if d not in explicit]
        kids = []
        for sub in subs:
            place(sub, where)
            kids.append({"label": sub.split("/", 1)[1] + "/", "count": counts.get(sub, 0), "note": notes.get(sub, ""), "children": []})
        count = counts.get(path, 0)
        if only is not None:
            direct = count - sum(counts.get(d, 0) for d in _subs(counts, path))
            count = direct + sum(counts.get(d, 0) for d in only)
        return {"label": path + "/", "count": count, "note": notes.get(path, ""), "children": kids}

    out = []
    for group in groups:
        nodes = []
        for item in group.get("items", []):
            path = item["path"]
            if path not in counts:
                errors.append(f"tree group names missing folder: {path}")
                continue
            entry = node(path, group["title"], item.get("only"))
            for child in item.get("children", []):
                if child in counts:
                    shown = node(child, group["title"])
                    shown["label"] += " [루트 폴더]"
                    entry["children"].append(shown)
                else:
                    errors.append(f"tree group names missing folder: {child}")
            nodes.append(entry)
        out.append({"title": group["title"], "nodes": nodes})
    for folder in sorted(counts):
        if folder not in placed:
            errors.append(f"tree folder not in a group: {folder}")
    return out, errors


def tree_text(grouped: list[dict]) -> list[str]:
    lines = ["GuildOps"]

    def walk(nodes: list[dict], prefix: str) -> None:
        for i, n in enumerate(nodes):
            last = i == len(nodes) - 1
            note = f"  {n['note']}" if n["note"] else ""
            lines.append(f"{prefix}{'└── ' if last else '├── '}{n['label']} ({n['count']}){note}")
            walk(n["children"], prefix + ("    " if last else "│   "))

    for gi, group in enumerate(grouped):
        glast = gi == len(grouped) - 1
        lines.append(f"{'└── ' if glast else '├── '}[{group['title']}]")
        walk(group["nodes"], "    " if glast else "│   ")
    return lines


def validate_tree(counts: dict[str, int], notes: dict[str, str], groups: list[dict] | None = None) -> list[str]:
    errors = [f"tree note missing: {d}" for d in sorted(counts) if d not in notes]
    errors += [f"tree note for missing folder: {d}" for d in sorted(notes) if d not in counts]
    if groups is not None:
        errors += group_tree(counts, notes, groups)[1]
    return errors


def render_tree(files: list[str], grouped: list[dict]) -> str:
    lines = [HEADER, "# 코드 트리 (생성)\n\n"]
    lines.append(
        f"파일 {len(files)}개 기준(`git ls-files`의 추적·새 파일, 무시 목록과 `var/` 제외). 사람이 보기 쉽게 **묶음**으로 보인다"
        "(실제 경로는 그대로, 묶음 규칙은 `sources/docs/tree-notes.json`의 `groups`). 설명이 없거나 어느 묶음에도 없는 폴더가 생기면 CI가 실패한다. "
        "괄호는 그 아래 파일 수.\n\n```text\n"
    )
    lines.append("\n".join(tree_text(grouped)) + "\n```\n\n## 루트 파일\n\n")
    for name in [f for f in files if "/" not in f]:
        lines.append(f"- `{name}`\n")
    return "".join(lines)


# ---------------------------------------------------------------- main


def build() -> dict[str, str]:
    query = face_query()
    routes = scan_routes()
    tests = scan_tests()
    flows = json.loads(FLOWS.read_text(encoding="utf-8"))
    tree_spec = json.loads(TREE_NOTES.read_text(encoding="utf-8"))
    notes = tree_spec["notes"]
    groups = tree_spec.get("groups", [])
    errors = validate_flows(flows, query, routes)
    # The generated folder is counted by what this run writes, so one --write is a fixed point.
    files = sorted(
        [f for f in tracked_files() if not f.startswith("sources/docs/generated/")]
        + ["sources/docs/generated/" + name for name in GENERATED]
    )
    counts = tree_dirs(files)
    errors += validate_tree(counts, notes, groups)
    if errors:
        raise DocgenError("\n".join(errors))
    db = parse_v07()
    labels = {a["id"]: a["label"] for a in query["areas"]}
    grouped = group_tree(counts, notes, groups)[0]
    data = {
        "query": query,
        "routes": routes,
        "tests": tests,
        "flows": flows,
        "db": db,
        "files": files,
        "counts": counts,
        "notes": notes,
        "explainers": explainer_pages(files),
        "grouped": grouped,
        "tree_text": tree_text(grouped),
        "flows_overview": flows_overview(flows, query),
        "db_overview": db_overview(db),
    }
    docs = {
        "FUNCTIONAL_MAP.md": render_functional(query, routes, tests),
        "USER_FLOWS.md": render_flows(flows, query),
        "DB_SCHEMA.md": render_db(db),
        "CODE_TREE.md": render_tree(files, grouped),
    }
    docs.update(render_site(data, lambda flow: flow_mermaid(flow, labels), DOMAINS))
    if tuple(sorted(docs)) != tuple(sorted(GENERATED)):
        raise DocgenError("GENERATED list does not match the rendered files")
    return docs


def explainer_pages(files: list[str]) -> list[dict]:
    """Hand-written stream explainer pages (goals/streams/*.html), linked from the site index."""
    out = []
    for path in files:
        if not re.fullmatch(r"goals/streams/[^/]+\.html", path):
            continue
        text = (ROOT / path).read_text(encoding="utf-8", errors="replace")[:8192]
        match = re.search(r"<title>([^<]*)</title>", text, re.IGNORECASE)
        out.append({"path": path, "title": (match.group(1).strip() if match else path), "href": "../../../../" + path})
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="check/docgen.py")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        docs = build()
    except DocgenError as exc:
        sys.stderr.write(f"docgen: FAIL\n{exc}\n")
        return 1
    stale = []
    for name, content in docs.items():
        target = OUT / name
        current = target.read_text(encoding="utf-8") if target.exists() else None
        if current != content:
            stale.append(name)
            if args.write:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
    expected = set(docs)
    extra = sorted(
        p.relative_to(OUT).as_posix() for p in OUT.rglob("*") if p.is_file() and p.relative_to(OUT).as_posix() not in expected
    ) if OUT.exists() else []
    for name in extra:
        stale.append(f"{name} (not generated)")
        if args.write:
            (OUT / name).unlink()
    if args.check and stale:
        sys.stderr.write(
            "docgen: STALE " + ", ".join(stale) + "\n"
            "run: python3 check/docgen.py --write  (then commit sources/docs/generated/)\n"
        )
        return 1
    sys.stdout.write(f"docgen: {'WROTE ' + ', '.join(stale) if args.write and stale else 'PASS'}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
