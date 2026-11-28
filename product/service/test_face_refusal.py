"""Refusals on bid, correction and withdrawal forms keep the status code, name the reason, and leave a way back.

Subclasses NextFaceTest. Does not edit that module. The modal (RefusalGuard) is client-side; these checks
pin the server half it reads: the 403/400 status, the first <p> as the reason, and the same-origin back link.
"""

from __future__ import annotations

import re

from product.service.test_next_face import NextFaceTest


class FaceRefusalTest(NextFaceTest):
    def _operator_bid_page(self) -> str:
        return self.get("/g/g-zeus?role=operator&area=bid")

    def test_bid_refusal_names_the_rule_and_links_back_on_the_same_origin_path(self):
        code, body = self.post_status(
            "/g/g-zeus/bids",
            {
                "role": "member",
                "action": "place",
                "auction_id": "a-sealed",
                "character_id": "c-alpha",
                "min_minor": "2300",
                "max_minor": "3000",
            },
        )
        self.assertEqual(code, 403)
        self.assertIn('<p>이 입찰은 할 수 없어요. 이 경매에 입찰할 자격이 없어요.</p>', body)
        self.assertIn('href="/g/g-zeus?area=bid"', body)
        self.assertNotIn("://", body.split('href="', 1)[1].split('"', 1)[0])

    def test_bid_form_is_opted_into_the_refusal_modal(self):
        page = self.get("/g/g-zeus?role=member&area=bid")
        self.assertIn("data-refusal-form", page)
        self.assertIn('class="refusal-dialog"', page)

    def test_correction_form_has_a_visible_optional_reason_and_no_hidden_constant(self):
        page = self._operator_bid_page()
        self.assertIn('name="reason"', page)
        self.assertIn("사유 (선택)", page)
        self.assertNotIn("synthetic-cancel", page)
        self.assertIn("data-refusal-form", page)

    def test_correction_with_empty_reason_is_recorded_without_a_reason(self):
        page = self._operator_bid_page()
        result_ids = re.findall(r'name="result_id" value="(\d+)"', page)
        self.assertTrue(result_ids, "the closed auction should show a correction form")
        code, body = self.post_status(
            "/g/g-zeus/auctions",
            {"role": "operator", "action": "cancel", "result_id": result_ids[0], "reason": "", "period": "7d"},
        )
        self.assertEqual(code, 200)
        self.assertNotIn("synthetic-cancel", body)
        self.assertNotIn("synthetic-cancel", self._operator_bid_page())

    def test_correction_for_a_missing_result_shows_the_reason_in_the_refusal(self):
        code, body = self.post_status(
            "/g/g-zeus/auctions",
            {"role": "operator", "action": "cancel", "result_id": "999999", "reason": "합성 사유", "period": "7d"},
        )
        self.assertEqual(code, 403)
        self.assertIn("정정할 낙찰을 찾지 못했어요.", body)
        self.assertIn('href="/g/g-zeus?area=bid"', body)

    def test_withdrawal_reject_without_reason_names_the_gap_and_links_back(self):
        code, body = self.post_status(
            "/g/g-zeus/withdrawals",
            {"role": "operator", "action": "reject", "item_id": "1", "reason": ""},
        )
        self.assertEqual(code, 400)
        self.assertIn("거절 이유를 적어 주세요.", body)
        # escapeHtml writes & as &amp; inside the attribute, which is the same URL to a browser.
        self.assertIn('href="/g/g-zeus?area=bank&amp;tab=personal"', body)
        self.assertNotIn("://", body)


if __name__ == "__main__":
    import unittest

    unittest.main()
