"""Live auction-function tests against guildops_v07. Skipped unless GUILDOPS_V07_LIVE=1."""

from __future__ import annotations

import json
import os
import subprocess
import unittest

from product.service.store import ROOT, run_linked_sql

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"

GAME = "aaaaaaaa-0001-4000-8000-000000000001"
GUILD = "bbbbbbbb-0001-4000-8000-000000000001"
OPERATOR = "cccccccc-0001-4000-8000-000000000001"
MEMBER = "cccccccc-0001-4000-8000-000000000003"
EVENT = "eeeeeeee-0001-4000-8000-000000000001"
CHAR = {
    "A": "dddddddd-0001-4000-8000-000000000001",
    "B": "dddddddd-0001-4000-8000-000000000002",
    "C": "dddddddd-0001-4000-8000-000000000003",
    "A-alt": "dddddddd-0001-4000-8000-000000000010",
}
DRAW_SEED = "11" * 32
DEFAULT_BAL = 1_000_000_000


def _run(sql: str):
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


def _cid(name):
    if name is None:
        return None
    return CHAR.get(name, name)


def _sql_str(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def _load_vectors() -> list:
    script = (
        "import { VECTORS } from './product/face/lib/bids/vectors.mjs';"
        "process.stdout.write(JSON.stringify(VECTORS));"
    )
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)
    return json.loads(result.stdout)


def _js_decide(payload: dict) -> dict:
    script = (
        "import { decideAuction } from './product/face/lib/bids/rules.js';"
        "const v = JSON.parse(process.argv[1]);"
        "process.stdout.write(JSON.stringify(decideAuction(v)));"
    )
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script, json.dumps(payload, ensure_ascii=False)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)
    return json.loads(result.stdout)


def _mapped_payload(vector: dict, auction_id: str) -> dict:
    bids = []
    for row in vector.get("bids") or []:
        bids.append(
            {
                "c": _cid(row["c"]),
                "min": row["min"],
                "max": row["max"],
                "at": row.get("at"),
                "withdrawn": bool(row.get("withdrawn")),
            }
        )
    powers = {_cid(key): value for key, value in (vector.get("powers") or {}).items()}
    classes = {_cid(key): value for key, value in (vector.get("classes") or {}).items()}
    links = [[_cid(a), _cid(b)] for a, b in (vector.get("links") or [])]
    balances = {_cid(key): value for key, value in (vector.get("balances") or {}).items()}
    for row in bids:
        balances.setdefault(row["c"], DEFAULT_BAL)
    return {
        "startMinor": vector["startMinor"],
        "unit": vector["unit"],
        "qty": vector["qty"],
        "rule": vector.get("rule") or "none",
        "ruleClasses": vector.get("ruleClasses") or [],
        "bids": bids,
        "powers": powers,
        "classes": classes,
        "links": links,
        "balances": balances,
        "seedHex": DRAW_SEED,
        "auctionId": auction_id,
    }


def _setup_sql(vector: dict) -> str:
    parts = [
        "begin;",
        "create temp table ids (id uuid) on commit drop;",
        "create temp table run_ids (id uuid) on commit drop;",
        "grant all on table ids to guildops_app;",
        "insert into guildops_v07.game_classes (game_id, slug, name, role) values",
        f"  ({_sql_str(GAME)}, 'synthetic-healer', '힐러', 'healer'),",
        f"  ({_sql_str(GAME)}, 'synthetic-dealer', '딜러', 'dealer')",
        "on conflict (game_id, slug) do update set name = excluded.name, role = excluded.role;",
        "insert into guildops_v07.characters (id, game_id, guild_id, name, owner_user_id) values",
        f"  ({_sql_str(CHAR['A-alt'])}, {_sql_str(GAME)}, {_sql_str(GUILD)}, 'synthetic-zeus-alpha-alt', {_sql_str(MEMBER)})",
        "on conflict (id) do nothing;",
        # The balance B11 reads is the whole bank (062): start each vector from only its own ledger rows, whatever
        # other tests left on these synthetic characters. Rolled back with the rest.
        "delete from guildops_v07.ledger_entries where guild_id = "
        f"{_sql_str(GUILD)}::uuid and character_id in ({', '.join(_sql_str(v) + '::uuid' for v in CHAR.values())});",
        "insert into run_ids (id) values (gen_random_uuid());",
        "insert into guildops_v07.settlement_runs",
        "  (id, guild_id, event_id, status, method, budget_minor, remainder_minor, created_by)",
        "select id,",
        f"  {_sql_str(GUILD)}::uuid, {_sql_str(EVENT)}::uuid, 'posted', 'equal_split', 0, 0, {_sql_str(OPERATOR)}::uuid",
        "from run_ids;",
    ]
    for name, cid in CHAR.items():
        amount = (vector.get("balances") or {}).get(name, DEFAULT_BAL)
        parts.append(
            "insert into guildops_v07.ledger_entries "
            "(guild_id, run_id, character_id, amount_minor, kind) "
            f"select {_sql_str(GUILD)}::uuid, id, {_sql_str(cid)}::uuid, {int(amount)}, 'credit' from run_ids;"
        )
    for name, power in (vector.get("powers") or {}).items():
        parts.append(
            "insert into guildops_v07.combat_power_snapshots "
            "(guild_id, character_id, value, measured_at, source, confirmed_by) values ("
            f"{_sql_str(GUILD)}::uuid, {_sql_str(_cid(name))}::uuid, {int(power)}, now(), 'manual', {_sql_str(OPERATOR)}::uuid);"
        )
    for name, class_name in (vector.get("classes") or {}).items():
        parts.append(
            "update guildops_v07.characters set class_id = ("
            f"select id from guildops_v07.game_classes where game_id = {_sql_str(GAME)}::uuid "
            f"and name = {_sql_str(class_name)} limit 1"
            f") where id = {_sql_str(_cid(name))}::uuid;"
        )
    for pair in vector.get("links") or []:
        parts.append(
            "insert into guildops_v07.character_links (guild_id, main_id, alt_id, confirmed_by) values ("
            f"{_sql_str(GUILD)}::uuid, {_sql_str(_cid(pair[0]))}::uuid, {_sql_str(_cid(pair[1]))}::uuid, {_sql_str(OPERATOR)}::uuid);"
        )
    bid_ids = {row["c"] for row in (vector.get("bids") or [])}
    if "A-alt" in bid_ids:
        # 024: a confirmed roster is locked; the vector adds its participant while the roster is a draft.
        parts.append(f"update guildops_v07.events set roster_status = 'draft' where id = {_sql_str(EVENT)}::uuid;")
        parts.append(
            "insert into guildops_v07.participations (guild_id, event_id, character_id, status) values ("
            f"{_sql_str(GUILD)}::uuid, {_sql_str(EVENT)}::uuid, {_sql_str(CHAR['A-alt'])}::uuid, 'present')"
            " on conflict (event_id, character_id) do update set status = 'present';"
        )
    rule = vector.get("rule") or "none"
    classes = vector.get("ruleClasses") or []
    if classes:
        arr = "array[" + ",".join(_sql_str(item) for item in classes) + "]::text[]"
    else:
        arr = "'{}'::text[]"
    category = "스킬북" if rule == "combat_power" else "synthetic-cat"
    if rule == "class":
        parts.append(
            "insert into guildops_v07.item_category_rules (guild_id, category, rule, rule_classes) values ("
            f"{_sql_str(GUILD)}::uuid, 'synthetic-cat', 'class', {arr}"
            ") on conflict (guild_id, category) do update set rule = excluded.rule, rule_classes = excluded.rule_classes;"
        )
    parts.append(f"set local role guildops_app;")
    parts.append(f"select set_config('app.user_id', {_sql_str(OPERATOR)}, true);")
    parts.append(
        "insert into ids select guildops_v07.open_auction("
        f"{_sql_str(GUILD)}::uuid, {_sql_str(EVENT)}::uuid, null, 'synthetic-item', {_sql_str(category)}, "
        f"{int(vector.get('qty') or 1)}::int, {int(vector.get('startMinor') or 0)}::bigint, {_sql_str(OPERATOR)}::uuid);"
    )
    parts.append("reset role;")
    parts.append(
        "update guildops_v07.auctions set "
        f"seed = decode({_sql_str(DRAW_SEED)}, 'hex'), "
        f"seed_hash = extensions.digest(decode({_sql_str(DRAW_SEED)}, 'hex'), 'sha256'), "
        f"rule = {_sql_str(rule)}, rule_classes = {arr}, "
        f"qty = {int(vector.get('qty') or 1)}, "
        f"start_minor = {int(vector.get('startMinor') or 0)}, "
        f"unit_minor = {int(vector.get('unit') or 100)}, "
        "closes_at = now() + interval '1 day', status = 'open', closed_at = null "
        "where id = (select id from ids);"
    )
    return "\n".join(parts)


def _place_sql(vector: dict) -> str:
    lines = []
    for row in vector.get("bids") or []:
        lines.append("set local role guildops_app;")
        lines.append(f"select set_config('app.user_id', {_sql_str(OPERATOR)}, true);")
        lines.append(
            "select guildops_v07.place_bid("
            f"(select id from ids), {_sql_str(_cid(row['c']))}::uuid, "
            f"{int(row['min'])}::bigint, {int(row['max'])}::bigint, {_sql_str(OPERATOR)}::uuid);"
        )
        if row.get("at"):
            lines.append("reset role;")
            lines.append(
                "update guildops_v07.bids set placed_at = "
                f"{_sql_str(row['at'])}::timestamptz "
                f"where auction_id = (select id from ids) and character_id = {_sql_str(_cid(row['c']))}::uuid;"
            )
    return "\n".join(lines)


def _catch_place(token: str, min_v: int, max_v: int, character: str = "A") -> str:
    return f"""
set local role guildops_app;
select set_config('app.user_id', {_sql_str(OPERATOR)}, true);
do $$
declare
  v_id uuid;
begin
  select id into v_id from ids;
  perform guildops_v07.place_bid(
    v_id,
    {_sql_str(_cid(character))}::uuid,
    {int(min_v)}::bigint,
    {int(max_v)}::bigint,
    {_sql_str(OPERATOR)}::uuid
  );
  raise exception 'unexpected_success';
exception
  when others then
    if sqlerrm not like '%{token}%' then
      raise;
    end if;
end $$;
"""


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07AuctionsRemoteTest(unittest.TestCase):
    def test_vectors_match_js_winners_and_prices(self):
        for vector in _load_vectors():
            with self.subTest(vector["name"]):
                self._run_vector(vector)

    def _run_vector(self, vector: dict):
        kind = vector.get("kind") or "close"
        setup = _setup_sql(vector)
        if kind == "place":
            place = vector.get("place") or {}
            if vector.get("expectPlaceError") == "bid_not_eligible":
                body = (
                    setup
                    + "\n"
                    + _catch_place("bid_not_eligible", place.get("min", 2300), place.get("max", 3000), "A-alt")
                    + "\nselect 'ok' as probe;\nrollback;"
                )
                rows = _rows(_run(body))
                self.assertTrue(rows)
                return
            if vector.get("expectPlaceError"):
                token = vector["expectPlaceError"]
                extra = ""
                if token == "auction_closed":
                    extra = (
                        "set local role guildops_app;\n"
                        f"select set_config('app.user_id', {_sql_str(OPERATOR)}, true);\n"
                        f"select guildops_v07.close_auction((select id from ids), {_sql_str(OPERATOR)}::uuid);\n"
                    )
                body = (
                    setup
                    + "\n"
                    + extra
                    + _catch_place(token, place["min"], place["max"])
                    + "\nselect 'ok' as probe;\nrollback;"
                )
                rows = _rows(_run(body))
                self.assertTrue(rows)
                return
            body = (
                setup
                + "\nset local role guildops_app;\n"
                + f"select set_config('app.user_id', {_sql_str(OPERATOR)}, true);\n"
                + "select guildops_v07.place_bid("
                + f"(select id from ids), {_sql_str(CHAR['A'])}::uuid, "
                + f"{int(place['min'])}::bigint, {int(place['max'])}::bigint, {_sql_str(OPERATOR)}::uuid);\n"
                # Before close RLS hides other members' bids from the operator (by design);
                # read back what place_bid stored with the owner role.
                + "reset role;\n"
                + "select min_minor as min, max_minor as max from guildops_v07.bids "
                + "where auction_id = (select id from ids) and character_id = "
                + f"{_sql_str(CHAR['A'])}::uuid;\nrollback;"
            )
            rows = _rows(_run(body))
            self.assertTrue(rows)
            expect = vector.get("expectPlace") or {}
            bid = next(row for row in rows if "min" in row and "max" in row)
            self.assertEqual(int(bid["min"]), int(expect["min"]))
            self.assertEqual(int(bid["max"]), int(expect["max"]))
            return

        body = (
            setup
            + "\n"
            + _place_sql(vector)
            + "\nset local role guildops_app;\n"
            + f"select set_config('app.user_id', {_sql_str(OPERATOR)}, true);\n"
            + f"select guildops_v07.close_auction((select id from ids), {_sql_str(OPERATOR)}::uuid);\n"
        )
        if kind == "cancel":
            body += (
                f"select guildops_v07.cancel_auction_result("
                f"(select id from guildops_v07.auction_results where auction_id = (select id from ids) order by id limit 1), "
                f"{_sql_str((vector.get('cancel') or {}).get('reason') or 'synthetic-cancel')}, "
                f"{_sql_str(OPERATOR)}::uuid);\n"
            )
        body += (
            "select (select id::text from ids) as auction_id, "
            "r.character_id::text as c, r.price_minor as price, r.decided_by as decided_by, "
            "r.rank as rank, r.cancelled as cancelled, r.cancel_reason as cancel_reason, "
            "(select count(*)::int from guildops_v07.auction_results where auction_id = (select id from ids)) as n, "
            "(select count(*)::int from guildops_v07.audit_events where action = 'auction_result_cancel' "
            "and guild_id = r.guild_id) as notes, "
            # 042: who the close left out and why, read as the operator (app role, RLS on).
            "(select coalesce(json_agg(json_build_object('c', e.character_id::text, 'reason', e.reason) order by e.id), '[]'::json) "
            "from guildops_v07.auction_exclusions e where e.auction_id = (select id from ids)) as excluded "
            "from guildops_v07.auction_results r "
            "where r.auction_id = (select id from ids) "
            "order by r.rank;\nrollback;"
        )
        rows = _rows(_run(body))
        self.assertTrue(rows, vector["name"])
        auction_id = str(rows[0]["auction_id"])
        js = _js_decide(_mapped_payload(vector, auction_id))
        expected = js.get("winners") or []
        self.assertEqual(len(rows), len(expected), vector["name"])
        for got, want in zip(rows, expected):
            got_c = got.get("c")
            want_c = want.get("c")
            if got_c in ("", None) and want_c in ("", None):
                pass
            else:
                self.assertEqual(str(got_c), str(want_c), vector["name"])
            got_price = got.get("price")
            want_price = want.get("price")
            if got_price is None or want_price is None:
                self.assertEqual(got_price, want_price, vector["name"])
            else:
                self.assertEqual(int(got_price), int(want_price), vector["name"])
            self.assertEqual(str(got.get("decided_by")), str(want.get("decidedBy")), vector["name"])
        static = (vector.get("expect") or {}).get("winners") or []
        if static and static[0].get("among"):
            among = {_cid(item) for item in static[0]["among"]}
            self.assertIn(str(rows[0].get("c")), among)
            self.assertEqual(str(rows[0].get("decided_by")), "draw")
        got_excluded = rows[0].get("excluded")
        if isinstance(got_excluded, str):
            got_excluded = json.loads(got_excluded)
        self.assertEqual(
            sorted((str(row["c"]), row["reason"]) for row in got_excluded or []),
            sorted((str(row["c"]), row["reason"]) for row in js.get("excluded") or []),
            vector["name"],
        )
        if (vector.get("expect") or {}).get("excluded") is not None:
            self.assertEqual(
                sorted((_cid(row["c"]), row["reason"]) for row in vector["expect"]["excluded"]),
                sorted((str(row["c"]), row["reason"]) for row in got_excluded or []),
                vector["name"],
            )
        valid = [b for b in vector.get("bids") or [] if not b.get("withdrawn") and int(b["max"]) >= int(vector["startMinor"])]
        if valid:
            self.assertNotIn("no_bids", [str(row.get("decided_by")) for row in rows], vector["name"])
        if kind == "cancel":
            self.assertTrue(got_flag(rows[0].get("cancelled")))
            self.assertEqual(int(rows[0]["n"]), 1)
            self.assertGreaterEqual(int(rows[0]["notes"]), 1)

    def test_seed_not_selectable_before_close(self):
        sql = f"""
begin;
create temp table ids (id uuid) on commit drop;
grant all on table ids to guildops_app;
set local role guildops_app;
select set_config('app.user_id', {_sql_str(OPERATOR)}, true);
insert into ids select guildops_v07.open_auction(
  {_sql_str(GUILD)}::uuid, {_sql_str(EVENT)}::uuid, null, 'synthetic-seed-item', '장신구',
  1, 2000, {_sql_str(OPERATOR)}::uuid
);
do $$
declare
  denied boolean := false;
begin
  begin
    perform seed from guildops_v07.auctions where id = (select id from ids);
  exception
    when insufficient_privilege then
      denied := true;
  end;
  if not denied then
    raise exception 'seed_selectable';
  end if;
end $$;
select seed is null as seed_hidden
from guildops_v07.auctions_public
where id = (select id from ids);
rollback;
"""
        rows = _rows(_run(sql))
        self.assertTrue(rows)
        self.assertTrue(got_flag(rows[0].get("seed_hidden")))

    def test_member_sees_only_own_bid_before_close(self):
        sql = f"""
begin;
create temp table ids (id uuid) on commit drop;
grant all on table ids to guildops_app;
set local role guildops_app;
select set_config('app.user_id', {_sql_str(OPERATOR)}, true);
insert into ids select guildops_v07.open_auction(
  {_sql_str(GUILD)}::uuid, {_sql_str(EVENT)}::uuid, null, 'synthetic-seal-item', '장신구',
  1, 2000, {_sql_str(OPERATOR)}::uuid
);
select guildops_v07.place_bid((select id from ids), {_sql_str(CHAR['A'])}::uuid, 2500, 3200, {_sql_str(OPERATOR)}::uuid);
select guildops_v07.place_bid((select id from ids), {_sql_str(CHAR['B'])}::uuid, 2600, 3000, {_sql_str(OPERATOR)}::uuid);
select set_config('app.user_id', {_sql_str(MEMBER)}, true);
select
  (select count(*)::int from guildops_v07.bids where auction_id = (select id from ids)) as visible_n,
  (select character_id::text from guildops_v07.bids where auction_id = (select id from ids) limit 1) as visible_c,
  guildops_v07.auction_bid_count((select id from ids)) as counted;
rollback;
"""
        rows = _rows(_run(sql))
        self.assertTrue(rows)
        self.assertEqual(int(rows[0]["visible_n"]), 1)
        self.assertEqual(str(rows[0]["visible_c"]), CHAR["A"])
        self.assertEqual(int(rows[0]["counted"]), 2)

    def test_bid_after_close_is_auction_closed(self):
        sql = f"""
begin;
create temp table ids (id uuid) on commit drop;
grant all on table ids to guildops_app;
set local role guildops_app;
select set_config('app.user_id', {_sql_str(OPERATOR)}, true);
insert into ids select guildops_v07.open_auction(
  {_sql_str(GUILD)}::uuid, {_sql_str(EVENT)}::uuid, null, 'synthetic-closed-item', '장신구',
  1, 2000, {_sql_str(OPERATOR)}::uuid
);
select guildops_v07.close_auction((select id from ids), {_sql_str(OPERATOR)}::uuid);
do $$
begin
  perform guildops_v07.place_bid(
    (select id from ids), {_sql_str(CHAR['A'])}::uuid, 2300, 3000, {_sql_str(OPERATOR)}::uuid
  );
  raise exception 'unexpected_success';
exception
  when others then
    if sqlerrm not like '%auction_closed%' then
      raise;
    end if;
end $$;
select 'ok' as probe;
rollback;
"""
        rows = _rows(_run(sql))
        self.assertTrue(rows)

    def test_member_cannot_open_or_close_auction(self):
        sql = f"""
begin;
create temp table ids (id uuid) on commit drop;
grant all on table ids to guildops_app;
set local role guildops_app;
select set_config('app.user_id', {_sql_str(OPERATOR)}, true);
insert into ids select guildops_v07.open_auction(
  {_sql_str(GUILD)}::uuid, {_sql_str(EVENT)}::uuid, null, 'synthetic-op-item', '장신구',
  1, 2000, {_sql_str(OPERATOR)}::uuid
);
select set_config('app.user_id', {_sql_str(MEMBER)}, true);
do $$
begin
  perform guildops_v07.open_auction(
    {_sql_str(GUILD)}::uuid, {_sql_str(EVENT)}::uuid, null, 'synthetic-member-open', '장신구',
    1, 2000, {_sql_str(MEMBER)}::uuid
  );
  raise exception 'unexpected_success';
exception
  when others then
    if sqlerrm not like '%not_operator%' then
      raise;
    end if;
end $$;
do $$
begin
  perform guildops_v07.close_auction((select id from ids), {_sql_str(MEMBER)}::uuid);
  raise exception 'unexpected_success';
exception
  when others then
    if sqlerrm not like '%not_operator%' then
      raise;
    end if;
end $$;
select 'ok' as probe;
rollback;
"""
        rows = _rows(_run(sql))
        self.assertTrue(rows)

    # D99 (062, min 2026-12-02 "B11 필수"): every award, the priority award too, is paid from the winner's guild bank.
    def _close_with_ledger(self, vector: dict, then: str = "") -> list:
        body = (
            _setup_sql(vector)
            + "\n"
            + _place_sql(vector)
            + "\nset local role guildops_app;\n"
            + f"select set_config('app.user_id', {_sql_str(OPERATOR)}, true);\n"
            + f"select guildops_v07.close_auction((select id from ids), {_sql_str(OPERATOR)}::uuid);\n"
            + then
            + "reset role;\n"
            + "select "
            + "(select coalesce(json_agg(json_build_object('c', r.character_id::text, 'price', r.price_minor, "
            + "'decided_by', r.decided_by, 'paid', r.paid_from_bank) order by r.rank), '[]'::json) "
            + "from guildops_v07.auction_results r where r.auction_id = (select id from ids)) as results, "
            + "(select coalesce(json_agg(json_build_object('c', le.character_id::text, 'amount', le.amount_minor, "
            + "'kind', le.kind) order by le.id), '[]'::json) "
            + "from guildops_v07.ledger_entries le join guildops_v07.auction_results r on r.id = le.auction_result_id "
            + "where r.auction_id = (select id from ids)) as charges, "
            + "(select coalesce(json_object_agg(c.name, guildops_v07.personal_balance(c.guild_id, c.id)), '{}'::json) "
            + f"from guildops_v07.characters c where c.id in ({', '.join(_sql_str(v) for v in CHAR.values())})) as balances, "
            + "(select coalesce(json_agg(json_build_object('c', e.character_id::text, 'reason', e.reason) order by e.id), '[]'::json) "
            + "from guildops_v07.auction_exclusions e where e.auction_id = (select id from ids)) as excluded;\n"
            + "rollback;"
        )
        rows = _rows(_run(body))
        self.assertTrue(rows)
        row = rows[0]
        return [json.loads(row[k]) if isinstance(row[k], str) else row[k] for k in ("results", "charges", "excluded")]

    def _vector(self, name: str) -> dict:
        return next(v for v in _load_vectors() if v["name"] == name)

    def test_priority_short_winner_skipped_and_only_the_real_winner_pays(self):
        results, charges, excluded = self._close_with_ledger(self._vector("D99 priority winner short → next power who can pay"))
        self.assertEqual(
            [(r["c"], int(r["price"]), r["decided_by"], got_flag(r["paid"])) for r in results],
            [(CHAR["B"], 2000, "fallback_power", True)],
        )
        self.assertEqual([(e["c"], e["reason"]) for e in excluded], [(CHAR["A"], "balance_short_power")])
        self.assertEqual([(c["c"], int(c["amount"]), c["kind"]) for c in charges], [(CHAR["B"], -2000, "auction_payment")])

    def test_priority_nobody_can_pay_is_no_payable_and_charges_nobody(self):
        results, charges, excluded = self._close_with_ledger(
            self._vector("D99 priority nobody with power can pay → no_payable (no-power bidder stays out)")
        )
        self.assertEqual([(r["c"], r["decided_by"], got_flag(r["paid"])) for r in results], [(None, "no_payable", False)])
        self.assertEqual(charges, [])
        self.assertEqual(
            sorted((e["c"], e["reason"]) for e in excluded),
            sorted([(CHAR["C"], "no_power"), (CHAR["A"], "balance_short_power"), (CHAR["B"], "balance_short_power")]),
        )

    def test_ordinary_award_keeps_b11_and_charges_the_own_price(self):
        results, charges, _ = self._close_with_ledger(self._vector("B11 balance fallback"))
        self.assertEqual([(r["c"], int(r["price"]), r["decided_by"]) for r in results], [(CHAR["B"], 2600, "fallback_balance")])
        self.assertEqual([(c["c"], int(c["amount"]), c["kind"]) for c in charges], [(CHAR["B"], -2600, "auction_payment")])

    def test_cancel_gives_the_price_back_once(self):
        vector = self._vector("D99 priority winner whose balance equals the start price wins")
        cancel = (
            "select guildops_v07.cancel_auction_result("
            "(select id from guildops_v07.auction_results where auction_id = (select id from ids) order by id limit 1), "
            f"'synthetic-cancel', {_sql_str(OPERATOR)}::uuid);\n"
        )
        results, charges, _ = self._close_with_ledger(vector, then=cancel + cancel)
        self.assertEqual([(r["c"], r["decided_by"]) for r in results], [(CHAR["A"], "priority_power")])
        self.assertEqual(
            [(c["c"], int(c["amount"]), c["kind"]) for c in charges],
            [(CHAR["A"], -2000, "auction_payment"), (CHAR["A"], 2000, "auction_refund")],
        )

    def test_one_balance_can_not_pay_two_awards(self):
        # B wins the first ordinary auction at 2600 out of 3000; a second 2000 auction then finds 400 and no sale.
        vector = dict(self._vector("B11 balance fallback"))
        vector["balances"] = {"A": 1000, "B": 3000}
        second = (
            "insert into ids select guildops_v07.open_auction("
            f"{_sql_str(GUILD)}::uuid, {_sql_str(EVENT)}::uuid, null, 'synthetic-item-2', 'synthetic-cat', 1, 2000, "
            f"{_sql_str(OPERATOR)}::uuid);\n"
            "create temp table second_id on commit drop as select id from ids where id <> "
            "(select a.id from guildops_v07.auctions a join ids on ids.id = a.id where a.closed_at is not null);\n"
            f"select guildops_v07.place_bid((select id from second_id), {_sql_str(CHAR['B'])}::uuid, 2000, 2500, {_sql_str(OPERATOR)}::uuid);\n"
            f"select guildops_v07.close_auction((select id from second_id), {_sql_str(OPERATOR)}::uuid);\n"
            "delete from ids where id in (select id from second_id);\n"
            "reset role;\n"
            "create temp table second_result on commit drop as "
            "select decided_by, character_id from guildops_v07.auction_results where auction_id = (select id from second_id);\n"
            "grant select on second_result to guildops_app;\n"
            "set local role guildops_app;\n"
        )
        body = (
            _setup_sql(vector)
            + "\n"
            + _place_sql(vector)
            + "\nset local role guildops_app;\n"
            + f"select set_config('app.user_id', {_sql_str(OPERATOR)}, true);\n"
            + f"select guildops_v07.close_auction((select id from ids), {_sql_str(OPERATOR)}::uuid);\n"
            + second
            + "reset role;\n"
            + "select (select decided_by from second_result) as second_decided, "
            + f"guildops_v07.personal_balance({_sql_str(GUILD)}::uuid, {_sql_str(CHAR['B'])}::uuid) as b_balance;\n"
            + "rollback;"
        )
        rows = _rows(_run(body))
        self.assertTrue(rows)
        self.assertEqual(rows[0]["second_decided"], "no_payable")
        self.assertEqual(int(rows[0]["b_balance"]), 400)


def got_flag(value) -> bool:
    if value is True or value == 1:
        return True
    text = str(value).strip().lower()
    return text in {"t", "true", "1"}


if __name__ == "__main__":
    unittest.main()
