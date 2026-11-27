"""Face POST redirects stay on the request's own origin (Location is a path).

Subclasses NextFaceTest. Does not edit that module.
"""

from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request

from product.service.test_next_face import NextFaceTest


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: D401 - urllib hook
        return None


class FaceRedirectTest(NextFaceTest):
    def _post_location(self, path: str, form: dict) -> tuple[int, str]:
        opener = urllib.request.build_opener(_NoRedirect)
        data = urllib.parse.urlencode(form, doseq=True).encode()
        request = urllib.request.Request(self.base + path, data=data, headers=self._headers(path))
        try:
            with opener.open(request, timeout=10) as res:
                return res.status, res.headers.get("Location") or ""
        except urllib.error.HTTPError as err:
            location = err.headers.get("Location") or ""
            code = err.code
            err.close()
            return code, location

    def test_redirect_after_post_is_same_origin_path_not_localhost(self):
        # request.url can read as localhost under `next start`; the Location must not hop hosts.
        code, location = self._post_location(
            "/g/g-zeus/withdrawals",
            {"role": "member", "action": "request", "amount_minor": "1", "receive_character": "c-alpha", "period": "7d"},
        )
        self.assertEqual(code, 303, location)
        self.assertTrue(location.startswith("/g/g-zeus?"), location)
        self.assertNotIn("://", location)
        self.assertNotIn("localhost", location)
        self.assertIn("notice=", location)

    def test_refused_post_does_not_redirect_to_another_host(self):
        # 로그인 없는 쓰기는 403 페이지이고 Location을 만들지 않는다.
        code, location = self._post_location(
            "/g/g-zeus/tonight",
            {"role": "member", "boss_name": "x", "sale_minor": "1", "split_method": "equal_split"},
        )
        self.assertEqual(code, 403)
        self.assertNotIn("://", location)
