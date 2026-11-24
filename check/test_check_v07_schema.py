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
        tenancy = (ROOT / "schema" / "v07" / "001_tenancy.sql").read_text(encoding="utf-8")
        rls = (ROOT / "schema" / "v07" / "002_rls.sql").read_text(encoding="utf-8")
        seed = (ROOT / "schema" / "v07" / "003_seed_synthetic.sql").read_text(encoding="utf-8")
        extra = (ROOT / "schema" / "v07" / "004_demo_and_invites.sql").read_text(encoding="utf-8")
        app_role = (ROOT / "schema" / "v07" / "005_app_role.sql").read_text(encoding="utf-8")
        profiles = (ROOT / "schema" / "v07" / "007_profiles_and_splits.sql").read_text(encoding="utf-8")
        seed_profiles = (ROOT / "schema" / "v07" / "008_seed_profiles.sql").read_text(encoding="utf-8")
        screenshot = (ROOT / "schema" / "v07" / "009_screenshot_writes.sql").read_text(encoding="utf-8")
        reasons = self.mod.evaluate(tenancy, rls, complete=True)
        reasons += self.mod.seed_reasons(seed)
        reasons += self.mod.extra_reasons(extra)
        reasons += self.mod.extra_reasons(app_role)
        reasons += self.mod.app_role_reasons(app_role)
        reasons += self.mod.extra_reasons(profiles)
        reasons += self.mod.extra_reasons(seed_profiles)
        reasons += self.mod.extra_reasons(screenshot)
        reasons += self.mod.split_function_reasons(profiles)
        self.assertEqual(reasons, [])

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


if __name__ == "__main__":
    unittest.main()
