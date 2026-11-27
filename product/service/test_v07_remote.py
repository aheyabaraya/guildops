"""Live constraint tests against guildops_v07. Skipped unless GUILDOPS_V07_LIVE=1."""

from __future__ import annotations

import os
import unittest

from product.service.store import run_linked_sql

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


CROSS_GUILD_SQL = """
begin;
do $$
declare
  guild_a uuid;
  event_a uuid;
  char_b uuid;
begin
  select id into strict guild_a from guildops_v07.guilds
    where name = 'synthetic-zeus-guild';
  select id into strict event_a from guildops_v07.events
    where guild_id = guild_a limit 1;
  select c.id into strict char_b
    from guildops_v07.characters c
    join guildops_v07.guilds g on g.id = c.guild_id
    where g.name = 'synthetic-lordsnine-guild'
    limit 1;
  insert into guildops_v07.participations (guild_id, event_id, character_id, status)
    values (guild_a, event_a, char_b, 'present');
  raise exception 'cross_guild_participation_accepted';
exception
  when foreign_key_violation then
    null;
end $$;
rollback;
"""

CROSS_GAME_SQL = """
begin;
do $$
declare
  lords_game uuid;
  zeus_guild uuid;
begin
  select id into strict lords_game from guildops_v07.games where slug = 'lordsnine';
  select id into strict zeus_guild from guildops_v07.guilds
    where name = 'synthetic-zeus-guild';
  insert into guildops_v07.characters (game_id, guild_id, name)
    values (lords_game, zeus_guild, 'synthetic-mixed-character');
  raise exception 'cross_game_character_accepted';
exception
  when foreign_key_violation then
    null;
end $$;
rollback;
"""

NEGATIVE_TOKENS_SQL = """
begin;
do $$
begin
  insert into guildops_v07.model_usage_logs (
    feature, backend, model, input_tokens, output_tokens, ok
  ) values (
    'other', 'claude_cli', 'synthetic-model', -1, 0, true
  );
  raise exception 'negative_tokens_accepted';
exception
  when check_violation then
    null;
end $$;
rollback;
"""

SEED_SQL = """
select g.name as guild_name, count(c.id)::int as character_count
from guildops_v07.guilds g
join guildops_v07.characters c on c.guild_id = g.id
group by g.id, g.name
order by g.name;
"""


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07RemoteTest(unittest.TestCase):
    def test_cross_guild_participation_fails(self):
        _run(CROSS_GUILD_SQL)

    def test_cross_game_character_fails(self):
        _run(CROSS_GAME_SQL)

    def test_negative_model_usage_tokens_fail(self):
        _run(NEGATIVE_TOKENS_SQL)

    def test_seed_has_three_guilds_with_three_characters(self):
        rows = _rows(_run(SEED_SQL))
        core = [row for row in rows if row.get("guild_name") != "synthetic-demo-guild"]
        self.assertEqual(len(core), 3, rows)
        names = {row["guild_name"] for row in core}
        self.assertEqual(
            names,
            {
                "synthetic-zeus-guild",
                "synthetic-lordsnine-guild",
                "synthetic-hit2-guild",
            },
        )
        for row in core:
            self.assertEqual(int(row["character_count"]), 3, row)
            self.assertTrue(str(row["guild_name"]).startswith("synthetic-"))


if __name__ == "__main__":
    unittest.main()
