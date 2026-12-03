"""Face bid area. Subclasses NextFaceTest. Does not edit that module."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

from product.service.test_next_face import ROOT, NextFaceTest, _chunk, _visible


DELETED_CARD_LINES = (
    "이미 넣은 값은 이 칸에서 고쳐요",
    "이 보탐에 참석한 사람만 입찰할 수 있어요",
    "마감 시간이 아직 없어요",
    "최댓값은 시작가",
    "자격",
    "우선 규칙",
)


def _card_for_item(page: str, item: str) -> str:
    for auction_id in re.findall(r'id="(auction-[^"]+)"', page):
        chunk = _chunk(page, auction_id)
        if item in chunk:
            return chunk
    return ""


def _auction_ids_for_item(page: str, item: str) -> list[str]:
    ids: list[str] = []
    for auction_id in re.findall(r'id="(auction-[^"]+)"', page):
        chunk = _chunk(page, auction_id)
        if item in chunk:
            ids.append(auction_id.removeprefix("auction-"))
    return ids


CSS = ROOT / "product" / "face" / "components" / "BidArea.module.css"

_VOID = {"input", "br", "hr", "img", "meta", "link", "source", "area", "base", "col", "embed", "wbr"}


class _Ancestry(HTMLParser):
    """Records, for every element that has an id or class, the open ancestors at that point."""

    def __init__(self):
        super().__init__()
        self.stack: list[tuple[str, dict]] = []
        self.seen: list[tuple[str, dict, list[tuple[str, dict]]]] = []

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        self.seen.append((tag, attr, list(self.stack)))
        if tag not in _VOID:
            self.stack.append((tag, attr))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def find(self, tag, *, id=None, cls=None):
        for name, attr, parents in self.seen:
            if name != tag:
                continue
            if id is not None and attr.get("id") != id:
                continue
            if cls is not None and cls not in (attr.get("class") or "").split():
                continue
            return attr, parents
        raise AssertionError(f"no <{tag}> id={id} class={cls}")


class FaceBidsTest(NextFaceTest):
    def test_member_sees_bid_form_without_operator_controls(self):
        page = _visible(self.get("/g/g-zeus?role=member&area=bid"))
        self.assertIn('id="bid-form"', page)
        self.assertIn("최솟값", page)
        self.assertIn("최댓값", page)
        opened = _chunk(page, "auction-a-open")
        self.assertIn("data-bid-rules", opened)
        self.assertIn("마감 전에는 남의 입찰이 안 보여요", opened)
        self.assertNotIn('id="bid-howto"', page)
        self.assertNotIn('id="auction-open"', page)
        self.assertNotIn('id="auction-close"', page)
        self.assertNotIn("입찰을 열어요", page)
        self.assertNotIn("마감해요", page)

    def test_operator_sees_open_and_close(self):
        page = self.get("/g/g-zeus?role=operator&area=bid")
        self.assertNotIn('id="auction-open"', page)
        self.assertIn('id="auction-close"', page)
        self.assertIn("마감해요", page)
        self.assertIn('id="bid-form"', page)
        opened = self.get("/g/g-zeus?role=operator&area=bid&tab=open")
        self.assertIn('id="auction-open"', opened)
        self.assertIn("입찰을 열어요", opened)
        self.assertNotIn("data-bid-state", opened)

    def test_operator_auction_form_is_open_and_not_mixed_with_invite_form(self):
        # 2026-11-30 walkthrough: in a guild with no auctions the form sat inside a closed <details>, the section
        # shrank to the summary line, and the invite button was the only control left under it.
        for path in ("/g/g-zeus?role=operator&area=bid&tab=open", "/g/g-zeus?role=operator&area=bid&tab=open&period=30d"):
            tree = _Ancestry()
            tree.feed(self.get(path))
            form_attr, form_parents = tree.find("form", id="auction-open")
            self.assertFalse(any(tag == "details" for tag, _ in form_parents), "the open form is not inside details")
            self.assertIn("bid-area", [a.get("id") for _, a in form_parents])
            self.assertTrue(
                any(tag == "button" for tag, _, parents in tree.seen if any(a.get("id") == "auction-open" for _, a in parents)),
                "the open button belongs to the auction form",
            )
            # D110 (P0-6): the invite form is not under the bid area at all; it lives in 명단's 「초대」 sheet.
            self.assertFalse([1 for tag, attr, _ in tree.seen if "invite-form" in (attr.get("class") or "")])
            self.assertFalse([1 for tag, attr, _ in tree.seen if attr.get("id") == "invite-fold"])
        member = _Ancestry()
        member.feed(self.get("/g/g-zeus?role=member&area=bid"))
        self.assertFalse([1 for tag, attr, _ in member.seen if "invite-form" in (attr.get("class") or "")])

    def test_bid_area_wrapper_is_not_a_scroll_box(self):
        css = CSS.read_text(encoding="utf-8")
        wrap = css[css.index(".wrap {"):css.index("}", css.index(".wrap {"))]
        self.assertIn("overflow-x: clip", wrap)
        self.assertNotRegex(wrap.split("overflow-x: clip")[-1], r"overflow[^:]*:\s*(hidden|auto)")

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
        self.assertIn("최솟값", opened)
        self.assertIn("최댓값", opened)
        self.assertIn("시작가", opened)
        self.assertIn("data-bid-rules", opened)
        self.assertIn("마감 전에는 남의 입찰이 안 보여요", opened)
        self.assertNotIn('id="bid-howto"', member)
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

    def _open_manual(self, item: str, category: str, start: str = "2000") -> str:
        self.post(
            "/g/g-zeus/auctions",
            {"role": "operator", "action": "open", "item": item, "category": category, "qty": "1", "start_minor": start},
        )
        page = _visible(self.get("/g/g-zeus?role=operator&area=bid"))
        ids = _auction_ids_for_item(page, item)
        self.assertEqual(len(ids), 1, item)
        return ids[0]

    def test_ui_closed_auction_says_why_and_drops_open_controls(self):
        # 2026-11-30 run 4 (synthetic): one member bid 2100–2500 and the card said "입찰이 없어 미거래예요"; the
        # closed card also kept 마감해요·연장해요. Fixture member c-alpha has no posted ledger, so B11 skips it.
        bid_id = self._open_manual("synthetic-r4-close-item", "장신구")
        empty_id = self._open_manual("synthetic-r4-empty-item", "장신구")
        self.post(
            "/g/g-zeus/bids",
            {"role": "member", "action": "place", "auction_id": bid_id, "character_id": "c-alpha", "min_minor": "2100", "max_minor": "2500"},
        )
        for auction_id in (bid_id, empty_id):
            self.post("/g/g-zeus/auctions", {"role": "operator", "action": "close", "auction_id": auction_id})
        for role in ("operator", "member"):
            page = _visible(self.get(f"/g/g-zeus?role={role}&area=bid"))
            card = _chunk(page, f"auction-{bid_id}")
            self.assertRegex(page, rf'<article[^>]*id="auction-{bid_id}"[^>]*data-bid-state="closed"')
            self.assertIn("synthetic-alpha · 2100–2500", card)
            self.assertNotIn("입찰이 없어", card)
            self.assertIn("은행 잔액이 낙찰가보다 적어", card)
            self.assertIn('data-decided-by="no_payable"', card)
            empty = _chunk(page, f"auction-{empty_id}")
            self.assertIn("입찰이 없어 미거래예요", empty)
            for chunk in (card, empty):
                self.assertNotIn("마감해요", chunk)
                self.assertNotIn("연장해요", chunk)
                self.assertNotIn("입찰해요", chunk)
                self.assertNotIn('name="max_minor"', chunk)
                self.assertNotIn("data-open-controls", chunk)
            live = json.loads(self.get(f"/g/g-zeus/auctions/{bid_id}/live?role=member"))
            self.assertTrue(live.get("closed"))
            self.assertEqual((live.get("result") or {}).get("decided_by"), "no_payable")

    def test_ui_closed_auction_skill_item_with_power(self):
        # 전투력 우선 with combat power: the fixture gives c-alpha power 100 and a posted bank balance of 333.
        # D99 (062): the winner pays the start price from the guild bank, and the card says so. A small price keeps
        # the shared fixture's balance at three digits for the home-page test.
        auction_id = self._open_manual("synthetic-r4-skill-item", "스킬류", start="100")
        self.post(
            "/g/g-zeus/bids",
            {"role": "member", "action": "place", "auction_id": auction_id, "character_id": "c-alpha", "min_minor": "100", "max_minor": "200"},
        )
        self.post("/g/g-zeus/auctions", {"role": "operator", "action": "close", "auction_id": auction_id})
        card = _chunk(_visible(self.get("/g/g-zeus?role=member&area=bid")), f"auction-{auction_id}")
        self.assertIn("전투력 우선", card)
        self.assertIn("synthetic-alpha · 100 · 전투력 우선으로 낙찰했어요", card)
        self.assertIn("낙찰가는 synthetic-alpha의 길드 은행 잔액에서 빠졌어요 (−100)", card)
        self.assertNotIn("입찰이 없어", card)

    def test_ui_closed_auction_skill_item_power_but_short_balance(self):
        # D99 (062, min 2026-12-02 "B11 필수"): before, the highest power won a 2000 item whatever the bank held
        # (QA 2026-11-30 run 6). Now c-alpha (balance below 2000) is skipped and nobody else with power bid.
        auction_id = self._open_manual("synthetic-d99-skill-item", "스킬류")
        self.post(
            "/g/g-zeus/bids",
            {"role": "member", "action": "place", "auction_id": auction_id, "character_id": "c-alpha", "min_minor": "2100", "max_minor": "2500"},
        )
        self.post("/g/g-zeus/auctions", {"role": "operator", "action": "close", "auction_id": auction_id})
        card = _chunk(_visible(self.get("/g/g-zeus?role=member&area=bid")), f"auction-{auction_id}")
        self.assertIn('data-decided-by="no_payable"', card)
        self.assertIn('data-excluded="balance_short_power"', card)
        self.assertIn("전투력 우선 순서에서 은행 잔액이 시작가보다 적은 1명을 건너뛰었어요", card)
        self.assertNotIn("전투력 우선으로 낙찰했어요", card)
        self.assertNotIn("길드 은행 잔액에서 빠졌어요", card)

    def test_fold375_present_in_shipped_css(self):
        css = CSS.read_text(encoding="utf-8")
        self.assertIn("fold375", css)
        self.assertIn("375px", css)
        page = self.get("/g/g-zeus?role=member&area=bid")
        self.assertIn("fold375", page)
        self.assertTrue(CSS.is_file())
        self.assertGreater(Path(CSS).stat().st_size, 0)

    def test_ui_bid_card_has_no_explanatory_text(self):
        member = _visible(self.get("/g/g-zeus?role=member&area=bid"))
        opened = _chunk(member, "auction-a-open")
        self.assertTrue(opened)
        self.assertIn("synthetic-open-item", opened)
        self.assertIn("희귀", opened)
        self.assertIn("장신구", opened)
        self.assertIn("시작가", opened)
        self.assertIn("2000", opened)
        self.assertIn("남았어요", opened)
        self.assertIn("최솟값", opened)
        self.assertIn("최댓값", opened)
        self.assertIn("입찰해요", opened)
        self.assertNotIn("data-rule-badge", opened)
        self.assertNotIn('data-rule-badge="combat_power"', opened)
        self.assertNotIn("클래스 우선", opened)
        for line in DELETED_CARD_LINES:
            self.assertNotIn(line, opened)
        self.assertNotIn('id="bid-howto"', member)
        self.assertNotIn("입찰 방법", member)
        self.assertIn("data-bid-rules", opened)
        self.assertIn("최대값이 가장 높은 사람이 사요. 값은 2등보다 한 단위 위까지만 내요.", opened)
        self.assertIn("같으면 공개 추첨해요. 기록은 모두 볼 수 있어요.", opened)
        self.assertIn("마감 전에는 남의 입찰이 안 보여요.", opened)
        self.post(
            "/g/g-zeus/auctions",
            {
                "role": "operator",
                "action": "open",
                "item": "synthetic-skill-blade",
                "category": "스킬",
                "qty": "1",
                "start_minor": "1500",
                "event_id": "e-sealed",
            },
        )
        self.post(
            "/g/g-zeus/auctions",
            {
                "role": "operator",
                "action": "open",
                "item": "synthetic-class-helm",
                "category": "synthetic-class-cat",
                "qty": "1",
                "start_minor": "1800",
                "event_id": "e-sealed",
            },
        )
        after = _visible(self.get("/g/g-zeus?role=member&area=bid"))
        power = _card_for_item(after, "synthetic-skill-blade")
        klass = _card_for_item(after, "synthetic-class-helm")
        self.assertTrue(power)
        self.assertTrue(klass)
        self.assertIn("전투력 우선", power)
        self.assertIn('data-rule-badge="combat_power"', power)
        self.assertNotIn("입찰한 사람 중 전투력이 가장 높은 사람이 시작가에 가져가요.", power)
        self.assertIn("클래스 우선", klass)
        self.assertIn('data-rule-badge="class"', klass)
        default = _chunk(after, "auction-a-open")
        self.assertNotIn('data-rule-badge="combat_power"', default)
        self.assertNotIn("클래스 우선", default)

    def test_ui_raid_confirm_auto_opens_auction_for_graded_items(self):
        self.post(
            "/g/g-zeus/screenshot/confirm",
            {
                "role": "operator",
                "kind": "raid",
                "row_kind": ["participation", "loot", "loot"],
                "row_text": ["synthetic-alpha", "synthetic-auto-blade", "synthetic-auto-gem"],
                "row_name": ["synthetic-alpha", "", ""],
                "row_sale": ["", "41", "42"],
                "row_grade": ["", "영웅", "희귀"],
                "row_category": ["", "무기", "장신구"],
                "split_method": "equal_split",
                "boss_name": "침공",
            },
        )
        page = _visible(self.get("/g/g-zeus?role=operator&area=bid"))
        blade_ids = _auction_ids_for_item(page, "synthetic-auto-blade")
        gem_ids = _auction_ids_for_item(page, "synthetic-auto-gem")
        self.assertEqual(len(blade_ids), 1)
        self.assertEqual(len(gem_ids), 1)
        blade = _card_for_item(page, "synthetic-auto-blade")
        gem = _card_for_item(page, "synthetic-auto-gem")
        self.assertIn("시작가 41", blade)
        self.assertIn("시작가 42", gem)
        self.assertIn("남았어요", blade)
        listed = _chunk(page, "listed-items")
        self.assertNotIn("synthetic-auto-blade", listed)
        self.assertNotIn("synthetic-auto-gem", listed)
        for auction_id in blade_ids + gem_ids:
            live = json.loads(self.get(f"/g/g-zeus/auctions/{auction_id}/live?role=operator"))
            self.assertTrue(live.get("ok"))
            self.assertFalse(live.get("closed"))
            closes = live.get("closes_at")
            self.assertTrue(closes)
            parsed = datetime.fromisoformat(str(closes).replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            delta = (parsed - datetime.now(timezone.utc)).total_seconds()
            self.assertGreater(delta, 23 * 3600)
            self.assertLess(delta, 25 * 3600)

    def test_ui_raid_confirm_does_not_open_unresolved_item(self):
        self.post(
            "/g/g-zeus/screenshot/confirm",
            {
                "role": "operator",
                "kind": "raid",
                "row_kind": ["participation", "loot"],
                "row_text": ["synthetic-alpha", "synthetic-ungraded-ore"],
                "row_name": ["synthetic-alpha", ""],
                "row_sale": ["", "9"],
                "row_grade": ["", ""],
                "split_method": "equal_split",
                "boss_name": "침공",
            },
        )
        page = _visible(self.get("/g/g-zeus?role=operator&area=bid"))
        self.assertEqual(_auction_ids_for_item(page, "synthetic-ungraded-ore"), [])
        self.assertIn('id="listed-hint"', page)
        opened = _visible(self.get("/g/g-zeus?role=operator&area=bid&tab=open"))
        listed = _chunk(opened, "listed-items")
        self.assertIn("올라온 아이템", listed)
        self.assertIn("synthetic-ungraded-ore", listed)
        self.assertIn("경매 열기", listed)

    def test_ui_raid_confirm_draft_survives_auction_failure(self):
        body = self.post(
            "/g/g-zeus/screenshot/confirm",
            {
                "role": "operator",
                "kind": "raid",
                "row_kind": ["participation", "loot"],
                "row_text": ["synthetic-alpha", "synthetic-fail-open"],
                "row_name": ["synthetic-alpha", ""],
                "row_sale": ["", "55"],
                "row_grade": ["", "영웅"],
                "split_method": "equal_split",
                "boss_name": "침공",
            },
        )
        self.assertIn("계산됨 · 승인 전", body)
        self.assertIn("경매를 열지 못한 아이템 1개", body)
        page = _visible(self.get("/g/g-zeus?role=operator&area=bid"))
        self.assertEqual(_auction_ids_for_item(page, "synthetic-fail-open"), [])
        opened = _visible(self.get("/g/g-zeus?role=operator&area=bid&tab=open"))
        listed = _chunk(opened, "listed-items")
        self.assertIn("synthetic-fail-open", listed)

    def test_ui_bid_operator_listed_item_opens_one_auction(self):
        self.post(
            "/g/g-zeus/screenshot/confirm",
            {
                "role": "operator",
                "kind": "raid",
                "row_kind": ["participation", "loot"],
                "row_text": ["synthetic-alpha", "synthetic-listed-ore"],
                "row_name": ["synthetic-alpha", ""],
                "row_sale": ["", "12"],
                "row_grade": ["", ""],
                "split_method": "equal_split",
                "boss_name": "침공",
            },
        )
        page = _visible(self.get("/g/g-zeus?role=operator&area=bid&tab=open"))
        listed = _chunk(page, "listed-items")
        self.assertIn("synthetic-listed-ore", listed)
        row_id = None
        for listed_id in re.findall(r'id="(listed-[^"]+)"', listed):
            row = _chunk(page, listed_id)
            if "synthetic-listed-ore" in row:
                row_id = listed_id
                break
        self.assertTrue(row_id)
        row = _chunk(page, row_id)
        loot_id = re.search(r'name="loot_id"[^>]*value="([^"]+)"|value="([^"]+)"[^>]*name="loot_id"', row)
        event_id = re.search(r'name="event_id"[^>]*value="([^"]+)"|value="([^"]+)"[^>]*name="event_id"', row)
        self.assertTrue(loot_id)
        self.assertTrue(event_id)
        form = {
            "role": "operator",
            "action": "open",
            "loot_id": loot_id.group(1) or loot_id.group(2),
            "event_id": event_id.group(1) or event_id.group(2),
            "item": "synthetic-listed-ore",
            "category": "",
            "qty": "1",
            "start_minor": "12",
        }
        self.post("/g/g-zeus/auctions", form)
        self.post("/g/g-zeus/auctions", form)
        after_open = _visible(self.get("/g/g-zeus?role=operator&area=bid&tab=open"))
        after_listed = _chunk(after_open, "listed-items")
        self.assertNotIn("synthetic-listed-ore", after_listed)
        after = _visible(self.get("/g/g-zeus?role=operator&area=bid"))
        self.assertEqual(len(_auction_ids_for_item(after, "synthetic-listed-ore")), 1)

    def test_ui_bid_member_has_no_open_controls(self):
        self.post(
            "/g/g-zeus/screenshot/confirm",
            {
                "role": "operator",
                "kind": "raid",
                "row_kind": ["participation", "loot"],
                "row_text": ["synthetic-alpha", "synthetic-member-hidden-ore"],
                "row_name": ["synthetic-alpha", ""],
                "row_sale": ["", "8"],
                "row_grade": ["", ""],
                "split_method": "equal_split",
                "boss_name": "침공",
            },
        )
        for role in ("member", "approver"):
            page = _visible(self.get(f"/g/g-zeus?role={role}&area=bid"))
            self.assertNotIn("올라온 아이템", page)
            self.assertNotIn("경매 열기", page)
            self.assertNotIn("직접 아이템 적기", page)
            self.assertNotIn('id="listed-items"', page)
            self.assertNotIn('id="auction-open"', page)
            self.assertNotIn('id="auction-open-manual"', page)
            self.assertNotIn("입찰을 열어요", page)
            self.assertNotIn("synthetic-member-hidden-ore", page)
