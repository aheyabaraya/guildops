"""Drive shipped chat.answer: refuse, bank glance, slots, no xlsx."""

from __future__ import annotations

import unittest

from product.service.chat import (
    MODEL_ID,
    PACK_PATH,
    REFUSE_TEXT,
    answer,
    glance_answer,
    grok_command,
    load_pack,
    slot_summary,
)
from product.service.pipeline import dashboard_view
from product.service.store import connect
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _view():
    conn = connect()
    conn.executescript((ROOT / "examples" / "db" / "draft" / "scenario_month.sql").read_text(encoding="utf-8"))
    view = dashboard_view(conn, "u-zeus-mem", "g-zeus")
    conn.close()
    return view


class ChatTest(unittest.TestCase):
    def test_pack_names_slots_and_refuse_rules(self):
        pack = load_pack()
        self.assertEqual(PACK_PATH.name, "dashboard-ask.md")
        for token in ("share", "bank", "attendance", "combat", "reviews", "peer"):
            self.assertIn(token, pack)
        self.assertIn("승인·원장 반영·신원 병합은 할 수 없어요.", pack)
        self.assertIn("xlsx", pack)
        self.assertEqual(MODEL_ID, "grok-4.6")

    def test_refuse_approve_without_calling_grok(self):
        called = []

        def grok(pack, prompt):
            called.append(prompt)
            return "ok"

        text = answer(_view(), "이 금액 승인해주세요", grok=grok)
        self.assertEqual(text, REFUSE_TEXT)
        self.assertEqual(called, [])

    def test_bank_question_uses_posted_share_from_slots(self):
        view = _view()
        expected = glance_answer(view, "은행이 얼마예요")

        def grok(pack, prompt):
            raise RuntimeError("cli missing")

        text = answer(view, "은행이 얼마예요", grok=grok)
        self.assertEqual(text, expected)
        self.assertIn(str(view["recap"]["bank"]), text)
        self.assertIn("길드 잔여는 내 잔액이 아니에요", text)

    def test_why_less_does_not_mix_weeks(self):
        view = _view()
        text = answer(view, "왜 적어요", grok=lambda pack, prompt: (_ for _ in ()).throw(RuntimeError("off")))
        self.assertIn("엔빵", text)
        self.assertIn("예전 주와 섞지 않아요", text)

    def test_model_approval_draft_is_refused(self):
        text = answer(_view(), "내 몫이 왜 이래요", grok=lambda pack, prompt: "원장에 반영했습니다.")
        self.assertEqual(text, REFUSE_TEXT)

    def test_slot_summary_excludes_full_roster_and_xlsx(self):
        view = _view()
        prompt = slot_summary(view, "은행")
        self.assertIn("share:", prompt)
        self.assertIn("bank:", prompt)
        self.assertIn("combat:", prompt)
        self.assertNotIn("peer_name:", prompt)
        self.assertNotIn(".xlsx", prompt)
        self.assertNotIn("synthetic-zeus-bravo", prompt)
        self.assertNotIn("synthetic-zeus-charlie", prompt)

    def test_comparison_adds_one_peer_public_slot(self):
        view = _view()
        view["roster"] = [
            {"display_name": "synthetic-zeus-alpha", "combat_label": "100", "attendance_count": 2},
            {"display_name": "synthetic-peer", "combat_label": "9000", "attendance_count": 3},
        ]
        view["personal_payouts"] = [{"display_name": "synthetic-zeus-alpha"}]
        prompt = slot_summary(view, "왜 synthetic-peer보다 적어요")
        self.assertIn("peer_name: synthetic-peer", prompt)
        self.assertIn("peer_combat: 9000", prompt)
        self.assertIn("peer_attendance: 3", prompt)
        self.assertNotIn("synthetic-zeus-bravo", prompt)

    def test_grok_command_is_cli_46_medium_single(self):
        cmd = grok_command(Path("/tmp/pack.md"), Path("/tmp/prompt.md"), Path("/tmp"))
        self.assertEqual(cmd[0], "grok")
        self.assertIn("grok-4.6", cmd)
        self.assertIn("medium", cmd)
        self.assertIn("--single", cmd)
        self.assertNotIn(".xlsx", " ".join(cmd))


if __name__ == "__main__":
    unittest.main()
