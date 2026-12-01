"""Live session RLS checks against guildops_v07. Skipped unless GUILDOPS_V07_LIVE=1."""

from __future__ import annotations

import os
import unittest

from product.service.store import run_linked_sql

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"

ZEUS_MEMBER = "cccccccc-0001-4000-8000-000000000003"
ZEUS_OPERATOR = "cccccccc-0001-4000-8000-000000000001"
ZEUS_GUILD = "bbbbbbbb-0001-4000-8000-000000000001"


def _rows(payload) -> list:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        rows = payload.get("rows")
        if isinstance(rows, list):
            return rows
        if payload:
            return [payload]
    return []


def _run(sql: str) -> dict:
    return run_linked_sql(sql)


def _names(rows: list, kind: str) -> set[str]:
    found: set[str] = set()
    for row in rows:
        if row.get("kind") == kind and row.get("name"):
            found.add(row["name"])
        elif not row.get("kind") and row.get("name") and kind == "guild":
            found.add(row["name"])
    return found


MEMBER_VISIBLE_SQL = f"""
begin;
set local role guildops_app;
select set_config('app.user_id', '{ZEUS_MEMBER}', true);
select 'guild' as kind, g.name as name from guildops_v07.guilds g
union all
select 'character', g.name
from guildops_v07.characters c
join guildops_v07.guilds g on g.id = c.guild_id
union all
select 'event', g.name
from guildops_v07.events e
join guildops_v07.guilds g on g.id = e.guild_id;
rollback;
"""

NO_USER_SQL = """
begin;
set local role guildops_app;
select set_config('app.user_id', '', true);
select 'guild' as kind, g.name as name from guildops_v07.guilds g;
rollback;
"""

SESSIONS_DENIED_SQL = """
begin;
set local role guildops_app;
select set_config('app.user_id', '', true);
do $$
declare
  denied boolean := false;
begin
  begin
    perform 1 from guildops_v07.sessions;
  exception
    when insufficient_privilege then
      denied := true;
  end;
  if not denied then
    raise exception 'sessions_select_allowed';
  end if;
end $$;
select 'sessions_denied' as probe;
rollback;
"""

FIND_SESSION_SQL = f"""
begin;
insert into guildops_v07.sessions (user_id, token_hash, provider, expires_at, revoked_at)
values
  (
    '{ZEUS_MEMBER}',
    sha256('synthetic-live-token'::bytea),
    'invite',
    now() + interval '1 day',
    null
  ),
  (
    '{ZEUS_MEMBER}',
    sha256('synthetic-revoked-token'::bytea),
    'invite',
    now() + interval '1 day',
    now()
  ),
  (
    '{ZEUS_MEMBER}',
    sha256('synthetic-expired-token'::bytea),
    'invite',
    now() - interval '1 day',
    null
  );
set local role guildops_app;
select
  (select count(*)::int from guildops_v07.find_session(sha256('synthetic-unknown-token'::bytea))) as unknown_n,
  (select count(*)::int from guildops_v07.find_session(sha256('synthetic-revoked-token'::bytea))) as revoked_n,
  (select count(*)::int from guildops_v07.find_session(sha256('synthetic-expired-token'::bytea))) as expired_n,
  (select count(*)::int from guildops_v07.find_session(sha256('synthetic-live-token'::bytea))) as live_n;
rollback;
"""

EVENT_WRITE_SQL = f"""
begin;
set local role guildops_app;
select set_config('app.user_id', '{ZEUS_MEMBER}', true);
do $$
declare
  denied boolean := false;
begin
  begin
    insert into guildops_v07.events (guild_id, boss, happened_at)
    values ('{ZEUS_GUILD}', 'synthetic-member-event', now());
  exception
    when insufficient_privilege then
      denied := true;
  end;
  if not denied then
    raise exception 'member_insert_allowed';
  end if;
end $$;
select set_config('app.user_id', '{ZEUS_OPERATOR}', true);
insert into guildops_v07.events (guild_id, boss, happened_at)
values ('{ZEUS_GUILD}', 'synthetic-operator-event', now());
select count(*)::int as operator_n
from guildops_v07.events
where boss = 'synthetic-operator-event';
rollback;
"""


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07SessionRemoteTest(unittest.TestCase):
    def test_rls_returns_only_the_session_guild(self):
        rows = _rows(_run(MEMBER_VISIBLE_SQL))
        guilds = _names(rows, "guild")
        characters = _names(rows, "character")
        events = _names(rows, "event")
        allowed = {"synthetic-zeus-guild", "synthetic-demo-guild"}
        self.assertIn("synthetic-zeus-guild", guilds)
        self.assertIn("synthetic-demo-guild", guilds)
        self.assertTrue(guilds.issubset(allowed))
        self.assertNotIn("synthetic-lordsnine-guild", guilds)
        self.assertNotIn("synthetic-hit2-guild", guilds)
        self.assertTrue(characters.issubset(allowed))
        self.assertNotIn("synthetic-lordsnine-guild", characters)
        self.assertTrue(events.issubset(allowed))
        self.assertNotIn("synthetic-lordsnine-guild", events)

    def test_rls_without_user_returns_only_demo(self):
        rows = _rows(_run(NO_USER_SQL))
        guilds = _names(rows, "guild")
        self.assertEqual(guilds, {"synthetic-demo-guild"})

    def test_app_role_cannot_select_sessions(self):
        rows = _rows(_run(SESSIONS_DENIED_SQL))
        probes = {row.get("probe") for row in rows if row.get("probe")}
        self.assertIn("sessions_denied", probes)

    def test_find_session_hides_unknown_revoked_and_expired(self):
        rows = _rows(_run(FIND_SESSION_SQL))
        self.assertTrue(rows)
        row = rows[0]
        self.assertEqual(int(row["unknown_n"]), 0)
        self.assertEqual(int(row["revoked_n"]), 0)
        self.assertEqual(int(row["expired_n"]), 0)
        self.assertEqual(int(row["live_n"]), 1)

    def test_member_event_insert_denied_operator_allowed(self):
        rows = _rows(_run(EVENT_WRITE_SQL))
        self.assertTrue(rows)
        self.assertEqual(int(rows[0].get("operator_n") or 0), 1)


if __name__ == "__main__":
    unittest.main()


USAGE_ADMIN_SQL = f"""
begin;
insert into guildops_v07.users (id, display_name, is_admin)
  values ('dddddddd-0001-4000-8000-0000000000ad', 'synthetic-admin', true)
  on conflict (id) do update set is_admin = true;
insert into guildops_v07.model_usage_logs (feature, backend, model, guild_id, ok)
  values ('other', 'claude_cli', 'synthetic-model', '{ZEUS_GUILD}', true);
create temp table usage_probe (who text, n int) on commit drop;
grant insert, select on usage_probe to guildops_app;
set local role guildops_app;
select set_config('app.user_id', '{ZEUS_MEMBER}', true);
insert into usage_probe select 'member', count(*) from guildops_v07.model_usage_logs;
select set_config('app.user_id', 'dddddddd-0001-4000-8000-0000000000ad', true);
insert into usage_probe select 'admin', count(*) from guildops_v07.model_usage_logs;
select who, n from usage_probe;
rollback;
"""


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07UsageAdminRemoteTest(unittest.TestCase):
    def test_usage_logs_admin_only(self):
        rows = _rows(_run(USAGE_ADMIN_SQL))
        counts = {row["who"]: int(row["n"]) for row in rows if "who" in row}
        self.assertEqual(counts["member"], 0)
        self.assertGreaterEqual(counts["admin"], 1)


SNAPSHOT_SQL = f"""
begin;
create temp table snap_probe (who text, outcome text) on commit drop;
grant insert, select on snap_probe to guildops_app;
set local role guildops_app;
select set_config('app.user_id', '{ZEUS_OPERATOR}', true);
do $$ begin
  insert into guildops_v07.combat_power_snapshots (guild_id, character_id, value, measured_at, source, confirmed_by)
  select c.guild_id, c.id, 12345, now(), 'screenshot_read', '{ZEUS_OPERATOR}'::uuid
    from guildops_v07.characters c where c.guild_id = '{ZEUS_GUILD}'::uuid limit 1;
  insert into snap_probe values ('operator', 'ok');
exception when others then insert into snap_probe values ('operator', 'denied:' || sqlerrm); end $$;
select set_config('app.user_id', '{ZEUS_MEMBER}', true);
do $$ begin
  insert into guildops_v07.combat_power_snapshots (guild_id, character_id, value, measured_at, source, confirmed_by)
  select c.guild_id, c.id, 1, now(), 'screenshot_read', '{ZEUS_MEMBER}'::uuid
    from guildops_v07.characters c where c.guild_id = '{ZEUS_GUILD}'::uuid limit 1;
  insert into snap_probe values ('member', 'ok');
exception when others then insert into snap_probe values ('member', 'denied:' || sqlerrm); end $$;
select who, outcome from snap_probe;
rollback;
"""


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07SnapshotWriteRemoteTest(unittest.TestCase):
    def test_operator_writes_snapshot_member_denied(self):
        rows = _rows(_run(SNAPSHOT_SQL))
        got = {row["who"]: row["outcome"] for row in rows if "who" in row}
        self.assertEqual(got.get("operator"), "ok", got)
        self.assertTrue(got.get("member", "").startswith("denied"), got)


SLUG_SQL = """
begin;
set local role guildops_app;
select set_config('app.user_id', '', true);
select
  guildops_v07.guild_uuid('g-demo')::text as demo,
  guildops_v07.guild_uuid('g-zeus')::text as zeus,
  guildops_v07.guild_uuid('bbbbbbbb-0001-4000-8000-000000000001')::text as by_uuid,
  coalesce(guildops_v07.guild_uuid('no-such-guild')::text, 'null') as missing,
  coalesce(guildops_v07.guild_uuid('x'' or 1=1 --')::text, 'null') as injected,
  (select count(*) from guildops_v07.guilds where id = guildops_v07.guild_uuid('g-zeus'))::int as zeus_visible_anon;
rollback;
"""


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07GuildSlugRemoteTest(unittest.TestCase):
    def test_a_slug_never_reaches_the_uuid_cast_even_on_an_index_plan(self):
        # 2026-12-01: after a data wipe the planner used the id index and cast 'g-…' to uuid (047 fixes it).
        rows = _rows(_run("""
            begin;
            set local enable_seqscan = off;
            select coalesce(guildops_v07.guild_uuid('g-no-such-guild')::text, 'null') as missing,
                   coalesce(guildops_v07.guild_uuid('00000000-0000-4000-8000-000000000000')::text, 'null') as no_uuid;
            rollback;
        """))
        row = next(r for r in rows if "missing" in r)
        self.assertEqual(row["missing"], "null")
        self.assertEqual(row["no_uuid"], "null")

    def test_slug_resolves_and_rls_still_applies(self):
        rows = _rows(_run(SLUG_SQL))
        row = next(r for r in rows if "demo" in r)
        self.assertEqual(row["demo"], "bbbbbbbb-0001-4000-8000-000000000099")
        self.assertEqual(row["zeus"], ZEUS_GUILD)
        self.assertEqual(row["by_uuid"], ZEUS_GUILD)
        self.assertEqual(row["missing"], "null")
        self.assertEqual(row["injected"], "null")
        # Resolving a slug does not reveal the guild's rows: without a session the zeus row stays hidden.
        self.assertEqual(int(row["zeus_visible_anon"]), 0)
