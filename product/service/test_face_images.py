"""UI-16 face: read photos kept 24 hours, operator-only thumbnails, the authenticated image route,
and the secret-guarded purge route. Subclasses NextFaceTest. Synthetic PNG bytes only.
"""

from __future__ import annotations

import re
import urllib.error
import urllib.request

from product.service.test_next_face import NextFaceTest, TINY_PNG


class FaceImagesTest(NextFaceTest):
    def _get(self, path: str) -> tuple[int, dict, bytes]:
        request = urllib.request.Request(self.base + path, headers=self._headers(path))
        try:
            with urllib.request.urlopen(request, timeout=10) as res:
                return res.status, {k.lower(): v for k, v in res.headers.items()}, res.read()
        except urllib.error.HTTPError as err:
            body = err.read()
            headers = {k.lower(): v for k, v in err.headers.items()}
            err.close()
            return err.code, headers, body

    def _upload(self) -> tuple[str, str]:
        page = self.post_multipart(
            "/g/g-zeus/screenshot",
            {"role": "operator", "kind_hint": "participation"},
            {"image": ("shot.png", TINY_PNG, "image/png")},
        )
        ids = re.findall(r'/g/g-zeus/images/([0-9a-f-]{36})', page)
        return page, (ids[0] if ids else "")

    def test_operator_upload_shows_a_thumbnail_with_the_24_hour_note_and_no_inline_bytes(self):
        page, image_id = self._upload()
        self.assertTrue(image_id, "the confirmation page should link the kept photo")
        self.assertIn("24시간 뒤 사라져요", page)
        self.assertNotIn("iVBORw0KGgo", page)

    def test_operator_reads_the_kept_photo_with_private_headers(self):
        _, image_id = self._upload()
        code, headers, body = self._get(f"/g/g-zeus/images/{image_id}?role=operator")
        self.assertEqual(code, 200)
        self.assertEqual(headers.get("content-type"), "image/png")
        self.assertEqual(headers.get("cache-control"), "private, no-store")
        self.assertEqual(headers.get("x-content-type-options"), "nosniff")
        self.assertTrue(body.startswith(b"\x89PNG"))

    def test_member_cannot_read_raid_evidence(self):
        _, image_id = self._upload()
        code, _, body = self._get(f"/g/g-zeus/images/{image_id}?role=member")
        self.assertEqual(code, 404)
        self.assertNotIn(b"\x89PNG", body)

    def test_other_guild_operator_gets_the_same_404(self):
        _, image_id = self._upload()
        code, _, _ = self._get(f"/g/g-lords/images/{image_id}?role=operator")
        self.assertEqual(code, 404)

    def test_no_session_is_refused_and_a_malformed_id_is_404(self):
        code, _, _ = self._get("/g/g-zeus/images/00000000-0000-4000-8000-000000000000")
        self.assertIn(code, (401, 404))
        code, _, _ = self._get("/g/g-zeus/images/not-an-id?role=operator")
        self.assertEqual(code, 404)

    def test_purge_route_is_off_without_a_secret_and_refuses_a_wrong_bearer(self):
        code, _, _ = self._get("/api/purge-images")
        self.assertEqual(code, 503)
        request = urllib.request.Request(self.base + "/api/purge-images", headers={"authorization": "Bearer wrong"})
        try:
            with urllib.request.urlopen(request, timeout=10) as res:
                code = res.status
        except urllib.error.HTTPError as err:
            code = err.code
            err.close()
        self.assertIn(code, (401, 503))


if __name__ == "__main__":
    import unittest

    unittest.main()
