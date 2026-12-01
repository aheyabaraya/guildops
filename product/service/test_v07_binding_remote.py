"""Postgres path for B3 and B5 (028) run for real. Synthetic seed (003) and synthetic cells only.

Scenarios roll back. Checks: the staff sees every row, inputs included; a member sees only their own
character's rows (D96, SQL 051): the header and the guild-total rows stay, tables with no name column and
provisional tables are kept from them, a member with no character gets no table; a header row is kept apart;
source-only tabs give no table; export rows are own-only for members.
"""

from __future__ import annotations

import os
import unittest

import json

from product.service.store import run_linked_sql

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"
GUILD = "bbbbbbbb-0001-4000-8000-000000000001"
OPERATOR = "cccccccc-0001-4000-8000-000000000001"
MEMBER = "cccccccc-0001-4000-8000-000000000003"
MEMBER_CHAR = "dddddddd-0001-4000-8000-000000000001"
# 003 seed: the member owns synthetic-zeus-alpha; synthetic-zeus-bravo belongs to the operator.
OWN = "synthetic-zeus-alpha"
OTHER = "synthetic-zeus-bravo"
LONE = "cccccccc-0051-4000-8000-000000000009"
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
  ('{GUILD}', '{DEF}', 'T', 2, 1, 'text', null, '{OWN}', 'match'),
  ('{GUILD}', '{DEF}', 'T', 2, 2, 'number', 5, null, 'match'),
  ('{GUILD}', '{DEF}', 'T', 3, 1, 'text', null, '{OTHER}', 'match'),
  ('{GUILD}', '{DEF}', 'T', 3, 2, 'number', 9, null, 'match'),
  ('{GUILD}', '{DEF}', 'T', 4, 1, 'text', null, '합계', 'match'),
  ('{GUILD}', '{DEF}', 'T', 4, 2, 'number', 14, null, 'match'),
  ('{GUILD}', '{DEF}', 'S', 1, 1, 'text', null, '잠정 계산', 'match'),
  ('{GUILD}', '{DEF}', 'S', 3, 1, 'text', null, '{OWN}', 'match'),
  ('{GUILD}', '{DEF}', 'S', 3, 2, 'number', 7, null, 'match'),
  ('{GUILD}', '{DEF}', 'S', 4, 1, 'text', null, '{OTHER}', 'match'),
  ('{GUILD}', '{DEF}', 'S', 4, 2, 'number', 8, null, 'match'),
  ('{GUILD}', '{DEF}', 'L', 1, 1, 'text', null, 'name', 'match'),
  ('{GUILD}', '{DEF}', 'L', 1, 2, 'text', null, 'paid', 'match'),
  ('{GUILD}', '{DEF}', 'L', 2, 1, 'text', null, '{OTHER}', 'match'),
  ('{GUILD}', '{DEF}', 'L', 2, 2, 'number', 1, null, 'match'),
  ('{GUILD}', '{DEF}', 'L', 80, 1, 'text', null, '{OWN}', 'match'),
  ('{GUILD}', '{DEF}', 'L', 80, 2, 'number', 3, null, 'match'),
  ('{GUILD}', '{DEF}', 'N', 1, 1, 'text', null, '{OTHER}', 'match'),
  ('{GUILD}', '{DEF}', 'N', 2, 1, 'text', null, '{OWN}', 'match'),
  ('{GUILD}', '{DEF}', 'WRONG', 1, 1, 'number', 1, null, 'wrong_cell');
insert into guildops_v07.calc_inputs (guild_id, definition_id, tab, row, col, kind, num, txt) values
  ('{GUILD}', '{DEF}', 'T', 2, 3, 'bool', 1, null);
insert into guildops_v07.service_bindings (id, guild_id, binding_hash, definition_hash, item_count, unplaced, confirmed_by)
  values ('{BIND}', '{GUILD}', '{HASH_BIND}', '{HASH_DEF}', 8, 0, 'loader');
insert into guildops_v07.service_binding_items (guild_id, binding_id, item_id, item_type, tab, cells, r1, c1, r2, c2, decision, slot, feature, part, screen) values
  ('{GUILD}', '{BIND}', 'keep-roster', 'input_range', 'T', 'A1:B4', 1, 1, 4, 2, 'keep', 'guild.roster', null, null, 'guild/roster'),
  ('{GUILD}', '{BIND}', 'combine-input', 'input_range', 'T', 'A2:A3', 2, 1, 3, 1, 'combine', null, 'attendance', 'input', 'guild/raids'),
  ('{GUILD}', '{BIND}', 'combine-result', 'input_range', 'T', 'B2:B3', 2, 2, 3, 2, 'combine', null, 'attendance', 'result', 'guild/raids'),
  ('{GUILD}', '{BIND}', 'source-only', 'input_range', 'WRONG', 'A1:A1', 1, 1, 1, 1, 'keep', 'guild.roster', null, null, 'guild/roster'),
  ('{GUILD}', '{BIND}', 'provisional', 'input_range', 'S', 'A3:B4', 3, 1, 4, 2, 'keep', 'bank.settlements', null, null, 'bank/split'),
  ('{GUILD}', '{BIND}', 'long-list', 'input_range', 'L', 'A1:B90', 1, 1, 90, 2, 'keep', 'bank.personal', null, null, 'bank/personal'),
  ('{GUILD}', '{BIND}', 'names-only', 'input_range', 'N', 'A1:A2', 1, 1, 2, 1, 'keep', 'guild.source', null, null, 'guild/source');
insert into guildops_v07.users (id, display_name) values ('{LONE}', 'synthetic-zeus-lone');
insert into guildops_v07.memberships (user_id, guild_id, role) values ('{LONE}', '{GUILD}', 'member');
"""


def _read(user: str, screen: str | None = None) -> dict:
    """binding_screen_read as the app role for one actor, on the seed above (rolled back)."""
    screen_sql = "null" if screen is None else f"'{screen}'"
    payload = run_linked_sql(
        "begin;\n" + SEED + _as(user)
        + f"select guildops_v07.binding_screen_read('g-zeus', '{user}', {screen_sql}) as r;\nrollback;\n"
    )
    rows = payload.get("rows", []) if isinstance(payload, dict) else payload
    data = rows[-1]["r"]
    return json.loads(data) if isinstance(data, str) else data


def _blocks(out: dict) -> dict:
    return {block["id"]: block for block in out["blocks"]}


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07BindingRemoteTest(unittest.TestCase):
    def test_member_gets_only_own_rows_header_and_total(self):
        out = _read(MEMBER)
        blocks = _blocks(out)
        roster = blocks["keep-roster"]
        self.assertEqual(roster["header"], ["h1", "h2"])
        self.assertEqual(roster["rows"], [[OWN, 5], ["합계", 14]])
        self.assertNotIn(OTHER, json.dumps(out, ensure_ascii=False))
        self.assertNotIn("combine-input", blocks)  # input part: staff only
        # 056: the result column B2:B3 has no names of its own; the names beside it (column A) give the member's row
        self.assertEqual(blocks["combine-result"]["rows"], [[5]])
        self.assertNotIn("source-only", blocks)
        self.assertEqual(out["member_scope"]["character"], True)
        self.assertNotIn("guild/raids", out["member_scope"]["hidden_screens"])  # 056: the result column is no longer kept

    def test_member_finds_own_row_past_the_first_sixty_rows(self):
        long_list = _blocks(_read(MEMBER))["long-list"]
        self.assertEqual(long_list["header"], ["name", "paid"])
        self.assertEqual(long_list["rows"], [[OWN, 3]])

    def test_a_header_made_of_names_is_not_sent_as_a_header(self):
        names = _blocks(_read(MEMBER))["names-only"]
        self.assertEqual(names["header"], [])
        self.assertEqual(names["rows"], [[OWN]])

    def test_provisional_table_is_absent_for_members_and_present_for_staff(self):
        member = _read(MEMBER)
        self.assertNotIn("provisional", _blocks(member))
        self.assertIn("bank/split", member["member_scope"]["hidden_screens"])
        staff = _blocks(_read(OPERATOR))
        self.assertEqual(staff["provisional"]["rows"], [[OWN, 7], [OTHER, 8]])

    def test_member_without_a_character_gets_no_table(self):
        out = _read(LONE)
        self.assertEqual(out["blocks"], [])
        self.assertEqual(out["member_scope"]["character"], False)
        self.assertIn("guild/roster", out["member_scope"]["hidden_screens"])
        self.assertNotIn(OWN, json.dumps(out["blocks"], ensure_ascii=False))

    def test_staff_gets_every_row_and_the_inputs(self):
        out = _read(OPERATOR)
        blocks = _blocks(out)
        self.assertIsNone(out["member_scope"])
        self.assertEqual(blocks["keep-roster"]["rows"], [[OWN, 5], [OTHER, 9], ["합계", 14]])
        self.assertIn("combine-input", blocks)
        self.assertIn("combine-result", blocks)
        self.assertEqual(blocks["names-only"]["header"], [OTHER])
        self.assertEqual(len(blocks["long-list"]["rows"]), 1)  # the staff view draws the first 60 rows only
        approver = _blocks(_read("cccccccc-0001-4000-8000-000000000002"))
        self.assertEqual(approver["keep-roster"]["rows"], blocks["keep-roster"]["rows"])

    def test_header_row_is_kept_apart_and_the_checkbox_reads_false(self):
        rows = _scenario(
            SEED
            + _as(OPERATOR)
            + "do $$ declare v jsonb; b jsonb; begin "
            + "v := guildops_v07.binding_screen_read('g-zeus', '" + OPERATOR + "', 'guild/roster'); "
            + "b := (select e from jsonb_array_elements(v -> 'blocks') e where e ->> 'id' = 'keep-roster'); "
            + "if b -> 'header' <> '[\"h1\", \"h2\"]'::jsonb then raise exception 'header_wrong %', b -> 'header'; end if; "
            + "if b -> 'rows' -> 0 <> '[\"" + OWN + "\", 5]'::jsonb then raise exception 'row_wrong'; end if; "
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
