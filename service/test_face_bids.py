"""Face bid area. Subclasses NextFaceTest. Does not edit that module."""

from __future__ import annotations

from pathlib import Path

from service.test_next_face import ROOT, NextFaceTest, _visible


CSS = ROOT / "face" / "components" / "BidArea.module.css"


class FaceBidsTest(NextFaceTest):
    def test_member_sees_bid_form_without_operator_controls(self):
        page = _visible(self.get("/g/g-zeus?role=member&area=bid"))
        self.assertIn('id="bid-form"', page)
        self.assertIn("이 값 아래로는 안 사요", page)
        self.assertIn("여기까지 쓸게요", page)
        self.assertIn("마감 전에는 남의 입찰이 안 보여요", page)
        self.assertNotIn('id="auction-open"', page)
        self.assertNotIn('id="auction-close"', page)
        self.assertNotIn("입찰을 열어요", page)
        self.assertNotIn("마감해요", page)

    def test_operator_sees_open_and_close(self):
        page = self.get("/g/g-zeus?role=operator&area=bid")
        self.assertIn('id="auction-open"', page)
        self.assertIn('id="auction-close"', page)
        self.assertIn("입찰을 열어요", page)
        self.assertIn("마감해요", page)
        self.assertIn('id="bid-form"', page)

    def test_non_eligible_bid_is_refused(self):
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
        self.assertIn("이 입찰은 할 수 없어요", body)
        self.assertNotIn('id="my-chips"', body)

    def test_fold375_present_in_shipped_css(self):
        css = CSS.read_text(encoding="utf-8")
        self.assertIn("fold375", css)
        self.assertIn("375px", css)
        page = self.get("/g/g-zeus?role=member&area=bid")
        self.assertIn("fold375", page)
        self.assertTrue(CSS.is_file())
        self.assertGreater(Path(CSS).stat().st_size, 0)
