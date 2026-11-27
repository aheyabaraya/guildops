"""Stop-point packet. Calls python3 -m product.service.packet and talks to the local server over HTTP."""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

from product.service.packet import PacketState, load_packet_file, start_server
from product.service.test_sheet_inventory import write_xlsx
from product.service.triage import (
    DECISIONS,
    DISCARD_REASON_VALUES,
    FEATURE_PARTS,
    FEATURES,
    HUMAN_DISCARD_REASONS,
    SLOTS,
)

ROOT = Path(__file__).resolve().parents[2]
GUILD = "synth-guild"
PRIVATE = "SYNTH_PRIVATE_합성값"
MARKER = "SYNTH_AMOUNT_MARKER"
WIDTH_PX = re.compile(r"(?:min-|max-)?width\s*:\s*\d+(?:\.\d+)?px", re.I)


class PacketTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.dir = Path(self.folder.name)
        self.db = self.dir / "calc.sqlite"
        self.packets = self.dir / "packets"
        self.binding = self.dir / "triage.json"
        self.server = None
        self.base = ""
        self.token = ""

    def tearDown(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        self.folder.cleanup()

    def _run(self, args):
        return subprocess.run(
            [sys.executable, "-m", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def _load(self, path, game="zeus"):
        return self._run(
            [
                "product.service.calc_runtime",
                "load",
                "--game",
                game,
                "--guild",
                GUILD,
                "--db",
                str(self.db),
                str(path),
            ]
        )

    def _triage(self, path, game="zeus"):
        return self._run(
            [
                "product.service.triage",
                "--game",
                game,
                "--out",
                str(self.binding),
                str(path),
            ]
        )

    def _build(self, path, game="zeus"):
        return self._run(
            [
                "product.service.packet",
                "build",
                "--game",
                game,
                "--guild",
                GUILD,
                "--db",
                str(self.db),
                "--binding",
                str(self.binding),
                "--packets-dir",
                str(self.packets),
                str(path),
            ]
        )

    def _prepare(self, path, game="zeus"):
        load = self._load(path, game=game)
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        triage = self._triage(path, game=game)
        self.assertEqual(triage.returncode, 0, triage.stdout + triage.stderr)
        built = self._build(path, game=game)
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        return built

    def _start(self):
        packet = load_packet_file(self.packets, GUILD)
        conn = sqlite3.connect(str(self.db))
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT definition_json FROM calc_definitions WHERE guild = ? ORDER BY id DESC LIMIT 1",
            (GUILD,),
        ).fetchone()
        conn.close()
        self.assertIsNotNone(row)
        definition = json.loads(row["definition_json"])
        state = PacketState(
            packet,
            db_path=self.db,
            packets_dir=self.packets,
            definition=definition,
        )
        self.server = start_server(state, host="127.0.0.1", port=0)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.token = state.token
        self.state = state

    def _request(
        self,
        method,
        path,
        data=None,
        token=None,
        origin=None,
        content_type="application/json",
    ):
        url = f"{self.base}{path}"
        if token is None:
            token = self.token
        if token:
            sep = "&" if "?" in path else "?"
            url = f"{url}{sep}token={quote(token, safe='')}"
        headers = {}
        raw = None
        if method == "POST":
            raw = json.dumps(data or {}).encode("utf-8")
            if content_type is not None:
                headers["Content-Type"] = content_type
            if origin is None:
                headers["Origin"] = self.base
            elif origin:
                headers["Origin"] = origin
        req = urllib.request.Request(url, data=raw, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, exc.read().decode("utf-8")
            finally:
                exc.close()

    def _get(self, path="/", token=None):
        return self._request("GET", path, token=token)

    def _post(self, path, data, token=None, origin=None, content_type="application/json"):
        return self._request(
            "POST",
            path,
            data=data,
            token=token,
            origin=origin,
            content_type=content_type,
        )

    def _post_item(self, item_id, patch):
        return self._post("/items/" + quote(item_id, safe=""), patch)

    def _packet_payload(self):
        code, body = self._get("/packet")
        self.assertEqual(code, 200, body)
        return json.loads(body)

    def _grade_book(self):
        path = self.dir / "grade.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "Synth분배",
                    "cells": [
                        {"r": "A1", "t": "str", "v": "머리글합성"},
                        {"r": "A2", "v": "1"},
                        {"r": "G2", "v": "1"},
                        {"r": "H2", "v": "10"},
                        {"r": "E2", "f": "VLOOKUP(A2,$G:$H,2,FALSE)", "v": "10"},
                    ],
                }
            ],
        )
        return path

    def _private_book(self):
        path = self.dir / "private.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "Synth명단",
                    "cells": [
                        {"r": "A1", "t": "str", "v": "이름"},
                        {"r": "A2", "t": "str", "v": PRIVATE},
                        {"r": "A3", "t": "str", "v": MARKER},
                    ],
                },
                {
                    "name": "Synth분배",
                    "cells": [
                        {"r": "A1", "t": "str", "v": "머리글합성"},
                        {"r": "A2", "v": "1"},
                        {"r": "G2", "v": "1"},
                        {"r": "H2", "v": "10"},
                        {"r": "E2", "f": "VLOOKUP(A2,$G:$H,2,FALSE)", "v": "10"},
                    ],
                },
            ],
        )
        return path

    def _open_book(self):
        path = self.dir / "open.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthOpen",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "B1", "f": "A1+1", "v": "2"},
                    ],
                }
            ],
        )
        return path

    def _strict_fail_book(self):
        path = self.dir / "strict-fail.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "Synth분배",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "B1", "f": "INDEX(A1,1)", "v": "1"},
                    ],
                }
            ],
        )
        return path

    def _resolve_unresolved(self):
        payload = self._packet_payload()
        for item in payload["packet"]["items"]:
            if item.get("decision") != "unresolved":
                continue
            if item.get("money_chain") or item.get("money_candidate"):
                patch = {
                    "decision": "combine",
                    "feature": "distribution",
                    "part": "calc",
                    "reason": None,
                    "slot": None,
                }
            else:
                patch = {
                    "decision": "keep",
                    "feature": None,
                    "part": None,
                    "reason": None,
                    "slot": "guild.source",
                }
            code, body = self._post_item(item["id"], patch)
            self.assertEqual(code, 200, body)

    def _edit_one_keep(self):
        payload = self._packet_payload()
        for item in payload["packet"]["items"]:
            if item.get("decision") == "keep" and item.get("slot") != "memo":
                patch = {
                    "decision": "keep",
                    "feature": None,
                    "part": None,
                    "reason": None,
                    "slot": "memo",
                }
                code, body = self._post_item(item["id"], patch)
                self.assertEqual(code, 200, body)
                return json.loads(body)["packet_hash"]
        self.fail("no keep item to edit")

    def test_packet_has_no_values(self):
        path = self._private_book()
        self._prepare(path)
        digest = (self.packets / GUILD / "CURRENT").read_text(encoding="utf-8").strip()
        packet_text = (self.packets / GUILD / f"{digest}.json").read_text(encoding="utf-8")
        self.assertNotIn(PRIVATE, packet_text)
        self.assertNotIn(MARKER, packet_text)
        self._start()
        code, page = self._get("/")
        self.assertEqual(code, 200, page)
        self.assertNotIn(PRIVATE, page)
        self.assertNotIn(MARKER, page)
        code, body = self._get("/packet")
        self.assertEqual(code, 200, body)
        self.assertNotIn(PRIVATE, body)
        self.assertNotIn(MARKER, body)
        packet = json.loads(body)["packet"]
        for item in packet["items"]:
            for header in item.get("headers") or []:
                self.assertNotIn(PRIVATE, header)
                self.assertNotIn(MARKER, header)

    def test_serve_refuses_non_loopback(self):
        result = self._run(
            [
                "product.service.packet",
                "serve",
                "--guild",
                GUILD,
                "--host",
                "0.0.0.0",
                "--port",
                "8770",
                "--db",
                str(self.db),
                "--packets-dir",
                str(self.packets),
            ]
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("non_loopback", result.stderr)
        result = self._run(
            [
                "product.service.packet",
                "serve",
                "--guild",
                GUILD,
                "--host",
                "192.168.1.10",
                "--db",
                str(self.db),
                "--packets-dir",
                str(self.packets),
            ]
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("non_loopback", result.stderr)

    def test_requests_without_token_rejected(self):
        path = self._grade_book()
        self._prepare(path)
        self._start()
        code, body = self._get("/", token="")
        self.assertEqual(code, 401, body)
        code, body = self._get("/packet", token="")
        self.assertEqual(code, 401, body)
        code, body = self._post(
            "/confirm",
            {"packet_hash": "x", "actor": "synth-actor"},
            token="",
        )
        self.assertEqual(code, 401, body)
        code, body = self._get("/", token="wrong-token")
        self.assertEqual(code, 401, body)

    def test_money_item_cannot_be_discarded_via_post(self):
        path = self._grade_book()
        self._prepare(path)
        self._start()
        payload = self._packet_payload()
        target = None
        for item in payload["packet"]["items"]:
            if item.get("money_chain") or item.get("money_candidate"):
                target = item
                break
        self.assertIsNotNone(target)
        code, body = self._post_item(
            target["id"],
            {
                "decision": "discard",
                "feature": None,
                "part": None,
                "reason": "human_decision",
                "slot": None,
            },
        )
        self.assertEqual(code, 400, body)
        data = json.loads(body)
        self.assertEqual(data.get("reason"), "discard_money")

    def test_confirm_blocked_while_unresolved(self):
        path = self._open_book()
        self._prepare(path)
        self._start()
        payload = self._packet_payload()
        self.assertTrue(payload["packet"]["unresolved"])
        code, body = self._post(
            "/confirm",
            {"packet_hash": payload["packet_hash"], "actor": "synth-actor"},
        )
        self.assertEqual(code, 409, body)
        self.assertEqual(json.loads(body).get("reason"), "unresolved_items")

    def test_confirm_blocked_when_strict_fail(self):
        path = self._strict_fail_book()
        self._prepare(path)
        self._start()
        payload = self._packet_payload()
        self.assertFalse(payload["packet"]["fidelity"]["strict_pass"])
        self._resolve_unresolved()
        payload = self._packet_payload()
        self.assertEqual(payload["packet"]["coverage"]["unresolved"], 0)
        code, body = self._post(
            "/confirm",
            {"packet_hash": payload["packet_hash"], "actor": "synth-actor"},
        )
        self.assertEqual(code, 409, body)
        self.assertEqual(json.loads(body).get("reason"), "strict_fail")

    def test_confirm_writes_binding_log_and_calls_runtime_confirm(self):
        path = self._grade_book()
        self._prepare(path)
        self._start()
        self._resolve_unresolved()
        self._edit_one_keep()
        payload = self._packet_payload()
        self.assertEqual(payload["packet"]["coverage"]["unresolved"], 0)
        self.assertTrue(payload["packet"]["fidelity"]["strict_pass"])
        code, body = self._post(
            "/confirm",
            {"packet_hash": payload["packet_hash"], "actor": "synth-actor"},
        )
        self.assertEqual(code, 200, body)
        data = json.loads(body)
        self.assertTrue(data.get("ok"))
        self.assertEqual(data.get("confirmed_hash"), payload["packet_hash"])
        confirmed = list((self.packets / GUILD).glob("confirmed-*.json"))
        self.assertEqual(len(confirmed), 1)
        binding = json.loads(confirmed[0].read_text(encoding="utf-8"))
        self.assertEqual(binding["kind"], "service_binding")
        self.assertEqual(binding["coverage"]["unresolved"], 0)
        logs = list((self.packets / GUILD).glob("edits-*.json"))
        self.assertEqual(len(logs), 1)
        log = json.loads(logs[0].read_text(encoding="utf-8"))
        self.assertEqual(log["actor"], "synth-actor")
        self.assertTrue(log["changes"])
        change = log["changes"][0]
        self.assertIn("before", change)
        self.assertIn("after", change)
        self.assertNotEqual(change["before"], change["after"])
        conn = sqlite3.connect(str(self.db))
        row = conn.execute(
            "SELECT confirmed_by FROM calc_definitions WHERE guild = ?",
            (GUILD,),
        ).fetchone()
        conn.close()
        self.assertEqual(row[0], "synth-actor")
        verify = self._run(
            ["product.service.calc_runtime", "verify", "--guild", GUILD, "--db", str(self.db)]
        )
        self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)
        self.assertIn("verify: PASS", verify.stdout)

    def test_confirm_rejects_stale_packet_hash(self):
        path = self._grade_book()
        self._prepare(path)
        self._start()
        payload = self._packet_payload()
        stale = payload["packet_hash"]
        self._edit_one_keep()
        code, body = self._post(
            "/confirm",
            {"packet_hash": stale, "actor": "synth-actor"},
        )
        self.assertEqual(code, 409, body)
        self.assertEqual(json.loads(body).get("reason"), "stale_packet_hash")

    def test_second_confirm_rejected(self):
        path = self._grade_book()
        self._prepare(path)
        self._start()
        self._resolve_unresolved()
        self._edit_one_keep()
        payload = self._packet_payload()
        first = self._post(
            "/confirm",
            {"packet_hash": payload["packet_hash"], "actor": "synth-actor"},
        )
        self.assertEqual(first[0], 200, first[1])
        second = self._post(
            "/confirm",
            {"packet_hash": payload["packet_hash"], "actor": "synth-actor"},
        )
        self.assertEqual(second[0], 409, second[1])
        self.assertEqual(json.loads(second[1]).get("reason"), "already_confirmed")

    def test_html_375px_has_no_horizontal_overflow_markers(self):
        path = self._grade_book()
        self._prepare(path)
        self._start()
        code, page = self._get("/")
        self.assertEqual(code, 200, page)
        self.assertIsNone(WIDTH_PX.search(page))
        self.assertIn("overflow-x", page)
        self.assertIn("table-wrap", page)

    def test_allowed_values_come_from_constants(self):
        path = self._grade_book()
        self._prepare(path)
        self._start()
        code, page = self._get("/")
        self.assertEqual(code, 200, page)
        blob = page.split('id="triage-constants">', 1)[1].split("</script>", 1)[0]
        data = json.loads(blob)
        self.assertEqual(data["decisions"], list(DECISIONS))
        self.assertEqual(data["slots"], list(SLOTS))
        self.assertEqual(data["features"], list(FEATURES))
        self.assertEqual(data["parts"], list(FEATURE_PARTS))
        self.assertEqual(data["discard_reasons"], list(DISCARD_REASON_VALUES))
        self.assertEqual(data["human_discard_reasons"], list(HUMAN_DISCARD_REASONS))
        for value in (*DECISIONS, *SLOTS, *FEATURES, *FEATURE_PARTS, *DISCARD_REASON_VALUES):
            self.assertIn(f'value="{value}"', page)

    def _current_packet(self):
        digest = (self.packets / GUILD / "CURRENT").read_text(encoding="utf-8").strip()
        path = self.packets / GUILD / f"{digest}.json"
        return digest, json.loads(path.read_text(encoding="utf-8"))

    def _apply_review(self, review):
        review_path = self.dir / "review.json"
        review_path.write_text(json.dumps(review, ensure_ascii=False, indent=2), encoding="utf-8")
        return self._run(
            [
                "product.service.packet",
                "apply-review",
                "--guild",
                GUILD,
                "--review",
                str(review_path),
                "--actor",
                "agent-review",
                "--db",
                str(self.db),
                "--packets-dir",
                str(self.packets),
            ]
        )

    def _review_changes_for_unresolved(self, packet):
        changes = []
        for item in packet["items"]:
            if item.get("decision") != "unresolved":
                continue
            if item.get("money_chain") or item.get("money_candidate"):
                changes.append(
                    {
                        "decision": "combine",
                        "evidence": "돈 항목은 조합",
                        "feature": "distribution",
                        "id": item["id"],
                        "part": "calc",
                        "reason": "human_decision",
                        "slot": None,
                    }
                )
            else:
                changes.append(
                    {
                        "decision": "keep",
                        "evidence": "남은 항목은 살림",
                        "feature": None,
                        "id": item["id"],
                        "part": None,
                        "reason": "human_decision",
                        "slot": "guild.source",
                    }
                )
        return changes

    def test_apply_review_validates_all_or_nothing(self):
        path = self._grade_book()
        self._prepare(path)
        digest, packet = self._current_packet()
        keep_item = next(item for item in packet["items"] if item.get("decision") == "keep")
        other = next(item for item in packet["items"] if item["id"] != keep_item["id"])
        original_keep = dict(keep_item)
        original_other = dict(other)
        result = self._apply_review(
            {
                "packet_hash": digest,
                "reviewer": "agent-review",
                "changes": [
                    {
                        "decision": "keep",
                        "evidence": "자리만 바꿈",
                        "feature": None,
                        "id": keep_item["id"],
                        "part": None,
                        "reason": "human_decision",
                        "slot": "memo",
                    },
                    {
                        "decision": "keep",
                        "evidence": "잘못된 자리",
                        "feature": None,
                        "id": other["id"],
                        "part": None,
                        "reason": "human_decision",
                        "slot": "not_a_slot",
                    },
                ],
            }
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("review_invalid", result.stderr)
        self.assertIn("slot_not_allowed", result.stderr)
        self.assertFalse(list((self.packets / GUILD).glob("confirmed-*.json")))
        self.assertFalse(list((self.packets / GUILD).glob("review-*.json")))
        after_digest, after = self._current_packet()
        self.assertEqual(after_digest, digest)
        after_keep = next(item for item in after["items"] if item["id"] == keep_item["id"])
        after_other = next(item for item in after["items"] if item["id"] == other["id"])
        self.assertEqual(after_keep.get("decision"), original_keep.get("decision"))
        self.assertEqual(after_keep.get("slot"), original_keep.get("slot"))
        self.assertEqual(after_other.get("decision"), original_other.get("decision"))
        self.assertEqual(after_other.get("slot"), original_other.get("slot"))

    def test_apply_review_confirms_and_logs(self):
        path = self._grade_book()
        self._prepare(path)
        digest, packet = self._current_packet()
        changes = self._review_changes_for_unresolved(packet)
        if not changes:
            keep_item = next(item for item in packet["items"] if item.get("decision") == "keep")
            slot = "memo" if keep_item.get("slot") != "memo" else "guild.source"
            changes = [
                {
                    "decision": "keep",
                    "evidence": "자리만 바꿈",
                    "feature": None,
                    "id": keep_item["id"],
                    "part": None,
                    "reason": "human_decision",
                    "slot": slot,
                }
            ]
        result = self._apply_review(
            {
                "packet_hash": digest,
                "reviewer": "agent-review",
                "changes": changes,
            }
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("confirmed", result.stdout)
        confirmed = list((self.packets / GUILD).glob("confirmed-*.json"))
        self.assertEqual(len(confirmed), 1)
        binding = json.loads(confirmed[0].read_text(encoding="utf-8"))
        self.assertEqual(binding["coverage"]["unresolved"], 0)
        logs = list((self.packets / GUILD).glob("review-*.json"))
        self.assertEqual(len(logs), 1)
        log = json.loads(logs[0].read_text(encoding="utf-8"))
        self.assertEqual(log["actor"], "agent-review")
        self.assertEqual(log["reviewer"], "agent-review")
        self.assertEqual(log["source_packet_hash"], digest)
        self.assertTrue(log["changes"])
        change = log["changes"][0]
        self.assertIn("before", change)
        self.assertIn("after", change)
        self.assertIn("reason", change)
        self.assertIn("evidence", change)
        self.assertNotEqual(change["before"], change["after"])
        conn = sqlite3.connect(str(self.db))
        row = conn.execute(
            "SELECT confirmed_by FROM calc_definitions WHERE guild = ?",
            (GUILD,),
        ).fetchone()
        conn.close()
        self.assertEqual(row[0], "agent-review")
        verify = self._run(
            ["product.service.calc_runtime", "verify", "--guild", GUILD, "--db", str(self.db)]
        )
        self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)
        self.assertIn("verify: PASS", verify.stdout)

    def test_apply_review_rejects_money_discard(self):
        path = self._grade_book()
        self._prepare(path)
        digest, packet = self._current_packet()
        target = next(
            item
            for item in packet["items"]
            if item.get("money_chain") or item.get("money_candidate")
        )
        result = self._apply_review(
            {
                "packet_hash": digest,
                "reviewer": "agent-review",
                "changes": [
                    {
                        "decision": "discard",
                        "evidence": "돈 항목 버림 시도",
                        "feature": None,
                        "id": target["id"],
                        "part": None,
                        "reason": "human_decision",
                        "slot": None,
                    }
                ],
            }
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("discard_money", result.stderr)
        self.assertFalse(list((self.packets / GUILD).glob("confirmed-*.json")))
        after_digest, after = self._current_packet()
        self.assertEqual(after_digest, digest)
        after_item = next(item for item in after["items"] if item["id"] == target["id"])
        self.assertEqual(after_item.get("decision"), target.get("decision"))

    def test_apply_review_requires_packet_hash_match(self):
        path = self._grade_book()
        self._prepare(path)
        _digest, packet = self._current_packet()
        keep_item = next(item for item in packet["items"] if item.get("decision") == "keep")
        result = self._apply_review(
            {
                "packet_hash": "0" * 64,
                "reviewer": "agent-review",
                "changes": [
                    {
                        "decision": "keep",
                        "evidence": "해시 불일치",
                        "feature": None,
                        "id": keep_item["id"],
                        "part": None,
                        "reason": "human_decision",
                        "slot": "memo",
                    }
                ],
            }
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("stale_packet_hash", result.stderr)
        self.assertFalse(list((self.packets / GUILD).glob("confirmed-*.json")))
        self.assertFalse(list((self.packets / GUILD).glob("review-*.json")))


if __name__ == "__main__":
    unittest.main()
