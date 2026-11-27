"""Profile seed matches screenshot-read JSON and the committed SQL file."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from product.service.profile_seed import GAME_ORDER, GAMES_DIR, SEED_PATH, iter_profile_items, render_seed_sql, sql_str

ROOT = Path(__file__).resolve().parents[2]


def _names_from_json() -> set[tuple[str, str, str]]:
    items: set[tuple[str, str, str]] = set()
    for slug in GAME_ORDER:
        data = json.loads((GAMES_DIR / f"{slug}.json").read_text(encoding="utf-8"))
        for row in data.get("item_grades") or []:
            items.add(("game_grades", slug, row["name"]))
        for row in data.get("item_categories") or []:
            items.add(("game_item_categories", slug, row["name"]))
        for row in data.get("classes") or []:
            items.add(("game_classes", slug, row["name"]))
    return items


class ProfileSeedTest(unittest.TestCase):
    def test_every_json_grade_category_class_is_in_seed_and_nothing_else(self):
        from_json = _names_from_json()
        from_gen = set(iter_profile_items())
        self.assertEqual(from_gen, from_json)
        self.assertTrue(from_json)
        committed = SEED_PATH.read_text(encoding="utf-8")
        self.assertEqual(committed, render_seed_sql())
        for _kind, _game, name in from_json:
            self.assertIn(sql_str(name), committed)
        self.assertIn("ax-guildops", committed)
        self.assertIn("aheyabaraya_prod", committed)
        self.assertNotIn("메데이아", committed)
        self.assertNotIn("아이기스", committed)
        self.assertNotIn("아르사딤", committed)


if __name__ == "__main__":
    unittest.main()
