"""HTML site for the generated docs (used by check/docgen.py). Same data as the Markdown.

Pages: index, functional, flows, db, tree. Mermaid blocks are `<pre class="mermaid">`; the
page loads mermaid from a pinned CDN only when nothing has rendered them already.
"""

from __future__ import annotations

import html
import re

ROLES = ("member", "operator", "approver")
ROLE_KO = {"member": "구성원", "operator": "총무", "approver": "승인자"}
PAGES = (
    ("index.html", "개요"),
    ("functional.html", "기능 지도"),
    ("flows.html", "유저 플로우"),
    ("db.html", "DB 아키텍처"),
    ("tree.html", "코드 트리"),
)
MERMAID = "https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.min.js"

CSS = """/* GuildOps generated docs. Tokens follow wiki/sources/references/ui-redesign/DESIGN_SPEC.md.
   Layout: sticky page bar, one reading column; tables and diagrams scroll in their own box. */
:root {
  --bg: #F5F6F8; --surface: #FFFFFF; --nav: #ECEEF2; --surface2: #F0F2F5; --line: #E3E6EB;
  --text: #1E2229; --muted: #6A717D; --accent: #46678F; --accent-soft: #E6ECF4;
  --ok: #367253; --ok-soft: #E5F0EA; --wait: #87632C; --wait-soft: #F5EDE0;
  --font-body: "IBM Plex Sans KR", "Pretendard", "Apple SD Gothic Neo", "Malgun Gothic", system-ui, sans-serif;
  --font-mono: "IBM Plex Mono", ui-monospace, "SFMono-Regular", Menlo, monospace;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --bg: #15171B; --surface: #1D2026; --nav: #1A1D22; --surface2: #23272E; --line: #2E333B;
  --text: #E6E8EC; --muted: #9AA1AC; --accent: #88A2C8; --accent-soft: #24303F;
  --ok: #7DB396; --ok-soft: #1F3229; --wait: #D1AC6E; --wait-soft: #3A3122; color-scheme: dark; } }
:root[data-theme="dark"] {
  --bg: #15171B; --surface: #1D2026; --nav: #1A1D22; --surface2: #23272E; --line: #2E333B;
  --text: #E6E8EC; --muted: #9AA1AC; --accent: #88A2C8; --accent-soft: #24303F;
  --ok: #7DB396; --ok-soft: #1F3229; --wait: #D1AC6E; --wait-soft: #3A3122; color-scheme: dark; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font: 15px/1.6 var(--font-body); }
body::before { content: ""; position: fixed; inset: 0 0 auto; height: env(safe-area-inset-top, 0px); z-index: 10; background: var(--nav); }
.bar { position: sticky; top: env(safe-area-inset-top, 0px); z-index: 5; background: var(--nav); border-bottom: 1px solid var(--line); }
.bar-inner, main { max-width: 1120px; margin: 0 auto; padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
.bar-inner { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 16px; padding-block: 10px; }
.brand { font-weight: 700; letter-spacing: .01em; margin-right: 8px; }
.bar a { color: var(--muted); text-decoration: none; padding: 4px 2px; border-bottom: 2px solid transparent; }
.bar a[aria-current="page"] { color: var(--text); border-bottom-color: var(--accent); }
.bar a:hover, .bar a:focus-visible { color: var(--text); }
main { padding-block: 28px 64px; display: grid; gap: 28px; }
main > * { min-width: 0; }
h1 { font-size: 26px; line-height: 1.3; margin: 0; text-wrap: balance; }
h2 { font-size: 18px; margin: 0 0 10px; text-wrap: balance; }
h3 { font-size: 15px; margin: 18px 0 8px; }
p { margin: 0 0 10px; max-width: 68ch; }
.lede { color: var(--muted); }
.eyebrow { font-size: 12px; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); margin-bottom: 6px; }
a { color: var(--accent); }
a:focus-visible, summary:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
code { font-family: var(--font-mono); font-size: .9em; background: var(--surface2); padding: 1px 5px; border-radius: 4px; }
section { min-width: 0; }
.box { background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 16px; min-width: 0; }
.scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th, td { text-align: left; padding: 7px 10px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { font-size: 12px; color: var(--muted); font-weight: 600; white-space: nowrap; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
td.mark { text-align: center; color: var(--ok); }
.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; }
.stat { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; }
.stat b { display: block; font-size: 26px; font-variant-numeric: tabular-nums; line-height: 1.2; }
.stat span { color: var(--muted); font-size: 13px; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; }
.card { display: grid; gap: 4px; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 14px; text-decoration: none; color: var(--text); }
.card:hover { border-color: var(--accent); }
.card strong { color: var(--accent); }
.card span { color: var(--muted); font-size: 14px; }
.pill { display: inline-block; font-size: 12px; border-radius: 999px; padding: 0 8px; background: var(--accent-soft); color: var(--text); margin: 0 4px 4px 0; white-space: nowrap; }
.pill.op { background: var(--wait-soft); }
.pill.ap { background: var(--ok-soft); }
.rule { border-left: 3px solid var(--accent); padding: 6px 12px; background: var(--surface); border-radius: 0 8px 8px 0; }
pre.mermaid { margin: 0; background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 14px; overflow-x: auto; font-family: var(--font-mono); font-size: 12px; color: var(--muted); }
pre.tree { margin: 0; font-family: var(--font-mono); font-size: 13px; line-height: 1.55; overflow-x: auto; }
details { border-top: 1px solid var(--line); padding-block: 6px; }
summary { cursor: pointer; padding-block: 4px; }
.toc { display: flex; flex-wrap: wrap; gap: 6px 14px; font-size: 14px; }
.muted { color: var(--muted); }
@media (prefers-reduced-motion: reduce) { * { scroll-behavior: auto !important; } }
"""

LOADER = (
    "<script>(function(){function go(){var b=document.querySelectorAll('pre.mermaid');"
    "if(!b.length)return;var done=Array.prototype.some.call(b,function(e){return e.querySelector('svg');});"
    "if(done||window.mermaid)return;var s=document.createElement('script');s.src='" + MERMAID + "';"
    "s.onload=function(){var dark=document.documentElement.dataset.theme==='dark'||"
    "(!document.documentElement.dataset.theme&&matchMedia('(prefers-color-scheme: dark)').matches);"
    "window.mermaid.initialize({startOnLoad:false,theme:dark?'dark':'neutral',securityLevel:'strict'});"
    "window.mermaid.run({querySelector:'pre.mermaid'});};document.head.appendChild(s);}"
    "if(document.readyState==='loading'){document.addEventListener('DOMContentLoaded',function(){setTimeout(go,300);});}"
    "else{setTimeout(go,300);}})();</script>"
)


def e(text) -> str:
    return html.escape(str(text), quote=True)


def roles_html(roles) -> str:
    cls = {"member": "", "operator": " op", "approver": " ap"}
    return "".join(f'<span class="pill{cls[r]}">{ROLE_KO[r]}</span>' for r in roles) or '<span class="muted">—</span>'


def page(name: str, title: str, body: str) -> str:
    current = ' aria-current="page"'
    nav = "".join(
        f'<a href="{file}"{current if file == name else ""}>{label}</a>' for file, label in PAGES
    )
    return (
        "<!doctype html>\n<html lang=\"ko\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\">\n"
        f"<title>{e(title)}</title>\n<meta name=\"claude:viewport-fit-sides\" content=\"cover\">\n"
        "<link rel=\"stylesheet\" href=\"https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans+KR:wght@400;600;700&display=swap\">\n"
        "<link rel=\"stylesheet\" href=\"site.css\">\n"
        "<!-- 생성 문서. python3 check/docgen.py --write 로 만든다. 손으로 고치지 않는다. -->\n"
        "</head>\n<body>\n"
        f"<header class=\"bar\"><nav class=\"bar-inner\"><span class=\"brand\">GuildOps 문서</span>{nav}</nav></header>\n"
        f"<main>\n{body}\n</main>\n{LOADER}\n</body>\n</html>\n"
    )


def mermaid_block(source: str) -> str:
    return f'<pre class="mermaid">{e(source)}</pre>'


# ---------------------------------------------------------------- pages


def index_page(data: dict) -> str:
    q, routes, tests, flows, db, files = data["query"], data["routes"], data["tests"], data["flows"], data["db"], data["files"]
    actions = sum(len(r["actions"]) for r in routes)
    test_names = sum(len(t["names"]) for t in tests)
    stats = [
        (len(q["areas"]), "화면 영역"),
        (len(routes), f"경로 · 작업 {actions}"),
        (len(flows["flows"]), "유저 플로우"),
        (len(db["tables"]), "DB 표"),
        (len(db["functions"]), f"DB 함수 · 앱 실행 {len(db['grants'])}"),
        (test_names, "테스트 이름"),
        (len(files), "파일"),
    ]
    stat_html = "".join(f'<div class="stat"><b>{n}</b><span>{e(label)}</span></div>' for n, label in stats)
    cards = [
        ("functional.html", "기능 지도", "역할별 영역·탭, 모든 경로의 작업과 허용 역할, 테스트 목록"),
        ("flows.html", "유저 플로우", "보상·명단·신규 인원·출금·입찰·시작 잔액·시트 넣기·초대 흐름 그림"),
        ("db.html", "DB 아키텍처", "guildops_v07 관계도, 영역별 ER, 표·함수 권한·트리거"),
        ("tree.html", "코드 트리", "폴더 구조와 폴더마다 하는 일"),
    ]
    card_html = "".join(
        f'<a class="card" href="{href}"><strong>{e(t)}</strong><span>{e(d)}</span></a>' for href, t, d in cards
    )
    explainers = data["explainers"]
    exp_html = (
        "<ul>" + "".join(f'<li><a href="{e(x["href"])}">{e(x["title"])}</a> <span class="muted"><code>{e(x["path"])}</code></span></li>' for x in explainers) + "</ul>"
        if explainers
        else '<p class="muted">아직 없다. 갈래가 <code>goals/streams/*.html</code>에 설명 페이지를 두면 병합 뒤 여기 자동으로 모인다.</p>'
    )
    flow_list = "".join(f'<li><a href="flows.html#{e(f["id"])}">{e(f["title"])}</a></li>' for f in flows["flows"])
    body = f"""
<section>
  <div class="eyebrow">생성 문서 · 코드에서 만듦</div>
  <h1>GuildOps 설계 문서</h1>
  <p class="lede">이 사이트는 지금 코드에서 만든다. 화면·경로·작업은 <code>product/face/</code>, DB는 <code>product/db/v07/*.sql</code>, 흐름은 <code>wiki/sources/docs/flows.json</code>을 코드와 대조한 결과다. 이유와 규칙 문장은 <code>wiki/sources/docs/FUNCTIONAL_SPEC.md</code>·<code>ARCHITECTURE.md</code>, 결정은 <code>wiki/decisions.md</code>.</p>
</section>
<section class="stats">{stat_html}</section>
<section><div class="cards">{card_html}</div></section>
<section class="box">
  <h2>유저 플로우</h2>
  <ul>{flow_list}</ul>
</section>
<section class="box">
  <h2>갈래 설명 페이지</h2>
  <p class="muted">손으로 쓴 설명 페이지. 생성 사이트가 링크로만 모은다.</p>
  {exp_html}
</section>
<section class="box">
  <h2>관리 규칙</h2>
  <div class="rule"><p><code>python3 check/docgen.py --write</code>로 다시 만들고 <code>wiki/sources/docs/generated/</code>를 같이 커밋한다. 경로·영역·작업·SQL·폴더가 바뀌면 <code>flows.json</code>·<code>tree-notes.json</code>도 고친다.</p></div>
  <p>PR: CI가 생성 문서가 코드와 다르면 실패시킨다. 통합 브랜치(<code>main</code>, 기준 브랜치)에 들어가면 CI가 다시 만들어 봇 커밋한다. 근거: <code>AGENTS.md</code> PR 확인 5번과 "최종 반영" 절, <code>.github/workflows/docs.yml</code>.</p>
</section>
"""
    return page("index.html", "GuildOps 설계 문서", body)


def functional_page(data: dict) -> str:
    q, routes, tests = data["query"], data["routes"], data["tests"]
    area_rows = "".join(
        f"<tr><td><code>{e(a['id'])}</code></td><td>{e(a['label'])}</td>"
        + "".join(f'<td class="mark">{"○" if r in a["roles"] else ""}</td>' for r in ROLES)
        + "</tr>"
        for a in q["areas"]
    )
    guild = {r: dict(q["guildTabs"][r]) for r in ROLES}
    guild_rows = "".join(
        f"<tr><td><code>{e(t[0])}</code></td>" + "".join(f"<td>{e(guild[r].get(t[0], ''))}</td>" for r in ROLES) + "</tr>"
        for t in q["guildTabs"]["member"]
    )
    bank_rows = "".join(f"<tr><td><code>{e(t)}</code></td><td>{e(label)}</td></tr>" for t, label in q["bankTabs"])
    route_rows = []
    for r in routes:
        acts = "".join(
            f'<div><code>{e(name)}</code> {roles_html(roles) if roles else ""}</div>' for name, roles in r["actions"].items()
        ) or '<span class="muted">—</span>'
        route_rows.append(
            f"<tr><td><code>{e(r['path'])}</code></td><td>{e(', '.join(r['methods']))}</td><td>{roles_html(r['roles'])}</td>"
            f"<td>{acts}</td><td class=\"muted\">{e(r['note'][:260]) or '—'}</td></tr>"
        )
    test_html = "".join(
        f"<details><summary><code>{e(t['file'])}</code> · {len(t['names'])}</summary><ul>"
        + "".join(f"<li>{e(n)}</li>" for n in t["names"])
        + "</ul></details>"
        for t in tests
    )
    total = sum(len(t["names"]) for t in tests)
    body = f"""
<section><div class="eyebrow">생성 · product/face/lib/query.js, product/face/app</div><h1>기능 지도</h1>
<p class="lede">누가 어떤 화면을 열고 어떤 작업을 할 수 있는지. 역할은 경로 코드에 적힌 값이다.</p></section>
<section class="box"><h2>영역과 역할</h2><div class="scroll"><table><thead><tr><th>영역</th><th>이름</th><th>구성원</th><th>총무</th><th>승인자</th></tr></thead><tbody>{area_rows}</tbody></table></div>
<p class="muted">기간: {e(", ".join(p["label"] for p in q["periods"]))}</p></section>
<section class="box"><h2>길드관리 탭</h2><p class="muted">같은 탭이 보는 사람에 따라 이름과 내용이 다르다.</p><div class="scroll"><table><thead><tr><th>탭</th><th>구성원</th><th>총무</th><th>승인자</th></tr></thead><tbody>{guild_rows}</tbody></table></div></section>
<section class="box"><h2>은행관리 탭</h2><div class="scroll"><table><thead><tr><th>탭</th><th>이름</th></tr></thead><tbody>{bank_rows}</tbody></table></div>
<p class="muted">게임에 따라 support(히트2 없음)와 warehouse(히트2만)가 빠진다.</p></section>
<section class="box"><h2>경로와 작업</h2><div class="scroll"><table><thead><tr><th>경로</th><th>메서드</th><th>역할</th><th>작업 → 역할</th><th>설명</th></tr></thead><tbody>{''.join(route_rows)}</tbody></table></div></section>
<section class="box"><h2>테스트 목록 ({total})</h2><p class="muted">출시된 진입점을 부르고 나쁜 경우를 실패시킨다. 이름이 곧 지키는 동작이다.</p>{test_html}</section>
"""
    return page("functional.html", "GuildOps 기능 지도", body)


def flows_page(data: dict, flow_mermaid) -> str:
    q, flows = data["query"], data["flows"]
    labels = {a["id"]: a["label"] for a in q["areas"]}
    toc = "".join(f'<a href="#{e(f["id"])}">{e(f["title"])}</a>' for f in flows["flows"])
    parts = []
    for f in flows["flows"]:
        rows = []
        for i, s in enumerate(f["steps"], start=1):
            if "screen" in s:
                sc = s["screen"]
                where = f"화면 <code>{e(sc['area'])}</code> {e(labels.get(sc['area'], ''))}" + (f" / <code>{e(sc['tab'])}</code>" if sc.get("tab") else "")
            else:
                c = s["call"]
                where = f"<code>{e(c.get('method', 'POST'))} {e(c['route'])}</code>" + (f" <code>action={e(c['action'])}</code>" if c.get("action") else "")
            alt_tag = ' <span class="pill">또는</span>'
            opt_tag = ' <span class="pill">선택</span>'
            tag = alt_tag if s.get("alt") else opt_tag if s.get("optional") else ""
            rows.append(f"<tr><td class=\"num\">{i}</td><td>{roles_html([s['actor']])}</td><td>{where}</td><td>{e(s['label'])}{tag}</td></tr>")
        decisions = ", ".join(f.get("decisions", []))
        parts.append(
            f'<section class="box" id="{e(f["id"])}"><h2>{e(f["title"])}</h2>'
            + (f'<p class="muted">근거 {e(decisions)}</p>' if decisions else "")
            + mermaid_block(flow_mermaid(f))
            + f'<div class="scroll"><table><thead><tr><th class="num">#</th><th>누가</th><th>화면·호출</th><th>하는 일</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div></section>'
        )
    body = f"""
<section><div class="eyebrow">생성 · wiki/sources/docs/flows.json ↔ 코드</div><h1>유저 플로우</h1>
<p class="lede">단계가 가리키는 영역·탭·경로·작업은 생성할 때 코드와 대조한다. 그 역할이 할 수 없는 단계가 있으면 CI가 실패한다. 점선 <b>또는</b>은 앞 단계 대신, 점선만 있는 단계는 건너뛸 수 있다.</p>
<nav class="toc">{toc}</nav></section>
<section class="box"><h2>한눈에</h2><p class="muted">흐름마다 한 줄. 상자는 같은 역할이 이어서 하는 단계 묶음이고, 화살표는 다음 사람에게 넘어가는 지점이다. 색: 구성원 파랑 · 총무 갈색 · 승인자 초록.</p>{mermaid_block(data["flows_overview"])}</section>
{''.join(parts)}
"""
    return page("flows.html", "GuildOps 유저 플로우", body)


def _mtype(text: str) -> str:
    word = re.sub(r"[^A-Za-z0-9_]+", "_", text.split("(")[0].strip()).strip("_")
    return word or "any"


def db_page(data: dict, domains) -> str:
    db = data["db"]
    tables = db["tables"]
    rel = ["erDiagram"]
    for name in sorted(tables):
        for col, target in sorted(tables[name]["fks"]):
            if target in tables and target != name:
                rel.append(f'  {target} ||--o{{ {name} : "{col.replace(",", "_")[:30]}"')
    placed, groups = set(), []
    for title, names in domains:
        present = [n for n in names if n in tables]
        placed.update(present)
        groups.append((title, present))
    rest = sorted(set(tables) - placed)
    if rest:
        groups.append(("기타", rest))
    toc = "".join(f'<a href="#d{i}">{e(t)}</a>' for i, (t, names) in enumerate(groups) if names)
    sections = []
    for i, (title, names) in enumerate(groups):
        if not names:
            continue
        er = ["erDiagram"]
        inside = set(names)
        for n in names:
            cols = tables[n]["columns"]
            fk_cols = {c.split(",")[-1] for c, _ in tables[n]["fks"]} | {c for c, _ in tables[n]["fks"] if "," not in c}
            er.append(f"  {n} {{")
            for c in cols:
                key = " PK" if c["pk"] else (" FK" if c["name"] in fk_cols or c["ref"] else "")
                er.append(f"    {_mtype(c['type'])} {c['name']}{key}")
            er.append("  }")
        for n in names:
            for col, target in sorted(tables[n]["fks"]):
                if target in tables and target != n:
                    er.append(f'  {target} ||--o{{ {n} : "{col.replace(",", "_")[:30]}"')
        tbls = []
        for n in names:
            t = tables[n]
            pk_tag = ' <span class="pill">PK</span>'
            rows = "".join(
                f"<tr><td><code>{e(c['name'])}</code>{pk_tag if c['pk'] else ''}</td><td>{e(c['type'])}</td>"
                f"<td>{e(c['ref'] or '')}</td><td>{'' if c['file'] == t['file'] else '<code>' + e(c['file']) + '</code>'}</td></tr>"
                for c in t["columns"]
            )
            comp = [f"({c}) → {tg}" for c, tg in sorted(t["fks"]) if "," in c]
            pols = [t["policies"][k] for k in sorted(t["policies"])]
            tbls.append(
                f"<details><summary><code>{e(n)}</code> <span class=\"muted\">{'RLS' if t['rls'] else 'RLS 없음'} · 처음 {e(t['file'])} · 열 {len(t['columns'])}</span></summary>"
                f"<div class=\"scroll\"><table><thead><tr><th>열</th><th>타입</th><th>참조</th><th>추가</th></tr></thead><tbody>{rows}</tbody></table></div>"
                + (f"<p class=\"muted\">복합 외래키: {e(', '.join(comp))}</p>" if comp else "")
                + (f"<p class=\"muted\">정책: {e(', '.join(pols))}</p>" if pols else "")
                + "</details>"
            )
        _ = inside
        sections.append(f'<section class="box" id="d{i}"><h2>{e(title)}</h2>{mermaid_block(chr(10).join(er))}{"".join(tbls)}</section>')
    fn_rows = "".join(
        f"<tr><td><code>{e(n)}</code></td><td class=\"muted\">{e(db['functions'][n]['args']) or '—'}</td><td>{e(db['functions'][n]['returns'])}</td>"
        f"<td>{e(db['functions'][n]['security'])}</td><td class=\"mark\">{'○' if n in db['grants'] else ''}</td><td><code>{e(db['functions'][n]['file'])}</code></td></tr>"
        for n in sorted(db["functions"])
    )
    trg_rows = "".join(
        f"<tr><td><code>{e(t['name'])}</code></td><td><code>{e(t['table'])}</code></td><td>{e(t['when'])}</td><td><code>{e(t['function'])}</code></td><td><code>{e(t['file'])}</code></td></tr>"
        for t in sorted(db["triggers"], key=lambda t: (t["table"], t["name"]))
    )
    body = f"""
<section><div class="eyebrow">생성 · product/db/v07/*.sql 최종 상태</div><h1>DB 아키텍처</h1>
<p class="lede">Supabase <code>ax-guildops</code>의 <code>guildops_v07</code>. 번호 순서로 읽고 뒤 파일의 alter·create or replace·drop을 반영했다. 저장소 SQL 기준이며 원격 적용 여부는 <code>STATUS.md</code>. 표 {len(tables)} · 함수 {len(db['functions'])}(앱 실행 {len(db['grants'])}) · 트리거 {len(db['triggers'])}.</p>
<nav class="toc">{toc}<a href="#fn">함수</a><a href="#trg">트리거</a></nav></section>
<section class="box"><h2>한눈에</h2><p class="muted">상자는 영역(표 묶음), 화살표는 아래 영역의 표가 위 영역의 표를 참조한다는 뜻이고 숫자는 외래키 수다.</p>{mermaid_block(data["db_overview"])}</section>
<section class="box"><h2>전체 관계</h2>{mermaid_block(chr(10).join(rel))}</section>
{''.join(sections)}
<section class="box" id="fn"><h2>함수</h2><div class="scroll"><table><thead><tr><th>함수</th><th>인자</th><th>반환</th><th>보안</th><th>앱 실행</th><th>마지막 정의</th></tr></thead><tbody>{fn_rows}</tbody></table></div></section>
<section class="box" id="trg"><h2>트리거</h2><div class="scroll"><table><thead><tr><th>트리거</th><th>표</th><th>시점</th><th>함수</th><th>파일</th></tr></thead><tbody>{trg_rows}</tbody></table></div></section>
"""
    return page("db.html", "GuildOps DB 아키텍처", body)


def tree_page(data: dict) -> str:
    files, grouped = data["files"], data["grouped"]

    def rows(nodes, depth=0):
        out = []
        for n in nodes:
            pad = "&nbsp;" * (depth * 4)
            out.append(f"<tr><td>{pad}<code>{e(n['label'])}</code></td><td class=\"num\">{n['count']}</td><td>{e(n['note'])}</td></tr>")
            out += rows(n["children"], depth + 1)
        return out

    tables = "".join(
        f"<section class=\"box\"><h2>{e(g['title'])}</h2><div class=\"scroll\"><table><thead><tr><th>폴더</th><th class=\"num\">파일</th><th>하는 일</th></tr></thead><tbody>{''.join(rows(g['nodes']))}</tbody></table></div></section>"
        for g in grouped
    )
    root_files = "".join(f"<li><code>{e(f)}</code></li>" for f in files if "/" not in f)
    body = f"""
<section><div class="eyebrow">생성 · git ls-files + wiki/sources/docs/tree-notes.json</div><h1>코드 트리</h1>
<p class="lede">파일 {len(files)}개. 맨 위 폴더가 곧 묶음이다: <code>product/</code> 제품, <code>ax-agent/</code> AX 에이전트, <code>examples/</code> 예시·합성 자료, <code>check/</code>·<code>.github/</code> 검사·CI, <code>wiki/</code> 문서, <code>goals/</code> 플랜. 설명이 없거나 순서에 없는 맨 위 폴더가 생기면 CI가 실패한다.</p></section>
<section class="box"><pre class="tree">{e(chr(10).join(data["tree_text"]))}</pre></section>
{tables}
<section class="box"><h2>루트 파일</h2><ul>{root_files}</ul></section>
"""
    return page("tree.html", "GuildOps 코드 트리", body)


def render_site(data: dict, flow_mermaid, domains) -> dict[str, str]:
    return {
        "site/site.css": CSS,
        "site/index.html": index_page(data),
        "site/functional.html": functional_page(data),
        "site/flows.html": flows_page(data, flow_mermaid),
        "site/db.html": db_page(data, domains),
        "site/tree.html": tree_page(data),
    }
