"""UI-16 temp images (029) run for real: save, read, expiry, attach, purge. Synthetic seed (003).

Needs a database with product/db/v07 applied (linked project or GUILDOPS_V07_LOCAL_DSN). Every
scenario rolls back. The PNG-shaped bytes are a synthetic 8-byte header, never a real screenshot.
"""

from __future__ import annotations

import os
import unittest

from product.service.store import run_linked_sql

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"

GUILD = "bbbbbbbb-0001-4000-8000-000000000001"
OPERATOR = "cccccccc-0001-4000-8000-000000000001"
APPROVER = "cccccccc-0001-4000-8000-000000000002"
MEMBER = "cccccccc-0001-4000-8000-000000000003"
EVENT = "eeeeeeee-0009-4000-8000-000000000001"
AUCTION = "aaaaaaaa-0009-4000-8000-000000000001"
PNG = r"'\x89504e470d0a1a0a'::bytea"


def _as(user: str) -> str:
    return f"set local role guildops_app;\nselect set_config('app.user_id', '{user}', true);\n"


def _expect(token: str, statement: str) -> str:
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


def _scenario(body: str) -> list:
    payload = run_linked_sql("begin;\n" + body + "\nselect 'ok' as probe;\nrollback;")
    return payload.get("rows", []) if isinstance(payload, dict) else payload


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07ImagesRemoteTest(unittest.TestCase):
    def test_operator_saves_and_reads_raid_evidence_members_cannot(self):
        rows = _scenario(
            _as(OPERATOR)
            + f"create temp table img on commit drop as select guildops_v07.save_temp_image('g-zeus', '{OPERATOR}', 'raid_evidence', 'image/png', {PNG}) as id;\n"
            + f"do $$ begin if (select count(*) from guildops_v07.read_temp_image((select id from img), '{OPERATOR}')) <> 1 then raise exception 'operator_cannot_read'; end if; end $$;\n"
            + _as(MEMBER)
            + f"do $$ begin if (select count(*) from guildops_v07.read_temp_image((select id from img), '{MEMBER}')) <> 0 then raise exception 'member_reads_evidence'; end if; end $$;\n"
            + _as(APPROVER)
            + f"do $$ begin if (select count(*) from guildops_v07.read_temp_image((select id from img), '{APPROVER}')) <> 1 then raise exception 'approver_cannot_read'; end if; end $$;\n"
            + _as(MEMBER)
            + _expect("not_operator", f"perform guildops_v07.save_temp_image('g-zeus', '{MEMBER}', 'raid_evidence', 'image/png', {PNG})")
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_expired_image_reads_nothing_and_purge_deletes_only_expired(self):
        rows = _scenario(
            _as(OPERATOR)
            + f"create temp table img on commit drop as select guildops_v07.save_temp_image('g-zeus', '{OPERATOR}', 'raid_evidence', 'image/png', {PNG}) as id;\n"
            + f"create temp table keep_img on commit drop as select guildops_v07.save_temp_image('g-zeus', '{OPERATOR}', 'raid_evidence', 'image/png', {PNG}) as id;\n"
            + "reset role;\n"
            + "update guildops_v07.temp_images set expires_at = now() - interval '1 minute' where id = (select id from img);\n"
            + _as(OPERATOR)
            + f"do $$ begin if (select count(*) from guildops_v07.read_temp_image((select id from img), '{OPERATOR}')) <> 0 then raise exception 'expired_readable'; end if; end $$;\n"
            + f"do $$ begin if (select guildops_v07.purge_expired_temp_images()) < 1 then raise exception 'purge_removed_nothing'; end if; end $$;\n"
            + f"do $$ begin if (select count(*) from guildops_v07.read_temp_image((select id from keep_img), '{OPERATOR}')) <> 1 then raise exception 'fresh_row_lost'; end if; end $$;\n"
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_attach_makes_a_member_readable_item_photo_that_outlives_the_auction(self):
        rows = _scenario(
            _as(OPERATOR)
            + f"create temp table img on commit drop as select guildops_v07.save_temp_image('g-zeus', '{OPERATOR}', 'raid_evidence', 'image/png', {PNG}) as id;\n"
            + "reset role;\n"
            + f"insert into guildops_v07.events (id, guild_id, boss, happened_at) values ('{EVENT}', '{GUILD}', 'synthetic-boss', now());\n"
            + f"insert into guildops_v07.auctions (id, guild_id, event_id, item_name, status, closes_at) values ('{AUCTION}', '{GUILD}', '{EVENT}', 'synthetic-item', 'open', now() + interval '1 hour');\n"
            + _as(OPERATOR)
            + f"create temp table att on commit drop as select guildops_v07.attach_temp_image_to_auction((select id from img), '{AUCTION}', '{OPERATOR}') as until;\n"
            + _as(MEMBER)
            + f"do $$ begin if (select count(*) from guildops_v07.read_temp_image((select id from img), '{MEMBER}')) <> 1 then raise exception 'member_cannot_read_item_photo'; end if; end $$;\n"
            + f"do $$ begin if (select until from att) < now() + interval '24 hours' then raise exception 'not_24h_after_close'; end if; end $$;\n"
            + _as(MEMBER)
            + _expect("not_operator", f"perform guildops_v07.attach_temp_image_to_auction((select id from img), '{AUCTION}', '{MEMBER}')")
        )
        self.assertEqual(rows[-1]["probe"], "ok")

    def test_bad_purpose_and_oversize_are_refused(self):
        rows = _scenario(
            _as(OPERATOR)
            + _expect("purpose_refused", f"perform guildops_v07.save_temp_image('g-zeus', '{OPERATOR}', 'item_photo', 'image/png', {PNG})")
            + _expect("temp_images_bytes_check", f"perform guildops_v07.save_temp_image('g-zeus', '{OPERATOR}', 'raid_evidence', 'image/png', decode(repeat('00', 2097153), 'hex'))")
        )
        self.assertEqual(rows[-1]["probe"], "ok")


if __name__ == "__main__":
    unittest.main()
