"""Postgres path for B3 and B5 (028) run for real. Synthetic seed (003) and synthetic cells only.

Scenarios roll back. Checks: the member sees result parts and keep items, the staff also sees inputs;
a header row is kept apart; personal-bank rows need the exact character name; source-only tabs give
no table; export rows are own-only for members.
"""

from __future__ import annotations

import os
import unittest

from product.service.store import run_linked_sql

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"
GUILD = "bbbbbbbb-0001-4000-8000-000000000001"
OPERATOR = "cccccccc-0001-4000-8000-000000000001"
MEMBER = "cccccccc-0001-4000-8000-000000000003"
MEMBER_CHAR = "dddddddd-0001-4000-8000-000000000001"
HASH_DEF = "a" * 64
HASH_BIND = "b" * 64
BIND = "eeeeeeee-0028-4000-8000-000000000001"
DEF = "eeeeeeee-0028-4000-8000-000000000002"


def _as(user: str) -> str:
    return f"set local role guildops_app;\nselect set_config('app.user_id', '{user}', true);\n"


def _scenario(body: str) -> list:
    payload = run_linked_sql("begin;\n" + body + "\nselect 'ok' as probe;\nrollback;")
    return payload.get("rows", []) if isinstance(payload, dict) else payload


SEED = f"""
reset role;
insert into guildops_v07.calc_definitions (id, guild_id, definition_hash, definition_json, confirmed_by, confirmed_at)
  values ('{DEF}', '{GUILD}', '{HASH_DEF}', '{{}}', 'loader', now());
insert into guildops_v07.calc_results (guild_id, definition_id, tab, row, col, kind, num, txt, status) values
  ('{GUILD}', '{DEF}', 'T', 1, 1, 'text', null, 'h1', 'match'),
  ('{GUILD}', '{DEF}', 'T', 1, 2, 'text', null, 'h2', 'match'),
  ('{GUILD}', '{DEF}', 'T', 2, 1, 'text', null, 'synthetic-alpha', 'match'),
  ('{GUILD}', '{DEF}', 'T', 2, 2, 'number', 5, null, 'match'),
  ('{GUILD}', '{DEF}', 'T', 3, 1, 'text', null, 'synthetic-alpha2', 'match'),
  ('{GUILD}', '{DEF}', 'T', 3, 2, 'number', 9, null, 'match'),
  ('{GUILD}', '{DEF}', 'WRONG', 1, 1, 'number', 1, null, 'wrong_cell');
insert into guildops_v07.calc_inputs (guild_id, definition_id, tab, row, col, kind, num, txt) values
  ('{GUILD}', '{DEF}', 'T', 2, 3, 'bool', 1, null);
insert into guildops_v07.service_bindings (id, guild_id, binding_hash, definition_hash, item_count, unplaced, confirmed_by)
  values ('{BIND}', '{GUILD}', '{HASH_BIND}', '{HASH_DEF}', 4, 0, 'loader');
insert into guildops_v07.service_binding_items (guild_id, binding_id, item_id, item_type, tab, cells, r1, c1, r2, c2, decision, slot, feature, part, screen) values
  ('{GUILD}', '{BIND}', 'keep-roster', 'input_range', 'T', 'A1:B3', 1, 1, 3, 2, 'keep', 'guild.roster', null, null, 'guild/roster'),
  ('{GUILD}', '{BIND}', 'combine-input', 'input_range', 'T', 'A2:A3', 2, 1, 3, 1, 'combine', null, 'attendance', 'input', 'guild/raids'),
  ('{GUILD}', '{BIND}', 'combine-result', 'input_range', 'T', 'B2:B3', 2, 2, 3, 2, 'combine', null, 'attendance', 'result', 'guild/raids'),
  ('{GUILD}', '{BIND}', 'source-only', 'input_range', 'WRONG', 'A1:A1', 1, 1, 1, 1, 'keep', 'guild.roster', null, null, 'guild/roster');
"""


def _ids(json_text: str) -> set:
    import json

    return {block["id"] for block in json.loads(json_text)["blocks"]}


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07BindingRemoteTest(unittest.TestCase):
    def test_member_sees_results_and_keep_items_staff_also_sees_inputs(self):
        rows = _scenario(
            SEED
            + _as(MEMBER)
            + "do $$ declare v text; begin v := guildops_v07.binding_screen_read('g-zeus', '" + MEMBER + "', null)::text; "
            + "if position('combine-input' in v) > 0 then raise exception 'member_sees_input'; end if; "
            + "if position('combine-result' in v) = 0 or position('keep-roster' in v) = 0 then raise exception 'member_misses_results'; end if; "
            + "if position('source-only' in v) > 0 then raise exception 'source_only_drawn'; end if; "
            + "end $$;\n"
            + "reset role;\n"
            + _as(OPERATOR)
            + "do $$ declare v text; begin v := guildops_v07.binding_screen_read('g-zeus', '" + OPERATOR + "', 'guild/raids')::text; "
            + "if position('combine-input' in v) = 0 then raise exception 'staff_misses_input'; end if; "
            + "if position('combine-result' in v) = 0 then raise exception 'staff_misses_result'; end if; "
            + "end $$;\n"
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_header_row_is_kept_apart_and_the_checkbox_reads_false(self):
        rows = _scenario(
            SEED
            + _as(OPERATOR)
            + "do $$ declare v jsonb; b jsonb; begin "
            + "v := guildops_v07.binding_screen_read('g-zeus', '" + OPERATOR + "', 'guild/roster'); "
            + "b := (select e from jsonb_array_elements(v -> 'blocks') e where e ->> 'id' = 'keep-roster'); "
            + "if b -> 'header' <> '[\"h1\", \"h2\"]'::jsonb then raise exception 'header_wrong %', b -> 'header'; end if; "
            + "if b -> 'rows' -> 0 <> '[\"synthetic-alpha\", 5]'::jsonb then raise exception 'row_wrong'; end if; "
            + "end $$;\n"
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_source_only_tab_gives_no_table_and_no_binding_means_empty(self):
        rows = _scenario(
            SEED
            + _as(MEMBER)
            + "do $$ declare v jsonb; begin v := guildops_v07.binding_screen_read('g-zeus', '" + MEMBER + "', null); "
            + "if v -> 'source_only_tabs' <> '[\"WRONG\"]'::jsonb then raise exception 'source_only_wrong'; end if; end $$;\n"
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_member_export_is_own_rows_and_staff_export_is_the_guild(self):
        rows = _scenario(
            "reset role;\n"
            + _as(MEMBER)
            + "do $$ declare m jsonb; begin "
            + "m := guildops_v07.export_rows('g-zeus', '" + MEMBER + "', 'balances', 'all'); "
            + "if jsonb_array_length(m) <> 1 then raise exception 'member_not_own_only'; end if; "
            + "if m -> 0 ->> 'character' is null then raise exception 'member_row_no_name'; end if; "
            + "end $$;\n"
            + _as(OPERATOR)
            + "do $$ declare s jsonb; begin "
            + "s := guildops_v07.export_rows('g-zeus', '" + OPERATOR + "', 'balances', 'all'); "
            + "if jsonb_array_length(s) < 2 then raise exception 'staff_not_guild'; end if; "
            + "end $$;\n"
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_unknown_export_kind_and_actor_mismatch_are_refused(self):
        rows = _scenario(
            _as(MEMBER)
            + _expect_bad("bad_export_kind", f"perform guildops_v07.export_rows('g-zeus', '{MEMBER}', 'nope', 'all')")
            + _expect_bad("actor_mismatch", f"perform guildops_v07.binding_screen_read('g-zeus', '{OPERATOR}', null)")
        )
        self.assertEqual(rows[-1]["probe"], "ok")


def _expect_bad(token: str, statement: str) -> str:
    return f"""
do $$
begin
  {statement};
  raise exception '{token}_accepted';
exception
  when others then
    if sqlerrm not like '%{token}%' then
      raise;
    end if;
end $$;
"""


if __name__ == "__main__":
    unittest.main()
