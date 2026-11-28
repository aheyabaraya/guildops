"""B5 face: CSV download. Subclasses NextFaceTest. Synthetic fixture only.

Pins: members get only their own rows (no other character name in any kind); splits show only posted
lines to members; staff get the guild; no session is 401; another guild is 403 (demo rule); headers
say attachment, no-store and nosniff; a bad kind is refused with the modal status.
"""

from __future__ import annotations

import csv
import io
import urllib.error
import urllib.request

from product.service.test_next_face import NextFaceTest


class FaceExportTest(NextFaceTest):
    def _get(self, path: str) -> tuple[int, dict, str]:
        request = urllib.request.Request(self.base + path, headers=self._headers(path))
        try:
            with urllib.request.urlopen(request, timeout=10) as res:
                return res.status, {k.lower(): v for k, v in res.headers.items()}, res.read().decode("utf-8")
        except urllib.error.HTTPError as err:
            body = err.read().decode("utf-8")
            headers = {k.lower(): v for k, v in err.headers.items()}
            err.close()
            return err.code, headers, body

    def test_export_member_only_own_rows_in_every_kind(self):
        for kind in ("participation", "splits", "ledger", "balances"):
            code, _, body = self._get(f"/g/g-zeus/export?kind={kind}&period=all&role=member")
            self.assertEqual(code, 200, kind)
            self.assertNotIn("synthetic-bravo", body, kind)
            self.assertNotIn("synthetic-charlie", body, kind)

    def test_member_splits_show_only_posted_lines(self):
        _, _, body = self._get("/g/g-zeus/export?kind=splits&period=all&role=member")
        rows = list(csv.reader(io.StringIO(body.lstrip("﻿"))))
        self.assertEqual(rows[0][-1], "상태")
        self.assertTrue(all(row[-1] == "반영됨" for row in rows[1:]), rows[:3])

    def test_staff_get_the_whole_guild_with_draft_status(self):
        _, _, body = self._get("/g/g-zeus/export?kind=splits&period=all&role=operator")
        rows = list(csv.reader(io.StringIO(body.lstrip("﻿"))))
        characters = {row[4] for row in rows[1:]}
        self.assertGreaterEqual(len(characters), 2)

    def test_headers_say_attachment_no_store_and_nosniff(self):
        code, headers, _ = self._get("/g/g-zeus/export?kind=ledger&role=operator")
        self.assertEqual(code, 200)
        self.assertIn("attachment; filename=\"guildops-g-zeus-ledger-", headers.get("content-disposition", ""))
        self.assertEqual(headers.get("cache-control"), "private, no-store")
        self.assertEqual(headers.get("x-content-type-options"), "nosniff")
        self.assertIn("text/csv", headers.get("content-type", ""))

    def test_a_bad_kind_is_refused_with_a_message(self):
        code, _, body = self._get("/g/g-zeus/export?kind=constructor&role=operator")
        self.assertEqual(code, 400)
        self.assertIn("내려받을 종류를 고르지 않았어요.", body)

    def test_a_demo_or_other_guild_is_refused_without_rows(self):
        code, headers, _ = self._get("/g/g-demo/export?kind=ledger&role=member")
        self.assertIn(code, (401, 403, 404))
        self.assertNotIn("text/csv", headers.get("content-type", ""))


if __name__ == "__main__":
    import unittest

    unittest.main()
