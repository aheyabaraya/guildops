"""Live hardening checks against guildops_v07. Skipped unless GUILDOPS_V07_LIVE=1.

Verifier applies product/db/v07/019 before this module. begin … rollback.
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
EVENT = "eeeeeeee-0001-4000-8000-000000000001"
OPERATOR = "cccccccc-0001-4000-8000-000000000001"
MEMBER = "cccccccc-0001-4000-8000-000000000003"
LORDS_MEMBER = "cccccccc-0001-4000-8000-000000000006"
CHAR_A = "dddddddd-0001-4000-8000-000000000001"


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


PROBE = """
create temp table p21a_probe (k text, v text) on commit drop;
grant insert, select on p21a_probe to guildops_app;
"""


INSERT_SESSION_SQL = f"""
begin;
{PROBE}
set local role guildops_app;
select set_config('app.user_id', '{MEMBER}', true);
do $$
begin
  begin
    perform guildops_v07.insert_session(
      '{MEMBER}'::uuid,
      sha256('synthetic-p21a-insert-session'::bytea),
      'invite',
      now() + interval '1 day'
    );
    insert into p21a_probe values ('insert_session', 'allowed');
  exception
    when insufficient_privilege then
      insert into p21a_probe values ('insert_session', 'denied');
    when others then
      insert into p21a_probe values ('insert_session', sqlerrm);
  end;
end $$;
select k, v from p21a_probe;
rollback;
"""

REDEEM_SQL = f"""
begin;
{PROBE}
insert into guildops_v07.invites (
  guild_id, created_by, code_hash, role, expires_at
) values (
  '{ZEUS}'::uuid,
  '{OPERATOR}'::uuid,
  sha256('synthetic-p21a-invite-once'::bytea),
  'member',
  now() + interval '1 day'
);
insert into guildops_v07.auth_attempts (ip_hash, kind, ok)
select sha256('synthetic-p21a-ip-rl'::bytea), 'redeem', false
from generate_series(1, 10);
set local role guildops_app;
do $$
declare
  v_slug text;
  v_user uuid;
begin
  select guild_slug, user_id into v_slug, v_user
  from guildops_v07.redeem_invite_create_session(
    sha256('synthetic-p21a-invite-once'::bytea),
    sha256('synthetic-p21a-sess-a'::bytea),
    now() + interval '14 days',
    sha256('synthetic-p21a-ip-ok'::bytea)
  );
  insert into p21a_probe values (
    'first', coalesce(v_slug, '') || ':' || coalesce(v_user::text, '')
  );
  begin
    perform guildops_v07.redeem_invite_create_session(
      sha256('synthetic-p21a-invite-once'::bytea),
      sha256('synthetic-p21a-sess-b'::bytea),
      now() + interval '14 days',
      sha256('synthetic-p21a-ip-ok'::bytea)
    );
    insert into p21a_probe values ('second', 'allowed');
  exception
    when others then
      insert into p21a_probe values ('second', sqlerrm);
  end;
  begin
    perform guildops_v07.redeem_invite_create_session(
      sha256('synthetic-p21a-invite-missing'::bytea),
      sha256('synthetic-p21a-sess-c'::bytea),
      now() + interval '14 days',
      sha256('synthetic-p21a-ip-rl'::bytea)
    );
    insert into p21a_probe values ('eleventh', 'allowed');
  exception
    when others then
      insert into p21a_probe values ('eleventh', sqlerrm);
  end;
end $$;
select k, v from p21a_probe;
rollback;
"""

REVOKE_SQL = f"""
begin;
{PROBE}
insert into guildops_v07.sessions (
  id, user_id, token_hash, provider, expires_at, last_seen_at
) values
  (
    'aaaaaaaa-0021-4000-8000-0000000000a1',
    '{MEMBER}'::uuid,
    sha256('synthetic-p21a-sess-member'::bytea),
    'invite',
    now() + interval '1 day',
    now()
  ),
  (
    'aaaaaaaa-0021-4000-8000-0000000000a2',
    '{OPERATOR}'::uuid,
    sha256('synthetic-p21a-sess-operator'::bytea),
    'invite',
    now() + interval '1 day',
    now()
  );
set local role guildops_app;
select set_config('app.user_id', '{MEMBER}', true);
select guildops_v07.revoke_session('aaaaaaaa-0021-4000-8000-0000000000a2'::uuid);
reset role;
insert into p21a_probe
select 'other_revoked',
  case when revoked_at is null then 'intact' else 'revoked' end
from guildops_v07.sessions
where id = 'aaaaaaaa-0021-4000-8000-0000000000a2';
select k, v from p21a_probe;
rollback;
"""

FIND_SQL = f"""
begin;
{PROBE}
insert into guildops_v07.sessions (
  user_id, token_hash, provider, expires_at, last_seen_at
) values
  (
    '{MEMBER}'::uuid,
    sha256('synthetic-p21a-expired'::bytea),
    'invite',
    now() - interval '1 day',
    now()
  ),
  (
    '{MEMBER}'::uuid,
    sha256('synthetic-p21a-idle'::bytea),
    'invite',
    now() + interval '1 day',
    now() - interval '8 days'
  ),
  (
    '{MEMBER}'::uuid,
    sha256('synthetic-p21a-live'::bytea),
    'invite',
    now() + interval '1 day',
    now()
  );
set local role guildops_app;
insert into p21a_probe
select 'expired', count(*)::text
from guildops_v07.find_session(sha256('synthetic-p21a-expired'::bytea));
insert into p21a_probe
select 'idle', count(*)::text
from guildops_v07.find_session(sha256('synthetic-p21a-idle'::bytea));
insert into p21a_probe
select 'live', count(*)::text
from guildops_v07.find_session(sha256('synthetic-p21a-live'::bytea));
select k, v from p21a_probe;
rollback;
"""

INVITE_ROLE_SQL = f"""
begin;
{PROBE}
set local role guildops_app;
select set_config('app.user_id', '{OPERATOR}', true);
do $$
begin
  begin
    perform guildops_v07.create_invite(
      '{ZEUS}'::uuid,
      '{OPERATOR}'::uuid,
      sha256('synthetic-p21a-approver-invite'::bytea),
      'approver',
      now() + interval '1 day',
      null
    );
    insert into p21a_probe values ('operator_approver', 'allowed');
  exception
    when others then
      insert into p21a_probe values ('operator_approver', sqlerrm);
  end;
end $$;
reset role;
update guildops_v07.users set is_admin = true where id = '{OPERATOR}'::uuid;
set local role guildops_app;
select set_config('app.user_id', '{OPERATOR}', true);
do $$
begin
  begin
    perform guildops_v07.create_invite(
      '{ZEUS}'::uuid,
      '{OPERATOR}'::uuid,
      sha256('synthetic-p21a-admin-approver'::bytea),
      'approver',
      now() + interval '1 day',
      null
    );
    insert into p21a_probe values ('admin_approver', 'ok');
  exception
    when others then
      insert into p21a_probe values ('admin_approver', sqlerrm);
  end;
end $$;
select k, v from p21a_probe;
rollback;
"""

ACTOR_SQL = f"""
begin;
{PROBE}
insert into guildops_v07.auctions (
  id, guild_id, event_id, item_name, start_minor, status, qty, unit_minor,
  closes_at, rule, created_by
) values (
  'abababab-0021-4000-8000-0000000000a1',
  '{ZEUS}'::uuid,
  '{EVENT}'::uuid,
  'synthetic-p21a-item',
  0,
  'open',
  1,
  100,
  now() + interval '1 day',
  'none',
  '{OPERATOR}'::uuid
);
set local role guildops_app;
select set_config('app.user_id', '{MEMBER}', true);
do $$
begin
  begin
    perform guildops_v07.place_bid(
      'abababab-0021-4000-8000-0000000000a1'::uuid,
      '{CHAR_A}'::uuid,
      100,
      200,
      '{OPERATOR}'::uuid
    );
    insert into p21a_probe values ('place_bid', 'allowed');
  exception
    when others then
      insert into p21a_probe values ('place_bid', sqlerrm);
  end;
  begin
    perform guildops_v07.close_auction(
      'abababab-0021-4000-8000-0000000000a1'::uuid,
      '{OPERATOR}'::uuid
    );
    insert into p21a_probe values ('close_auction', 'allowed');
  exception
    when others then
      insert into p21a_probe values ('close_auction', sqlerrm);
  end;
end $$;
select k, v from p21a_probe;
rollback;
"""

OWNER_FACE_SQL = """
begin;
create temp table p21a_probe (k text, v text) on commit drop;
do $$
begin
  begin
    perform guildops_v07.face_read(null, 'g-zeus', 'home', null, '7d');
    insert into p21a_probe values ('owner_face_read', 'allowed');
  exception
    when others then
      insert into p21a_probe values ('owner_face_read', sqlerrm);
  end;
end $$;
select k, v from p21a_probe;
rollback;
"""

FACE_AUTH_SQL = f"""
begin;
insert into guildops_v07.sessions (
  user_id, token_hash, provider, expires_at, last_seen_at
) values
  (
    '{MEMBER}'::uuid,
    sha256('synthetic-p21a-face-member'::bytea),
    'invite',
    now() + interval '1 day',
    now()
  ),
  (
    '{LORDS_MEMBER}'::uuid,
    sha256('synthetic-p21a-face-lords'::bytea),
    'invite',
    now() + interval '1 day',
    now()
  );
set local role guildops_app;
select
  guildops_v07.face_read(null, 'g-no-such-p21a', 'home', null, '7d') as nosess_unknown,
  guildops_v07.face_read(null, 'g-zeus', 'home', null, '7d') as nosess_zeus,
  guildops_v07.face_read(
    sha256('synthetic-p21a-face-lords'::bytea), 'g-zeus', 'home', null, '7d'
  ) as other_guild,
  guildops_v07.face_read(
    sha256('synthetic-p21a-face-member'::bytea), 'g-no-such-p21a', 'home', null, '7d'
  ) as unknown_slug;
rollback;
"""

STAFF_SQL = f"""
begin;
insert into guildops_v07.sessions (
  user_id, token_hash, provider, expires_at, last_seen_at
) values
  (
    '{MEMBER}'::uuid,
    sha256('synthetic-p21a-staff-member'::bytea),
    'invite',
    now() + interval '1 day',
    now()
  ),
  (
    '{OPERATOR}'::uuid,
    sha256('synthetic-p21a-staff-op'::bytea),
    'invite',
    now() + interval '1 day',
    now()
  );
insert into guildops_v07.settlement_runs (
  guild_id, event_id, status, method, budget_minor, remainder_minor, created_by
) values (
  '{ZEUS}'::uuid,
  '{EVENT}'::uuid,
  'draft',
  'equal_split',
  1000,
  1,
  '{OPERATOR}'::uuid
);
set local role guildops_app;
select
  guildops_v07.face_read(
    sha256('synthetic-p21a-staff-op'::bytea), 'g-zeus', 'home', null, '7d'
  ) as operator_home,
  guildops_v07.face_read(
    sha256('synthetic-p21a-staff-member'::bytea), 'g-zeus', 'home', null, '7d'
  ) as member_home;
rollback;
"""


def _probe_map(rows: list) -> dict[str, str]:
    return {row["k"]: str(row["v"]) for row in rows if "k" in row}


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07HardeningRemoteTest(unittest.TestCase):
    def test_app_cannot_call_insert_session(self):
        got = _probe_map(_rows(_run(INSERT_SESSION_SQL)))
        self.assertEqual(got.get("insert_session"), "denied", got)

    def test_redeem_refuses_second_use_and_rate_limit(self):
        got = _probe_map(_rows(_run(REDEEM_SQL)))
        self.assertTrue(got.get("first", "").startswith("g-zeus:"), got)
        self.assertIn("invite_used", got.get("second", ""), got)
        self.assertIn("rate_limited", got.get("eleventh", ""), got)

    def test_revoke_session_refuses_other_user(self):
        got = _probe_map(_rows(_run(REVOKE_SQL)))
        self.assertEqual(got.get("other_revoked"), "intact", got)

    def test_find_session_hides_expired_and_idle(self):
        got = _probe_map(_rows(_run(FIND_SQL)))
        self.assertEqual(got.get("expired"), "0", got)
        self.assertEqual(got.get("idle"), "0", got)
        self.assertEqual(got.get("live"), "1", got)

    def test_operator_cannot_create_approver_invite_admin_can(self):
        got = _probe_map(_rows(_run(INVITE_ROLE_SQL)))
        self.assertIn("invite_role_forbidden", got.get("operator_approver", ""), got)
        self.assertEqual(got.get("admin_approver"), "ok", got)

    def test_auction_actor_mismatch(self):
        got = _probe_map(_rows(_run(ACTOR_SQL)))
        self.assertIn("actor_mismatch", got.get("place_bid", ""), got)
        self.assertIn("actor_mismatch", got.get("close_auction", ""), got)

    def test_face_read_owner_role_refused(self):
        got = _probe_map(_rows(_run(OWNER_FACE_SQL)))
        self.assertIn("app_role_required", got.get("owner_face_read", ""), got)

    def test_face_read_auth_is_401_or_404(self):
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        rows = _rows(_run(FACE_AUTH_SQL))
        self.assertTrue(rows)
        row = rows[0]
        nosess_unknown = _as_obj(row.get("nosess_unknown"))
        nosess_zeus = _as_obj(row.get("nosess_zeus"))
        other = _as_obj(row.get("other_guild"))
        unknown = _as_obj(row.get("unknown_slug"))
        self.assertEqual(int(nosess_unknown.get("status")), 401)
        self.assertFalse(nosess_unknown.get("ok"))
        self.assertEqual(int(nosess_zeus.get("status")), 401)
        self.assertFalse(nosess_zeus.get("ok"))
        self.assertEqual(int(other.get("status")), 404)
        self.assertFalse(other.get("ok"))
        self.assertEqual(int(unknown.get("status")), 404)
        self.assertFalse(unknown.get("ok"))
        for payload in (nosess_unknown, nosess_zeus, other, unknown):
            self.assertNotEqual(int(payload.get("status")), 403)
            self.assertIsNone(payload.get("staff"))
            validate_face(payload, schema)

    def test_staff_block_matches_v2_contract(self):
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        rows = _rows(_run(STAFF_SQL))
        self.assertTrue(rows)
        row = rows[0]
        operator = _as_obj(row.get("operator_home"))
        member = _as_obj(row.get("member_home"))
        validate_face(operator, schema)
        validate_face(member, schema)
        self.assertEqual(operator.get("v"), 2)
        self.assertEqual(member.get("v"), 2)
        self.assertIsInstance(operator.get("staff"), dict)
        self.assertEqual(operator["staff"].get("split_method_default"), "equal_split")
        runs = operator["staff"].get("pending_runs")
        self.assertIsInstance(runs, list)
        self.assertGreaterEqual(len(runs), 1)
        self.assertTrue(any(item.get("created_by_me") for item in runs))
        self.assertTrue(all("author_name" in item for item in runs))
        self.assertTrue(
            any(
                item.get("created_by_me") and item.get("author_name") == "synthetic-zeus-bravo"
                for item in runs
            ),
            runs,
        )
        self.assertIsNone(member.get("staff"))
        self.assertNotIn("pending_runs", member)


if __name__ == "__main__":
    unittest.main()
