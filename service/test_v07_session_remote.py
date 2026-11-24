"""Live session RLS checks against guildops_v07. Skipped unless GUILDOPS_V07_LIVE=1."""

from __future__ import annotations

import os
import unittest

from service.store import run_linked_sql

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"


def _rows(payload) -> list:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        rows = payload.get("rows")
        if isinstance(rows, list):
            return rows
    return []


def _run(sql: str) -> dict:
    return run_linked_sql(sql)


SESSION_RLS_SQL = """
begin;
insert into guildops_v07.users (id, display_name, is_admin)
  values ('cccccccc-0001-4000-8000-0000000000aa', 'synthetic-session-user', false)
  on conflict (id) do nothing;
insert into guildops_v07.memberships (user_id, guild_id, role)
  select 'cccccccc-0001-4000-8000-0000000000aa', id, 'member'
  from guildops_v07.guilds
  where name = 'synthetic-zeus-guild'
  on conflict (user_id, guild_id) do nothing;
insert into guildops_v07.sessions (user_id, token_hash, provider, expires_at)
  values (
    'cccccccc-0001-4000-8000-0000000000aa',
    sha256('synthetic-session-token'::bytea),
    'invite',
    now() + interval '1 day'
  )
  on conflict (token_hash) do nothing;
alter table guildops_v07.guilds force row level security;
alter table guildops_v07.characters force row level security;
select set_config('app.user_id', 'cccccccc-0001-4000-8000-0000000000aa', true);
select g.name as guild_name
from guildops_v07.guilds g
order by g.name;
select c.name as character_name, g.name as guild_name
from guildops_v07.characters c
join guildops_v07.guilds g on g.id = c.guild_id
order by g.name, c.name;
rollback;
"""


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07SessionRemoteTest(unittest.TestCase):
    def test_rls_returns_only_the_session_guild(self):
        payload = _run(SESSION_RLS_SQL)
        rows = _rows(payload)
        names = [row.get("guild_name") for row in rows if row.get("guild_name")]
        character_guilds = [row.get("guild_name") for row in rows if row.get("character_name")]
        visible = {name for name in names if name}
        self.assertIn("synthetic-zeus-guild", visible)
        self.assertNotIn("synthetic-lordsnine-guild", visible)
        self.assertNotIn("synthetic-hit2-guild", visible)
        for name in character_guilds:
            self.assertIn(name, {"synthetic-zeus-guild", "synthetic-demo-guild"})
        self.assertNotIn("synthetic-lordsnine-guild", character_guilds)


if __name__ == "__main__":
    unittest.main()
