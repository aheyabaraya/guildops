"""D84 ② 참여 기록: operator 명단 기록 and member 참여 내역 on the same tab.

Subclasses NextFaceTest. Does not edit that module. Calls the shipped face server.
Counts only; members never see other members' names here; roster-only records
never become settlement drafts.
"""

from __future__ import annotations

import re

from service.test_next_face import NextFaceTest, _chunk, _visible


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
