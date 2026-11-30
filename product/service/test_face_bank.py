"""F3 bank: personal bank, withdrawal requests, operator inbox, approver post-confirm (D76).

Subclasses NextFaceTest. Does not edit that module. Calls the shipped face server.
Balances come from the ledger only; tests read them from the screen before and after
and never recompute a split.
"""

from __future__ import annotations

import re

from product.service.test_next_face import NextFaceTest, _chunk, _visible


def _metric(page: str, element_id: str) -> int:
    chunk = _chunk(page, element_id)
    match = re.search(r'class="v"[^>]*>(-?\d+)<', chunk)
    return int(match.group(1)) if match else -10**9


class FaceBankTest(NextFaceTest):
    def _personal(self, role: str = "member") -> str:
        return self.get(f"/g/g-zeus?role={role}&area=bank&tab=personal")

    def _balance(self) -> int:
        return _metric(self._personal(), "my-personal-balance")

    def _request(self, amount: int) -> str:
        return self.post(
            "/g/g-zeus/withdrawals",
            {"role": "member", "action": "request", "amount_minor": str(amount), "receive_character": "c-alpha"},
        )

    def _open_ids(self) -> list[str]:
        return re.findall(r'data-withdrawal="(\d+)"', _chunk(self.get("/g/g-zeus?role=operator&area=tasks"), "tasks-withdrawals"))

    def _drain(self) -> None:
        for wid in self._open_ids():
            self.post("/g/g-zeus/withdrawals", {"role": "operator", "action": "reject", "item_id": wid, "reason": "합성 정리"})

    def test_personal_tab_shows_own_balance_and_form(self):
        page = self._personal()
        self.assertIn("개인 은행", _chunk(page, "tab-nav"))
        self.assertIn("정산 내역", _chunk(page, "tab-nav"))
        self.assertGreater(_metric(page, "my-personal-balance"), 0)
        self.assertIn('id="withdraw-form"', page)
        self.assertIn('name="amount_minor"', page)
        self.assertIn('id="my-personal-entries"', page)

    def test_withdrawal_request_over_balance_is_refused(self):
        self._drain()
        balance = self._balance()
        body = self._request(balance + 1)
        self.assertIn("잔액보다 많이 요청할 수 없어요", body)
        self.assertEqual(self._open_ids(), [])
        self.assertEqual(self._balance(), balance)

    def test_withdrawal_open_requests_reserve_balance(self):
        self._drain()
        balance = self._balance()
        self.assertIn("출금을 요청했어요", self._request(balance))
        self.assertIn("잔액보다 많이 요청할 수 없어요", self._request(1))
        self.assertEqual(len(self._open_ids()), 1)
        self._drain()

    def test_withdrawal_process_creates_one_negative_ledger_entry(self):
        self._drain()
        before = self._balance()
        self._request(40)
        wid = self._open_ids()[0]
        body = self.post("/g/g-zeus/withdrawals", {"role": "operator", "action": "process", "item_id": wid})
        self.assertIn("출금을 처리했어요", body)
        page = self._personal()
        self.assertEqual(_metric(page, "my-personal-balance"), before - 40)
        entries = _chunk(page, "my-personal-entries")
        self.assertIn("출금", entries)
        self.assertIn("-40", entries)
        self.assertIn("미확인", entries)
        again = self.post("/g/g-zeus/withdrawals", {"role": "operator", "action": "process", "item_id": wid})
        self.assertIn("이미 처리됐거나 열려 있지 않은 요청이에요", again)
        self.assertEqual(self._balance(), before - 40)

    def test_withdrawal_reject_needs_reason_and_keeps_ledger(self):
        self._drain()
        before = self._balance()
        self._request(10)
        wid = self._open_ids()[0]
        code, _ = self.post_status("/g/g-zeus/withdrawals", {"role": "operator", "action": "reject", "item_id": wid})
        self.assertEqual(code, 400)
        self.post(
            "/g/g-zeus/withdrawals",
            {"role": "operator", "action": "reject", "item_id": wid, "reason": "합성 이유 문장"},
        )
        mine = _chunk(self._personal(), "my-withdrawals")
        self.assertIn("거절됨", mine)
        self.assertIn("합성 이유 문장", mine)
        self.assertEqual(self._balance(), before)

    def test_withdrawal_confirm_by_approver_only(self):
        self._drain()
        self._request(5)
        wid = self._open_ids()[0]
        self.post("/g/g-zeus/withdrawals", {"role": "operator", "action": "process", "item_id": wid})
        for role in ("member", "operator"):
            code, _ = self.post_status("/g/g-zeus/withdrawals", {"role": role, "action": "confirm", "item_id": wid})
            self.assertEqual(code, 403, role)
        desk = _chunk(self.get("/g/g-zeus?role=approver&area=approve"), "post-confirm")
        self.assertIn(f'data-withdrawal="{wid}"', desk)
        body = self.post("/g/g-zeus/withdrawals", {"role": "approver", "action": "confirm", "item_id": wid})
        self.assertIn("출금 처리를 확인했어요", body)
        desk = _chunk(self.get("/g/g-zeus?role=approver&area=approve"), "post-confirm")
        self.assertNotIn(f'data-withdrawal="{wid}"', desk)
        mine = _chunk(self._personal(), "my-withdrawals")
        self.assertIn("처리됨", mine)

    def test_member_cannot_process_or_see_others(self):
        self._drain()
        self._request(3)
        wid = self._open_ids()[0]
        for action in ("process", "reject"):
            code, _ = self.post_status(
                "/g/g-zeus/withdrawals", {"role": "member", "action": action, "item_id": wid, "reason": "x"}
            )
            self.assertEqual(code, 403)
        page = _visible(self._personal())
        self.assertNotIn('id="bank-members"', page)
        self.assertNotIn("synthetic-bravo", _chunk(page, "bank-personal"))
        staff = self._personal("operator")
        self.assertIn('id="bank-members"', staff)
        self.assertIn("synthetic-bravo", _chunk(staff, "bank-members"))
        self._drain()

    def test_cancel_only_own_requested(self):
        self._drain()
        self._request(2)
        wid = self._open_ids()[0]
        other = self.post("/g/g-zeus/withdrawals", {"role": "operator", "action": "cancel", "item_id": wid})
        self.assertIn("이미 처리됐거나 열려 있지 않은 요청이에요", other)
        self.assertEqual(self._open_ids(), [wid])
        mine = self.post("/g/g-zeus/withdrawals", {"role": "member", "action": "cancel", "item_id": wid})
        self.assertIn("출금 요청을 취소했어요", mine)
        self.assertEqual(self._open_ids(), [])

    def test_other_guild_cannot_touch_zeus_bank(self):
        code, _ = self.post_status(
            "/g/g-lords/withdrawals",
            {"role": "member", "action": "request", "amount_minor": "1", "receive_character": "c-alpha"},
        )
        self.assertNotEqual(code, 200)
        page = self.get("/g/g-lords?role=member&area=bank&tab=personal")
        self.assertNotIn("synthetic-alpha", _chunk(page, "bank-personal"))

    def test_item_delivery_only_for_closed_auction_and_idempotent(self):
        tasks = self.get("/g/g-zeus?role=operator&area=tasks")
        open_items = _chunk(tasks, "tasks-deliveries")
        self.assertIn('data-auction="a-closed"', open_items)
        self.assertNotIn('data-auction="a-open"', open_items)
        refused = self.post("/g/g-zeus/deliveries", {"role": "operator", "action": "done", "auction_id": "a-open"})
        self.assertIn("아직 마감되지 않았거나 낙찰자가 없는 경매예요", refused)
        before = self._balance()
        self.post("/g/g-zeus/deliveries", {"role": "operator", "action": "done", "auction_id": "a-closed"})
        self.post("/g/g-zeus/deliveries", {"role": "operator", "action": "done", "auction_id": "a-closed"})
        tasks = _chunk(self.get("/g/g-zeus?role=operator&area=tasks"), "tasks-deliveries")
        self.assertNotIn('data-auction="a-closed"', tasks)
        done = re.findall(r'data-delivery="(\d+)"', tasks)
        self.assertEqual(len(done), 1)
        self.post("/g/g-zeus/deliveries", {"role": "operator", "action": "undo", "item_id": done[0]})
        tasks = _chunk(self.get("/g/g-zeus?role=operator&area=tasks"), "tasks-deliveries")
        self.assertIn('data-auction="a-closed"', tasks)
        self.assertEqual(self._balance(), before)

    def test_opening_balance_needs_different_approver(self):
        desk = _chunk(self.get("/g/g-zeus?role=approver&area=approve"), "opening-batches")
        ids = re.findall(r'data-opening="(\d+)"', desk)
        self.assertEqual(len(ids), 1)
        code, _ = self.post_status("/g/g-zeus/opening", {"role": "operator", "action": "approve", "item_id": ids[0]})
        self.assertEqual(code, 403)
        before = _metric(self._personal("approver"), "my-personal-balance")
        body = self.post("/g/g-zeus/opening", {"role": "approver", "action": "approve", "item_id": ids[0]})
        self.assertIn("시작 잔액을 원장에 넣었어요", body)
        self.assertGreater(_metric(self._personal("approver"), "my-personal-balance"), before)
        again = self.post("/g/g-zeus/opening", {"role": "approver", "action": "approve", "item_id": ids[0]})
        self.assertIn("이미 처리됐거나 열려 있지 않은 요청이에요", again)

    def test_tasks_area_operator_only(self):
        for role in ("member", "approver"):
            page = self.get(f"/g/g-zeus?role={role}&area=tasks")
            self.assertNotIn('id="tasks-area"', page)
            self.assertNotIn('value="process"', page)
        operator = self.get("/g/g-zeus?role=operator&area=tasks")
        self.assertIn('id="tasks-area"', operator)
        self.assertIn("처리함", _chunk(operator, "area-nav"))

    def test_settlements_grouped_by_week_with_kind_badge(self):
        page = self.get("/g/g-zeus?role=member&area=bank&tab=split&period=7d")
        self.assertIn("게임의 주간 초기화 시각을 아직 확인하지 못했어요", page)
        self.assertIn("월요일 00:00(한국 시간)으로 가정해서", page)
        table = _chunk(page, "bank-table")
        self.assertIn(">주<", table)
        self.assertRegex(table, r"\d{2}/\d{2}–\d{2}/\d{2}")
        self.assertIn('data-kind="siege"', table)
        self.assertIn("길드 보유금", _chunk(page, "bank-totals"))
