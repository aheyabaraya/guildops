"""Local operating screen. Reads the month scenario. This is not Discord login."""

from __future__ import annotations

import html
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from service.pipeline import (
    ServiceError,
    add_boss_time,
    approve_settlement,
    create_equal_split,
    dashboard_view,
    post_settlement,
    record_participation,
    refuse_pool_character_payout,
    set_item_grade_status,
)
from service.store import connect

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = ROOT / "schema" / "draft" / "scenario_month.sql"
ROLE_LABEL = {"operator": "운영자", "approver": "승인자", "member": "구성원"}
ORIGIN_LABEL = {"import": "시트", "operator_entry": "이후 입력"}
STATE_LABEL = {"posted": "게시", "draft": "초안", "approved": "승인", "open": "미해결"}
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
    "formula_unapplied": "수식 문구는 보이되 계산해 넣지 않는다.",
    "opening_unresolved": "금액 없음.",
}
GAME_ORDER = ("zeus", "lordsnine", "hit2")
ROLE_ORDER = ("operator", "approver", "member")
SESSION_NOTE = "테스트 세션이며 Discord 로그인이 아니다."

CONN = None


def reset_scenario() -> None:
    global CONN
    previous = CONN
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
body {{ font-family: sans-serif; margin: 2rem; line-height: 1.45; color: #111; }}
h1, h2 {{ margin: 0 0 0.6rem; }}
header#mast {{ margin-bottom: 2rem; }}
header#mast p {{ margin: 0.25rem 0; }}
header#mast nav {{ margin: 0.6rem 0 0; }}
header#mast nav a {{ margin-right: 0.85rem; }}
section {{ margin-bottom: 2rem; }}
table {{ border-collapse: collapse; margin: 0.5rem 0 0.8rem; }}
th, td {{ border: 1px solid #444; padding: 0.4rem 0.7rem; }}
th {{ background: #eee; font-weight: 700; text-align: left; }}
.denied {{ color: #8a1f1f; }}
</style>
</head>
<body>
{body}
</body>
</html>
"""
    return document.encode("utf-8")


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


def _home() -> bytes:
    items = []
    for row in _member_guilds():
        href = f"/g/{html.escape(row['guild_id'])}?actor={html.escape(row['user_id'])}"
        items.append(f"<li><a href=\"{href}\">{html.escape(row['game_key'])}</a></li>")
    body = f"<h1>게임</h1><p>{SESSION_NOTE}</p><ul>{''.join(items)}</ul>"
    return _page("GuildOps", body)


def _mast(view: dict) -> str:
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
        f"<p>역할 {html.escape(ROLE_LABEL[view['role']])}</p>"
        f"<p>{SESSION_NOTE}</p>"
        f"<nav>{''.join(role_links)}</nav>"
        f"<nav>{''.join(game_links)}</nav>"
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


def _month_section(view: dict, actor_id: str) -> str:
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
    return (
        "<section id=\"month\">"
        "<h2>이번 달</h2>"
        "<table id=\"month-table\">"
        "<thead><tr><th>날짜</th><th>일정</th><th>종류</th><th>들어온 곳</th>"
        "<th>참석</th><th>미체크</th><th>예산</th><th>잔여</th><th>상태</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></section>"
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


def _guild_page(guild_id: str, actor_id: str, notice: str = "") -> bytes:
    view = dashboard_view(CONN, actor_id, guild_id)
    if not view["allowed"]:
        return _denied(guild_id)
    notice_html = f"<p>{html.escape(notice)}</p>" if notice else ""
    body = (
        f"{notice_html}{_mast(view)}{_mine_section(view)}"
        f"{_month_section(view, actor_id)}{_review_section(view)}"
    )
    return _page(view["guild_name"], body)


def _event_page(guild_id: str, event_id: str, actor_id: str) -> bytes:
    view = dashboard_view(CONN, actor_id, guild_id)
    if not view["allowed"]:
        return _denied(guild_id)
    name = event_id
    for item in view["month"]:
        if item["event_id"] == event_id:
            name = item["name"]
            break
    body = f"<p>{html.escape(name)}</p><p>이 일정 화면은 다음 세션에서 연다</p>"
    return _page(name, body)


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, payload: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self._send(200, b"ok\n", "text/plain; charset=utf-8")
            return
        if parsed.path == "/":
            self._send(200, _home(), "text/html; charset=utf-8")
            return
        parts = [part for part in parsed.path.split("/") if part]
        actor = parse_qs(parsed.query).get("actor", [""])[0]
        if len(parts) == 2 and parts[0] == "g":
            self._send(200, _guild_page(parts[1], actor), "text/html; charset=utf-8")
            return
        if len(parts) == 4 and parts[0] == "g" and parts[2] == "e":
            self._send(200, _event_page(parts[1], parts[3], actor), "text/html; charset=utf-8")
            return
        self._send(404, b"missing\n", "text/plain; charset=utf-8")

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        form = parse_qs(self.rfile.read(length).decode("utf-8"))
        actor = form.get("actor", [""])[0]
        guild_id = form.get("guild_id", [""])[0]
        path = urlparse(self.path).path
        notice = ""
        try:
            if path.startswith("/g/") and path.endswith("/events"):
                guild_id = path.removeprefix("/g/").removesuffix("/events").strip("/")
                created = add_boss_time(
                    CONN,
                    guild_id=guild_id,
                    actor_id=actor,
                    name=form.get("event_name", [""])[0],
                    occurred_on=form.get("occurred_on", [""])[0],
                    starts_at=form.get("starts_at", [""])[0],
                    event_kind=form.get("event_kind", ["boss"])[0],
                    boss_name=form.get("boss_name", [""])[0],
                )
                notice = f"일정 {created['event_id']}"
            elif path.startswith("/g/") and path.endswith("/participations"):
                guild_id = path.removeprefix("/g/").removesuffix("/participations").strip("/")
                recorded = record_participation(
                    CONN,
                    guild_id=guild_id,
                    actor_id=actor,
                    event_id=form.get("event_id", [""])[0],
                    character_id=form.get("character_id", [""])[0],
                    status=form.get("participation_status", [""])[0],
                )
                notice = f"참여 {recorded['status']}"
            elif path.startswith("/g/") and path.endswith("/grades"):
                guild_id = path.removeprefix("/g/").removesuffix("/grades").strip("/")
                updated = set_item_grade_status(
                    CONN,
                    guild_id=guild_id,
                    actor_id=actor,
                    item_id=form.get("item_id", [""])[0],
                    grade_status=form.get("grade_status", [""])[0],
                )
                notice = f"등급 상태 {updated['grade_status']}"
            elif path.startswith("/g/") and path.endswith("/settlements"):
                guild_id = path.removeprefix("/g/").removesuffix("/settlements").strip("/")
                event_id = form.get("event_id", [""])[0] or None
                created = create_equal_split(
                    CONN,
                    guild_id=guild_id,
                    event_name=form.get("event_name", [""])[0],
                    participant_ids=form.get("participant", []),
                    budget_minor=int(form.get("budget_minor", ["x"])[0]),
                    currency=form.get("currency", [""])[0],
                    actor_id=actor,
                    event_id=event_id,
                )
                notice = f"초안 {created['run_id']} 잔여 {created['remainder_minor']}"
            elif path.startswith("/runs/") and path.endswith("/approve"):
                run_id = path.removeprefix("/runs/").removesuffix("/approve").strip("/")
                approve_settlement(CONN, run_id, actor)
                notice = "정산 초안을 승인했다."
            elif path.startswith("/runs/") and path.endswith("/post"):
                run_id = path.removeprefix("/runs/").removesuffix("/post").strip("/")
                posted = post_settlement(CONN, run_id, actor, form.get("idempotency_key", [""])[0])
                notice = f"원장 항목 {posted['entry_count']}"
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
            else:
                self._send(404, b"missing\n", "text/plain; charset=utf-8")
                return
        except ServiceError as exc:
            notice = exc.code
        except ValueError:
            notice = "amount_not_integer"
        if not guild_id:
            self._send(200, _page("GuildOps", f"<p>{html.escape(notice)}</p>"), "text/html; charset=utf-8")
            return
        self._send(200, _guild_page(guild_id, actor, notice), "text/html; charset=utf-8")

    def log_message(self, fmt: str, *args) -> None:
        return


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    server = HTTPServer((host, port), Handler)
    print(f"http://{host}:{port}")
    server.serve_forever()


reset_scenario()


if __name__ == "__main__":
    serve()
