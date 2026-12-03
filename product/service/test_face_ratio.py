"""Distribution ratio face (B ratio): A's ratio rows, the operator reviews and applies them alone (D95, SQL 050: no
second approver for ratios), members read the applied version without source cells. Subclasses NextFaceTest.
Synthetic fixture only (the seeded version lives in lib/data/ratio-fixture.js).

Bad cases pinned here: a guild without sheet ratios has no draft control, an amount in the address, a sum of 99% is
refused, a member cannot propose or apply, an approver cannot apply (D95), a member's page shows no source cell, no
draft and no history. Money keeps its second approver (lib/ratio/handle.test.mjs pins that side of D95).
"""

from __future__ import annotations

from product.service.test_next_face import NextFaceTest


class FaceRatioTest(NextFaceTest):
    def test_the_preview_amount_is_never_read_from_or_put_in_the_address(self):
        # QA 2026-11-30: the preview put the amount in the address (?budget=). It is now a browser-only input.
        page = self.get("/g/g-zeus?role=operator&area=guild&tab=ratio&budget=1000")
        self.assertIn('id="ratio-preview"', page)
        self.assertIn('id="ratio-preview-amount"', page)
        self.assertNotIn('name="preview_amount"', page)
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
        # D95: an approver never applies ratios; the operator applies the own draft alone.
        code, _ = self.post_status("/g/g-lords/ratio", {"role": "approver", "action": "apply"})
        self.assertEqual(code, 403, "an approver cannot apply ratios (D95)")
        code, _ = self.post_status("/g/g-lords/ratio", {"role": "operator", "action": "apply"})
        self.assertEqual(code, 200, "the operator applies the own draft (D95)")
        member = self.get("/g/g-lords?role=member&area=guild&tab=ratio")
        self.assertIn("이 길드는", member)
        self.assertIn("전투력", member)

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

    def test_approver_cannot_apply_ratios(self):
        # D95 (SQL 050): ratios have no second approver; the approver neither applies nor (old action) approves them,
        # and the refused press leaves no draft behind.
        for action in ("apply", "approve"):
            code, _ = self.post_status("/g/g-zeus/ratio", {"role": "approver", "action": action, "pct_w1": "70", "pct_w2": "30"})
            self.assertEqual(code, 403, action)
        staff = self.get("/g/g-zeus?role=operator&area=guild&tab=ratio")
        self.assertNotIn('id="ratio-draft-table"', staff, "a refused press stores nothing")

    def test_ratio_tab_is_on_the_guild_area_with_the_right_parts_for_each_role(self):
        staff = self.get("/g/g-zeus?role=operator&area=guild&tab=ratio")
        for part in ('id="ratio-current"', 'id="ratio-evidence"', 'id="ratio-new"', 'id="ratio-preview"', 'id="ratio-history"'):
            self.assertIn(part, staff)
        self.assertNotIn('id="ratio-draft"', staff, "no empty draft fold")
        self.assertIn("이 길드는", staff)
        self.assertIn("이 방식으로 적용해요", staff)
        member = self.get("/g/g-zeus?role=member&area=guild&tab=ratio")
        self.assertIn('id="ratio-current"', member)
        self.assertIn('id="ratio-preview"', member)
        self.assertIn("이 길드는", member)
        for part in ('id="ratio-evidence"', 'id="ratio-draft"', 'id="ratio-new"', 'id="ratio-history"', 'id="ratio-methods"'):
            self.assertNotIn(part, member)
        self.assertNotIn("탭 1 · B2", member, "a member never sees the source cell")
        self.assertNotIn("적용 전 초안 없음", staff)
        self.assertNotIn("검토 중인 초안이 없어요", staff)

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

    def test_propose_then_the_operator_applies_the_adjustment_alone(self):
        # D95 (SQL 050): the operator applies the own draft; the approver sees it but has no apply control.
        code, _ = self.post_status("/g/g-zeus/ratio", {"role": "operator", "action": "propose", "pct_w1": "60", "pct_w2": "40", "note": "합성 메모"})
        self.assertEqual(code, 200)
        draft_page = self.get("/g/g-zeus?role=operator&area=guild&tab=ratio")
        self.assertIn('id="ratio-draft-table"', draft_page)
        self.assertIn('name="action" value="apply"', draft_page.split('id="ratio-approve-row"', 1)[1])
        approver_page = self.get("/g/g-zeus?role=approver&area=guild&tab=ratio").split('id="ratio-panel"', 1)[1]
        self.assertIn('id="ratio-draft-table"', approver_page)
        self.assertNotIn('name="action" value="apply"', approver_page)
        self.assertNotIn('name="action" value="approve"', approver_page)
        self.assertIn("분배 비율은 총무가 적용해요.", approver_page)
        code, _ = self.post_status("/g/g-zeus/ratio", {"role": "approver", "action": "approve"})
        self.assertEqual(code, 403, "an approver cannot apply ratios (D95)")
        code, _ = self.post_status("/g/g-zeus/ratio", {"role": "operator", "action": "apply"})
        self.assertEqual(code, 200)
        member = self.get("/g/g-zeus?role=member&area=guild&tab=ratio")
        self.assertIn("버전 2", member)
        self.assertIn("60%", member)
        self.assertNotIn('id="ratio-draft"', member, "a member never sees the draft")


if __name__ == "__main__":
    import unittest

    unittest.main()
