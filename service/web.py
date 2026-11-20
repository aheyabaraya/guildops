"""Local demo server for one approved test session. This is not Discord login."""

from __future__ import annotations

import html
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from service.cli import build
from service.pipeline import ServiceError, approve_mapping, approve_settlement, create_equal_split, post_settlement, read_guild

CONN, ROSTER = build(check_same_thread=False)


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
</style>
</head>
<body>
<p>GuildOps 로컬 초안. 매핑 계약은 승인 전이다. 이 화면은 테스트 세션이며 Discord 로그인이 아니다.</p>
{body}
</body>
</html>
"""
    return document.encode("utf-8")


def _home() -> bytes:
    links = []
    for game_key, guild_id in ROSTER["guilds"].items():
        member = ROSTER["users"][f"{game_key}-member"]
        operator = ROSTER["users"][f"{game_key}-operator"]
        links.append(
            f"<li><a href=\"/g/{html.escape(guild_id)}?actor={html.escape(member)}\">{html.escape(game_key)} 길드원 보기</a>"
            f" · <a href=\"/g/{html.escape(guild_id)}?actor={html.escape(operator)}\">운영자 보기</a></li>"
        )
    outsider = (
        f"<li><a href=\"/g/guild-zeus?actor={html.escape(ROSTER['users']['outsider'])}\">길드 밖 세션</a></li>"
    )
    return _page("GuildOps", "<ul>" + "".join(links) + outsider + "</ul>")


def _guild_page(guild_id: str, actor_id: str, notice: str = "") -> bytes:
    view = read_guild(CONN, actor_id, guild_id)
    if not view["allowed"]:
        body = f"<p class=\"denied\">이 세션은 {html.escape(guild_id)} 를 볼 수 없다.</p>"
        return _page("GuildOps", body)
    issues = "".join(
        f"<li><code>{html.escape(issue['code'])}</code> {html.escape(issue['detail'])}</li>"
        for issue in view["issues"]
    ) or "<li>열린 이슈 없음</li>"
    imports = "".join(
        f"<li>{html.escape(item['sheet'])} — {html.escape(item['status'])}</li>" for item in view["imports"]
    )
    blocks = []
    for item in view["settlements"]:
        rows = "".join(
            f"<tr><td>{html.escape(line['display_name'])}</td><td>{line['amount_minor']}</td></tr>"
            for line in item["lines"]
        )
        cells = "".join(
            f"<li>{html.escape(cell['sheet'])} {html.escape(cell['cell'])} = {html.escape(cell['raw_value'])}</li>"
            for cell in item["source_cells"]
        ) or "<li>운영자 입력. 원본 시트 없음.</li>"
        blocks.append(
            f"<section><h2>{html.escape(item['event_name'])}</h2>"
            f"<p>정책 {html.escape(item['policy_type'])}. 예산 {item['budget_minor']} {html.escape(item['currency'])}. "
            f"잔여 {item['remainder_minor']}.</p><table><tr><th>이름</th><th>금액</th></tr>{rows}</table>"
            f"<ul>{cells}</ul></section>"
        )
    draft_forms = []
    for draft in view["drafts"]:
        game_key_for_draft = guild_id.removeprefix("guild-")
        approver = ROSTER["users"][f"{game_key_for_draft}-approver"]
        operator = ROSTER["users"][f"{game_key_for_draft}-operator"]
        actions = ""
        if draft["status"] == "draft":
            actions = (
                f"<form method=\"post\" action=\"/runs/{html.escape(draft['run_id'])}/approve\">"
                f"<input type=\"hidden\" name=\"actor\" value=\"{html.escape(approver)}\">"
                f"<input type=\"hidden\" name=\"guild_id\" value=\"{html.escape(guild_id)}\">"
                "<button type=\"submit\">승인</button></form>"
            )
        if draft["status"] == "approved":
            actions = (
                f"<form method=\"post\" action=\"/runs/{html.escape(draft['run_id'])}/post\">"
                f"<input type=\"hidden\" name=\"actor\" value=\"{html.escape(operator)}\">"
                f"<input type=\"hidden\" name=\"guild_id\" value=\"{html.escape(guild_id)}\">"
                f"<input type=\"hidden\" name=\"idempotency_key\" value=\"demo-{html.escape(draft['run_id'])}\">"
                "<button type=\"submit\">원장 반영</button></form>"
            )
        draft_forms.append(
            f"<li>{html.escape(draft['run_id'])} {html.escape(draft['status'])} "
            f"예산 {draft['budget_minor']} 잔여 {draft['remainder_minor']} {actions}</li>"
        )
    form = ""
    if view["role"] == "operator":
        options = []
        game_key = guild_id.removeprefix("guild-")
        for name, character_id in ROSTER["characters"].get(game_key, {}).items():
            options.append(
                f"<label><input type=\"checkbox\" name=\"participant\" value=\"{html.escape(character_id)}\" checked> {html.escape(name)}</label>"
            )
        pending = "".join(
            f"<form method=\"post\" action=\"/imports/{html.escape(item['batch_id'])}/approve\">"
            f"<input type=\"hidden\" name=\"actor\" value=\"{html.escape(ROSTER['users'][game_key + '-approver'])}\">"
            f"<input type=\"hidden\" name=\"guild_id\" value=\"{html.escape(guild_id)}\">"
            f"<button type=\"submit\">{html.escape(item['sheet'])} 매핑 승인</button></form>"
            for item in view["imports"]
            if item["status"] == "review_required"
        )
        form = (
            "<h2>신규 균등 분배</h2>"
            f"<form method=\"post\" action=\"/g/{html.escape(guild_id)}/settlements\">"
            f"<input type=\"hidden\" name=\"actor\" value=\"{html.escape(actor_id)}\">"
            "<p><input name=\"event_name\" value=\"sample new event\" required></p>"
            "<p><input name=\"budget_minor\" value=\"100\" required> <input name=\"currency\" value=\"SAMPLE\" required></p>"
            f"<p>{' '.join(options)}</p><button type=\"submit\">초안 만들기</button></form>"
            f"<h2>승인 대기 매핑</h2>{pending or '<p>대기 중인 매핑 없음</p>'}"
        )
    notice_html = f"<p>{html.escape(notice)}</p>" if notice else ""
    body = (
        f"{notice_html}<p>세션 {html.escape(actor_id)} / 역할 {html.escape(view['role'])}</p>"
        f"<h2>검토 필요</h2><ul>{issues}</ul><h2>가져온 시트</h2><ul>{imports}</ul>"
        + "".join(blocks)
        + "<h2>아직 반영되지 않은 정산</h2><ul>"
        + ("".join(draft_forms) or "<li>없음</li>")
        + "</ul>"
        + form
    )
    return _page(guild_id, body)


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
            guild_id = parsed.path.removeprefix("/g/").strip("/")
            actor = parse_qs(parsed.query).get("actor", [""])[0]
            self._send(200, _guild_page(guild_id, actor), "text/html; charset=utf-8")
            return
        self._send(404, b"missing\n", "text/plain; charset=utf-8")

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        form = parse_qs(self.rfile.read(length).decode("utf-8"))
        actor = form.get("actor", [""])[0]
        guild_id = form.get("guild_id", [""])[0]
        notice = ""
        try:
            if self.path.startswith("/imports/") and self.path.endswith("/approve"):
                batch_id = self.path.removeprefix("/imports/").removesuffix("/approve").strip("/")
                approve_mapping(CONN, batch_id, actor)
                notice = "매핑을 승인했다. 금액 원장은 생기지 않았다."
            elif self.path.startswith("/g/") and self.path.endswith("/settlements"):
                guild_id = self.path.removeprefix("/g/").removesuffix("/settlements").strip("/")
                created = create_equal_split(
                    CONN,
                    guild_id=guild_id,
                    event_name=form.get("event_name", [""])[0],
                    participant_ids=form.get("participant", []),
                    budget_minor=int(form.get("budget_minor", ["x"])[0]),
                    currency=form.get("currency", [""])[0],
                    actor_id=actor,
                )
                notice = f"초안 {created['run_id']} 잔여 {created['remainder_minor']}"
            elif self.path.startswith("/runs/") and self.path.endswith("/approve"):
                run_id = self.path.removeprefix("/runs/").removesuffix("/approve").strip("/")
                approve_settlement(CONN, run_id, actor)
                notice = "정산 초안을 승인했다."
            elif self.path.startswith("/runs/") and self.path.endswith("/post"):
                run_id = self.path.removeprefix("/runs/").removesuffix("/post").strip("/")
                posted = post_settlement(CONN, run_id, actor, form.get("idempotency_key", [""])[0])
                notice = f"원장 항목 {posted['entry_count']}"
            else:
                self._send(404, b"missing\n", "text/plain; charset=utf-8")
                return
        except ServiceError as exc:
            notice = exc.code
        except ValueError:
            notice = "amount_not_integer"
        self._send(200, _guild_page(guild_id, actor, notice), "text/html; charset=utf-8")

    def log_message(self, fmt: str, *args) -> None:
        return


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    server = HTTPServer((host, port), Handler)
    print(f"http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    serve()
