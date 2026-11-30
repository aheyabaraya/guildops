"""Ratio drafts for every guild (041) run for real. Synthetic seed only; each scenario rolls back.

The QA walkthrough (2026-11-30) found no way to start a ratio draft: propose needed an approved version that no app
path ever wrote. 041's propose_ratio_draft starts from what the guild has (approved sheet version, the work server's
sheet policy, or the default method). Bad cases: a draft refused for a guild without sheet ratios, weights not summing
to 100, a ratio on a method that has none, a per-record method as a guild ratio, the sheet's method changed, the author
approving, a member proposing. Good path: draft -> a different approver approves -> the next reward draft uses it.
"""

from __future__ import annotations

import json
import os
import unittest

from product.service.store import run_linked_sql

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"
GUILD = "bbbbbbbb-0001-4000-8000-000000000001"
OPERATOR = "cccccccc-0001-4000-8000-000000000001"
APPROVER = "cccccccc-0001-4000-8000-000000000002"
MEMBER = "cccccccc-0001-4000-8000-000000000003"
EVENT = "eeeeeeee-0001-4000-8000-000000000001"
ALPHA = "dddddddd-0001-4000-8000-000000000001"
BRAVO = "dddddddd-0001-4000-8000-000000000002"
CHARLIE = "dddddddd-0001-4000-8000-000000000003"

# A synthetic work-server sheet policy (the app server reads it with its token; never from the browser).
SHEET = json.dumps({
    "method": "sheet_formula",
    "params": {"w_power": 0.5, "w_participation": 0.5},
    "ratios": [
        {"key": "w1", "role": "power", "group": "weights", "label": "합성 전투력 비율", "value": 0.5, "pct": 50, "adjustable": True,
         "source": {"kind": "input_cell", "tab_index": 1, "cell": "B2"}},
        {"key": "w2", "role": "participation", "group": "weights", "label": "합성 참여 비율", "value": 0.5, "pct": 50, "adjustable": True,
         "source": {"kind": "input_cell", "tab_index": 1, "cell": "B3"}},
        {"key": "c1", "role": "other", "group": "factors", "label": "", "value": 6.3, "pct": None, "adjustable": False,
         "source": {"kind": "formula_literal", "tab_index": 1, "cell": "G7"}},
    ],
    "text_conflicts": [],
    "unresolved": [],
}, ensure_ascii=False)


def _as(user: str) -> str:
    return f"set local role guildops_app;\nselect set_config('app.user_id', '{user}', true);\n"


def _su() -> str:
    return "reset role;\n"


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


def _propose(user: str, method: str | None, ratios: str, sheet: str | None = None) -> str:
    m = "null" if method is None else f"'{method}'"
    s = "null" if sheet is None else "'" + sheet.replace("'", "''") + "'::jsonb"
    return f"guildops_v07.propose_ratio_draft('g-zeus', '{user}', '', {m}, '{ratios}'::jsonb, {s})"


def _scenario(body: str) -> list:
    payload = run_linked_sql("begin;\n" + body + "\nrollback;")
    return payload.get("rows", []) if isinstance(payload, dict) else payload


def _read(user: str) -> str:
    return _as(user) + f"select guildops_v07.distribution_policy_read('g-zeus', '{user}') as r;\n"


def _approve_draft() -> str:
    return (
        _as(APPROVER)
        + "select guildops_v07.approve_distribution_version('g-zeus', "
        f"'{APPROVER}', (guildops_v07.distribution_policy_read('g-zeus', '{APPROVER}') -> 'draft' ->> 'id')::bigint);\n"
    )


def _powers() -> str:
    return _su() + "".join(
        f"insert into guildops_v07.combat_power_snapshots (guild_id, character_id, value, measured_at, source, confirmed_by)"
        f" values ('{GUILD}', '{cid}', {value}, now(), 'manual', '{OPERATOR}');\n"
        for cid, value in ((ALPHA, 100), (BRAVO, 200), (CHARLIE, 700))
    )


def _doc(rows: list) -> dict:
    value = rows[-1]["r"]
    return json.loads(value) if isinstance(value, str) else value


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07RatioDraftRemoteTest(unittest.TestCase):
    def test_a_guild_without_sheet_ratios_starts_a_draft_from_the_default_method(self):
        rows = _scenario(
            _as(MEMBER)
            + _expect("not_operator", "perform " + _propose(MEMBER, "equal_split", "[]"))
            + _as(OPERATOR)
            + _expect("not_adjustable", "perform " + _propose(OPERATOR, "equal_split", '[{"key":"w1","pct":100}]'))
            + _expect("pct_not_100", "perform " + _propose(OPERATOR, "sheet_formula", '[{"key":"w1","pct":60},{"key":"w2","pct":30}]'))
            + _expect("ratios_missing", "perform " + _propose(OPERATOR, "sheet_formula", '[{"key":"w1","pct":100}]'))
            + _expect("not_adjustable", "perform " + _propose(OPERATOR, "sheet_formula", '[{"key":"w1","pct":50},{"key":"w3","pct":50}]'))
            + _expect("bad_percent", "perform " + _propose(OPERATOR, "sheet_formula", '[{"key":"w1","pct":150},{"key":"w2","pct":-50}]'))
            + _expect("duplicate_key", "perform " + _propose(OPERATOR, "sheet_formula", '[{"key":"w1","pct":50},{"key":"w1","pct":50}]'))
            + _expect("method_unknown", "perform " + _propose(OPERATOR, "custom", "[]"))
            + "select " + _propose(OPERATOR, "sheet_formula", '[{"key":"w1","pct":70},{"key":"w2","pct":30}]') + ";\n"
            + _expect("draft_exists", "perform " + _propose(OPERATOR, "equal_split", "[]"))
            + _read(OPERATOR)
        )
        doc = _doc(rows)
        self.assertEqual(doc["basis"], "none")
        self.assertIsNone(doc["approved"])
        self.assertEqual(doc["draft"]["origin"], "template")
        self.assertEqual(doc["draft"]["method"], "sheet_formula")
        self.assertEqual([r["pct"] for r in doc["draft"]["ratios"]], [70, 30])
        self.assertEqual(doc["draft"]["params"], {"w_participation": 0.7, "w_power": 0.3})

    def test_the_author_cannot_approve_and_a_different_approver_must(self):
        rows = _scenario(
            _as(OPERATOR)
            + "select " + _propose(OPERATOR, "combat_power", "[]") + ";\n"
            + _expect("not_approver", f"perform guildops_v07.approve_distribution_version('g-zeus', '{OPERATOR}', "
                      f"(guildops_v07.distribution_policy_read('g-zeus', '{OPERATOR}') -> 'draft' ->> 'id')::bigint)")
            # The same person as author and approver: refused even with the approver role.
            + _su() + f"update guildops_v07.distribution_policy_versions set created_by = '{APPROVER}' where guild_id = '{GUILD}' and status = 'draft';\n"
            + _as(APPROVER)
            + _expect("approver_must_differ", f"perform guildops_v07.approve_distribution_version('g-zeus', '{APPROVER}', "
                      f"(guildops_v07.distribution_policy_read('g-zeus', '{APPROVER}') -> 'draft' ->> 'id')::bigint)")
            + _read(OPERATOR)
        )
        doc = _doc(rows)
        self.assertIsNone(doc["approved"], "nothing applied before a different approver approves")
        self.assertEqual(doc["split_default"]["method"], "equal_split")

    def test_an_approved_method_is_the_next_reward_drafts_method(self):
        rows = _scenario(
            _powers()
            + _as(OPERATOR)
            + "select " + _propose(OPERATOR, "combat_power", "[]") + ";\n"
            + _approve_draft()
            # The reward path reads its default method from the same place (face_read split_method_default = guild_policies).
            + _as(OPERATOR)
            + "select guildops_v07.create_split_draft("
            f"'{EVENT}', (guildops_v07.distribution_policy_read('g-zeus', '{OPERATOR}') -> 'split_default' ->> 'method'), 1000, '{OPERATOR}', '{{}}'::jsonb);\n"
            + _su()
            + f"select r.method, (select jsonb_agg(l.amount_minor order by l.amount_minor) from guildops_v07.settlement_lines l where l.run_id = r.id and l.kind = 'credit') as shares,"
            f" r.remainder_minor as rem"
            f" from guildops_v07.settlement_runs r where r.event_id = '{EVENT}';\n"
        )
        last = rows[-1]
        self.assertEqual(last["method"], "combat_power")
        shares = last["shares"] if isinstance(last["shares"], list) else json.loads(last["shares"])
        self.assertEqual([int(x) for x in shares], [100, 200, 700])
        self.assertEqual(int(last["rem"]), 0)

    def test_approved_template_weights_split_by_participation_and_power(self):
        rows = _scenario(
            _powers()
            + _as(OPERATOR)
            + "select " + _propose(OPERATOR, "sheet_formula", '[{"key":"w1","pct":70},{"key":"w2","pct":30}]') + ";\n"
            + _as(OPERATOR)
            + _expect("not_template_weights", f"perform * from guildops_v07.split_template_weights('g-zeus', '{EVENT}', 1000)")
            + _approve_draft()
            + _as(MEMBER)
            + _expect("not_staff", f"perform * from guildops_v07.split_template_weights('g-zeus', '{EVENT}', 1000)")
            + _as(OPERATOR)
            + f"select s.member_id, s.member_share, s.guild_remainder from guildops_v07.split_template_weights('g-zeus', '{EVENT}', 1000) s;\n"
        )
        # 043: shares of the pot. 70% of 1000 equally by 3 -> 233.33 each; 30% by power 100:200:700 of 1000 -> 30, 60, 210.
        # Floors 263, 293, 443; 1 to the guild.
        by_id = {row["member_id"]: int(row["member_share"]) for row in rows}
        self.assertEqual(by_id, {ALPHA: 263, BRAVO: 293, CHARLIE: 443})
        self.assertEqual({int(row["guild_remainder"]) for row in rows}, {1})

    def test_a_sheet_guild_starts_from_the_sheet_default_values(self):
        rows = _scenario(
            _as(OPERATOR)
            + _expect("pct_not_100", "perform " + _propose(OPERATOR, None, '[{"key":"w1","pct":49},{"key":"w2","pct":50}]', SHEET))
            + _expect("not_adjustable", "perform " + _propose(OPERATOR, None, '[{"key":"w1","pct":50},{"key":"w2","pct":40},{"key":"c1","pct":10}]', SHEET))
            + _expect("method_fixed_by_sheet", "perform " + _propose(OPERATOR, "equal_split", '[{"key":"w1","pct":60},{"key":"w2","pct":40}]', SHEET))
            + _expect("ratios_missing", "perform " + _propose(OPERATOR, None, '[{"key":"w1","pct":100}]', SHEET))
            + "select " + _propose(OPERATOR, None, '[{"key":"w1","pct":60},{"key":"w2","pct":40}]', SHEET) + ";\n"
            + _read(OPERATOR)
        )
        doc = _doc(rows)
        self.assertEqual(doc["draft"]["origin"], "sheet")
        self.assertEqual({r["key"]: r["pct"] for r in doc["draft"]["ratios"]}, {"w1": 60, "w2": 40, "c1": None})
        self.assertEqual({r["key"]: r["pct"] for r in doc["sheet_default"]["ratios"]}, {"w1": 50, "w2": 50, "c1": None})

    def test_an_approved_sheet_version_is_adjusted_and_a_sheet_payload_is_ignored(self):
        rows = _scenario(
            _as(OPERATOR)
            + "select " + _propose(OPERATOR, None, '[{"key":"w1","pct":60},{"key":"w2","pct":40}]', SHEET) + ";\n"
            + _approve_draft()
            + _as(OPERATOR)
            # The approved sheet version is the base now; a template method or a sheet payload cannot replace it.
            + _expect("method_fixed_by_sheet", "perform " + _propose(OPERATOR, "combat_power", "[]"))
            + "select " + _propose(OPERATOR, None, '[{"key":"w1","pct":20},{"key":"w2","pct":80}]', None) + ";\n"
            + _read(MEMBER)
        )
        doc = _doc(rows)
        self.assertEqual(doc["basis"], "sheet")
        self.assertIsNone(doc["draft"], "a member never sees the draft")
        self.assertEqual({r["key"]: r["pct"] for r in doc["approved"]["ratios"]}, {"w1": 60, "w2": 40, "c1": None})
        self.assertTrue(all("source" not in r and "sheet_pct" not in r for r in doc["approved"]["ratios"]))


if __name__ == "__main__":
    unittest.main()
