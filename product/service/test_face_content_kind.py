"""D84 shared-content rewards: boss raid and siege are one category.

Subclasses NextFaceTest. Does not edit that module. Calls the shipped face server.
The calculation rule is the guild calc definition or the guild default (D72, D80);
there is no siege-only rule, so siege drafts must come out exactly like boss drafts.
"""

from __future__ import annotations

import re

from product.service.test_next_face import NextFaceTest, _chunk, _visible


def _raid_form(content_kind: str | None, *, sales=("40", "60"), name="합성 보상") -> dict:
    form = {
        "role": "operator",
        "kind": "raid",
        "row_kind": ["participation", "participation", "loot", "loot"],
        "row_text": ["synthetic-alpha", "synthetic-bravo", "synthetic-ring", "synthetic-gem"],
        "row_name": ["synthetic-alpha", "synthetic-bravo", "", ""],
        "row_sale": ["", "", sales[0], sales[1]],
        "row_grade": ["", "", "", ""],
        "row_confidence": ["sure", "sure", "sure", "sure"],
        "split_method": "equal_split",
        "boss_name": name,
    }
    if content_kind is not None:
        form["content_kind"] = content_kind
    return form


def _preview_amounts(body: str) -> list[int]:
    preview = _chunk(body, "split-preview")
    return [int(value) for value in re.findall(r'class="num"[^>]*>([^<]+)', preview)]


def newest_draft_event(page: str, name: str) -> str:
    """Event id of the newest draft roster whose row shows `name` (명단 기록, newest first)."""
    for match in re.finditer(r'<details class="roster-event"[^>]*id="roster-([^"]+)"', page):
        block = page[match.start() : match.start() + 4000]
        end = block.find("</details>")
        block = block[: end if end > 0 else len(block)]
        if name in block and 'id="roster-edit-' in block:
            return match.group(1)
    return ""


class FaceContentKindTest(NextFaceTest):
    def _confirm_roster(self, name: str) -> None:
        page = self.get("/g/g-zeus?role=operator&area=guild&tab=raids&period=1d")
        event_id = newest_draft_event(page, name)
        self.assertTrue(event_id, name)
        body = self.post(
            "/g/g-zeus/roster",
            {"role": "operator", "action": "confirm", "event_id": event_id, "period": "1d"},
        )
        self.assertIn("명단을 확정했어요", body)

    def _approve_count(self) -> int:
        return self.get("/g/g-zeus?role=approver&area=approve").count('class="approve-item')

    def test_siege_uses_same_draft_and_approval_flow(self):
        before = self._approve_count()
        body = self.post("/g/g-zeus/screenshot/confirm", _raid_form("siege", name="합성 공성 흐름"))
        self.assertIn("계산됨 · 승인 전", body)
        amounts = _preview_amounts(body)
        self.assertEqual(len(amounts), 2)
        self.assertEqual(sum(amounts), 100)
        desk = self.get("/g/g-zeus?role=approver&area=approve")
        self.assertEqual(desk.count('class="approve-item'), before + 1)
        self._confirm_roster("합성 공성 흐름")
        desk = self.get("/g/g-zeus?role=approver&area=approve")
        selected = desk[desk.index('data-selected="true"') :]
        self.assertIn('data-kind="siege"', selected[:2000])
        posted = self.post("/g/g-zeus/approve", {"role": "approver", "actor": "u-zeus-ap"})
        self.assertIn("은행에 반영했어요", posted)
        self.assertEqual(self._approve_count(), before)

    def test_siege_author_cannot_approve(self):
        self.post("/g/g-zeus/screenshot/confirm", _raid_form("siege", name="합성 공성 작성자"))
        self._confirm_roster("합성 공성 작성자")
        same = self.post("/g/g-zeus/approve", {"role": "operator", "actor": "u-zeus-op"})
        self.assertIn("초안을 만든 사람은 승인할 수 없어요", same)

    def test_siege_and_boss_use_identical_split(self):
        boss = _preview_amounts(self.post("/g/g-zeus/screenshot/confirm", _raid_form("boss", sales=("70", "31"))))
        siege = _preview_amounts(self.post("/g/g-zeus/screenshot/confirm", _raid_form("siege", sales=("70", "31"))))
        self.assertEqual(len(boss), 2)
        self.assertEqual(boss, siege)
        missing = _preview_amounts(self.post("/g/g-zeus/screenshot/confirm", _raid_form(None, sales=("70", "31"))))
        self.assertEqual(missing, boss)

    def test_unknown_content_kind_is_rejected(self):
        before = self._approve_count()
        code, body = self.post_status("/g/g-zeus/screenshot/confirm", _raid_form("raid_x"))
        self.assertEqual(code, 400)
        self.assertNotIn("split-preview", body)
        code, _ = self.post_status(
            "/g/g-zeus/tonight",
            {"role": "operator", "content_kind": "invasion", "sale_minor": "100", "participant": ["c-alpha"]},
        )
        self.assertEqual(code, 400)
        self.assertEqual(self._approve_count(), before)

    def test_member_cannot_post_siege(self):
        before = self._approve_count()
        form = _raid_form("siege")
        form["role"] = "member"
        code, body = self.post_status("/g/g-zeus/screenshot/confirm", form)
        self.assertEqual(code, 403)
        self.assertNotIn('class="num"', body)
        code, _ = self.post_status(
            "/g/g-zeus/tonight", {"role": "member", "content_kind": "siege", "sale_minor": "100"}
        )
        self.assertEqual(code, 403)
        self.assertEqual(self._approve_count(), before)

    def test_raids_and_split_rows_show_content_kind(self):
        raids = _chunk(self.get("/g/g-zeus?role=member&area=guild&tab=raids&period=7d"), "raid-log")
        self.assertIn('data-kind="boss"', raids)
        self.assertIn('data-kind="siege"', raids)
        self.assertIn(">공성<", raids)
        self.assertIn(">보탐<", raids)
        split = _chunk(self.get("/g/g-zeus?role=member&area=bank&tab=split&period=7d"), "bank-table")
        self.assertIn('data-kind="siege"', split)
        self.assertIn('data-kind="boss"', split)

    def test_reward_area_label_and_wizard_toggle(self):
        page = self.get("/g/g-zeus?role=operator&area=raid")
        nav = _chunk(page, "area-nav")
        self.assertIn("보상 등록", nav)
        self.assertNotIn("보탐 기록", _visible(page))
        wizard = _chunk(page, "raid-wizard")
        radios = re.findall(r'<input[^>]*name="content_kind"[^>]*>', wizard)
        self.assertEqual(len(radios), 2)
        boss = [tag for tag in radios if 'value="boss"' in tag]
        self.assertEqual(len(boss), 1)
        self.assertIn("checked", boss[0])
        manual = _chunk(page, "tonight")
        self.assertEqual(len(re.findall(r'name="content_kind"', manual)), 2)
        member = self.get("/g/g-zeus?role=member&area=raid")
        self.assertNotIn('name="content_kind"', member)
        self.assertNotIn("보상 등록", _chunk(member, "area-nav"))
