"""Face bid area. Subclasses NextFaceTest. Does not edit that module."""

from __future__ import annotations

import json
from pathlib import Path

from service.test_next_face import ROOT, NextFaceTest, _chunk, _visible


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

    def test_ui_bid_sealed_before_close(self):
        member = _visible(self.get("/g/g-zeus?role=member&area=bid"))
        opened = _chunk(member, "auction-a-open")
        sealed = _chunk(member, "auction-a-sealed")
        closed = _chunk(member, "auction-a-closed")
        self.assertTrue(opened)
        self.assertTrue(sealed)
        self.assertTrue(closed)
        self.assertIn('id="bid-form"', opened)
        self.assertIn("이 값 아래로는 안 사요", opened)
        self.assertIn("여기까지 쓸게요", opened)
        self.assertIn("시작가", opened)
        self.assertIn("자격", opened)
        self.assertIn("우선 규칙", opened)
        self.assertIn("마감 전에는 남의 입찰이 안 보여요", opened)
        self.assertNotIn("입찰 공개", opened)
        self.assertNotIn("입찰 공개", sealed)
        for amount in ("2500", "2600", "3000", "3100", "3200"):
            self.assertNotIn(amount, opened)
            self.assertNotIn(amount, sealed)
        self.assertIn("입찰 공개", closed)
        self.assertIn("2500", closed)
        self.assertIn("3200", closed)
        self.assertIn("2600", closed)
        self.assertIn("3000", closed)
        live_open = json.loads(self.get("/g/g-zeus/auctions/a-open/live?role=member"))
        live_sealed = json.loads(self.get("/g/g-zeus/auctions/a-sealed/live?role=member"))
        live_closed = json.loads(self.get("/g/g-zeus/auctions/a-closed/live?role=member"))
        open_text = json.dumps(live_open)
        sealed_text = json.dumps(live_sealed)
        self.assertTrue(live_open.get("ok"))
        self.assertFalse(live_open.get("closed"))
        self.assertIsNone(live_open.get("my_bid"))
        self.assertIsNone(live_open.get("result"))
        self.assertNotIn("bids", live_open)
        for amount in ("2500", "2600", "3000", "3100", "3200"):
            self.assertNotIn(amount, open_text)
            self.assertNotIn(amount, sealed_text)
        self.assertTrue(live_closed.get("closed") or live_closed.get("status") == "closed")
        result = live_closed.get("result") or {}
        self.assertIn(str(result.get("price_minor") or ""), ("3100", "3100.0"))
        operator = _visible(self.get("/g/g-zeus?role=operator&area=bid"))
        op_open = _chunk(operator, "auction-a-open")
        for amount in ("2500", "2600", "3000", "3100", "3200"):
            self.assertNotIn(amount, op_open)

    def test_fold375_present_in_shipped_css(self):
        css = CSS.read_text(encoding="utf-8")
        self.assertIn("fold375", css)
        self.assertIn("375px", css)
        page = self.get("/g/g-zeus?role=member&area=bid")
        self.assertIn("fold375", page)
        self.assertTrue(CSS.is_file())
        self.assertGreater(Path(CSS).stat().st_size, 0)
