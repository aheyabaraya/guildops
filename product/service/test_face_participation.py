"""D84 ② 참여 기록: operator 명단 기록 and member 참여 내역 on the same tab.

Subclasses NextFaceTest. Does not edit that module. Calls the shipped face server.
Counts only; members never see other members' names here; roster-only records
never become settlement drafts.
"""

from __future__ import annotations

import re

from product.service.test_next_face import NextFaceTest, _chunk, _visible


def _metric_value(page: str, element_id: str) -> str:
    chunk = _chunk(page, element_id)
    match = re.search(r'class="v"[^>]*>([^<]*)<', chunk)
    return match.group(1) if match else ""


class FaceParticipationTest(NextFaceTest):
    def _approve_count(self) -> int:
        return self.get("/g/g-zeus?role=approver&area=approve").count('class="approve-item')

    def test_member_sees_own_participation_history(self):
        page = self.get("/g/g-zeus?role=member&area=guild&tab=raids&period=7d")
        self.assertIn("참여 내역", _chunk(page, "tab-nav"))
        self.assertNotIn("명단 기록", _visible(page))
        self.assertRegex(_metric_value(page, "participation-period"), r"^\d+/\d+$")
        self.assertRegex(_metric_value(page, "participation-all"), r"^\d+/\d+$")
        log = _chunk(page, "raid-log")
        self.assertIn('data-attended="true"', log)
        self.assertIn('data-attended="false"', log)
        self.assertIn("미체크", log)
        self.assertIn("미체크는 불참이 아니에요", page)
        self.assertNotIn("synthetic-bravo", log)
        self.assertNotIn('id="roster-record"', page)
        self.assertNotIn('action="/g/g-zeus/roster"', page)

    def test_operator_sees_roster_names_and_form(self):
        page = self.get("/g/g-zeus?role=operator&area=guild&tab=raids&period=7d")
        self.assertIn("명단 기록", _chunk(page, "tab-nav"))
        log = _chunk(page, "raid-log")
        self.assertIn('class="roster-names"', log)
        self.assertIn("synthetic-bravo", log)
        self.assertIn('id="roster-record"', page)
        form = _chunk(page, "roster-record")
        self.assertIn('action="/g/g-zeus/roster"', form)
        self.assertEqual(len(re.findall(r'name="content_kind"', form)), 2)
        self.assertNotIn('name="sale_minor"', form)
        approver = self.get("/g/g-zeus?role=approver&area=guild&tab=raids&period=7d")
        self.assertIn("synthetic-bravo", _chunk(approver, "raid-log"))
        self.assertNotIn('id="roster-record"', approver)

    def test_roster_record_saves_without_draft(self):
        before_drafts = self._approve_count()
        before_member = _metric_value(
            self.get("/g/g-zeus?role=member&area=guild&tab=raids&period=1d"), "participation-period"
        )
        body = self.post(
            "/g/g-zeus/roster",
            {
                "role": "operator",
                "content_kind": "siege",
                "boss_name": "합성 명단 공성",
                "participant": ["c-alpha", "c-charlie"],
                "period": "1d",
            },
        )
        self.assertIn("명단을 기록했어요", body)
        self.assertEqual(self._approve_count(), before_drafts)
        staff = self.get("/g/g-zeus?role=operator&area=guild&tab=raids&period=1d")
        log = _chunk(staff, "raid-log")
        idx = log.index("합성 명단 공성")
        event = log[max(0, idx - 600) : idx + 600]
        self.assertIn('data-kind="siege"', event)
        self.assertIn("2명", event)
        after_member = _metric_value(
            self.get("/g/g-zeus?role=member&area=guild&tab=raids&period=1d"), "participation-period"
        )
        b_n, b_of = (int(x) for x in before_member.split("/"))
        a_n, a_of = (int(x) for x in after_member.split("/"))
        self.assertEqual((a_n, a_of), (b_n + 1, b_of + 1))

    def test_roster_record_refusals(self):
        before = self._approve_count()
        code, _ = self.post_status(
            "/g/g-zeus/roster", {"role": "member", "content_kind": "boss", "participant": ["c-alpha"]}
        )
        self.assertEqual(code, 403)
        code, _ = self.post_status(
            "/g/g-zeus/roster", {"role": "operator", "content_kind": "boss", "participant": ["c-unknown"]}
        )
        self.assertEqual(code, 400)
        code, _ = self.post_status("/g/g-zeus/roster", {"role": "operator", "content_kind": "boss"})
        self.assertEqual(code, 400)
        code, _ = self.post_status(
            "/g/g-zeus/roster", {"role": "operator", "content_kind": "raid_x", "participant": ["c-alpha"]}
        )
        self.assertEqual(code, 400)
        code, _ = self.post_status(
            "/g/g-zeus/roster", {"role": "operator", "content_kind": "boss", "participant": ["c-lords-alpha"]}
        )
        self.assertEqual(code, 400)
        self.assertEqual(self._approve_count(), before)

    def test_participation_without_reward_is_roster_only(self):
        before = self._approve_count()
        body = self.post(
            "/g/g-zeus/screenshot/confirm",
            {
                "role": "operator",
                "kind": "raid",
                "content_kind": "boss",
                "row_kind": ["participation", "participation"],
                "row_text": ["synthetic-alpha", "synthetic-bravo"],
                "row_name": ["synthetic-alpha", "synthetic-bravo"],
                "row_sale": ["", ""],
                "row_grade": ["", ""],
                "row_confidence": ["sure", "sure"],
                "boss_name": "합성 무보상",
            },
        )
        self.assertIn("명단을 기록했어요", body)
        self.assertNotIn("계산됨 · 승인 전", body)
        self.assertEqual(self._approve_count(), before)
        self.assertIn("합성 무보상", _chunk(self.get("/g/g-zeus?role=operator&area=guild&tab=raids&period=1d"), "raid-log"))


def _event_block(page: str, name: str) -> tuple[str, str]:
    """(event_id, details block) of the newest 명단 기록 row showing `name`."""
    for match in re.finditer(r'<details class="roster-event"[^>]*id="roster-([^"]+)"', page):
        block = page[match.start() : match.start() + 6000]
        end = block.find("</details>")
        block = block[: end if end > 0 else len(block)]
        if name in block:
            return match.group(1), block
    return "", ""


class FaceRosterStateTest(NextFaceTest):
    """명단 draft/확정 and operator-approved new members (D84 ②)."""

    def _staff_raids(self, role: str = "operator") -> str:
        return self.get(f"/g/g-zeus?role={role}&area=guild&tab=raids&period=1d")

    def _reward(self, name: str, names: list[str], sales=("45", "45")) -> None:
        n = len(names)
        self.post(
            "/g/g-zeus/screenshot/confirm",
            {
                "role": "operator",
                "kind": "raid",
                "content_kind": "boss",
                "row_kind": ["participation"] * n + ["loot", "loot"],
                "row_text": names + ["synthetic-ring", "synthetic-gem"],
                "row_name": names + ["", ""],
                "row_sale": [""] * n + list(sales),
                "row_grade": [""] * (n + 2),
                "row_confidence": ["sure"] * (n + 2),
                "split_method": "equal_split",
                "boss_name": name,
            },
        )

    def test_draft_roster_edit_then_confirm_locks(self):
        self._reward("합성 명단 고치기", ["synthetic-alpha", "synthetic-bravo"])
        event_id, block = _event_block(self._staff_raids(), "합성 명단 고치기")
        self.assertTrue(event_id)
        self.assertIn('data-roster="draft"', block)
        self.assertIn("2명", block)
        self.assertIn(f'id="roster-edit-{event_id}"', block)
        desk = self.get("/g/g-zeus?role=approver&area=approve")
        self.assertIn("명단 확정 전", desk)
        body = self.post(
            "/g/g-zeus/roster",
            {
                "role": "operator",
                "action": "set",
                "event_id": event_id,
                "participant": ["c-alpha", "c-bravo", "c-charlie"],
                "period": "1d",
            },
        )
        self.assertIn("명단을 고쳤어요", body)
        _, block = _event_block(self._staff_raids(), "합성 명단 고치기")
        self.assertIn("3명", block)
        self.assertIn("synthetic-charlie", block)
        body = self.post(
            "/g/g-zeus/roster", {"role": "operator", "action": "confirm", "event_id": event_id, "period": "1d"}
        )
        self.assertIn("명단을 확정했어요", body)
        _, block = _event_block(self._staff_raids(), "합성 명단 고치기")
        self.assertIn('data-roster="confirmed"', block)
        self.assertNotIn("roster-edit-", block)
        locked = self.post(
            "/g/g-zeus/roster",
            {"role": "operator", "action": "set", "event_id": event_id, "participant": ["c-alpha"], "period": "1d"},
        )
        self.assertIn("확정한 명단은 고칠 수 없어요", locked)
        _, block = _event_block(self._staff_raids(), "합성 명단 고치기")
        self.assertIn("3명", block)

    def test_roster_actions_are_operator_only(self):
        self._reward("합성 명단 권한", ["synthetic-alpha"])
        event_id, _ = _event_block(self._staff_raids(), "합성 명단 권한")
        for role in ("member", "approver"):
            for action in ("set", "confirm"):
                code, _ = self.post_status(
                    "/g/g-zeus/roster",
                    {"role": role, "action": action, "event_id": event_id, "participant": ["c-alpha"]},
                )
                self.assertEqual(code, 403, (role, action))
        code, _ = self.post_status("/g/g-zeus/roster", {"role": "operator", "action": "drop_all"})
        self.assertEqual(code, 400)

    def test_new_member_needs_operator_approval(self):
        self._reward("합성 신규", ["synthetic-alpha", "synthetic-newcomer"])
        staff = self._staff_raids()
        candidates = _chunk(staff, "roster-candidates")
        self.assertIn("synthetic-newcomer", candidates)
        self.assertIn("사진에서 읽음", candidates)
        self.assertNotIn("synthetic-newcomer", self.get("/g/g-zeus?role=operator&area=guild&tab=roster"))
        member = self.get("/g/g-zeus?role=member&area=guild&tab=raids&period=1d")
        self.assertNotIn('id="roster-candidates"', member)
        self.assertNotIn("synthetic-newcomer", member)
        approver = self._staff_raids("approver")
        self.assertIn("총무 승인 대기", _chunk(approver, "roster-candidates"))
        self.assertNotIn('value="approve_candidate"', approver)
        candidate_id = re.search(r'data-candidate="(\d+)"[\s\S]*?synthetic-newcomer', candidates)
        self.assertIsNotNone(candidate_id)
        cid = re.findall(r'data-candidate="(\d+)"', candidates)[0]
        code, _ = self.post_status(
            "/g/g-zeus/roster", {"role": "approver", "action": "approve_candidate", "candidate_id": cid}
        )
        self.assertEqual(code, 403)
        self.assertNotIn("synthetic-newcomer", self.get("/g/g-zeus?role=operator&area=guild&tab=roster"))
        body = self.post(
            "/g/g-zeus/roster",
            {"role": "operator", "action": "approve_candidate", "candidate_id": cid, "period": "1d"},
        )
        self.assertIn("신규 인원을 길드 명단과 그 기록의 참석 명단에 넣었어요", body)
        self.assertIn("synthetic-newcomer", self.get("/g/g-zeus?role=operator&area=guild&tab=roster"))
        _, block = _event_block(self._staff_raids(), "합성 신규")
        self.assertIn("synthetic-newcomer", block)
        self.assertIn("2명", block)

    def test_manual_candidate_and_exact_name_guard(self):
        body = self.post(
            "/g/g-zeus/roster",
            {"role": "approver", "action": "candidate", "candidate_name": "synthetic-walkin", "period": "1d"},
        )
        self.assertIn("신규 인원 후보로 올렸어요", body)
        self.assertIn("synthetic-walkin", _chunk(self._staff_raids(), "roster-candidates"))
        same = self.post(
            "/g/g-zeus/roster",
            {"role": "operator", "action": "candidate", "candidate_name": "synthetic-alpha", "period": "1d"},
        )
        self.assertIn("같은 이름이 이미 명단에 있어요", same)
        code, _ = self.post_status(
            "/g/g-zeus/roster", {"role": "member", "action": "candidate", "candidate_name": "synthetic-x"}
        )
        self.assertEqual(code, 403)
        cid = re.findall(r'data-candidate="(\d+)"', _chunk(self._staff_raids(), "roster-candidates"))[-1]
        body = self.post(
            "/g/g-zeus/roster",
            {"role": "operator", "action": "reject_candidate", "candidate_id": cid, "period": "1d"},
        )
        self.assertIn("신규 인원 후보를 뺐어요", body)
        self.assertNotIn("synthetic-walkin", self.get("/g/g-zeus?role=operator&area=guild&tab=roster"))

    # QA 2026-11-30 (F2): a reward written with no one checked reaches a different approver after the roster.
    # Bad cases: a 0-person reward labelled 계산됨, a confirmed reward missing from 반영 대기, a roster message
    # without a roster change, the author approving.
    def _desk(self) -> str:
        return _chunk(self.get("/g/g-zeus?role=approver&area=approve"), "approve-desk")

    def _balance(self) -> int:
        return self._personal_balance()

    def test_reward_without_people_waits_then_reaches_another_approver(self):
        name = "합성 대기 보상"
        before_desk = self._desk().count('class="approve-item')
        body = self.post(
            "/g/g-zeus/tonight",
            {
                "role": "operator",
                "content_kind": "boss",
                "boss_name": name,
                "sale_minor": "90",
                "split_method": "equal_split",
                "period": "1d",
            },
        )
        self.assertIn("참석자가 없어 아직 계산하지 않았어요", body)
        self.assertNotIn("계산됨 · 승인 전", _visible(body))
        self.assertEqual(self._desk().count('class="approve-item'), before_desk, "no 0-person draft in 반영 대기")
        event_id, block = _event_block(self._staff_raids(), name)
        self.assertTrue(event_id)
        self.assertIn("0명", block)

        refused = self.post(
            "/g/g-zeus/roster", {"role": "operator", "action": "confirm", "event_id": event_id, "period": "1d"}
        )
        self.assertIn("참석자를 저장해 분배 초안을 만든 뒤에 확정해요", refused)
        _, block = _event_block(self._staff_raids(), name)
        self.assertIn('data-roster="draft"', block)

        saved = self.post(
            "/g/g-zeus/roster",
            {
                "role": "operator",
                "action": "set",
                "event_id": event_id,
                "participant": ["c-alpha", "c-bravo", "c-charlie"],
                "period": "1d",
            },
        )
        self.assertIn("적어 둔 보상으로 분배 초안을 만들었어요", saved)
        _, block = _event_block(self._staff_raids(), name)
        self.assertIn("3명", block)
        desk = self._desk()
        self.assertIn(name, desk)
        self.assertEqual(desk.count('class="approve-item'), before_desk + 1)

        self.post("/g/g-zeus/roster", {"role": "operator", "action": "confirm", "event_id": event_id, "period": "1d"})
        desk = self._desk()
        item = desk[desk.index(name) - 400 : desk.index(name) + 3000]
        run_id = re.search(r'name="run_id" value="([^"]+)"', item)
        self.assertIsNotNone(run_id, "the confirmed draft is approvable in 반영 대기")
        self.assertIn("다른 사람이 만든 초안", item)

        # The operator (the author's role) cannot approve: the desk is the approver's.
        same = self.post(
            "/g/g-zeus/approve", {"role": "operator", "actor": "u-zeus-op", "run_id": run_id.group(1), "period": "1d"}
        )
        self.assertIn("초안을 만든 사람은 승인할 수 없어요", same)
        balance = self._balance()
        posted = self.post(
            "/g/g-zeus/approve",
            {"role": "approver", "actor": "u-zeus-ap", "run_id": run_id.group(1), "period": "1d"},
        )
        self.assertIn("은행에 반영했어요", posted)
        self.assertNotIn(name, self._desk())
        self.assertEqual(self._balance(), balance + 30, "synthetic-alpha's share of 90 / 3")

    def test_custom_percent_without_people_says_no_draft(self):
        body = self.post(
            "/g/g-zeus/tonight",
            {
                "role": "operator",
                "content_kind": "boss",
                "boss_name": "합성 비율 대기",
                "sale_minor": "90",
                "split_method": "custom",
                "split_pcts": "40,40,20",
                "period": "1d",
            },
        )
        self.assertIn("참석자가 없어 분배 초안을 만들지 않았어요", body)
        self.assertNotIn("계산됨 · 승인 전. 은행에 넣지 않아요.</p>", body.split('id="tonight"')[0])

    def test_manual_candidate_message_matches_roster(self):
        self.post(
            "/g/g-zeus/roster",
            {"role": "operator", "action": "candidate", "candidate_name": "synthetic-zeus-echo", "period": "1d"},
        )
        cid = re.findall(r'data-candidate="(\d+)"', _chunk(self._staff_raids(), "roster-candidates"))[-1]
        body = self.post(
            "/g/g-zeus/roster",
            {"role": "operator", "action": "approve_candidate", "candidate_id": cid, "period": "1d"},
        )
        self.assertIn("신규 인원을 길드 명단에 넣었어요", body)
        self.assertIn("기록의 참석 명단은 그대로예요", body)
        self.assertNotIn("신규 인원을 명단에 넣었어요", body)

