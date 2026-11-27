#!/usr/bin/env python3
"""Drive the shipped v0.7 schema check. No network."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path

CHECK_PATH = Path(__file__).resolve().parent / "check_v07_schema.py"
ROOT = CHECK_PATH.parents[1]


def load_checker():
    spec = importlib.util.spec_from_file_location("guildops_check_v07_schema", CHECK_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HEADER = """
-- project ax-guildops only
-- Forbidden target: aheyabaraya_prod
create schema if not exists guildops_v07;
"""


class V07SchemaCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_checker()

    def test_cli_accepts_shipped_files(self):
        result = subprocess.run(
            [sys.executable, str(CHECK_PATH)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("decision: ACCEPT", result.stdout)
        self.assertIn("schema: guildops_v07", result.stdout)

    def test_container_without_uuid_pk_is_rejected(self):
        sql = HEADER + """
create table guildops_v07.games (
  id text primary key,
  slug text not null
);
"""
        reasons = self.mod.key_reasons(sql)
        self.assertIn("container_pk_not_uuid", reasons)

    def test_child_with_uuid_pk_is_rejected(self):
        sql = HEADER + """
create table guildops_v07.participations (
  id uuid primary key default gen_random_uuid(),
  guild_id uuid not null,
  event_id uuid not null,
  character_id uuid not null
);
"""
        reasons = self.mod.key_reasons(sql)
        self.assertIn("child_pk_not_bigint", reasons)

    def test_guild_scoped_child_without_guild_id_is_rejected(self):
        sql = HEADER + """
create table guildops_v07.participations (
  id bigint generated always as identity primary key,
  event_id uuid not null,
  character_id uuid not null,
  foreign key (event_id) references guildops_v07.events(id)
);
"""
        reasons = self.mod.tenancy_fk_reasons(sql)
        self.assertIn("guild_id_missing", reasons)

    def test_guild_scoped_child_without_composite_fk_is_rejected(self):
        sql = HEADER + """
create table guildops_v07.participations (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  event_id uuid not null,
  character_id uuid not null,
  foreign key (event_id) references guildops_v07.events(id),
  foreign key (character_id) references guildops_v07.characters(id)
);
"""
        reasons = self.mod.tenancy_fk_reasons(sql)
        self.assertIn("composite_fk_missing", reasons)

    def test_forbidden_content_columns_are_rejected(self):
        sql = HEADER + """
create table guildops_v07.audit_events (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  image text,
  prompt text
);
"""
        reasons = self.mod.forbidden_column_reasons(sql)
        self.assertIn("forbidden_column", reasons)

    def test_token_column_is_rejected_and_token_hash_is_allowed(self):
        bad = HEADER + """
create table guildops_v07.sessions (
  id uuid primary key default gen_random_uuid(),
  token text
);
"""
        good = HEADER + """
create table guildops_v07.sessions (
  id uuid primary key default gen_random_uuid(),
  token_hash bytea not null unique
);
"""
        self.assertIn("forbidden_column", self.mod.forbidden_column_reasons(bad))
        self.assertEqual(self.mod.forbidden_column_reasons(good), [])

    def test_public_or_other_schema_is_rejected(self):
        public_sql = HEADER + "create table public.games (id uuid primary key);"
        other_sql = HEADER + "create table other.games (id uuid primary key);"
        self.assertIn("schema_not_allowed", self.mod.schema_scope_reasons(public_sql))
        self.assertIn("schema_not_allowed", self.mod.schema_scope_reasons(other_sql))

    def test_guild_scoped_table_without_rls_is_rejected(self):
        tenancy = HEADER + """
create table guildops_v07.participations (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  event_id uuid not null,
  character_id uuid not null,
  foreign key (guild_id, event_id) references guildops_v07.events(guild_id, id),
  foreign key (guild_id, character_id) references guildops_v07.characters(guild_id, id)
);
"""
        rls = "-- project ax-guildops\nalter table guildops_v07.games enable row level security;"
        reasons = self.mod.rls_reasons(tenancy, rls)
        self.assertIn("rls_table_missing", reasons)

    def test_policy_without_app_role_is_rejected(self):
        sql = HEADER + """
create policy member_select on guildops_v07.guilds
  for select
  using (true);
"""
        reasons = self.mod.app_role_reasons(sql)
        self.assertIn("policy_role_missing", reasons)

    def test_definer_without_search_path_is_rejected(self):
        sql = HEADER + """
create function guildops_v07.find_session(token_hash bytea)
returns table (id uuid)
language sql
security definer
as $$ select null::uuid $$;
"""
        reasons = self.mod.app_role_reasons(sql)
        self.assertIn("definer_search_path_missing", reasons)

    def test_shipped_sql_has_no_evaluate_reasons(self):
        self.assertEqual(self.mod.repo_reasons(), [])

    def test_column_revoke_under_table_grant_is_rejected(self):
        sql = HEADER + """
grant select on guildops_v07.auctions to guildops_app;
revoke select (seed) on guildops_v07.auctions from guildops_app;
"""
        reasons = self.mod.privilege_reasons(sql)
        self.assertIn("column_revoke_under_table_grant", reasons)

    def test_table_revoke_then_column_grant_is_accepted(self):
        sql = HEADER + """
grant select on guildops_v07.auctions to guildops_app;
revoke select (seed) on guildops_v07.auctions from guildops_app;
revoke select on guildops_v07.auctions from guildops_app;
grant select (id, guild_id, seed_hash, closed_at) on guildops_v07.auctions to guildops_app;
"""
        self.assertEqual(self.mod.privilege_reasons(sql), [])

    def test_invoker_on_conflict_on_rls_table_is_rejected(self):
        sql = HEADER + """
create function guildops_v07.place_bid()
returns void
language plpgsql
security invoker
as $$
begin
  insert into bids (auction_id, character_id) values (null, null)
  on conflict (auction_id, character_id) do update set withdrawn = false;
end;
$$;
"""
        reasons = self.mod.invoker_on_conflict_reasons(sql)
        self.assertIn("invoker_on_conflict_rls", reasons)

    def test_definer_on_conflict_on_rls_table_is_accepted(self):
        sql = HEADER + """
create function guildops_v07.place_bid()
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  insert into bids (auction_id, character_id) values (null, null)
  on conflict (auction_id, character_id) do update set withdrawn = false;
end;
$$;
"""
        self.assertEqual(self.mod.invoker_on_conflict_reasons(sql), [])

    def test_later_definer_without_conflict_replaces_invoker(self):
        sql = HEADER + """
create or replace function guildops_v07.place_bid()
returns void
language plpgsql
security invoker
as $$
begin
  insert into bids (auction_id, character_id) values (null, null)
  on conflict (auction_id, character_id) do update set withdrawn = false;
end;
$$;
create or replace function guildops_v07.place_bid()
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  update bids set withdrawn = false where auction_id is null;
  if not found then
    insert into bids (auction_id, character_id) values (null, null);
  end if;
end;
$$;
"""
        self.assertEqual(self.mod.invoker_on_conflict_reasons(sql), [])

    def test_unqualified_split_function_is_rejected(self):
        sql = HEADER + """
create function split_equal(p_budget bigint, p_n int)
returns table (each_minor bigint, remainder_minor bigint)
language plpgsql
security invoker
set search_path = guildops_v07, pg_temp
as $$ select 1::bigint, 0::bigint $$;
"""
        reasons = self.mod.split_function_reasons(sql)
        self.assertIn("function_schema_not_allowed", reasons)
        self.assertIn("split_function_missing", reasons)

    def test_definer_split_function_is_rejected(self):
        sql = HEADER + """
create function guildops_v07.split_equal(p_budget bigint, p_n int)
returns table (each_minor bigint, remainder_minor bigint)
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$ select 1::bigint, 0::bigint $$;
"""
        reasons = self.mod.split_function_reasons(sql)
        self.assertIn("split_function_not_invoker", reasons)
        self.assertIn("split_function_missing", reasons)

    def test_rm_table_missing_is_rejected(self):
        reasons = self.mod.read_model_reasons(HEADER)
        self.assertIn("rm_table_missing", reasons)
        self.assertIn("face_read_missing", reasons)

    def test_rm_table_without_rls_is_rejected(self):
        sql = HEADER + RM_TABLES_SQL
        reasons = self.mod.read_model_reasons(sql)
        self.assertIn("rls_table_missing", reasons)

    def test_rm_policy_without_app_role_is_rejected(self):
        sql = HEADER + RM_TABLES_SQL + RM_RLS_SQL + """
create policy app_select on guildops_v07.rm_guild_version
  for select
  using (true);
create policy app_select on guildops_v07.rm_character_day
  for select
  to guildops_app
  using (true);
create policy app_select on guildops_v07.rm_guild_day
  for select
  to guildops_app
  using (true);
create policy app_select on guildops_v07.rm_character_power
  for select
  to guildops_app
  using (true);
create policy app_select on guildops_v07.rm_character_bank
  for select
  to guildops_app
  using (true);
"""
        reasons = self.mod.read_model_reasons(sql)
        self.assertIn("policy_role_missing", reasons)

    def test_trigger_function_without_search_path_is_rejected(self):
        sql = HEADER + """
create function guildops_v07.trg_rm_events()
returns trigger
language plpgsql
security definer
as $$
begin
  return new;
end;
$$;
"""
        reasons = self.mod.read_model_reasons(sql)
        self.assertIn("trigger_search_path_missing", reasons)

    def test_face_read_definer_is_rejected(self):
        sql = HEADER + """
create function guildops_v07.face_read(
  p_token_hash bytea, p_guild text, p_area text, p_tab text, p_period text, p_today date
)
returns jsonb
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  return '{}'::jsonb;
end;
$$;
"""
        reasons = self.mod.read_model_reasons(sql)
        self.assertIn("face_read_not_invoker", reasons)

    def test_definer_p_actor_without_session_bind_is_rejected(self):
        sql = HEADER + """
create function guildops_v07.place_bid(p_auction uuid, p_actor uuid)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  perform 1;
end;
$$;
"""
        reasons = self.mod.hardening_reasons(sql)
        self.assertIn("p_actor_not_bound", reasons)

    def test_definer_p_actor_null_guard_is_rejected(self):
        sql = HEADER + """
create function guildops_v07.close_auction(p_auction uuid, p_actor uuid)
returns int
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
declare
  v_session uuid;
begin
  v_session := nullif(current_setting('app.user_id', true), '')::uuid;
  if v_session is not null and v_session is distinct from p_actor then
    raise exception 'not_operator';
  end if;
  return 0;
end;
$$;
"""
        reasons = self.mod.hardening_reasons(sql)
        self.assertIn("p_actor_not_bound", reasons)

    def test_definer_p_actor_bound_to_session_is_accepted(self):
        sql = HEADER + """
create function guildops_v07.place_bid(p_auction uuid, p_actor uuid)
returns void
language plpgsql
security definer
set search_path = guildops_v07, pg_temp
as $$
begin
  if nullif(current_setting('app.user_id', true), '')::uuid is distinct from p_actor then
    raise exception 'actor_mismatch';
  end if;
end;
$$;
"""
        self.assertEqual(self.mod.hardening_reasons(sql), [])

    def _content_kind_sql(self) -> str:
        return (ROOT / "product" / "db" / "v07" / "023_content_kind.sql").read_text(encoding="utf-8")

    def test_shipped_content_kind_sql_has_no_reasons(self):
        self.assertEqual(self.mod.content_kind_reasons(self._content_kind_sql()), [])

    def test_content_kind_without_check_is_rejected(self):
        sql = self._content_kind_sql().replace("check (content_kind in ('boss', 'siege'))", "")
        self.assertIn("content_kind_check_missing", self.mod.content_kind_reasons(sql))

    def test_siege_only_split_rule_is_rejected(self):
        sql = self._content_kind_sql() + (
            "\nalter table guildops_v07.guild_policies add column if not exists siege_source text;\n"
        )
        self.assertIn("siege_only_rule_present", self.mod.content_kind_reasons(sql))

    def test_face_read_without_content_kind_rows_is_rejected(self):
        sql = self._content_kind_sql().replace("'content_kind', e.content_kind,", "")
        self.assertIn("content_kind_face_read_fields_missing", self.mod.content_kind_reasons(sql))

    def test_participation_roster_for_members_is_rejected(self):
        sql = self._content_kind_sql().replace(
            "when v_role in ('operator', 'approver') then coalesce((\n                select jsonb_agg(jsonb_build_object('character_id', c.id::text, 'name', c.name)",
            "when true then coalesce((\n                select jsonb_agg(jsonb_build_object('character_id', c.id::text, 'name', c.name)",
        )
        self.assertIn("participation_roster_not_staff_only", self.mod.content_kind_reasons(sql))

    def _roster_sql(self) -> str:
        return (ROOT / "product" / "db" / "v07" / "024_roster_states.sql").read_text(encoding="utf-8")

    def test_shipped_roster_sql_has_no_reasons(self):
        self.assertEqual(self.mod.roster_state_reasons(self._roster_sql()), [])

    def test_roster_without_approval_guard_is_rejected(self):
        sql = self._roster_sql().replace("raise exception 'roster_not_confirmed'", "return NEW")
        self.assertIn("settlement_roster_guard_missing", self.mod.roster_state_reasons(sql))

    def test_candidate_decision_by_any_staff_is_rejected(self):
        sql = self._roster_sql()
        start = sql.index("function guildops_v07.decide_roster_candidate")
        head, rest = sql[:start], sql[start:]
        rest = rest.replace("v_role is distinct from 'operator'", "v_role is null", 1)
        self.assertIn("decide_roster_candidate_not_operator_only", self.mod.roster_state_reasons(head + rest))

    def test_roster_candidates_for_members_is_rejected(self):
        sql = self._roster_sql().replace(
            "'candidates', case\n        when v_role in ('operator', 'approver') then",
            "'candidates', case\n        when true then",
        )
        self.assertIn("roster_candidates_not_staff_only", self.mod.roster_state_reasons(sql))

    def _bank_sql(self) -> str:
        return (ROOT / "product" / "db" / "v07" / "025_personal_bank.sql").read_text(encoding="utf-8")

    def test_shipped_bank_sql_has_no_reasons(self):
        self.assertEqual(self.mod.personal_bank_reasons(self._bank_sql()), [])

    def test_positive_withdrawal_is_rejected(self):
        sql = self._bank_sql().replace("withdrawal_id is not null and amount_minor < 0", "withdrawal_id is not null")
        self.assertIn("withdrawal_not_negative", self.mod.personal_bank_reasons(sql))

    def test_same_person_confirm_is_rejected(self):
        sql = self._bank_sql()
        start = sql.index("function guildops_v07.confirm_withdrawal")
        head, rest = sql[:start], sql[start:]
        rest = rest.replace("raise exception 'approver_must_differ'", "null", 1)
        self.assertIn("confirm_withdrawal_same_person_allowed", self.mod.personal_bank_reasons(head + rest))

    def test_unchecked_withdrawal_request_is_rejected(self):
        sql = self._bank_sql()
        start = sql.index("function guildops_v07.request_withdrawal")
        head, rest = sql[:start], sql[start:]
        rest = rest.replace("raise exception 'insufficient_balance'", "null", 1)
        self.assertIn("withdrawal_request_unchecked", self.mod.personal_bank_reasons(head + rest))

    def test_bank_members_for_member_role_is_rejected(self):
        sql = self._bank_sql().replace("'members', case when v_role in ('operator', 'approver')", "'members', case when true")
        self.assertIn("bank_members_not_staff_only", self.mod.personal_bank_reasons(sql))

    def test_insert_session_execute_grant_to_app_is_rejected(self):
        sql = HEADER + """
grant execute on function guildops_v07.insert_session(uuid, bytea, text, timestamptz) to guildops_app;
"""
        reasons = self.mod.hardening_reasons(sql)
        self.assertIn("insert_session_granted_to_app", reasons)

    def test_insert_session_revoke_after_grant_is_accepted(self):
        sql = HEADER + """
grant execute on function guildops_v07.insert_session(uuid, bytea, text, timestamptz) to guildops_app;
revoke all on function guildops_v07.insert_session(uuid, bytea, text, timestamptz) from guildops_app;
"""
        self.assertEqual(self.mod.hardening_reasons(sql), [])


RM_TABLES_SQL = """
create table guildops_v07.rm_guild_version (
  guild_id uuid not null,
  version bigint not null,
  updated_at timestamptz not null,
  primary key (guild_id)
);
create table guildops_v07.rm_character_day (
  guild_id uuid not null,
  character_id uuid not null,
  day date not null,
  attend_n int not null,
  share_posted_minor bigint not null,
  bank_delta_minor bigint not null,
  primary key (guild_id, character_id, day)
);
create table guildops_v07.rm_guild_day (
  guild_id uuid not null,
  day date not null,
  events_n int not null,
  posted_minor bigint not null,
  remainder_minor bigint not null,
  bank_delta_minor bigint not null,
  primary key (guild_id, day)
);
create table guildops_v07.rm_character_power (
  guild_id uuid not null,
  character_id uuid not null,
  value bigint not null,
  measured_at timestamptz not null,
  primary key (guild_id, character_id)
);
create table guildops_v07.rm_character_bank (
  guild_id uuid not null,
  character_id uuid not null,
  balance_minor bigint not null,
  primary key (guild_id, character_id)
);
"""

RM_RLS_SQL = """
alter table guildops_v07.rm_guild_version enable row level security;
alter table guildops_v07.rm_character_day enable row level security;
alter table guildops_v07.rm_guild_day enable row level security;
alter table guildops_v07.rm_character_power enable row level security;
alter table guildops_v07.rm_character_bank enable row level security;
"""


if __name__ == "__main__":
    unittest.main()
