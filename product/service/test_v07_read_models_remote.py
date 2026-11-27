"""Live read-model and face_read tests. Skipped unless GUILDOPS_V07_LIVE=1.

Verifier applies product/db/v07/016–018 before this module. begin … rollback.
Synthetic names and amounts only.
"""

from __future__ import annotations

import json
import os
import unittest
from pathlib import Path

from product.service.store import ROOT, run_linked_sql

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"
SCHEMA_PATH = ROOT / "product" / "face" / "lib" / "contract" / "face_read.schema.json"

ZEUS = "bbbbbbbb-0001-4000-8000-000000000001"
MEMBER = "cccccccc-0001-4000-8000-000000000003"
OPERATOR = "cccccccc-0001-4000-8000-000000000001"
LORDS_MEMBER = "cccccccc-0001-4000-8000-000000000006"
ALPHA = "dddddddd-0001-4000-8000-000000000001"
TODAY = "2026-11-24"


def _run(sql: str) -> dict:
    return run_linked_sql(sql)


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


def _as_obj(value):
    if value is None:
        return None
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return json.loads(value)
    raise AssertionError(f"expected json object, got {type(value).__name__}")


def _json_type_ok(value, types: list[str]) -> bool:
    mapping = {
        "object": lambda v: isinstance(v, dict),
        "array": lambda v: isinstance(v, list),
        "string": lambda v: isinstance(v, str),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        "boolean": lambda v: isinstance(v, bool),
        "null": lambda v: v is None,
    }
    return any(mapping[t](value) for t in types if t in mapping)


def _validate_fallback(instance, spec: dict, root: dict, path: str = "$") -> list[str]:
    if "$ref" in spec:
        ref = spec["$ref"]
        if not ref.startswith("#/$defs/"):
            return [f"{path}: unresolved ref {ref}"]
        name = ref.rsplit("/", 1)[-1]
        return _validate_fallback(instance, root["$defs"][name], root, path)
    if "oneOf" in spec:
        for option in spec["oneOf"]:
            if not _validate_fallback(instance, option, root, path):
                return []
        return [f"{path}: oneOf failed"]
    types = spec.get("type")
    if types is not None:
        if not isinstance(types, list):
            types = [types]
        if not _json_type_ok(instance, types):
            return [f"{path}: type {types} got {type(instance).__name__}"]
    if instance is None:
        return []
    if "const" in spec and instance != spec["const"]:
        return [f"{path}: const {spec['const']}"]
    if "enum" in spec and instance not in spec["enum"]:
        return [f"{path}: enum {instance!r}"]
    if isinstance(instance, dict):
        for key in spec.get("required") or []:
            if key not in instance:
                return [f"{path}: missing {key}"]
        props = spec.get("properties") or {}
        if spec.get("additionalProperties") is False:
            extra = set(instance) - set(props)
            if extra:
                return [f"{path}: extra {sorted(extra)[0]}"]
        for key, val in instance.items():
            if key in props:
                errs = _validate_fallback(val, props[key], root, f"{path}.{key}")
                if errs:
                    return errs
    if isinstance(instance, list) and "items" in spec:
        if "maxItems" in spec and len(instance) > spec["maxItems"]:
            return [f"{path}: maxItems {spec['maxItems']}"]
        for i, val in enumerate(instance):
            errs = _validate_fallback(val, spec["items"], root, f"{path}[{i}]")
            if errs:
                return errs
    return []


def validate_face(payload: dict, schema: dict) -> None:
    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        Draft202012Validator = None
    if Draft202012Validator is not None:
        Draft202012Validator(schema).validate(payload)
        return
    errs = _validate_fallback(payload, schema, schema)
    if errs:
        raise AssertionError(errs[0])


def member_money_leaks(obj, path: str = "$") -> str | None:
    if isinstance(obj, dict):
        state = obj.get("state")
        if state is not None and state != "posted":
            if obj.get("amount_minor") is not None:
                return f"{path}: amount_minor on state={state}"
            if obj.get("share_minor") is not None:
                return f"{path}: share_minor on state={state}"
        for key, val in obj.items():
            found = member_money_leaks(val, f"{path}.{key}")
            if found:
                return found
    elif isinstance(obj, list):
        for i, val in enumerate(obj):
            found = member_money_leaks(val, f"{path}[{i}]")
            if found:
                return found
    return None


def got_flag(value) -> bool:
    if value is True or value == 1:
        return True
    text = str(value).strip().lower()
    return text in {"t", "true", "1"}


LIVE_SQL = f"""
begin;

create temp table p20a_probe (
  k text primary key,
  n bigint,
  flag boolean,
  detail text
) on commit drop;
create temp table p20a_inc_cd on commit drop as
  select character_id, day, attend_n, share_posted_minor, bank_delta_minor
  from guildops_v07.rm_character_day where false;
create temp table p20a_inc_gd on commit drop as
  select day, events_n, posted_minor, remainder_minor, bank_delta_minor
  from guildops_v07.rm_guild_day where false;
create temp table p20a_inc_pw on commit drop as
  select character_id, value, measured_at
  from guildops_v07.rm_character_power where false;
create temp table p20a_inc_bk on commit drop as
  select character_id, balance_minor
  from guildops_v07.rm_character_bank where false;

insert into p20a_probe (k, n, flag, detail)
select 'version_before', coalesce(v.version, 0), true, null
from (select 1) s
left join guildops_v07.rm_guild_version v
  on v.guild_id = '{ZEUS}';

insert into guildops_v07.events (id, guild_id, boss, happened_at) values
  (
    'eeeeeeee-0020-4000-8000-0000000000a1',
    '{ZEUS}',
    'synthetic-p20a-posted-boss',
    timestamptz '2026-11-24 12:00:00+09'
  ),
  (
    'eeeeeeee-0020-4000-8000-0000000000a2',
    '{ZEUS}',
    'synthetic-p20a-draft-boss',
    timestamptz '2026-11-24 13:00:00+09'
  );

insert into guildops_v07.participations (
  guild_id, event_id, character_id, status
) values
  (
    '{ZEUS}',
    'eeeeeeee-0020-4000-8000-0000000000a1',
    '{ALPHA}',
    'present'
  ),
  (
    '{ZEUS}',
    'eeeeeeee-0020-4000-8000-0000000000a2',
    '{ALPHA}',
    'present'
  );

insert into guildops_v07.settlement_runs (
  id, guild_id, event_id, status, method, budget_minor, remainder_minor, created_by
) values
  (
    '12121212-0020-4000-8000-0000000000a1',
    '{ZEUS}',
    'eeeeeeee-0020-4000-8000-0000000000a1',
    'posted',
    'equal_split',
    3301,
    1,
    '{OPERATOR}'
  ),
  (
    '12121212-0020-4000-8000-0000000000a2',
    '{ZEUS}',
    'eeeeeeee-0020-4000-8000-0000000000a2',
    'draft',
    'equal_split',
    9900,
    0,
    '{OPERATOR}'
  );

insert into guildops_v07.ledger_entries (
  guild_id, run_id, character_id, amount_minor, kind, created_at
) values
  (
    '{ZEUS}',
    '12121212-0020-4000-8000-0000000000a1',
    '{ALPHA}',
    3300,
    'credit',
    timestamptz '2026-11-24 12:05:00+09'
  ),
  (
    '{ZEUS}',
    '12121212-0020-4000-8000-0000000000a1',
    null,
    1,
    'remainder',
    timestamptz '2026-11-24 12:05:00+09'
  ),
  (
    '{ZEUS}',
    '12121212-0020-4000-8000-0000000000a1',
    '{ALPHA}',
    100,
    'adjustment',
    timestamptz '2026-11-24 12:06:00+09'
  );

insert into guildops_v07.combat_power_snapshots (
  guild_id, character_id, value, measured_at, source, confirmed_by
) values
  (
    '{ZEUS}',
    '{ALPHA}',
    1000,
    timestamptz '2026-11-20 12:00:00+09',
    'manual',
    '{OPERATOR}'
  ),
  (
    '{ZEUS}',
    '{ALPHA}',
    2345,
    timestamptz '2026-11-24 12:00:00+09',
    'manual',
    '{OPERATOR}'
  );

insert into guildops_v07.auctions (
  id, guild_id, event_id, item_name, start_minor, status,
  qty, unit_minor, rule, seed_hash, seed, closes_at, closed_at, created_by
) values
  (
    'abababab-0020-4000-8000-0000000000a1',
    '{ZEUS}',
    'eeeeeeee-0020-4000-8000-0000000000a1',
    'synthetic-p20a-open-item',
    1000,
    'open',
    1,
    100,
    'none',
    sha256('synthetic-p20a-open-seed'::bytea),
    'synthetic-p20a-open-seed'::bytea,
    timestamptz '2026-11-25 12:00:00+09',
    null,
    '{OPERATOR}'
  ),
  (
    'abababab-0020-4000-8000-0000000000a2',
    '{ZEUS}',
    'eeeeeeee-0020-4000-8000-0000000000a1',
    'synthetic-p20a-closed-item',
    1000,
    'closed',
    1,
    100,
    'none',
    sha256('synthetic-p20a-closed-seed'::bytea),
    'synthetic-p20a-closed-seed'::bytea,
    timestamptz '2026-11-24 11:00:00+09',
    timestamptz '2026-11-24 11:00:00+09',
    '{OPERATOR}'
  );

insert into guildops_v07.bids (
  guild_id, auction_id, character_id, min_minor, max_minor
) values
  (
    '{ZEUS}',
    'abababab-0020-4000-8000-0000000000a1',
    '{ALPHA}',
    1100,
    1500
  );

insert into guildops_v07.sheet_intakes (
  id, guild_id, workbook_hash, file_name, status, created_by, committed_at
) values
  (
    '12121212-0020-4000-8000-0000000000b1',
    '{ZEUS}',
    sha256('synthetic-p20a-book'::bytea),
    'synthetic-p20a-workbook',
    'committed',
    '{OPERATOR}',
    timestamptz '2026-11-24 10:00:00+09'
  );

insert into guildops_v07.sheet_tabs (
  guild_id, intake_id, tab_index, tab_name, area, proposed_area, cells, tab_hash, calc_role
) values
  (
    '{ZEUS}',
    '12121212-0020-4000-8000-0000000000b1',
    0,
    'synthetic-p20a-source',
    'source',
    'source',
    '[]'::jsonb,
    sha256('synthetic-p20a-source'::bytea),
    'input'
  ),
  (
    '{ZEUS}',
    '12121212-0020-4000-8000-0000000000b1',
    1,
    'synthetic-p20a-memo',
    'memo',
    'memo',
    '[]'::jsonb,
    sha256('synthetic-p20a-memo'::bytea),
    'none'
  ),
  (
    '{ZEUS}',
    '12121212-0020-4000-8000-0000000000b1',
    2,
    'synthetic-p20a-result',
    'bank',
    'bank',
    '[]'::jsonb,
    sha256('synthetic-p20a-result'::bytea),
    'result'
  );

insert into guildops_v07.validation_issues (guild_id, code, detail, status)
values ('{ZEUS}', 'synthetic-p20a-open', 'synthetic review', 'open');

insert into guildops_v07.sessions (user_id, token_hash, provider, expires_at)
values
  (
    '{MEMBER}',
    sha256('synthetic-p20a-member'::bytea),
    'invite',
    now() + interval '1 day'
  ),
  (
    '{LORDS_MEMBER}',
    sha256('synthetic-p20a-lords'::bytea),
    'invite',
    now() + interval '1 day'
  ),
  (
    '{OPERATOR}',
    sha256('synthetic-p20a-operator'::bytea),
    'invite',
    now() + interval '1 day'
  );

insert into p20a_inc_cd
select character_id, day, attend_n, share_posted_minor, bank_delta_minor
from guildops_v07.rm_character_day
where guild_id = '{ZEUS}';
insert into p20a_inc_gd
select day, events_n, posted_minor, remainder_minor, bank_delta_minor
from guildops_v07.rm_guild_day
where guild_id = '{ZEUS}';
insert into p20a_inc_pw
select character_id, value, measured_at
from guildops_v07.rm_character_power
where guild_id = '{ZEUS}';
insert into p20a_inc_bk
select character_id, balance_minor
from guildops_v07.rm_character_bank
where guild_id = '{ZEUS}';

insert into p20a_probe (k, n, flag, detail)
select 'version_after_writes', v.version, v.version > p.n, null
from guildops_v07.rm_guild_version v
join p20a_probe p on p.k = 'version_before'
where v.guild_id = '{ZEUS}';

do $$
declare
  g uuid := '{ZEUS}';
  mismatch text := null;
begin
  if not coalesce((select flag from p20a_probe where k = 'version_after_writes'), false) then
    raise exception 'version_not_bumped';
  end if;

  perform guildops_v07.rebuild_read_models(g);

  if exists (
    select 1 from (
      select character_id, day, attend_n, share_posted_minor, bank_delta_minor from p20a_inc_cd
      except
      select character_id, day, attend_n, share_posted_minor, bank_delta_minor
      from guildops_v07.rm_character_day where guild_id = g
    ) s
  ) or exists (
    select 1 from (
      select character_id, day, attend_n, share_posted_minor, bank_delta_minor
      from guildops_v07.rm_character_day where guild_id = g
      except
      select character_id, day, attend_n, share_posted_minor, bank_delta_minor from p20a_inc_cd
    ) s
  ) then
    mismatch := 'character_day';
  elsif exists (
    select 1 from (
      select day, events_n, posted_minor, remainder_minor, bank_delta_minor from p20a_inc_gd
      except
      select day, events_n, posted_minor, remainder_minor, bank_delta_minor
      from guildops_v07.rm_guild_day where guild_id = g
    ) s
  ) or exists (
    select 1 from (
      select day, events_n, posted_minor, remainder_minor, bank_delta_minor
      from guildops_v07.rm_guild_day where guild_id = g
      except
      select day, events_n, posted_minor, remainder_minor, bank_delta_minor from p20a_inc_gd
    ) s
  ) then
    mismatch := 'guild_day';
  elsif exists (
    select 1 from (
      select character_id, value, measured_at from p20a_inc_pw
      except
      select character_id, value, measured_at
      from guildops_v07.rm_character_power where guild_id = g
    ) s
  ) or exists (
    select 1 from (
      select character_id, value, measured_at
      from guildops_v07.rm_character_power where guild_id = g
      except
      select character_id, value, measured_at from p20a_inc_pw
    ) s
  ) then
    mismatch := 'character_power';
  elsif exists (
    select 1 from (
      select character_id, balance_minor from p20a_inc_bk
      except
      select character_id, balance_minor
      from guildops_v07.rm_character_bank where guild_id = g
    ) s
  ) or exists (
    select 1 from (
      select character_id, balance_minor
      from guildops_v07.rm_character_bank where guild_id = g
      except
      select character_id, balance_minor from p20a_inc_bk
    ) s
  ) then
    mismatch := 'character_bank';
  end if;

  if mismatch is not null then
    raise exception 'rollups_mismatch_%', mismatch;
  end if;
end $$;

insert into p20a_probe (k, n, flag, detail)
select 'version_after_rebuild', v.version, true, null
from guildops_v07.rm_guild_version v
where v.guild_id = '{ZEUS}';

grant all on table p20a_probe to guildops_app;
set local role guildops_app;

select
  p_before.n as version_after_rebuild,
  reads.member_home,
  reads.member_roster,
  reads.member_raids,
  reads.member_contribution,
  reads.member_source,
  reads.member_split,
  reads.member_sales,
  reads.member_ledger,
  reads.member_support,
  reads.member_checks,
  reads.member_warehouse,
  reads.member_memo,
  reads.operator_split,
  reads.demo_home,
  reads.zeus_nosess,
  reads.other_guild,
  reads.unknown_guild,
  reads.live_open,
  reads.live_closed,
  v2.version as version_after_read
from p20a_probe p_before
cross join lateral (
  select
    guildops_v07.face_read(
      sha256('synthetic-p20a-member'::bytea), 'g-zeus', 'home', null, '7d', '{TODAY}'::date
    ) as member_home,
    guildops_v07.face_read(
      sha256('synthetic-p20a-member'::bytea), 'g-zeus', 'guild', 'roster', '7d', '{TODAY}'::date
    ) as member_roster,
    guildops_v07.face_read(
      sha256('synthetic-p20a-member'::bytea), 'g-zeus', 'guild', 'raids', '7d', '{TODAY}'::date
    ) as member_raids,
    guildops_v07.face_read(
      sha256('synthetic-p20a-member'::bytea), 'g-zeus', 'guild', 'contribution', '7d', '{TODAY}'::date
    ) as member_contribution,
    guildops_v07.face_read(
      sha256('synthetic-p20a-member'::bytea), 'g-zeus', 'guild', 'source', '7d', '{TODAY}'::date
    ) as member_source,
    guildops_v07.face_read(
      sha256('synthetic-p20a-member'::bytea), 'g-zeus', 'bank', 'split', '7d', '{TODAY}'::date
    ) as member_split,
    guildops_v07.face_read(
      sha256('synthetic-p20a-member'::bytea), 'g-zeus', 'bank', 'sales', '7d', '{TODAY}'::date
    ) as member_sales,
    guildops_v07.face_read(
      sha256('synthetic-p20a-member'::bytea), 'g-zeus', 'bank', 'ledger', '7d', '{TODAY}'::date
    ) as member_ledger,
    guildops_v07.face_read(
      sha256('synthetic-p20a-member'::bytea), 'g-zeus', 'bank', 'support', '7d', '{TODAY}'::date
    ) as member_support,
    guildops_v07.face_read(
      sha256('synthetic-p20a-member'::bytea), 'g-zeus', 'bank', 'checks', '7d', '{TODAY}'::date
    ) as member_checks,
    guildops_v07.face_read(
      sha256('synthetic-p20a-member'::bytea), 'g-zeus', 'bank', 'warehouse', '7d', '{TODAY}'::date
    ) as member_warehouse,
    guildops_v07.face_read(
      sha256('synthetic-p20a-member'::bytea), 'g-zeus', 'memo', null, '7d', '{TODAY}'::date
    ) as member_memo,
    guildops_v07.face_read(
      sha256('synthetic-p20a-operator'::bytea), 'g-zeus', 'bank', 'split', '7d', '{TODAY}'::date
    ) as operator_split,
    guildops_v07.face_read(
      null, 'g-demo', 'home', null, '7d', '{TODAY}'::date
    ) as demo_home,
    guildops_v07.face_read(
      null, 'g-zeus', 'home', null, '7d', '{TODAY}'::date
    ) as zeus_nosess,
    guildops_v07.face_read(
      sha256('synthetic-p20a-lords'::bytea), 'g-zeus', 'home', null, '7d', '{TODAY}'::date
    ) as other_guild,
    guildops_v07.face_read(
      sha256('synthetic-p20a-member'::bytea), 'g-no-such-p20a', 'home', null, '7d', '{TODAY}'::date
    ) as unknown_guild,
    guildops_v07.auction_live(
      sha256('synthetic-p20a-member'::bytea),
      'g-zeus',
      'abababab-0020-4000-8000-0000000000a1'::uuid
    ) as live_open,
    guildops_v07.auction_live(
      sha256('synthetic-p20a-member'::bytea),
      'g-zeus',
      'abababab-0020-4000-8000-0000000000a2'::uuid
    ) as live_closed
) reads
cross join lateral (
  select v.version
  from guildops_v07.rm_guild_version v
  where v.guild_id = '{ZEUS}'
    and reads.member_home is not null
) v2
where p_before.k = 'version_after_rebuild';

rollback;
"""

FACE_KEYS = (
    "member_home",
    "member_roster",
    "member_raids",
    "member_contribution",
    "member_source",
    "member_split",
    "member_sales",
    "member_ledger",
    "member_support",
    "member_checks",
    "member_warehouse",
    "member_memo",
    "operator_split",
    "demo_home",
    "zeus_nosess",
    "other_guild",
    "unknown_guild",
)

MEMBER_KEYS = (
    "member_home",
    "member_roster",
    "member_raids",
    "member_contribution",
    "member_source",
    "member_split",
    "member_sales",
    "member_ledger",
    "member_support",
    "member_checks",
    "member_warehouse",
    "member_memo",
)


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07ReadModelsRemoteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        rows = _rows(_run(LIVE_SQL))
        if not rows:
            raise AssertionError("live query returned no row")
        cls.row = rows[0]
        cls.payloads = {key: _as_obj(cls.row.get(key)) for key in FACE_KEYS}
        cls.live_open = _as_obj(cls.row.get("live_open"))
        cls.live_closed = _as_obj(cls.row.get("live_closed"))

    def test_face_read_matches_contract_for_every_area(self):
        for key, payload in self.payloads.items():
            with self.subTest(key=key):
                self.assertIsInstance(payload, dict)
                validate_face(payload, self.schema)

    def test_member_payload_hides_unposted_amounts(self):
        for key in MEMBER_KEYS:
            with self.subTest(key=key):
                leak = member_money_leaks(self.payloads[key])
                self.assertIsNone(leak, leak)

    def test_auth_statuses(self):
        demo = self.payloads["demo_home"]
        self.assertTrue(demo.get("ok"))
        self.assertEqual(int(demo.get("status")), 200)
        self.assertEqual(demo.get("role"), "member")
        self.assertIsNotNone(demo.get("data"))

        nosess = self.payloads["zeus_nosess"]
        self.assertFalse(nosess.get("ok"))
        self.assertEqual(int(nosess.get("status")), 401)
        self.assertIsNone(nosess.get("data"))
        self.assertIsNone(nosess.get("guild"))

        other = self.payloads["other_guild"]
        self.assertFalse(other.get("ok"))
        self.assertEqual(int(other.get("status")), 404)  # v2: non-member gets 404 (D69, S16)
        self.assertIsNone(other.get("data"))

        unknown = self.payloads["unknown_guild"]
        self.assertFalse(unknown.get("ok"))
        self.assertEqual(int(unknown.get("status")), 404)
        self.assertIsNone(unknown.get("data"))

    def test_rollups_match_rebuild_and_version_stable_on_read(self):
        before = int(self.row["version_after_rebuild"])
        after = int(self.row["version_after_read"])
        self.assertEqual(after, before)
        self.assertGreater(before, 0)

    def test_auction_live_hides_seed_before_close(self):
        self.assertIsInstance(self.live_open, dict)
        self.assertNotIn("seed", self.live_open)
        self.assertIsInstance(self.live_closed, dict)
        self.assertIn("seed", self.live_closed)
        self.assertTrue(self.live_closed.get("seed"))


if __name__ == "__main__":
    unittest.main()
