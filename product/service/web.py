"""Local GuildOps screens: role entry, 총무 desk, 승인자 queue, member books."""

from __future__ import annotations

import html
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from product.service.chat import answer as chat_answer
from product.service.ingest import connect_source, record_source
from product.service.pipeline import (
    ServiceError,
    actor_for_login,
    add_boss_time,
    approve_settlement,
    create_equal_split,
    create_tonight_split,
    dashboard_view,
    event_view,
    login_identities,
    post_settlement,
    record_participation,
    refuse_pool_character_payout,
    require_role,
    set_item_grade_status,
)
from product.service.store import DualConn, active_backend, connect, connect_remote

ROOT = Path(__file__).resolve().parents[2]
SCENARIO = ROOT / "examples" / "db" / "draft" / "scenario_month.sql"
ROLE_LABEL = {"operator": "총무", "approver": "승인자", "member": "구성원"}
GAME_LABEL = {"zeus": "제우스", "lordsnine": "로드나인", "hit2": "히트2"}
ORIGIN_LABEL = {"import": "시트", "operator_entry": "이후 입력"}
EVENT_ORIGIN_LABEL = {"import": "시트에서 온 일정", "operator_entry": "이후 입력"}
STATE_LABEL = {"posted": "게시", "draft": "초안", "approved": "승인", "open": "미해결"}
LEDGER_KIND_LABEL = {"credit": "몫", "remainder": "길드 잔여"}
PARTICIPATION_LABEL = {"present": "참석", "unmarked": "미체크"}
ERROR_LABEL = {
    "approver_must_differ": "초안을 만든 사람은 승인할 수 없습니다.",
    "pool_not_character_payout": "세금과 공성 풀은 캐릭터 지급이 아닙니다.",
    "participation_status_invalid": "참여는 참석 또는 미체크만 기록합니다.",
    "forbidden": "이 세션은 이 작업을 할 수 없다.",
    "workbook_missing": "플레이시트를 연결할 수 없어요. xlsx 경로를 확인해요.",
}
EVENT_KINDS = ("boss", "siege", "fortress", "invasion", "other")
REVIEW_KIND = {
    "tax": "세금",
    "siege": "공성",
    "formula": "수식",
    "opening_balance": "기초잔액",
    "points": "포인트",
    "policy": "가중치 문구",
    "unmarked": "미체크",
}
REVIEW_REASON = {
    "policy_parameter_mismatch": "문구와 입력 칸이 다르다. 새 분배는 균등 분배다.",
    "tax_unresolved": "캐릭터 지급으로 기록하지 않는다. 금액 없음.",
    "siege_unresolved": "캐릭터 지급으로 기록하지 않는다. 금액 없음.",
    "points_unsettled": "정책이 검토 중이며 그 주 반영이 없다.",
    "source_total_mismatch": "시트에 적힌 합과 행의 합이 다르다. 그 차이를 개인 지급으로 나누지 않는다.",
    "formula_unapplied": "수식 문구는 보이되 계산해 넣지 않는다.",
    "opening_unresolved": "금액 없음.",
}
GAME_ORDER = ("zeus", "lordsnine", "hit2")
ROLE_ORDER = ("operator", "approver", "member")
SESSION_NOTE = "테스트 세션이다. Discord 로그인은 아직 붙이지 않았다."
ENTRY_NOTE = "게임과 역할을 고른다. Discord 로그인은 나중에 붙인다."

CONN = None


def reset_scenario() -> None:
    global CONN
    previous = CONN
    if active_backend() == "remote":
        CONN = connect_remote()
    else:
        CONN = connect(check_same_thread=False)
        CONN.executescript(SCENARIO.read_text(encoding="utf-8"))
    if previous is not None:
        previous.close()


def _page(title: str, body: str) -> bytes:
    document = f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<title>{html.escape(title)}</title>
<style>
:root {{ --ink:#1b2430; --muted:#5b6570; --line:#d5dbe3; --paper:#f6f8fb; --shared:#1f4f7a; --personal:#2d6a4f; }}
body {{ font-family: "Avenir Next", "Segoe UI", sans-serif; margin: 0; background: var(--paper); color: var(--ink); line-height: 1.45; }}
main {{ max-width: 1080px; margin: 0 auto; padding: 1.4rem 1.6rem 3rem; }}
h1, h2, h3 {{ margin: 0 0 0.55rem; letter-spacing: -0.02em; }}
h2 {{ font-size: 1.15rem; }}
h3 {{ font-size: 0.95rem; color: var(--muted); }}
header#mast {{ background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 1rem 1.2rem; margin-bottom: 1.2rem; }}
header#mast p {{ margin: 0.15rem 0; }}
header#mast nav {{ margin: 0.55rem 0 0; }}
header#mast nav a {{ margin-right: 0.75rem; color: var(--shared); }}
#counts, #recap {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.7rem; margin: 0 0 1.2rem; padding: 0; list-style: none; }}
#counts li, #recap li {{ background: #fff; border: 1px solid var(--line); border-radius: 10px; padding: 0.75rem 0.9rem; }}
#counts .label, #recap .label {{ display: block; color: var(--muted); font-size: 0.78rem; }}
#counts .value, #recap .value {{ display: block; font-size: 1.45rem; font-weight: 700; }}
#tabs {{ display: flex; gap: 0.6rem; margin: 0 0 1rem; flex-wrap: wrap; }}
#tabs a {{ color: var(--shared); }}
#combat {{ background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 1rem 1.15rem; margin-bottom: 1.2rem; }}
#chatbot {{ background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 1rem 1.15rem; margin-bottom: 1.2rem; }}
#tonight {{ background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 1rem 1.15rem; margin-bottom: 1.2rem; }}
.lane {{ background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 1rem 1.15rem 0.4rem; margin-bottom: 1.2rem; }}
.lane-shared {{ border-top: 6px solid var(--shared); }}
.lane-personal {{ border-top: 6px solid var(--personal); }}
.lane > h2 {{ margin-bottom: 0.85rem; }}
section {{ margin-bottom: 1.3rem; }}
table {{ border-collapse: collapse; width: 100%; margin: 0.4rem 0 0.7rem; background: #fff; }}
th, td {{ border: 1px solid var(--line); padding: 0.4rem 0.65rem; text-align: left; }}
th {{ background: #eef3f8; font-weight: 700; }}
tbody tr:nth-child(even) {{ background: #fbfcfe; }}
.denied {{ color: #8a1f1f; }}
.empty {{ color: var(--muted); }}
form {{ margin: 0.8rem 0 1.2rem; }}
form p {{ margin: 0.35rem 0; }}
label {{ margin-right: 0.8rem; }}
button {{ background: var(--shared); color: #fff; border: 0; border-radius: 6px; padding: 0.35rem 0.7rem; }}
.login-shell {{ max-width: 560px; margin: 4rem auto; background: #fff; border: 1px solid var(--line); border-radius: 16px; padding: 2rem 1.8rem; }}
.identity {{ display: flex; justify-content: space-between; gap: 1rem; align-items: center; border: 1px solid var(--line); border-radius: 10px; padding: 0.7rem 0.9rem; margin: 0.5rem 0; }}
#desk, #approve-desk {{ }}
.work-cards {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.7rem; list-style: none; padding: 0; margin: 0 0 1rem; }}
.work-cards li {{ background: #f3f6fb; border-radius: 10px; padding: 0.75rem 0.9rem; }}
.work-cards .label {{ display: block; color: var(--muted); font-size: 0.78rem; }}
.work-cards .value {{ font-size: 1.35rem; font-weight: 700; }}
@media (max-width: 800px) {{ #counts, .work-cards {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
</style>
</head>
<body>
<main>
{body}
</main>
</body>
</html>
"""
    return document.encode("utf-8")


def _hidden(name: str, value: str) -> str:
    return f'<input type="hidden" name="{html.escape(name)}" value="{html.escape(value)}">'


def _notice_text(code: str) -> str:
    return ERROR_LABEL.get(code, code)


def _grade_status_label(status: str) -> str:
    if status == "kept":
        return "유지"
    return "검토"


def _amount_text(value) -> str:
    if value is None:
        return "—"
    return str(value)


def _evidence_text(evidence: list) -> str:
    parts = []
    for item in evidence:
        sheet = item.get("sheet") or ""
        cell = item.get("cell") or ""
        if sheet and cell:
            parts.append(f"{sheet} {cell}")
    return ", ".join(parts) if parts else "—"


def _source_text(sheet: str, cell: str) -> str:
    if sheet and cell:
        return f"{sheet} {cell}"
    return "—"


def _kind_label(kind: str) -> str:
    return REVIEW_KIND.get(kind, "항목")


def _reason_text(item: dict, month: list[dict]) -> str:
    code = item.get("reason_code")
    if code == "unmarked":
        event_id = item.get("event_id") or ""
        for row in month:
            if row["event_id"] == event_id:
                return f"{row['name']} {row['unmarked_count']}"
        return "미체크"
    text = REVIEW_REASON.get(code, "")
    formula = item.get("formula_text")
    if formula:
        text = f"{text} {formula}".strip()
    return text or "—"


def _member_guilds() -> list[dict]:
    found = {
        row["game_key"]: row
        for row in CONN.execute(
            """SELECT guilds.game_key AS game_key,
                      guilds.guild_id AS guild_id,
                      memberships.user_id AS user_id
               FROM guilds
               JOIN memberships
                 ON memberships.guild_id = guilds.guild_id
                AND memberships.role = 'member'"""
        )
    }
    return [found[key] for key in GAME_ORDER if key in found]


def _denied(guild_id: str) -> bytes:
    body = f"<p class=\"denied\">이 세션은 {html.escape(guild_id)} 를 볼 수 없다.</p>"
    return _page("GuildOps", body)


def _forbidden_page() -> bytes:
    body = '<p class="denied">이 세션은 이 작업을 할 수 없다.</p>'
    return _page("GuildOps", body)


def _home() -> bytes:
    cards = []
    for row in login_identities(CONN):
        role = ROLE_LABEL.get(row["role"], row["role"])
        game = GAME_LABEL.get(row["game_key"], row["game_key"])
        cards.append(
            '<div class="identity">'
            f"<div><strong>{html.escape(row['game_key'])} {html.escape(game)}</strong> {html.escape(role)}"
            f"<div>{html.escape(row['guild_name'])}</div></div>"
            f'<form method="post" action="/login">'
            f'{_hidden("guild_id", row["guild_id"])}{_hidden("role", row["role"])}'
            f'<button type="submit">{html.escape(role)}로 입장</button></form>'
            "</div>"
        )
    body = (
        '<section id="entry" class="login-shell">'
        "<h1>GuildOps</h1>"
        f"<p>{html.escape(ENTRY_NOTE)}</p>"
        f"{''.join(cards)}"
        "</section>"
    )
    return _page("GuildOps", body)


def _mast(view: dict, event_id: str = "") -> str:
    guild_id = view["guild_id"]
    roles = {
        row["role"]: row["user_id"]
        for row in CONN.execute(
            "SELECT role, user_id FROM memberships WHERE guild_id = ?",
            (guild_id,),
        )
    }
    role_links = []
    for role in ROLE_ORDER:
        user_id = roles.get(role)
        if not user_id:
            continue
        if event_id:
            href = (
                f"/g/{html.escape(guild_id)}/e/{html.escape(event_id)}"
                f"?actor={html.escape(user_id)}"
            )
        else:
            href = f"/g/{html.escape(guild_id)}?actor={html.escape(user_id)}"
        role_links.append(f"<a href=\"{href}\">{html.escape(ROLE_LABEL[role])}</a>")
    game_links = []
    for row in _member_guilds():
        href = f"/g/{html.escape(row['guild_id'])}?actor={html.escape(row['user_id'])}"
        game_links.append(f"<a href=\"{href}\">{html.escape(row['game_key'])}</a>")
    return (
        "<header id=\"mast\">"
        f"<p>게임 {html.escape(view['game_key'])}</p>"
        f"<p>길드 {html.escape(view['guild_name'])}</p>"
        f"<p>기간 {html.escape(view['period'])}</p>"
        f"<p>이번 주 {html.escape(view['week_label'])}</p>"
        f"<p>역할 {html.escape(ROLE_LABEL[view['role']])}</p>"
        f"<p>{SESSION_NOTE}</p>"
        f"<nav>{''.join(role_links)}</nav>"
        f"<nav>{''.join(game_links)}</nav>"
        '<p><a href="/logout">나가기</a></p>'
        "</header>"
    )


def _mine_section(view: dict) -> str:
    rows = []
    for item in view["mine"]:
        rows.append(
            "<tr>"
            f"<td>{html.escape(item['occurred_on'])}</td>"
            f"<td>{html.escape(item['event_name'])}</td>"
            f"<td>{html.escape(item['status_label'])}</td>"
            f"<td>{html.escape(_amount_text(item['amount_minor']))}</td>"
            f"<td>{html.escape(_evidence_text(item['evidence']))}</td>"
            "</tr>"
        )
    empty = "" if rows else "<p>반영된 내 몫이 없습니다.</p>"
    remainders = "".join(
        f"<p>길드 잔여 {html.escape(str(item['amount_minor']))}</p>" for item in view["guild_remainder"]
    )
    return (
        "<section id=\"mine\">"
        "<h2>내 정산</h2>"
        "<table id=\"mine-table\">"
        "<thead><tr><th>날짜</th><th>일정</th><th>내 상태</th><th>내 금액</th><th>근거</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        f"</table>{empty}{remainders}</section>"
    )


def _month_section(view: dict, actor_id: str, include_form: bool = True) -> str:
    guild_id = view["guild_id"]
    rows = []
    for item in view["month"]:
        href = (
            f"/g/{html.escape(guild_id)}/e/{html.escape(item['event_id'])}"
            f"?actor={html.escape(actor_id)}"
        )
        origin = ORIGIN_LABEL.get(item["origin"], "—")
        state = STATE_LABEL.get(item["state"], "미해결")
        rows.append(
            "<tr>"
            f"<td>{html.escape(item['occurred_on'])}</td>"
            f"<td><a href=\"{href}\">{html.escape(item['name'])}</a></td>"
            f"<td>{html.escape(item['event_kind'])}</td>"
            f"<td>{html.escape(origin)}</td>"
            f"<td>{html.escape(str(item['present_count']))}</td>"
            f"<td>{html.escape(str(item['unmarked_count']))}</td>"
            f"<td>{html.escape(_amount_text(item['budget_minor']))}</td>"
            f"<td>{html.escape(_amount_text(item['remainder_minor']))}</td>"
            f"<td>{html.escape(state)}</td>"
            "</tr>"
        )
    form = _new_event_form(view, actor_id) if include_form and view["role"] == "operator" else ""
    return (
        "<section id=\"month\">"
        "<h2>이번 달</h2>"
        "<table id=\"month-table\">"
        "<thead><tr><th>날짜</th><th>일정</th><th>종류</th><th>들어온 곳</th>"
        "<th>참석</th><th>미체크</th><th>예산</th><th>잔여</th><th>상태</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>{form}</section>"
    )


def _new_event_form(view: dict, actor_id: str) -> str:
    guild_id = view["guild_id"]
    kinds = "".join(f'<option value="{html.escape(kind)}">{html.escape(kind)}</option>' for kind in EVENT_KINDS)
    return (
        f'<form method="post" action="/g/{html.escape(guild_id)}/events">'
        f'{_hidden("actor", actor_id)}{_hidden("guild_id", guild_id)}'
        '<p><label>이름 <input name="event_name"></label></p>'
        '<p><label>날짜 <input name="occurred_on"></label></p>'
        '<p><label>시각 <input name="starts_at"></label></p>'
        f'<p><label>종류 <select name="event_kind">{kinds}</select></label></p>'
        '<p><label>보스 <input name="boss_name"></label></p>'
        '<p><button type="submit">일정 추가</button></p>'
        "</form>"
    )


def _review_section(view: dict) -> str:
    rows = []
    for item in view["review"]:
        rows.append(
            "<tr>"
            f"<td>{html.escape(_kind_label(item['kind']))}</td>"
            "<td>미해결</td>"
            f"<td>{html.escape(_reason_text(item, view['month']))}</td>"
            f"<td>{html.escape(_source_text(item.get('sheet') or '', item.get('cell') or ''))}</td>"
            "</tr>"
        )
    return (
        "<section id=\"review\">"
        "<h2>검토</h2>"
        "<table id=\"review-table\">"
        "<thead><tr><th>항목</th><th>상태</th><th>이유</th><th>출처</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></section>"
    )


def _count_list(view: dict) -> str:
    counts = view["counts"]
    chips = [
        ("count-characters", "캐릭터", counts["characters"]),
        ("count-items", "아이템", counts["items"]),
        ("count-payouts", "분배금", counts["payouts"]),
        ("count-raids", "보탐", counts["raids"]),
    ]
    items = "".join(
        f'<li id="{html.escape(chip_id)}"><span class="label">{html.escape(label)}</span>'
        f'<span class="value">{html.escape(str(value))}</span></li>'
        for chip_id, label, value in chips
    )
    return f'<ul id="counts">{items}</ul>'


def _payout_table(rows: list[dict], table_id: str) -> str:
    shown = rows[:200]
    body = "".join(
        "<tr>"
        f"<td>{html.escape(row['occurred_on'])}</td>"
        f"<td>{html.escape(row['event_name'])}</td>"
        f"<td>{html.escape(row['display_name'])}</td>"
        f"<td>{html.escape(_amount_text(row['amount_minor']))}</td>"
        f"<td>{html.escape(_source_text(row.get('sheet') or '', row.get('cell') or ''))}</td>"
        "</tr>"
        for row in shown
    )
    empty = "" if rows else '<p class="empty">분배금 기록이 없습니다.</p>'
    extra = f'<p class="empty">외 {len(rows) - len(shown)}건</p>' if len(rows) > len(shown) else ""
    return (
        f'<table id="{html.escape(table_id)}">'
        "<thead><tr><th>날짜</th><th>일정</th><th>캐릭터</th><th>금액</th><th>근거</th></tr></thead>"
        f"<tbody>{body}</tbody></table>{empty}{extra}"
    )


def _bank_table(rows: list[dict], table_id: str) -> str:
    shown = rows[:200]
    body = "".join(
        "<tr>"
        f"<td>{html.escape(row['label'])}</td>"
        f"<td>{html.escape(row.get('event_name') or '—')}</td>"
        f"<td>{html.escape(_amount_text(row['amount_minor']))}</td>"
        f"<td>{html.escape(row['status_label'])}</td>"
        "</tr>"
        for row in shown
    )
    empty = "" if rows else '<p class="empty">은행잔고 기록이 없습니다.</p>'
    extra = f'<p class="empty">외 {len(rows) - len(shown)}건</p>' if len(rows) > len(shown) else ""
    notes = "".join(
        f"<p>길드 잔여 {html.escape(str(row['amount_minor']))}</p>"
        for row in rows
        if row["kind"] == "remainder"
    )
    return (
        f'<table id="{html.escape(table_id)}">'
        "<thead><tr><th>구분</th><th>일정</th><th>금액</th><th>상태</th></tr></thead>"
        f"<tbody>{body}</tbody></table>{empty}{extra}{notes}"
    )


def _raid_table(rows: list[dict], table_id: str, actor_id: str, guild_id: str) -> str:
    shown = rows[:200]
    body_rows = []
    for row in shown:
        origin = ORIGIN_LABEL.get(row["origin"], "—")
        if row.get("event_id"):
            href = (
                f"/g/{html.escape(guild_id)}/e/{html.escape(row['event_id'])}"
                f"?actor={html.escape(actor_id)}"
            )
            name_cell = f'<a href="{href}">{html.escape(row["name"])}</a>'
        else:
            name_cell = html.escape(row["name"])
        body_rows.append(
            "<tr>"
            f"<td>{html.escape(row['occurred_on'])}</td>"
            f"<td>{name_cell}</td>"
            f"<td>{html.escape(row['boss_name'] or '—')}</td>"
            f"<td>{html.escape(origin)}</td>"
            f"<td>{html.escape(str(row['present_count']))}</td>"
            f"<td>{html.escape(str(row['loot_count']))}</td>"
            "</tr>"
        )
    empty = "" if rows else '<p class="empty">보탐 기록이 없습니다.</p>'
    extra = f'<p class="empty">외 {len(rows) - len(shown)}건</p>' if len(rows) > len(shown) else ""
    return (
        f'<table id="{html.escape(table_id)}">'
        "<thead><tr><th>날짜</th><th>일정</th><th>보스</th><th>들어온 곳</th>"
        "<th>참석</th><th>아이템</th></tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody></table>{empty}{extra}"
    )


def _character_table(rows: list[dict]) -> str:
    body = "".join(
        "<tr>"
        f"<td>{html.escape(row['display_name'])}</td>"
        "</tr>"
        for row in rows
    )
    empty = "" if rows else '<p class="empty">캐릭터가 없습니다.</p>'
    return (
        '<table id="character-table">'
        "<thead><tr><th>이름</th></tr></thead>"
        f"<tbody>{body}</tbody></table>{empty}"
    )


def _inventory_table(rows: list[dict]) -> str:
    body = "".join(
        "<tr>"
        f"<td>{html.escape(row['item_name'])}</td>"
        f"<td>{html.escape(row['grade'])}</td>"
        f"<td>{html.escape(_grade_status_label(row['grade_status']))}</td>"
        "</tr>"
        for row in rows
    )
    empty = "" if rows else '<p class="empty">아이템이 없습니다.</p>'
    return (
        '<table id="inventory-table">'
        "<thead><tr><th>이름</th><th>등급</th><th>등급 상태</th></tr></thead>"
        f"<tbody>{body}</tbody></table>{empty}"
    )


def _personal_bank_table(rows: list[dict]) -> str:
    body = "".join(
        "<tr>"
        f"<td>{html.escape(row['occurred_on'])}</td>"
        f"<td>{html.escape(row['event_name'])}</td>"
        f"<td>{html.escape(row['display_name'])}</td>"
        f"<td>{html.escape(_amount_text(row['amount_minor']))}</td>"
        "</tr>"
        for row in rows
    )
    empty = "" if rows else '<p class="empty">내 은행 적립이 없습니다.</p>'
    return (
        '<table id="personal-bank-table">'
        "<thead><tr><th>날짜</th><th>일정</th><th>캐릭터</th><th>금액</th></tr></thead>"
        f"<tbody>{body}</tbody></table>{empty}"
    )


def _shared_lane(view: dict, actor_id: str, include_month: bool = True) -> str:
    guild_id = view["guild_id"]
    month = _month_section(view, actor_id, include_form=False) if include_month else ""
    return (
        '<section id="shared" class="lane lane-shared">'
        "<h2>공통 기록</h2>"
        "<section id=\"payouts\"><h3>분배금</h3>"
        f"{_payout_table(view['payouts'], 'payout-table')}</section>"
        "<section id=\"bank\"><h3>은행잔고</h3>"
        f"{_bank_table(view['bank'], 'bank-table')}</section>"
        "<section id=\"raids\"><h3>보탐 기록</h3>"
        f"{_raid_table(view['raids'], 'raid-table', actor_id, guild_id)}</section>"
        "<section id=\"roster\"><h3>캐릭터</h3>"
        f"{_character_table(view['characters'])}</section>"
        "<section id=\"inventory\"><h3>아이템</h3>"
        f"{_inventory_table(view['inventory'])}</section>"
        f"{month}"
        f"{_review_section(view)}"
        "</section>"
    )


def _personal_lane(view: dict, actor_id: str) -> str:
    guild_id = view["guild_id"]
    return (
        '<section id="personal" class="lane lane-personal">'
        "<h2>자신의 내역</h2>"
        f"{_mine_section(view)}"
        "<section id=\"personal-payouts\"><h3>내 분배금</h3>"
        f"{_payout_table(view['personal_payouts'], 'personal-payout-table')}</section>"
        "<section id=\"personal-bank\"><h3>내 은행 적립</h3>"
        f"{_personal_bank_table(view['personal_bank'])}</section>"
        "<section id=\"personal-raids\"><h3>내가 참석한 보탐</h3>"
        f"{_raid_table(view['personal_raids'], 'personal-raid-table', actor_id, guild_id)}</section>"
        "</section>"
    )


def _work_cards(view: dict) -> str:
    drafts = sum(1 for row in view["work_runs"] if row["status"] == "draft")
    posting = sum(1 for row in view["work_runs"] if row["status"] == "approved")
    unmarked = sum(1 for row in view["month"] if row["unmarked_count"])
    return (
        '<ul class="work-cards">'
        f'<li><span class="label">미체크 일정</span><span class="value">{unmarked}</span></li>'
        f'<li><span class="label">분배 초안</span><span class="value">{drafts}</span></li>'
        f'<li><span class="label">반영 대기</span><span class="value">{posting}</span></li>'
        "</ul>"
    )


def _draft_table(view: dict, actor_id: str, *, approve: bool) -> str:
    guild_id = view["guild_id"]
    rows = []
    for item in view["work_runs"]:
        href = (
            f"/g/{html.escape(guild_id)}/e/{html.escape(item['event_id'])}"
            f"?actor={html.escape(actor_id)}"
        )
        action = ""
        if approve and item["status"] == "draft" and item["created_by"] != actor_id:
            action = (
                f'<form method="post" action="/runs/{html.escape(item["run_id"])}/approve">'
                f'{_hidden("actor", actor_id)}{_hidden("guild_id", guild_id)}'
                f'{_hidden("event_id", item["event_id"])}'
                '<button type="submit">승인</button></form>'
            )
        if view["role"] == "operator" and item["status"] == "approved":
            action = (
                f'<form method="post" action="/runs/{html.escape(item["run_id"])}/post">'
                f'{_hidden("actor", actor_id)}{_hidden("guild_id", guild_id)}'
                f'{_hidden("event_id", item["event_id"])}'
                f'{_hidden("idempotency_key", "post:" + item["run_id"])}'
                '<button type="submit">반영</button></form>'
            )
        rows.append(
            "<tr>"
            f"<td>{html.escape(item['occurred_on'])}</td>"
            f"<td><a href=\"{href}\">{html.escape(item['event_name'])}</a></td>"
            f"<td>{html.escape(STATE_LABEL.get(item['status'], item['status']))}</td>"
            f"<td>{html.escape(str(item['budget_minor']))}</td>"
            f"<td>{html.escape(str(item['remainder_minor']))}</td>"
            f"<td>{action}</td>"
            "</tr>"
        )
    empty = "" if rows else '<p class="empty">대기 중인 초안이 없습니다.</p>'
    table_id = "approve-table" if approve else "draft-table"
    return (
        f'<table id="{table_id}">'
        "<thead><tr><th>날짜</th><th>일정</th><th>상태</th><th>예산</th><th>잔여</th><th></th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>{empty}"
    )


def _desk_page(view: dict, actor_id: str, notice: str = "") -> bytes:
    notice_html = f"<p>{html.escape(notice)}</p>" if notice else ""
    body = (
        f'<section id="desk">{notice_html}{_mast(view)}'
        "<h1>총무 업무</h1>"
        f"{_count_list(view)}"
        '<section id="work" class="lane lane-shared">'
        "<h2>오늘 할 일</h2>"
        f"{_work_cards(view)}"
        "<h3>일정 추가</h3>"
        f"{_new_event_form(view, actor_id)}"
        "<h3>초안</h3>"
        f"{_draft_table(view, actor_id, approve=False)}"
        f"{_month_section(view, actor_id, include_form=False)}"
        "</section>"
        f"{_shared_lane(view, actor_id, include_month=False)}"
        "</section>"
    )
    return _page(f"총무 · {view['guild_name']}", body)


def _approve_page(view: dict, actor_id: str, notice: str = "") -> bytes:
    notice_html = f"<p>{html.escape(notice)}</p>" if notice else ""
    body = (
        f'<section id="approve-desk">{notice_html}{_mast(view)}'
        "<h1>승인</h1>"
        f"{_count_list(view)}"
        '<section id="work" class="lane lane-shared">'
        "<h2>승인 대기</h2>"
        f"{_draft_table(view, actor_id, approve=True)}"
        f"{_month_section(view, actor_id, include_form=False)}"
        "</section>"
        f"{_shared_lane(view, actor_id, include_month=False)}"
        "</section>"
    )
    return _page(f"승인 · {view['guild_name']}", body)


def _guild_page(guild_id: str, actor_id: str, notice: str = "", reply: str = "") -> bytes:
    view = dashboard_view(CONN, actor_id, guild_id)
    if not view["allowed"]:
        return _denied(guild_id)
    return _face_page(view, actor_id, notice, reply)


def _recap_list(view: dict) -> str:
    recap = view["recap"]
    items = [
        ("recap-share", "내 몫", recap["share"]),
        ("recap-bank", "내 은행", recap["bank"]),
        ("recap-attendance", "이번 주 참여", recap["attendance"]),
    ]
    chips = "".join(
        f'<li id="{html.escape(chip_id)}"><span class="label">{html.escape(label)}</span>'
        f'<span class="value">{html.escape(_amount_text(value))}</span></li>'
        for chip_id, label, value in items
    )
    return f'<ul id="recap">{chips}</ul>'


def _combat_section(view: dict) -> str:
    return (
        '<section id="combat">'
        "<h2>내 전투력</h2>"
        f'<p id="combat-value">{html.escape(view["combat"]["label"])}</p>'
        "</section>"
    )


def _week_raid_section(view: dict, actor_id: str) -> str:
    guild_id = view["guild_id"]
    rows = []
    for item in view["week_raids"]:
        href = (
            f"/g/{html.escape(guild_id)}/e/{html.escape(item['event_id'])}"
            f"?actor={html.escape(actor_id)}"
        )
        attended = "왔어요" if item["attended"] else "아직 기록 전"
        rows.append(
            "<tr>"
            f"<td>{html.escape(item['occurred_on'])}</td>"
            f"<td><a href=\"{href}\">{html.escape(item['name'])}</a></td>"
            f"<td>{html.escape(item['boss_name'] or '—')}</td>"
            f"<td>{html.escape(attended)}</td>"
            "</tr>"
        )
    empty = "" if rows else '<p class="empty">이번 주 보탐이 없어요.</p>'
    return (
        '<section id="week-raids">'
        "<h2>이번 주 보탐</h2>"
        '<table id="week-table">'
        "<thead><tr><th>날짜</th><th>일정</th><th>보스</th><th>나</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>{empty}</section>"
    )


def _roster_table(view: dict) -> str:
    body = "".join(
        "<tr>"
        f"<td>{html.escape(row['display_name'])}</td>"
        f"<td>{html.escape(row['combat_label'])}</td>"
        "</tr>"
        for row in view["roster"]
    )
    empty = "" if view["roster"] else '<p class="empty">명단이 없어요.</p>'
    return (
        '<table id="roster-table" class="character-table">'
        "<thead><tr><th>이름</th><th>전투력</th></tr></thead>"
        f"<tbody>{body}</tbody></table>{empty}"
    )


def _contribution_table(view: dict) -> str:
    body = "".join(
        "<tr>"
        f"<td>{html.escape(row['display_name'])}</td>"
        f"<td>{html.escape(row['written_value'])}</td>"
        "</tr>"
        for row in view["contribution"]
    )
    empty = "" if view["contribution"] else '<p class="empty">기여 칸이 아직 연결 전이에요.</p>'
    return (
        '<table id="contribution-table">'
        "<thead><tr><th>이름</th><th>포인트</th></tr></thead>"
        f"<tbody>{body}</tbody></table>{empty}"
    )


def _bank_tab_table(view: dict) -> str:
    spec_body = "".join(
        "<tr>"
        f"<td>{html.escape(row['label'])}</td>"
        f"<td>{html.escape(row['written_value'])}</td>"
        "</tr>"
        for row in view["bank_tab"]
    )
    return (
        '<table id="bank-tab-table">'
        "<thead><tr><th>항목</th><th>적힌 값</th></tr></thead>"
        f"<tbody>{spec_body}</tbody></table>"
        f"{_personal_bank_table(view['personal_bank'])}"
        f"{_bank_table(view['bank'], 'bank-table')}"
    )


def _connect_section(view: dict, actor_id: str) -> str:
    if view["role"] != "operator":
        return ""
    guild_id = view["guild_id"]
    if view["connection"]["connected"]:
        return ""
    return (
        f'<section id="connect">'
        "<h2>플레이시트를 연결해요</h2>"
        f'<form method="post" action="/g/{html.escape(guild_id)}/connect">'
        f'{_hidden("actor", actor_id)}{_hidden("guild_id", guild_id)}'
        '<p><label>xlsx 경로 <input name="workbook_path"></label></p>'
        '<p><label>시트 id <input name="sheet_id"></label></p>'
        '<p><button type="submit">시트를 연결해요</button></p>'
        "</form></section>"
    )


def _tonight_section(view: dict, actor_id: str) -> str:
    if view["role"] != "operator":
        return ""
    if not view["connection"]["connected"]:
        return ""
    guild_id = view["guild_id"]
    boxes = "".join(
        "<p><label>"
        f'<input type="checkbox" name="participant" value="{html.escape(row["character_id"])}"> '
        f"{html.escape(row['display_name'])}"
        "</label></p>"
        for row in view["characters"]
    )
    linked = view["connection"]["path_name"]
    return (
        f'<section id="tonight" class="desk">'
        f'<p id="connected">연결됨 · {html.escape(linked)}</p>'
        "<h2>오늘 보탐 추가</h2>"
        f'<form method="post" action="/g/{html.escape(guild_id)}/tonight">'
        f'{_hidden("actor", actor_id)}{_hidden("guild_id", guild_id)}'
        f"{boxes}"
        '<p><label>보스 <input name="boss_name"></label></p>'
        f'<p><label>날짜 <input name="occurred_on" value="{html.escape(view["week_end"])}"></label></p>'
        '<p><label>내판가 <input name="sale_minor"></label></p>'
        '<p><button type="submit">오늘 보탐 초안 만들어요</button></p>'
        "</form></section>"
    )


def _approver_section(view: dict, actor_id: str) -> str:
    if view["role"] != "approver":
        return ""
    return (
        '<section id="approvals" class="approve-desk">'
        '<div id="approve-desk"></div>'
        "<h2>승인 대기</h2>"
        f"{_draft_table(view, actor_id, approve=True)}"
        "</section>"
    )


def _operator_drafts(view: dict, actor_id: str) -> str:
    if view["role"] != "operator":
        return ""
    return (
        '<section id="desk">'
        "<h2>총무 업무</h2>"
        "<h3>초안</h3>"
        f"{_draft_table(view, actor_id, approve=False)}"
        "</section>"
    )


def _chatbot_section(view: dict, actor_id: str, reply: str = "") -> str:
    guild_id = view["guild_id"]
    shown = f'<p id="chat-answer">{html.escape(reply)}</p>' if reply else '<p id="chat-answer"></p>'
    return (
        '<section id="chatbot">'
        "<h2>챗봇</h2>"
        "<p>왜 이 숫자예요? 칸에 있는 말로 답해요.</p>"
        f'<form method="post" action="/g/{html.escape(guild_id)}/chat" id="chat-form">'
        f'{_hidden("actor", actor_id)}{_hidden("guild_id", guild_id)}'
        '<p><label>질문 <input name="question" id="chat-question"></label></p>'
        '<p><button type="submit">칸으로 물어봐요</button></p>'
        f"</form>{shown}</section>"
    )


def _face_page(view: dict, actor_id: str, notice: str = "", reply: str = "") -> bytes:
    notice_html = f"<p>{html.escape(notice)}</p>" if notice else ""
    member = view["role"] == "member"
    extras = "" if member else _connect_section(view, actor_id) + _tonight_section(view, actor_id) + _operator_drafts(view, actor_id) + _approver_section(view, actor_id)
    body = (
        f"{notice_html}{_mast(view)}"
        f'<p>이번 주 {html.escape(view["week_start"])}부터 {html.escape(view["week_end"])}까지예요.</p>'
        f"{_recap_list(view)}"
        f"{_combat_section(view)}"
        f"{_week_raid_section(view, actor_id)}"
        f"{extras}"
        '<nav id="tabs">'
        '<a href="#tab-roster">명단</a>'
        '<a href="#tab-week">이번 주</a>'
        '<a href="#tab-contribution">기여</a>'
        '<a href="#tab-bank">은행</a>'
        "</nav>"
        '<section id="tab-roster"><h2>명단</h2>'
        f"{_roster_table(view)}</section>"
        '<section id="tab-week"><h2>이번 주</h2>'
        f"{_mine_section(view)}"
        f"{_month_section(view, actor_id, include_form=False)}"
        f"{_payout_table(view['payouts'], 'payout-table')}"
        f"{_payout_table(view['personal_payouts'], 'personal-payout-table')}"
        f"{_raid_table(view['raids'], 'raid-table', actor_id, view['guild_id'])}"
        "</section>"
        '<section id="tab-contribution"><h2>기여</h2>'
        f"{_contribution_table(view)}</section>"
        '<section id="tab-bank"><h2>은행</h2>'
        f"{_bank_tab_table(view)}</section>"
        f"{_review_section(view)}"
        f"{_chatbot_section(view, actor_id, reply)}"
    )
    return _page(view["guild_name"], body)


def _event_page(guild_id: str, event_id: str, actor_id: str, notice: str = "") -> bytes:
    home = dashboard_view(CONN, actor_id, guild_id)
    if not home["allowed"]:
        return _denied(guild_id)
    view = event_view(CONN, actor_id, guild_id, event_id)
    notice_html = f"<p>{html.escape(notice)}</p>" if notice else ""
    if view["event"] is None:
        body = f"{notice_html}{_mast(home)}<section id=\"event\"><p>없는 일정입니다.</p></section>"
        return _page(home["guild_name"], body)
    body = f"{notice_html}{_mast(home, event_id)}{_event_section(view, actor_id)}"
    return _page(view["event"]["name"], body)


def _event_section(view: dict, actor_id: str) -> str:
    event = view["event"]
    guild_id = view["guild_id"]
    event_id = event["event_id"]
    origin = EVENT_ORIGIN_LABEL.get(event["origin"], "—")
    home_href = f"/g/{html.escape(guild_id)}?actor={html.escape(actor_id)}"
    summary = (
        "<table>"
        "<thead><tr><th>이름</th><th>날짜</th><th>시각</th><th>보스</th><th>종류</th><th>출처</th></tr></thead>"
        "<tbody><tr>"
        f"<td>{html.escape(event['name'])}</td>"
        f"<td>{html.escape(event['occurred_on'])}</td>"
        f"<td>{html.escape(event['starts_at'])}</td>"
        f"<td>{html.escape(event['boss_name'])}</td>"
        f"<td>{html.escape(event['event_kind'])}</td>"
        f"<td>{html.escape(origin)}</td>"
        "</tr></tbody></table>"
    )
    part_rows = []
    present_ids = set()
    for item in view["participations"]:
        if item["status"] == "present":
            present_ids.add(item["character_id"])
        part_rows.append(
            "<tr>"
            f"<td>{html.escape(item['display_name'])}</td>"
            f"<td>{html.escape(PARTICIPATION_LABEL.get(item['status'], '미체크'))}</td>"
            "</tr>"
        )
    item_rows = []
    for item in view["items"]:
        item_rows.append(
            "<tr>"
            f"<td>{html.escape(item['item_name'])}</td>"
            f"<td>{html.escape(item['grade'])}</td>"
            f"<td>{html.escape(_grade_status_label(item['grade_status']))}</td>"
            "</tr>"
        )
    ledger_rows = []
    for item in view["ledger"]:
        name = "—" if item["kind"] == "remainder" else (item["display_name"] or "—")
        ledger_rows.append(
            "<tr>"
            f"<td>{html.escape(name)}</td>"
            f"<td>{html.escape(_amount_text(item['amount_minor']))}</td>"
            f"<td>{html.escape(LEDGER_KIND_LABEL.get(item['kind'], '몫'))}</td>"
            "</tr>"
        )
    pending = "" if view["ledger"] else "<p>아직 반영되지 않았습니다.</p>"
    actions = _settlement_actions(view, actor_id)
    extras = _event_operator_forms(view, actor_id, present_ids)
    return (
        "<section id=\"event\">"
        f"<p><a href=\"{home_href}\">길드 홈</a></p>"
        "<h2>일정</h2>"
        f"{summary}"
        "<h2>참여</h2>"
        "<table id=\"participation-table\">"
        "<thead><tr><th>캐릭터</th><th>상태</th></tr></thead>"
        f"<tbody>{''.join(part_rows)}</tbody></table>"
        "<h2>아이템</h2>"
        "<table id=\"item-table\">"
        "<thead><tr><th>이름</th><th>등급</th><th>등급 상태</th></tr></thead>"
        f"<tbody>{''.join(item_rows)}</tbody></table>"
        "<h2>원장</h2>"
        f"{actions}"
        "<table id=\"ledger-table\">"
        "<thead><tr><th>이름</th><th>금액</th><th>종류</th></tr></thead>"
        f"<tbody>{''.join(ledger_rows)}</tbody></table>"
        f"{pending}{extras}</section>"
    )


def _settlement_actions(view: dict, actor_id: str) -> str:
    settlement = view.get("settlement")
    if not settlement:
        return ""
    guild_id = view["guild_id"]
    event_id = view["event"]["event_id"]
    run_id = settlement["run_id"]
    role = view["role"]
    if (
        role == "approver"
        and settlement["status"] == "draft"
        and settlement["created_by"] != actor_id
    ):
        return (
            f'<form method="post" action="/runs/{html.escape(run_id)}/approve">'
            f'{_hidden("actor", actor_id)}{_hidden("guild_id", guild_id)}{_hidden("event_id", event_id)}'
            '<p><button type="submit">승인</button></p>'
            "</form>"
        )
    if role == "operator" and settlement["status"] == "approved":
        return (
            f'<form method="post" action="/runs/{html.escape(run_id)}/post">'
            f'{_hidden("actor", actor_id)}{_hidden("guild_id", guild_id)}{_hidden("event_id", event_id)}'
            f'{_hidden("idempotency_key", "post:" + run_id)}'
            '<p><button type="submit">반영</button></p>'
            "</form>"
        )
    return ""


def _event_operator_forms(view: dict, actor_id: str, present_ids: set[str]) -> str:
    if view["role"] != "operator":
        return ""
    guild_id = view["guild_id"]
    event_id = view["event"]["event_id"]
    hidden = f'{_hidden("actor", actor_id)}{_hidden("guild_id", guild_id)}{_hidden("event_id", event_id)}'
    character_options = "".join(
        f'<option value="{html.escape(row["character_id"])}">{html.escape(row["display_name"])}</option>'
        for row in view["characters"]
    )
    participation = (
        f'<form method="post" action="/g/{html.escape(guild_id)}/participations">'
        f"{hidden}"
        f'<p><label>캐릭터 <select name="character_id">{character_options}</select></label></p>'
        '<p><label>상태 <select name="participation_status">'
        '<option value="present">참석</option>'
        '<option value="unmarked">미체크</option>'
        "</select></label></p>"
        '<p><button type="submit">참여 저장</button></p>'
        "</form>"
    )
    grade = ""
    if view["form_items"]:
        item_options = "".join(
            f'<option value="{html.escape(row["item_id"])}">{html.escape(row["item_name"])}</option>'
            for row in view["form_items"]
        )
        grade = (
            f'<form method="post" action="/g/{html.escape(guild_id)}/grades">'
            f"{hidden}"
            f'<p><label>아이템 <select name="item_id">{item_options}</select></label></p>'
            '<p><label>등급 상태 <select name="grade_status">'
            '<option value="review_required">검토</option>'
            '<option value="kept">유지</option>'
            "</select></label></p>"
            '<p><button type="submit">등급 상태 저장</button></p>'
            "</form>"
        )
    split = ""
    if view["equal_split"]:
        boxes = []
        for row in view["characters"]:
            checked = " checked" if row["character_id"] in present_ids else ""
            boxes.append(
                "<p><label>"
                f'<input type="checkbox" name="participant" value="{html.escape(row["character_id"])}"{checked}> '
                f"{html.escape(row['display_name'])}"
                "</label></p>"
            )
        split = (
            f'<form method="post" action="/g/{html.escape(guild_id)}/settlements">'
            f"{hidden}"
            f"{''.join(boxes)}"
            '<p><label>예산 <input name="budget_minor"></label></p>'
            '<p><label>재화 <input name="currency"></label></p>'
            '<p><button type="submit">균등 분배 초안</button></p>'
            "</form>"
        )
    return participation + grade + split


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, payload: bytes, content_type: str, extra_headers: list | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        for key, value in extra_headers or []:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(payload)

    def _redirect(self, location: str, cookies: list[str] | None = None) -> None:
        self.send_response(302)
        self.send_header("Location", location)
        for cookie in cookies or []:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _cookie_actor(self) -> str:
        raw = self.headers.get("Cookie", "")
        jar = SimpleCookie()
        try:
            jar.load(raw)
        except Exception:
            return ""
        morsel = jar.get("guildops_actor")
        if morsel is None:
            return ""
        return morsel.value

    def _actor(self, query: str) -> str:
        actor = parse_qs(query).get("actor", [""])[0]
        if actor:
            return actor
        return self._cookie_actor()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self._send(200, b"ok\n", "text/plain; charset=utf-8")
            return
        if parsed.path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
            return
        if parsed.path == "/":
            self._send(200, _home(), "text/html; charset=utf-8")
            return
        if parsed.path == "/login/discord":
            self._redirect("/")
            return
        if parsed.path == "/logout":
            self._redirect(
                "/",
                [
                    "guildops_actor=; Path=/; Max-Age=0",
                    "guildops_guild=; Path=/; Max-Age=0",
                ],
            )
            return
        parts = [part for part in parsed.path.split("/") if part]
        actor = self._actor(parsed.query)
        if len(parts) == 2 and parts[0] == "g":
            self._send(200, _guild_page(parts[1], actor), "text/html; charset=utf-8")
            return
        if len(parts) == 3 and parts[0] == "g" and parts[2] in {"desk", "approve", "bank", "raid"}:
            if parts[2] in {"bank", "raid"}:
                anchor = "tab-bank" if parts[2] == "bank" else "week-raids"
                query = f"?actor={actor}" if actor else ""
                self._redirect(f"/g/{parts[1]}{query}#{anchor}")
                return
            self._send(200, _guild_page(parts[1], actor), "text/html; charset=utf-8")
            return
        if len(parts) == 4 and parts[0] == "g" and parts[2] == "e":
            self._send(200, _event_page(parts[1], parts[3], actor), "text/html; charset=utf-8")
            return
        self._send(404, b"missing\n", "text/plain; charset=utf-8")

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        form = parse_qs(self.rfile.read(length).decode("utf-8"))
        actor = form.get("actor", [""])[0] or self._cookie_actor()
        guild_id = form.get("guild_id", [""])[0]
        event_id = form.get("event_id", [""])[0]
        path = urlparse(self.path).path
        notice = ""
        if path == "/login":
            role = form.get("role", [""])[0]
            user_id = actor_for_login(CONN, guild_id, role)
            if not user_id:
                self._send(400, _page("GuildOps", "<p>이 역할로 입장할 수 없다.</p>"), "text/html; charset=utf-8")
                return
            self._redirect(
                f"/g/{guild_id}",
                [
                    f"guildops_actor={user_id}; Path=/; HttpOnly; SameSite=Lax",
                    f"guildops_guild={guild_id}; Path=/; HttpOnly; SameSite=Lax",
                ],
            )
            return
        if path.startswith("/runs/"):
            if path.endswith("/approve"):
                run_id = path.removeprefix("/runs/").removesuffix("/approve").strip("/")
            elif path.endswith("/post"):
                run_id = path.removeprefix("/runs/").removesuffix("/post").strip("/")
            else:
                run_id = ""
            if run_id:
                run = CONN.execute(
                    "SELECT guild_id, event_id FROM settlement_runs WHERE run_id = ?",
                    (run_id,),
                ).fetchone()
                if run is not None:
                    guild_id = run["guild_id"]
                    event_id = run["event_id"]
        try:
            if path.startswith("/g/") and path.endswith("/events"):
                guild_id = path.removeprefix("/g/").removesuffix("/events").strip("/")
                require_role(CONN, guild_id, actor, {"operator"})
                add_boss_time(
                    CONN,
                    guild_id=guild_id,
                    actor_id=actor,
                    name=form.get("event_name", [""])[0],
                    occurred_on=form.get("occurred_on", [""])[0],
                    starts_at=form.get("starts_at", [""])[0],
                    event_kind=form.get("event_kind", ["boss"])[0],
                    boss_name=form.get("boss_name", [""])[0],
                )
                notice = "일정을 추가했습니다."
                event_id = ""
            elif path.startswith("/g/") and path.endswith("/participations"):
                guild_id = path.removeprefix("/g/").removesuffix("/participations").strip("/")
                require_role(CONN, guild_id, actor, {"operator"})
                recorded = record_participation(
                    CONN,
                    guild_id=guild_id,
                    actor_id=actor,
                    event_id=form.get("event_id", [""])[0],
                    character_id=form.get("character_id", [""])[0],
                    status=form.get("participation_status", [""])[0],
                )
                event_id = recorded["event_id"]
                notice = "참여를 기록했습니다."
            elif path.startswith("/g/") and path.endswith("/grades"):
                guild_id = path.removeprefix("/g/").removesuffix("/grades").strip("/")
                require_role(CONN, guild_id, actor, {"operator"})
                set_item_grade_status(
                    CONN,
                    guild_id=guild_id,
                    actor_id=actor,
                    item_id=form.get("item_id", [""])[0],
                    grade_status=form.get("grade_status", [""])[0],
                )
                notice = "등급 상태를 저장했습니다."
            elif path.startswith("/g/") and path.endswith("/connect"):
                guild_id = path.removeprefix("/g/").removesuffix("/connect").strip("/")
                require_role(CONN, guild_id, actor, {"operator"})
                connect_source(
                    CONN,
                    guild_id,
                    actor,
                    form.get("workbook_path", [""])[0],
                    form.get("sheet_id", [""])[0],
                )
                notice = "시트를 연결했어요."
                event_id = ""
            elif path.startswith("/g/") and path.endswith("/chat"):
                guild_id = path.removeprefix("/g/").removesuffix("/chat").strip("/")
                require_role(CONN, guild_id, actor, {"operator", "approver", "member"})
                view = dashboard_view(CONN, actor, guild_id)
                if not view["allowed"]:
                    raise ServiceError("forbidden")
                reply = chat_answer(view, form.get("question", [""])[0])
                self._send(200, _guild_page(guild_id, actor, reply=reply), "text/html; charset=utf-8")
                return
            elif path.startswith("/g/") and path.endswith("/tonight"):
                guild_id = path.removeprefix("/g/").removesuffix("/tonight").strip("/")
                require_role(CONN, guild_id, actor, {"operator"})
                created = create_tonight_split(
                    CONN,
                    guild_id=guild_id,
                    actor_id=actor,
                    participant_ids=form.get("participant", []),
                    boss_name=form.get("boss_name", [""])[0],
                    sale_minor=int(form.get("sale_minor", ["x"])[0]),
                    occurred_on=form.get("occurred_on", [""])[0],
                )
                event_id = created["event_id"]
                notice = f"초안을 만들었습니다. {created['remainder_minor']}"
                recorded = record_source(CONN, guild_id, "attendance")
                if not recorded.get("touched"):
                    notice += " 시트에 못 적었어요. DB에는 초안이 있어요."
            elif path.startswith("/g/") and path.endswith("/settlements"):
                guild_id = path.removeprefix("/g/").removesuffix("/settlements").strip("/")
                require_role(CONN, guild_id, actor, {"operator"})
                created = create_equal_split(
                    CONN,
                    guild_id=guild_id,
                    event_name=form.get("event_name", [""])[0],
                    participant_ids=form.get("participant", []),
                    budget_minor=int(form.get("budget_minor", ["x"])[0]),
                    currency=form.get("currency", [""])[0],
                    actor_id=actor,
                    event_id=form.get("event_id", [""])[0] or None,
                )
                event_id = created["event_id"]
                notice = f"초안을 만들었습니다. {created['remainder_minor']}"
            elif path.startswith("/runs/") and path.endswith("/approve"):
                run_id = path.removeprefix("/runs/").removesuffix("/approve").strip("/")
                approve_settlement(CONN, run_id, actor)
                notice = "승인했습니다."
            elif path.startswith("/runs/") and path.endswith("/post"):
                run_id = path.removeprefix("/runs/").removesuffix("/post").strip("/")
                require_role(CONN, guild_id, actor, {"operator"})
                post_settlement(CONN, run_id, actor, form.get("idempotency_key", [""])[0])
                notice = "반영했습니다."
                recorded = record_source(CONN, guild_id, "posted_share")
                if not recorded.get("touched"):
                    notice += " 시트에 못 적었어요. DB에는 반영이 있어요."
            elif path.startswith("/payouts/") and path.endswith("/character"):
                payout_id = path.removeprefix("/payouts/").removesuffix("/character").strip("/")
                amount_text = form.get("amount_minor", [""])[0]
                refuse_pool_character_payout(
                    CONN,
                    payout_id,
                    actor,
                    form.get("character_id", [""])[0] or None,
                    int(amount_text) if amount_text else None,
                )
                event_id = ""
            else:
                self._send(404, b"missing\n", "text/plain; charset=utf-8")
                return
        except ServiceError as exc:
            if exc.code == "forbidden":
                self._send(403, _forbidden_page(), "text/html; charset=utf-8")
                return
            notice = _notice_text(exc.code)
        except ValueError:
            notice = "amount_not_integer"
        if not guild_id:
            self._send(200, _page("GuildOps", f"<p>{html.escape(notice)}</p>"), "text/html; charset=utf-8")
            return
        if event_id:
            self._send(200, _event_page(guild_id, event_id, actor, notice), "text/html; charset=utf-8")
            return
        self._send(200, _guild_page(guild_id, actor, notice), "text/html; charset=utf-8")

    def log_message(self, fmt: str, *args) -> None:
        return


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    from product.service.ingest import load_connected_sources

    if active_backend() == "remote":
        if CONN is None or not isinstance(CONN, DualConn):
            reset_scenario()
    else:
        load_connected_sources(CONN)
    server = HTTPServer((host, port), Handler)
    print(f"http://{host}:{port}")
    server.serve_forever()


reset_scenario()


if __name__ == "__main__":
    serve()
