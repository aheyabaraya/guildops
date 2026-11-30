"""Distribution ratio face (B ratio): A's ratio rows, the operator proposes adjustments, a different
approver approves, members read the approved version without source cells. Subclasses NextFaceTest.
Synthetic fixture only (the seeded version lives in lib/data/ratio-fixture.js).

Bad cases pinned here: a guild without sheet ratios has no draft control, an amount in the address, a sum of 99% is refused, a member cannot propose or approve, the operator cannot
approve, a member's page shows no source cell, no draft and no history.
"""

from __future__ import annotations

from product.service.test_next_face import NextFaceTest


class FaceRatioTest(NextFaceTest):
    def test_the_preview_amount_is_never_read_from_or_put_in_the_address(self):
        # QA 2026-11-30: the preview put the amount in the address (?budget=). It is now a browser-only form.
        page = self.get("/g/g-zeus?role=operator&area=guild&tab=ratio&budget=1000")
        self.assertIn('id="ratio-preview-form"', page)
        self.assertNotIn('id="ratio-preview-table"', page, "an amount in the address is not read")
        self.assertNotIn("1000원 기준", page)
        self.assertNotIn('name="budget"', page)
        self.assertNotIn('method="get"', page.split('id="ratio-panel"', 1)[1])

    def test_a_guild_without_sheet_ratios_has_a_draft_control(self):
        # QA 2026-11-30: g-lords has no ratio version and no sheet policy; the operator still starts a draft.
        page = self.get("/g/g-lords?role=operator&area=guild&tab=ratio")
        self.assertIn('id="ratio-new-form"', page)
        for method in ("equal_split", "combat_power", "sheet_formula"):
            self.assertIn(f'value="{method}"', page)
        self.assertIn("기본 방식에서 시작해요", page)
        code, body = self.post_status("/g/g-lords/ratio", {"role": "operator", "action": "propose", "ratio_method": "sheet_formula", "pct_w1": "60", "pct_w2": "30"})
        self.assertEqual(code, 400)
        self.assertIn("비율의 합이 90%예요", body)
        code, _ = self.post_status("/g/g-lords/ratio", {"role": "operator", "action": "propose", "ratio_method": "combat_power"})
        self.assertEqual(code, 200)
        code, _ = self.post_status("/g/g-lords/ratio", {"role": "operator", "action": "approve"})
        self.assertEqual(code, 403, "the author cannot approve")
        code, _ = self.post_status("/g/g-lords/ratio", {"role": "approver", "action": "approve"})
        self.assertEqual(code, 200)
        member = self.get("/g/g-lords?role=member&area=guild&tab=ratio")
        self.assertIn("전투력", member)
        self.assertIn("기본 방식", member)

    def test_member_cannot_propose_or_approve(self):
        code, _ = self.post_status("/g/g-zeus/ratio", {"role": "member", "action": "propose", "pct_w1": "60", "pct_w2": "40"})
        self.assertEqual(code, 403)
        code, _ = self.post_status("/g/g-zeus/ratio", {"role": "member", "action": "approve"})
        self.assertEqual(code, 403)

    def test_operator_sum_of_99_percent_is_refused_with_the_sum(self):
        code, body = self.post_status("/g/g-zeus/ratio", {"role": "operator", "action": "propose", "pct_w1": "49", "pct_w2": "50"})
        self.assertEqual(code, 400)
        self.assertIn("비율의 합이 99%예요", body)
        self.assertIn('href="/g/g-zeus?area=guild&amp;tab=ratio"', body)

    def test_operator_cannot_approve(self):
        code, _ = self.post_status("/g/g-zeus/ratio", {"role": "operator", "action": "approve"})
        self.assertEqual(code, 403)

    def test_ratio_tab_is_on_the_guild_area_with_the_right_parts_for_each_role(self):
        staff = self.get("/g/g-zeus?role=operator&area=guild&tab=ratio")
        for part in ('id="ratio-current"', 'id="ratio-evidence"', 'id="ratio-draft"', 'id="ratio-new"', 'id="ratio-preview"', 'id="ratio-history"'):
            self.assertIn(part, staff)
        member = self.get("/g/g-zeus?role=member&area=guild&tab=ratio")
        self.assertIn('id="ratio-current"', member)
        for part in ('id="ratio-evidence"', 'id="ratio-draft"', 'id="ratio-new"', 'id="ratio-history"'):
            self.assertNotIn(part, member)
        # 034: the ratio applies only to the 시트 공식 method; the screen says so (members and staff).
        self.assertIn("「시트 공식」 방식으로 나누는 기록에만 적용돼요", staff)
        self.assertIn("엔빵·전투력·기타 %는 이 비율을 쓰지 않아요", member)
        self.assertNotIn("탭 1 · B2", member, "a member never sees the source cell")

    def test_sheet_default_is_for_staff_and_is_the_first_value_of_the_form(self):
        staff = self.get("/g/g-zeus?role=operator&area=guild&tab=ratio")
        self.assertIn('id="ratio-sheet-default"', staff)
        self.assertIn('id="ratio-sheet-default-table"', staff)
        # The adjustment form starts from the sheet default (50 / 50), not from a blank.
        import re
        tag = re.search(r'<input[^>]*name="pct_w1"[^>]*>', staff)
        self.assertIsNotNone(tag)
        self.assertIn('value="50"', tag.group(0))
        member = self.get("/g/g-zeus?role=member&area=guild&tab=ratio")
        self.assertNotIn('id="ratio-sheet-default"', member)

    def test_propose_then_a_different_approver_applies_the_adjustment(self):
        code, _ = self.post_status("/g/g-zeus/ratio", {"role": "operator", "action": "propose", "pct_w1": "60", "pct_w2": "40", "note": "합성 메모"})
        self.assertEqual(code, 200)
        draft_page = self.get("/g/g-zeus?role=operator&area=guild&tab=ratio")
        self.assertIn('id="ratio-draft-table"', draft_page)
        approver_page = self.get("/g/g-zeus?role=approver&area=guild&tab=ratio")
        self.assertIn('name="action" value="approve"', approver_page)
        code, _ = self.post_status("/g/g-zeus/ratio", {"role": "approver", "action": "approve"})
        self.assertEqual(code, 200)
        member = self.get("/g/g-zeus?role=member&area=guild&tab=ratio")
        self.assertIn("버전 2", member)
        self.assertIn("60%", member)
        self.assertNotIn('id="ratio-draft"', member, "a member never sees the draft")


if __name__ == "__main__":
    import unittest

    unittest.main()
