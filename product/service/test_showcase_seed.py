"""D107: the showcase seed reaches every step against a local stand-in of the face and the job server, and stops on a
refusal. The stand-in answers what the face routes answer (paths, notices, 303/202/JSON shapes; lib/showcase-flow.js,
app/g/[guild]/...) and checks what the face checks (same origin, a session cookie of the right role). Synthetic only.

    python3 -m unittest product.service.test_showcase_seed
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import subprocess
import threading
import unittest
from pathlib import Path
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from product.service import showcase_seed as seed

G = "/g/g-showcase"
PEOPLE = ["11111111-0000-4000-8000-00000000000%d" % i for i in range(1, 6)]
LINKED = PEOPLE[:3]
AUCTION = "22222222-0000-4000-8000-000000000001"


class FakeFace:
    """State of one seed run: which session is which role, what was posted, and the refusals a test turns on."""

    def __init__(self, job_end="confirmed", screenshot_status=200, base=""):
        self.base = base
        self.tokens: dict[str, str] = {}
        self.calls: list[str] = []
        self.job_end = job_end
        self.job_polls = 0
        self.drafts = 0
        self.approved = 0
        self.bids = 0
        self.pending: list[str] = []
        self.unconfirmed: list[dict] = []
        self.screenshot_status = screenshot_status
        self.reset_calls = 0
        self.lock = threading.Lock()

    def clear_drafts(self):
        """SQL showcase_reset: empty the drafts waiting for approval (and the counters that go with them)."""
        self.drafts = 0
        self.approved = 0
        self.pending = []
        self.unconfirmed = []


def make_handler(face: FakeFace):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # quiet
            pass

        def _role(self):
            cookie = self.headers.get("Cookie", "")
            match = re.search(r"go_session=([^;]+)", cookie)
            token = urllib.parse.unquote(match.group(1)) if match else ""
            digest = "sha:" + hashlib.sha256(token.encode()).hexdigest()  # what the database keeps (067 seed sessions)
            return next((role for role, value in face.tokens.items() if token and value in (token, digest)), "")

        def _send(self, status, body=b"", ctype="application/json", headers=None):
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode()
            elif isinstance(body, str):
                body = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def _form(self):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            ctype = self.headers.get("Content-Type", "")
            if ctype.startswith("multipart/form-data"):
                boundary = ctype.split("boundary=")[1].encode()
                fields = []
                for part in raw.split(b"--" + boundary):
                    m = re.match(rb'\r\nContent-Disposition: form-data; name="([^"]+)"(?:; filename="[^"]*")?\r\n(?:Content-Type: [^\r]+\r\n)?\r\n(.*)\r\n$', part, re.S)
                    if m:
                        fields.append((m.group(1).decode(), m.group(2).decode("utf-8", "replace")))
                return fields, raw
            return [], raw

        def _notice(self, notice, extra=""):
            location = f"{G}?notice={notice}{extra}"
            # like lib/http.js redirectFace: `notice` is the sentence, the code is only in the location
            self._send(200, {"location": location, "notice": f"문장 {notice}"}, headers={"x-guildops-location": location})

        def do_GET(self):
            path = self.path
            face.calls.append("GET " + path.split("?")[0] + ("?" + path.split("?")[1].split("&")[0] if "?" in path else ""))
            role = self._role()
            if not role:
                return self._send(401, "<h1>no session</h1>", "text/html")
            if re.match(rf"{G}/jobs/[^/]+/status", path):
                face.job_polls += 1
                done = face.job_polls >= 2
                return self._send(200, {"job_id": "j1", "status": face.job_end if done else "running", "unfinished": not done})
            if path == f"{G}?area=guild&tab=ratio":
                return self._send(200, f'<form method="post" action="{G}/ratio"><input type="hidden" name="role" value="operator">'
                                       '<input type="hidden" name="action" value="apply"><input type="number" name="pct_participation" value="60">'
                                       '<input type="number" name="pct_power" value="40"><button type="submit">적용</button></form>', "text/html")
            if path == f"{G}/ratio?view=state":
                return self._send(200, {"ok": True, "draft": None, "approved_version": 1})
            if path == f"{G}?area=raid":
                boxes = "".join(f'<input type="checkbox" name="participant" value="{p}">' for p in PEOPLE)
                return self._send(200, f'<form method="post" action="{G}/tonight"><select name="split_method"><option value="ratio_weights">비율</option>'
                                       f'<option value="equal_split">엔빵</option></select>{boxes}</form>', "text/html")
            if path == f"{G}?area=approve":
                if role != "approver":
                    return self._send(403, "<h1>denied</h1>", "text/html")
                if not face.pending:
                    return self._send(200, "<p>없음</p>", "text/html")
                parts = []
                for run_id in face.pending:
                    parts.append(f'<form method="post" action="{G}/approve"><input type="hidden" name="run_id" value="{run_id}"></form>')
                    parts.append(f'<form method="post" action="{G}/reject"><input type="hidden" name="run_id" value="{run_id}"></form>')
                return self._send(200, "".join(parts), "text/html")
            if path == f"{G}?area=bid":
                return self._send(200, f'<article id="auction-{AUCTION}"></article>', "text/html")
            if path == f"{G}?area=guild&tab=roster":
                return self._send(200, "".join(f'<li data-linked-character="{c}"></li>' for c in LINKED), "text/html")
            if path == f"{G}/auctions/{AUCTION}/live":
                return self._send(200, {"auction": {"status": "closed"}})
            if path == G:
                return self._send(200, '<div id="showcase-banner"></div>' if role == "member" else "", "text/html")
            return self._send(404, "<h1>not found</h1>", "text/html")

        def do_POST(self):
            path = self.path
            face.calls.append("POST " + path.split("?")[0] + ("?" + path.split("?")[1].split("&")[0] if "?" in path else ""))
            if path == "/showcase/reset":
                if self.headers.get("X-Job-Token") != "job-token":
                    return self._send(401, {"detail": "bad_token"})
                face.reset_calls += 1
                return self._send(200, {"ok": True, "folders": 2})
            # the face's same-origin check (lib/data/csrf.js)
            if self.headers.get("Origin") != face.base:
                return self._send(403, "<h1>csrf</h1>", "text/html")
            fields, raw = self._form()
            form = dict(fields)
            if path == "/try/enter":
                role = form.get("role", "")
                face.tokens[role] = f"try-{role}"
                return self._send(303, b"", headers={"Location": G, "Set-Cookie": f"go_session=try-{role}; Path=/; Max-Age=7200"})
            role = self._role()
            if not role:
                return self._send(401, "<h1>no session</h1>", "text/html")
            if path.startswith(f"{G}/intake/upload?step=begin"):
                body = json.loads(raw)
                return self._send(200, {"ok": True, "upload": {"id": "u1", "chunkBytes": 1048576, "chunkCount": 1, "size": body["size"]}})
            if path.startswith(f"{G}/intake/upload?step=chunk"):
                return self._send(200, {"ok": True, "seq": 0, "received": len(raw), "size": len(raw)})
            if path.startswith(f"{G}/intake/upload?step=finish"):
                return self._send(202, {"ok": True, "queued": True, "job": {"id": "j1", "status": "queued"}})
            if path == f"{G}/roster":
                if form.get("action") == "approve_sheet_all":
                    return self._notice("candidates-approved-all")
                if form.get("action") == "confirm":
                    if face.unconfirmed:
                        item = face.unconfirmed.pop(0)
                        face.pending.append(item["run_id"])
                    return self._notice("roster-confirmed")
            if path == f"{G}/ratio":
                assert form.get("pct_participation") == "60" and form.get("action") == "apply"
                return self._notice("ratio-applied")
            if path == f"{G}/tonight":
                assert role == "operator" and form.get("participant")
                face.drafts += 1
                run_id = f"run-{face.drafts}"
                event_id = f"ev-{face.drafts}"
                face.unconfirmed.append({"run_id": run_id, "event_id": event_id})
                return self._notice("draft-preview", f"&record_event={event_id}")
            if path == f"{G}/approve":
                if role != "approver":
                    return self._notice("same")
                run_id = form.get("run_id", "")
                if run_id in face.pending:
                    face.pending.remove(run_id)
                    face.approved += 1
                return self._notice("posted")
            if path == f"{G}/auctions":
                return self._notice("auction-opened" if form.get("action") == "open" else "auction-closed")
            if path == f"{G}/bids":
                assert form.get("character_id") in LINKED
                face.bids += 1
                return self._notice("bid-placed")
            if path.startswith(f"{G}/screenshot"):
                if face.screenshot_status != 200:
                    return self._send(face.screenshot_status, {"ok": False, "error": "샘플 길드에서 오늘 쓸 수 있는 AI 횟수를 다 썼어요."})
                return self._send(200, {"ok": True, "kind": "combat_power", "rows": [{}, {}, {}]})
            if path == f"{G}/operator-chat/api":
                return self._send(201, {"conversation": {"id": "c1"}})
            if path == f"{G}/operator-chat/api/c1/turn":
                return self._send(200, "event: state\ndata: {}\n\nevent: message\ndata: {}\n\nevent: end\ndata: {}\n\n", "text/event-stream")
            return self._send(404, "<h1>not found</h1>", "text/html")

    return Handler


class ShowcaseSeedTest(unittest.TestCase):
    def serve(self, face: FakeFace):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(face))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_address[1]}"
        face.base = base
        return base

    def sql_runner(self, face: FakeFace, statements: list[str]):
        def run(argv, path):
            text = Path(path).read_text(encoding="utf-8")
            statements.append(text.strip())
            if "showcase_reset()" in text:
                face.clear_drafts()
            match = re.search(r"showcase_seed_session\('(\w+)', decode\('([0-9a-f]{64})'", text)
            if match:  # the stand-in keeps only the hash, like the sessions table
                face.tokens[match.group(1)] = "sha:" + match.group(2)
            return subprocess.CompletedProcess(argv, 0, "", "")
        return run

    def run_seed(self, face: FakeFace, mode="dsn", job=True):
        base = self.serve(face)
        statements: list[str] = []
        lines: list[str] = []
        sql = seed.Sql(mode, "postgres://postgres@127.0.0.1:5432/guildops", runner=self.sql_runner(face, statements))
        s = seed.Seed(base=base, sql=sql, out=lines.append, poll_seconds=0.01,
                      job_url=base if job else "", job_token="job-token" if job else "")
        return s, statements, lines

    def test_the_linked_database_call_confirms_the_remote_write(self):
        # Supabase CLI 3.4 refuses a hosted query without --yes; the 2026-12-02 production seed stopped at step 1 (sql_failed).
        seen: list[list[str]] = []

        def runner(argv, _path):
            seen.append(argv)
            return subprocess.CompletedProcess(argv, 0, "", "")

        seed.Sql("supabase", runner=runner).run("select 1")
        self.assertIn("--linked", seen[0])
        self.assertIn("--yes", seen[0])

    def test_every_step_is_reached_in_order(self):
        face = FakeFace()
        s, statements, lines = self.run_seed(face)
        self.assertEqual(s.run(), 0)
        self.assertEqual(s.steps, ["reset", "sheet", "roster", "ratio", "rewards", "approve", "auction", "screenshot",
                                   "operator AI", "caps", "member 내 현황", "pending draft"])
        self.assertEqual(face.reset_calls, 1)
        self.assertEqual([face.drafts, face.approved, face.bids], [3, 2, 2])
        self.assertEqual(face.pending, ["run-3"])
        self.assertTrue(statements[0].startswith("select guildops_v07.showcase_reset()"))
        self.assertEqual(sum("showcase_seed_session" in st for st in statements), 3)
        self.assertTrue(any("showcase_link_characters" in st for st in statements))
        self.assertTrue(statements[-1].startswith("select guildops_v07.showcase_usage_clear()"))
        printed = "\n".join(lines)
        for token in face.tokens.values():
            self.assertNotIn(token, printed)  # statuses and counts only
        self.assertIn("job=confirmed", printed)
        self.assertIn("auction=closed", printed)
        self.assertIn("pending=1", printed)

    def test_dry_run_takes_sessions_from_try_and_runs_no_sql(self):
        face = FakeFace()
        s, statements, _ = self.run_seed(face, mode="none", job=False)
        self.assertEqual(s.run(), 0)
        self.assertEqual(statements, [])
        self.assertEqual(len(s.steps), 12)
        self.assertEqual(set(face.tokens), {"operator", "approver", "member"})

    def test_a_job_that_stops_for_review_stops_the_seed_at_the_sheet(self):
        face = FakeFace(job_end="needs_review")
        s, _, _ = self.run_seed(face)
        with self.assertRaises(seed.SeedError) as caught:
            s.run()
        self.assertIn("job_needs_review", str(caught.exception))
        self.assertEqual(s.steps, ["reset"])

    def test_a_showcase_cap_refusal_stops_the_seed(self):
        face = FakeFace(screenshot_status=429)
        s, _, _ = self.run_seed(face)
        with self.assertRaises(seed.SeedError) as caught:
            s.run()
        self.assertIn("screenshot_429", str(caught.exception))
        self.assertNotIn("screenshot", s.steps)

    def test_main_refuses_a_remote_dry_run_and_a_remote_dsn(self):
        err = io.StringIO()
        import contextlib

        with contextlib.redirect_stderr(err):
            self.assertEqual(seed.main(["https://guildops-gray.vercel.app", "--dry-run"]), 2)
            self.assertEqual(seed.main(["http://127.0.0.1:1", "--dsn", "postgres://u@db.example.com:5432/x"]), 2)

    def test_the_form_scraper_sends_what_a_browser_sends(self):
        forms = seed.forms_of('<form action="/x"><input type="hidden" name="a" value="1"><input type="checkbox" name="p" value="v1">'
                              '<input type="checkbox" name="p" value="v2" checked><select name="m"><option value="e">e</option>'
                              '<option value="r" selected>r</option></select><input type="submit" name="go" value="x"></form>')
        self.assertEqual(forms[0]["fields"], [("a", "1"), ("p", "v2"), ("m", "r")])
        self.assertEqual([c[1] for c in forms[0]["checkboxes"]], ["v1", "v2"])

    def test_reset_then_seed_twice_leaves_one_pending_draft(self):
        face = FakeFace()
        first, _, _ = self.run_seed(face)
        self.assertEqual(first.run(), 0)
        second, _, _ = self.run_seed(face)
        self.assertEqual(second.run(), 0)
        self.assertEqual(len(face.pending), 1)

    def test_a_rerun_without_reset_does_not_add_a_second_pending_draft(self):
        face = FakeFace()
        first, _, _ = self.run_seed(face, mode="none", job=False)
        self.assertEqual(first.run(), 0)
        second, _, lines = self.run_seed(face, mode="none", job=False)
        self.assertEqual(second.run(), 0)
        self.assertEqual(len(face.pending), 1)
        self.assertIn("already pending", "\n".join(lines))

    def test_two_pending_drafts_stop_the_seed(self):
        face = FakeFace()
        s, _, _ = self.run_seed(face, mode="none", job=False)
        s.reset()
        face.pending = ["run-a", "run-b"]
        with self.assertRaises(seed.SeedError) as caught:
            s.pending_draft()
        self.assertIn("pending_drafts_2", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
