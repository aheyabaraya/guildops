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
    operating_index,
    post_settlement,
    read_guild,
    record_participation,
    refuse_pool_character_payout,
    set_item_grade_status,
)
from service.store import connect

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = ROOT / "schema" / "draft" / "scenario_month.sql"
ROLE_LABEL = {"operator": "운영자", "approver": "승인자", "member": "구성원"}
POOL_LABEL = {
    "tax": "세금",
    "siege_pool": "공성",
    "formula": "수식",
    "opening_balance": "기초잔액",
    "boss_points": "포인트",
    "siege_tax": "세금",
    "trade_formula": "수식",
}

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
body {{ font-family: sans-serif; margin: 2rem; line-height: 1.45; }}
table {{ border-collapse: collapse; }}
td, th {{ border: 1px solid #ccc; padding: 0.3rem 0.5rem; }}
.denied {{ color: #8a1f1f; }}
form {{ margin: 0.4rem 0 1rem; }}
</style>
</head>
<body>
<p>GuildOps 로컬 운영. 매핑 계약은 승인 전이다. 이 화면은 테스트 세션이며 Discord 로그인이 아니다.</p>
{body}
</body>
</html>
"""
    return document.encode("utf-8")


def _money(amount) -> str:
    if amount is None:
        return ""
    return str(amount)


def _unresolved_items(rows: list[dict]) -> str:
    items = []
    for row in rows:
        label = POOL_LABEL.get(row["kind"], row["kind"])
        if row.get("amount_minor") is not None or row.get("character_id"):
            items.append(f"<li>{html.escape(label)} {_money(row.get('amount_minor'))} {html.escape(row['status'])}</li>")
            continue
        if row["kind"] == "formula":
            formula = html.escape(row.get("formula_text") or "")
            items.append(f"<li>수식 미적용 unresolved <code>{formula}</code></li>")
            continue
        if row["kind"] == "boss_points":
            items.append("<li>미정산 unresolved</li>")
            continue
        if row["kind"] == "opening_balance":
            items.append("<li>기초잔액 unresolved</li>")
            continue
        items.append(f"<li>{html.escape(label)} unresolved</li>")
    return "".join(items)


def _home() -> bytes:
    index = operating_index(CONN)
    games = []
    for game in index["games"]:
        roles = "".join(
            f"<li><a href=\"/g/{html.escape(game['guild_id'])}?actor={html.escape(role['user_id'])}\">"
            f"{html.escape(ROLE_LABEL[role['role']])}</a> {html.escape(role['display_name'])}</li>"
            for role in game["roles"]
        )
        games.append(
            f"<section><h2>{html.escape(game['game_key'])}</h2>"
            f"<p>길드 {html.escape(game['guild_name'])}</p><ul>{roles}</ul>"
            f"<ul>{_unresolved_items(game['unresolved'])}</ul></section>"
        )
    weeks = []
    for week in index["weeks"]:
        lines = []
        for event in week["events"]:
            lines.append(
                f"<li>{week['week']}주 {html.escape(event['game_key'])} {html.escape(event['name'])} "
                f"{html.escape(event['occurred_on'])} {html.escape(event['starts_at'])}</li>"
            )
        for posted in week["posted"]:
            lines.append(f"<li>예산 {posted['budget_minor']}. 잔여 {posted['remainder_minor']}.</li>")
        if week["unmarked"]:
            lines.append(f"<li>미체크 {week['unmarked']}</li>")
        if week["unsettled"]:
            lines.append("<li>미정산</li>")
        if week["formula_unapplied"]:
            lines.append("<li>수식 미적용 unresolved</li>")
        if week["opening_unresolved"]:
            lines.append("<li>기초잔액 unresolved</li>")
        for pool in week["pools"]:
            if pool["amount_minor"] is None:
                lines.append(f"<li>{html.escape(POOL_LABEL.get(pool['kind'], pool['kind']))} unresolved</li>")
        weeks.append(f"<section><h2>{week['week']}주</h2><ul>{''.join(lines)}</ul></section>")
    outsider = "<p><a href=\"/g/g-zeus?actor=user-outsider\">길드 밖 세션</a></p>"
    body = "<h1>게임</h1>" + "".join(games) + "<h1>이 달</h1>" + "".join(weeks) + outsider
    return _page("GuildOps", body)


def _participation_text(status: str) -> str:
    if status == "unmarked":
        return "미체크"
    if status == "present":
        return "참석"
    return status


def _guild_page(guild_id: str, actor_id: str, notice: str = "") -> bytes:
    view = read_guild(CONN, actor_id, guild_id)
    if not view["allowed"]:
        body = f"<p class=\"denied\">이 세션은 {html.escape(guild_id)} 를 볼 수 없다.</p>"
        return _page("GuildOps", body)
    notice_html = f"<p>{html.escape(notice)}</p>" if notice else ""
    roles = "".join(
        f"<li>{html.escape(ROLE_LABEL[member['role']])} {html.escape(member['display_name'])}</li>"
        for member in view["members"]
    )
    characters = "".join(f"<li>{html.escape(row['display_name'])}</li>" for row in view["characters"])
    intakes = "".join(
        f"<li>{html.escape(item['sheet'])} — {html.escape(item['status'])} 끝난 유입</li>" for item in view["imports"]
    ) or "<li>없음</li>"
    schedule = []
    for event in view["schedule"]:
        people = "".join(
            f"<li>{html.escape(person['display_name'])} {_participation_text(person['status'])}</li>"
            for person in event["participations"]
        ) or "<li>없음</li>"
        origin = "시트에서 온 일정" if event["origin"] == "import" else "이후 입력"
        week = f"{event['week']}주" if event["week"] else "주 없음"
        schedule.append(
            f"<li><p>{html.escape(week)} {html.escape(event['name'])} {html.escape(event['occurred_on'])} "
            f"{html.escape(event['starts_at'])} {html.escape(event['event_kind'])} {origin}</p><ul>{people}</ul></li>"
        )
    blocks = []
    for item in view["settlements"]:
        rows = "".join(
            f"<tr><td>{html.escape(line['display_name'])}</td><td>{line['amount_minor']}</td></tr>"
            for line in item["lines"]
        )
        ledger_rows = []
        for entry in item["ledger"]:
            if entry["kind"] == "remainder":
                ledger_rows.append(f"<tr><td>길드 잔여</td><td>{entry['amount_minor']}</td></tr>")
            else:
                ledger_rows.append(
                    f"<tr><td>{html.escape(entry['display_name'] or '')}</td><td>{entry['amount_minor']}</td></tr>"
                )
        cells = "".join(
            f"<li>{html.escape(cell['sheet'])} {html.escape(cell['cell'])}</li>" for cell in item["source_cells"]
        ) or "<li>원본 셀 없음</li>"
        week = f"{item['week']}주" if item["week"] else ""
        blocks.append(
            f"<section><h3>{html.escape(week)} {html.escape(item['event_name'])}</h3>"
            f"<p>정책 {html.escape(item['policy_type'])}. 예산 {item['budget_minor']}. 잔여 {item['remainder_minor']}.</p>"
            f"<table><tr><th>이름</th><th>금액</th></tr>{rows}</table>"
            f"<h4>원장</h4><table><tr><th>이름</th><th>금액</th></tr>{''.join(ledger_rows)}</table>"
            f"<ul>{cells}</ul></section>"
        )
    evidence = "".join(f"<li>{html.escape(note)}</li>" for note in view["evidence"]) or "<li>없음</li>"
    issues = [
        f"<li><code>{html.escape(issue['code'])}</code> {html.escape(issue['detail'])}</li>" for issue in view["issues"]
    ]
    for pool in view["pools"]:
        label = POOL_LABEL.get(pool["kind"], pool["kind"])
        if pool["amount_minor"] is None and not pool["character_id"]:
            issues.append(f"<li>{html.escape(label)} unresolved</li>")
        else:
            issues.append(f"<li>{html.escape(label)} {pool['amount_minor']} {html.escape(pool['status'])}</li>")
    for trade in view["trades"]:
        if trade["status"] == "unresolved":
            issues.append(f"<li>수식 미적용 unresolved <code>{html.escape(trade['formula_text'])}</code></li>")
    for opening in view["opening_balances"]:
        if opening["amount_minor"] is None:
            issues.append(f"<li>기초잔액 unresolved</li>")
    for policy in view["policies"]:
        if policy["policy_type"] == "boss_points" and policy["status"] == "review_required":
            issues.append("<li>미정산 unresolved</li>")
    for item in view["items"]:
        if item["grade_status"] == "review_required":
            issues.append(f"<li>등급 상태 review_required {html.escape(item['item_name'])}</li>")
    issue_html = "".join(issues) or "<li>열린 이슈 없음</li>"
    draft_html = ""
    if view["role"] in {"operator", "approver"}:
        draft_items = []
        for draft in view["drafts"]:
            actions = ""
            if view["role"] == "approver" and draft["status"] == "draft":
                actions = (
                    f"<form method=\"post\" action=\"/runs/{html.escape(draft['run_id'])}/approve\">"
                    f"<input type=\"hidden\" name=\"actor\" value=\"{html.escape(actor_id)}\">"
                    f"<input type=\"hidden\" name=\"guild_id\" value=\"{html.escape(guild_id)}\">"
                    "<button type=\"submit\">승인</button></form>"
                )
            if view["role"] == "operator" and draft["status"] == "approved":
                actions = (
                    f"<form method=\"post\" action=\"/runs/{html.escape(draft['run_id'])}/post\">"
                    f"<input type=\"hidden\" name=\"actor\" value=\"{html.escape(actor_id)}\">"
                    f"<input type=\"hidden\" name=\"guild_id\" value=\"{html.escape(guild_id)}\">"
                    f"<input type=\"hidden\" name=\"idempotency_key\" value=\"demo-{html.escape(draft['run_id'])}\">"
                    "<button type=\"submit\">원장 반영</button></form>"
                )
            draft_items.append(
                f"<li>{html.escape(draft['run_id'])} {html.escape(draft['status'])} "
                f"예산 {draft['budget_minor']} 잔여 {draft['remainder_minor']} {actions}</li>"
            )
        draft_html = "<h2>아직 반영되지 않은 정산</h2><ul>" + ("".join(draft_items) or "<li>없음</li>") + "</ul>"
    forms = _operator_forms(view, guild_id, actor_id) if view["role"] == "operator" else ""
    body = (
        f"{notice_html}<p>세션 {html.escape(actor_id)} / 역할 {html.escape(ROLE_LABEL[view['role']])} "
        f"/ 게임 {html.escape(view['game_key'])} / 길드 {html.escape(view['guild_name'])}</p>"
        f"<h2>역할</h2><ul>{roles}</ul><h2>캐릭터</h2><ul>{characters}</ul>"
        f"<h2>들어온 시트</h2><ul>{intakes}</ul><h2>이후 일정</h2><ul>{''.join(schedule) or '<li>없음</li>'}</ul>"
        f"<h2>반영된 원장</h2>{''.join(blocks) or '<p>없음</p>'}"
        f"<h2>근거</h2><ul>{evidence}</ul><h2>열린 이슈</h2><ul>{issue_html}</ul>"
        f"{draft_html}{forms}"
    )
    return _page(guild_id, body)


def _operator_forms(view: dict, guild_id: str, actor_id: str) -> str:
    hidden = (
        f"<input type=\"hidden\" name=\"actor\" value=\"{html.escape(actor_id)}\">"
        f"<input type=\"hidden\" name=\"guild_id\" value=\"{html.escape(guild_id)}\">"
    )
    event_options = "".join(
        f"<option value=\"{html.escape(event['event_id'])}\">{html.escape(event['name'])}</option>"
        for event in view["schedule"]
    )
    character_options = "".join(
        f"<option value=\"{html.escape(row['character_id'])}\">{html.escape(row['display_name'])}</option>"
        for row in view["characters"]
    )
    character_checks = "".join(
        f"<label><input type=\"checkbox\" name=\"participant\" value=\"{html.escape(row['character_id'])}\"> "
        f"{html.escape(row['display_name'])}</label>"
        for row in view["characters"]
    )
    item_options = "".join(
        f"<option value=\"{html.escape(item['item_id'])}\">{html.escape(item['item_name'])}</option>"
        for item in view["items"]
    )
    kinds = "".join(f"<option>{kind}</option>" for kind in ("boss", "invasion", "fortress", "siege", "other"))
    return (
        "<h2>보스 시간</h2>"
        f"<form method=\"post\" action=\"/g/{html.escape(guild_id)}/events\">{hidden}"
        "<p><input name=\"event_name\" required placeholder=\"일정 이름\"></p>"
        "<p><input name=\"occurred_on\" required placeholder=\"2026-11-02\"></p>"
        "<p><input name=\"starts_at\" required placeholder=\"2026-11-02T21:00\"></p>"
        f"<p><select name=\"event_kind\">{kinds}</select></p>"
        "<p><input name=\"boss_name\" placeholder=\"보스\"></p>"
        "<button type=\"submit\">보스 시간 추가</button></form>"
        "<h2>참여</h2>"
        f"<form method=\"post\" action=\"/g/{html.escape(guild_id)}/participations\">{hidden}"
        f"<p><select name=\"event_id\">{event_options}</select></p>"
        f"<p><select name=\"character_id\">{character_options}</select></p>"
        "<p><select name=\"participation_status\"><option value=\"present\">참석</option>"
        "<option value=\"unmarked\">미체크</option></select></p>"
        "<button type=\"submit\">참여 기록</button></form>"
        "<h2>아이템 등급 상태</h2>"
        f"<form method=\"post\" action=\"/g/{html.escape(guild_id)}/grades\">{hidden}"
        f"<p><select name=\"item_id\">{item_options}</select></p>"
        "<p><select name=\"grade_status\"><option value=\"review_required\">review_required</option>"
        "<option value=\"kept\">kept</option></select></p>"
        "<button type=\"submit\">등급 상태 기록</button></form>"
        "<h2>균등 분배 초안</h2>"
        f"<form method=\"post\" action=\"/g/{html.escape(guild_id)}/settlements\">{hidden}"
        f"<p><select name=\"event_id\">{event_options}</select></p>"
        f"<p>{character_checks}</p>"
        "<p><input name=\"budget_minor\" required> <input name=\"currency\" value=\"synthetic-coin\" required></p>"
        "<button type=\"submit\">초안 만들기</button></form>"
    )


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
        if parsed.path.startswith("/g/"):
            guild_id = parsed.path.removeprefix("/g/").strip("/").split("/")[0]
            actor = parse_qs(parsed.query).get("actor", [""])[0]
            self._send(200, _guild_page(guild_id, actor), "text/html; charset=utf-8")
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
