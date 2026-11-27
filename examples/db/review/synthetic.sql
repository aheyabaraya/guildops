-- Synthetic month for ax-guildops. Not guild records. Not a Phase 0 lock.
-- Forbidden target: aheyabaraya_prod.
-- Names and amounts are scenario values. They are not guild records.
-- Sheet intake is one batch per guild. Later rows are database operations.
-- Tax rates and siege prizes from public pages are not copied into amounts.


INSERT INTO games (game_key) VALUES ('zeus'), ('lordsnine'), ('hit2');

INSERT INTO guilds (guild_id, game_key, display_name) VALUES
  ('g-zeus', 'zeus', 'synthetic-zeus-guild'),
  ('g-lords', 'lordsnine', 'synthetic-lordsnine-guild'),
  ('g-hit', 'hit2', 'synthetic-hit2-guild');

INSERT INTO users (user_id, display_name) VALUES
  ('u-zeus-op', 'synthetic-zeus-operator'),
  ('u-zeus-ap', 'synthetic-zeus-approver'),
  ('u-zeus-mem', 'synthetic-zeus-member'),
  ('u-lords-op', 'synthetic-lordsnine-operator'),
  ('u-lords-ap', 'synthetic-lordsnine-approver'),
  ('u-lords-mem', 'synthetic-lordsnine-member'),
  ('u-hit-op', 'synthetic-hit2-operator'),
  ('u-hit-ap', 'synthetic-hit2-approver'),
  ('u-hit-mem', 'synthetic-hit2-member');

INSERT INTO memberships (membership_id, guild_id, user_id, role) VALUES
  ('m-zeus-op', 'g-zeus', 'u-zeus-op', 'operator'),
  ('m-zeus-ap', 'g-zeus', 'u-zeus-ap', 'approver'),
  ('m-zeus-mem', 'g-zeus', 'u-zeus-mem', 'member'),
  ('m-lords-op', 'g-lords', 'u-lords-op', 'operator'),
  ('m-lords-ap', 'g-lords', 'u-lords-ap', 'approver'),
  ('m-lords-mem', 'g-lords', 'u-lords-mem', 'member'),
  ('m-hit-op', 'g-hit', 'u-hit-op', 'operator'),
  ('m-hit-ap', 'g-hit', 'u-hit-ap', 'approver'),
  ('m-hit-mem', 'g-hit', 'u-hit-mem', 'member');

INSERT INTO characters (character_id, guild_id, display_name) VALUES
  ('c-zeus-a', 'g-zeus', 'synthetic-zeus-alpha'),
  ('c-zeus-b', 'g-zeus', 'synthetic-zeus-bravo'),
  ('c-zeus-c', 'g-zeus', 'synthetic-zeus-charlie'),
  ('c-lords-a', 'g-lords', 'synthetic-lordsnine-alpha'),
  ('c-lords-b', 'g-lords', 'synthetic-lordsnine-bravo'),
  ('c-hit-a', 'g-hit', 'synthetic-hit2-alpha'),
  ('c-hit-b', 'g-hit', 'synthetic-hit2-bravo');

INSERT INTO aliases (alias_id, character_id, display_name, status) VALUES
  ('alias-zeus-a', 'c-zeus-a', 'synthetic-zeus-alpha-old', 'unresolved');

-- Dashboard kept link for u-zeus-mem / c-zeus-a. The unresolved empty-user row is not a connection.
INSERT INTO character_links (link_id, character_id, user_id, status) VALUES
  ('link-zeus-a', 'c-zeus-a', NULL, 'unresolved'),
  ('link-zeus-mem-a', 'c-zeus-a', 'u-zeus-mem', 'kept');

INSERT INTO policy_versions (policy_version_id, guild_id, policy_type, params_json, status, note) VALUES
  ('p-zeus-equal', 'g-zeus', 'equal_split', '{"adopted_from":"new_events"}', 'active_for_new_events', 'New events use equal split.'),
  ('p-zeus-tax', 'g-zeus', 'siege_tax', '{"guild_rate":null,"source":"public_page_only"}', 'review_required', 'The guild sheet does not name a tax rate.'),
  ('p-zeus-weight', 'g-zeus', 'weighted_power_attendance', '{"adopted_attendance":"0.5","adopted_from":"input_cells","adopted_power":"0.5","e4":"0.5","h4":"0.5","text":"전투력 60% + 보스 참여도 40%","text_cell":"A7"}', 'review_required', 'Input cells are the adopted weights. Text mismatch stays visible. New events stay on equal_split.'),
  ('p-lords-points', 'g-lords', 'boss_points', '{"reset":"monday_04:00","source":"public_guild_boss"}', 'review_required', 'Point rows stay review until a guild rule is adopted.'),
  ('p-hit-formula', 'g-hit', 'trade_formula', '{"text":"F2=E2*1.6*0.7","applied":false}', 'review_required', 'The written formula is not evaluated.');

INSERT INTO import_batches (
  batch_id, guild_id, game_key, file_hash, sheet, status, proposal_json, payload_json, checker_reasons, created_by
) VALUES
  ('b-zeus', 'g-zeus', 'zeus', 'sha256:synthetic-intake-zeus', 'intake', 'mapping_approved', '{}', '{}', '[]', 'u-zeus-op'),
  ('b-lords', 'g-lords', 'lordsnine', 'sha256:synthetic-intake-lordsnine', 'intake', 'mapping_approved', '{}', '{}', '[]', 'u-lords-op'),
  ('b-hit', 'g-hit', 'hit2', 'sha256:synthetic-intake-hit2', 'intake', 'mapping_approved', '{}', '{}', '[]', 'u-hit-op'),
  ('b-zeus-shape', 'g-zeus', 'zeus', 'sha256:synthetic-shape-zeus', 'synthetic-weight-policy', 'mapping_approved', '{}', '{}', '[]', 'u-zeus-op'),
  ('b-lords-shape-matrix', 'g-lords', 'lordsnine', 'sha256:synthetic-shape-lords-matrix', 'synthetic-participation-matrix', 'mapping_approved', '{}', '{}', '[]', 'u-lords-op'),
  ('b-lords-shape-points', 'g-lords', 'lordsnine', 'sha256:synthetic-shape-lords-points', 'synthetic-point-rows', 'mapping_approved', '{}', '{}', '[]', 'u-lords-op'),
  ('b-hit-shape', 'g-hit', 'hit2', 'sha256:synthetic-shape-hit2', 'synthetic-trade-rows', 'mapping_approved', '{}', '{}', '[]', 'u-hit-op');

INSERT INTO evidence (evidence_id, guild_id, batch_id, note) VALUES
  ('ev-zeus', 'g-zeus', 'b-zeus', 'First workbook intake. Later rows are entered in the database.'),
  ('ev-lords', 'g-lords', 'b-lords', 'First workbook intake. Later rows are entered in the database.'),
  ('ev-hit', 'g-hit', 'b-hit', 'First workbook intake. Later rows are entered in the database.');

INSERT INTO source_refs (source_ref_id, batch_id, sheet, cell, raw_value) VALUES
  ('ref-zeus-a7', 'b-zeus-shape', 'synthetic-weight-policy', 'A7', '전투력 60% + 보스 참여도 40%'),
  ('ref-zeus-e4', 'b-zeus-shape', 'synthetic-weight-policy', 'E4', '0.5'),
  ('ref-zeus-h4', 'b-zeus-shape', 'synthetic-weight-policy', 'H4', '0.5'),
  ('ref-lords-c2', 'b-lords-shape-points', 'synthetic-point-rows', 'C2', '100'),
  ('ref-hit-g2', 'b-hit-shape', 'synthetic-trade-rows', 'G2', 'F2=E2*1.6*0.7');

INSERT INTO validation_issues (issue_id, batch_id, guild_id, code, detail, status) VALUES
  ('issue-zeus-weight', 'b-zeus-shape', 'g-zeus', 'policy_parameter_mismatch', 'A7 text says 60/40. Adopted weights are input cells E4 and H4. The prose is kept visible and is not the rule.', 'open'),
  ('issue-lords-total', 'b-lords-shape-points', 'g-lords', 'source_total_mismatch', 'C2 states 100. Sum of integer line cells is 90. Both values stay unchanged.', 'open');

-- Week 1. Zeus invasion bosses. Public pages describe Monday and Thursday 21:00.
INSERT INTO events (
  event_id, guild_id, name, occurred_on, boss_name, source_batch_id, origin, event_kind, starts_at
) VALUES
  ('e-zeus-w1-mon', 'g-zeus', 'synthetic-invasion-monday', '2026-11-02', 'synthetic-invasion-boss', 'b-zeus', 'import', 'invasion', '2026-11-02T21:00'),
  ('e-zeus-w1-thu', 'g-zeus', 'synthetic-invasion-thursday', '2026-11-05', 'synthetic-invasion-boss', NULL, 'operator_entry', 'invasion', '2026-11-05T21:00');

INSERT INTO participations (participation_id, event_id, character_id, status) VALUES
  ('part-w1-a', 'e-zeus-w1-mon', 'c-zeus-a', 'present'),
  ('part-w1-b', 'e-zeus-w1-mon', 'c-zeus-b', 'present'),
  ('part-w1-c', 'e-zeus-w1-mon', 'c-zeus-c', 'present'),
  ('part-w1-thu-a', 'e-zeus-w1-thu', 'c-zeus-a', 'present'),
  ('part-w1-thu-b', 'e-zeus-w1-thu', 'c-zeus-b', 'unmarked');

INSERT INTO items (item_id, guild_id, game_key, item_name, grade, grade_status) VALUES
  ('item-zeus-rare', 'g-zeus', 'zeus', 'synthetic-zeus-rare-loot', 'rare', 'review_required'),
  ('item-lords-hero', 'g-lords', 'lordsnine', 'synthetic-lordsnine-hero-loot', 'hero', 'review_required'),
  ('item-hit-unknown', 'g-hit', 'hit2', 'synthetic-hit2-loot', 'unknown', 'review_required');

INSERT INTO loot_records (loot_id, guild_id, event_id, item_id, character_id, status) VALUES
  ('loot-w1', 'g-zeus', 'e-zeus-w1-mon', 'item-zeus-rare', 'c-zeus-a', 'recorded');

INSERT INTO settlement_runs (
  run_id, guild_id, event_id, policy_version_id, budget_minor, remainder_minor, currency, status,
  idempotency_key, created_by, approved_by
) VALUES
  ('run-zeus-w1', 'g-zeus', 'e-zeus-w1-mon', 'p-zeus-equal', 100, 1, 'synthetic-coin', 'posted', 'post-zeus-w1', 'u-zeus-op', 'u-zeus-ap');

INSERT INTO settlement_lines (line_id, run_id, character_id, amount_minor) VALUES
  ('line-w1-a', 'run-zeus-w1', 'c-zeus-a', 33),
  ('line-w1-b', 'run-zeus-w1', 'c-zeus-b', 33),
  ('line-w1-c', 'run-zeus-w1', 'c-zeus-c', 33);

INSERT INTO ledger_entries (entry_id, run_id, guild_id, character_id, amount_minor, kind, idempotency_key) VALUES
  ('led-w1-a', 'run-zeus-w1', 'g-zeus', 'c-zeus-a', 33, 'credit', 'post-zeus-w1'),
  ('led-w1-b', 'run-zeus-w1', 'g-zeus', 'c-zeus-b', 33, 'credit', 'post-zeus-w1'),
  ('led-w1-c', 'run-zeus-w1', 'g-zeus', 'c-zeus-c', 33, 'credit', 'post-zeus-w1'),
  ('led-w1-r', 'run-zeus-w1', 'g-zeus', NULL, 1, 'remainder', 'post-zeus-w1');

-- Week 2. Lordsnine guild boss after the public Monday 04:00 reset. Points are not settled.
INSERT INTO events (
  event_id, guild_id, name, occurred_on, boss_name, source_batch_id, origin, event_kind, starts_at
) VALUES
  ('e-lords-w2', 'g-lords', 'synthetic-guild-boss', '2026-11-09', 'synthetic-stage-boss', 'b-lords', 'operator_entry', 'boss', '2026-11-09T04:00');

INSERT INTO participations (participation_id, event_id, character_id, status) VALUES
  ('part-w2-a', 'e-lords-w2', 'c-lords-a', 'present'),
  ('part-w2-b', 'e-lords-w2', 'c-lords-b', 'unmarked');

-- Wide participation converted to event and participation rows. FALSE is unmarked.
INSERT INTO events (
  event_id, guild_id, name, occurred_on, boss_name, source_batch_id, origin, event_kind, starts_at
) VALUES
  ('e-lords-north', 'g-lords', 'synthetic-boss-north', '2026-11-20', 'synthetic-boss-north', 'b-lords-shape-matrix', 'import', 'boss', '2026-11-20T19:00'),
  ('e-lords-south', 'g-lords', 'synthetic-boss-south', '2026-11-20', 'synthetic-boss-south', 'b-lords-shape-matrix', 'import', 'boss', '2026-11-20T19:00');

INSERT INTO participations (participation_id, event_id, character_id, status) VALUES
  ('part-shape-north-a', 'e-lords-north', 'c-lords-a', 'present'),
  ('part-shape-north-b', 'e-lords-north', 'c-lords-b', 'present'),
  ('part-shape-south-a', 'e-lords-south', 'c-lords-a', 'unmarked'),
  ('part-shape-south-b', 'e-lords-south', 'c-lords-b', 'present');

INSERT INTO loot_records (loot_id, guild_id, event_id, item_id, character_id, status) VALUES
  ('loot-w2', 'g-lords', 'e-lords-w2', 'item-lords-hero', NULL, 'unresolved');

-- Week 3. Hit2 trade text stays unresolved. Opening balance is not a number yet.
INSERT INTO events (
  event_id, guild_id, name, occurred_on, boss_name, source_batch_id, origin, event_kind, starts_at
) VALUES
  ('e-hit-w3', 'g-hit', 'synthetic-boss-hunt', '2026-11-16', 'synthetic-hunt-boss', 'b-hit', 'import', 'boss', '2026-11-16T20:00');

INSERT INTO participations (participation_id, event_id, character_id, status) VALUES
  ('part-w3-a', 'e-hit-w3', 'c-hit-a', 'present'),
  ('part-w3-b', 'e-hit-w3', 'c-hit-b', 'present');

INSERT INTO loot_records (loot_id, guild_id, event_id, item_id, character_id, status) VALUES
  ('loot-w3', 'g-hit', 'e-hit-w3', 'item-hit-unknown', 'c-hit-a', 'unresolved');

INSERT INTO trades (trade_id, guild_id, batch_id, item_label, written_amount_text, formula_text, status) VALUES
  ('trade-w3', 'g-hit', 'b-hit-shape', 'synthetic-hit2-loot', '11', 'F2=E2*1.6*0.7', 'unresolved');

INSERT INTO opening_balances (opening_id, guild_id, character_id, amount_minor, currency, status) VALUES
  ('open-hit', 'g-hit', NULL, NULL, 'synthetic-coin', 'unresolved');

-- Week 4. Siege and fortress stay unresolved pools. They are not member credits.
INSERT INTO events (
  event_id, guild_id, name, occurred_on, boss_name, source_batch_id, origin, event_kind, starts_at
) VALUES
  ('e-zeus-w4', 'g-zeus', 'synthetic-fortress', '2026-11-23', '', NULL, 'operator_entry', 'fortress', '2026-11-23T20:00'),
  ('e-hit-w4', 'g-hit', 'synthetic-siege', '2026-11-27', '', NULL, 'operator_entry', 'siege', '2026-11-27T20:00'),
  ('e-lords-w4', 'g-lords', 'synthetic-guild-boss-week-4', '2026-11-23', 'synthetic-stage-boss', NULL, 'operator_entry', 'boss', '2026-11-23T04:00');

INSERT INTO participations (participation_id, event_id, character_id, status) VALUES
  ('part-w4-zeus-a', 'e-zeus-w4', 'c-zeus-a', 'present'),
  ('part-w4-zeus-b', 'e-zeus-w4', 'c-zeus-b', 'present'),
  ('part-w4-hit-a', 'e-hit-w4', 'c-hit-a', 'present'),
  ('part-w4-lords-a', 'e-lords-w4', 'c-lords-a', 'present');

INSERT INTO payouts (payout_id, guild_id, run_id, character_id, amount_minor, kind, status) VALUES
  ('pay-zeus-tax', 'g-zeus', NULL, NULL, NULL, 'tax', 'unresolved'),
  ('pay-zeus-siege', 'g-zeus', NULL, NULL, NULL, 'siege_pool', 'unresolved'),
  ('pay-hit-tax', 'g-hit', NULL, NULL, NULL, 'tax', 'unresolved');

INSERT INTO settlement_runs (
  run_id, guild_id, event_id, policy_version_id, budget_minor, remainder_minor, currency, status,
  idempotency_key, created_by, approved_by
) VALUES
  ('run-zeus-w4', 'g-zeus', 'e-zeus-w1-thu', 'p-zeus-equal', 90, 0, 'synthetic-coin', 'posted', 'post-zeus-w4', 'u-zeus-op', 'u-zeus-ap');

INSERT INTO settlement_lines (line_id, run_id, character_id, amount_minor) VALUES
  ('line-w4-a', 'run-zeus-w4', 'c-zeus-a', 30),
  ('line-w4-b', 'run-zeus-w4', 'c-zeus-b', 30),
  ('line-w4-c', 'run-zeus-w4', 'c-zeus-c', 30);

INSERT INTO ledger_entries (entry_id, run_id, guild_id, character_id, amount_minor, kind, idempotency_key) VALUES
  ('led-w4-a', 'run-zeus-w4', 'g-zeus', 'c-zeus-a', 30, 'credit', 'post-zeus-w4'),
  ('led-w4-b', 'run-zeus-w4', 'g-zeus', 'c-zeus-b', 30, 'credit', 'post-zeus-w4'),
  ('led-w4-c', 'run-zeus-w4', 'g-zeus', 'c-zeus-c', 30, 'credit', 'post-zeus-w4');

-- Dashboard records: three guilds disagree on character, item, posted-line, and event counts.
-- New equal_split rows are historical posted samples. They are not active_for_new_events.
INSERT INTO characters (character_id, guild_id, display_name) VALUES
  ('c-lords-c', 'g-lords', 'synthetic-lordsnine-charlie'),
  ('c-lords-d', 'g-lords', 'synthetic-lordsnine-delta'),
  ('c-lords-e', 'g-lords', 'synthetic-lordsnine-echo');

INSERT INTO character_links (link_id, character_id, user_id, status) VALUES
  ('link-lords-mem-a', 'c-lords-a', 'u-lords-mem', 'kept'),
  ('link-hit-mem-a', 'c-hit-a', 'u-hit-mem', 'kept');

INSERT INTO items (item_id, guild_id, game_key, item_name, grade, grade_status) VALUES
  ('item-zeus-normal', 'g-zeus', 'zeus', 'synthetic-zeus-normal-loot', 'normal', 'kept'),
  ('item-lords-rare', 'g-lords', 'lordsnine', 'synthetic-lordsnine-rare-loot', 'rare', 'kept'),
  ('item-lords-normal', 'g-lords', 'lordsnine', 'synthetic-lordsnine-normal-loot', 'normal', 'kept'),
  ('item-lords-advanced', 'g-lords', 'lordsnine', 'synthetic-lordsnine-advanced-loot', 'advanced', 'review_required');

INSERT INTO policy_versions (policy_version_id, guild_id, policy_type, params_json, status, note) VALUES
  ('p-lords-posted', 'g-lords', 'equal_split', '{"adopted_from":"posted_sample"}', 'review_required', 'Posted sample only. New events do not use this policy.'),
  ('p-hit-posted', 'g-hit', 'equal_split', '{"adopted_from":"posted_sample"}', 'review_required', 'Posted sample only. New events do not use this policy.');

INSERT INTO events (
  event_id, guild_id, name, occurred_on, boss_name, source_batch_id, origin, event_kind, starts_at
) VALUES
  ('e-hit-hunt-a', 'g-hit', 'synthetic-boss-hunt-a', '2026-11-17', 'synthetic-hunt-boss-a', 'b-hit', 'import', 'boss', '2026-11-17T20:00'),
  ('e-hit-hunt-b', 'g-hit', 'synthetic-boss-hunt-b', '2026-11-18', 'synthetic-hunt-boss-b', 'b-hit', 'import', 'boss', '2026-11-18T20:00'),
  ('e-hit-hunt-c', 'g-hit', 'synthetic-boss-hunt-c', '2026-11-19', 'synthetic-hunt-boss-c', NULL, 'operator_entry', 'boss', '2026-11-19T20:00');

INSERT INTO participations (participation_id, event_id, character_id, status) VALUES
  ('part-w2-c', 'e-lords-w2', 'c-lords-c', 'present'),
  ('part-w2-d', 'e-lords-w2', 'c-lords-d', 'present'),
  ('part-w2-e', 'e-lords-w2', 'c-lords-e', 'present'),
  ('part-hit-hunt-a', 'e-hit-hunt-a', 'c-hit-a', 'present'),
  ('part-hit-hunt-b', 'e-hit-hunt-b', 'c-hit-a', 'present'),
  ('part-hit-hunt-c', 'e-hit-hunt-c', 'c-hit-b', 'unmarked');

INSERT INTO loot_records (loot_id, guild_id, event_id, item_id, character_id, status) VALUES
  ('loot-zeus-thu', 'g-zeus', 'e-zeus-w1-thu', 'item-zeus-normal', 'c-zeus-a', 'recorded'),
  ('loot-lords-rare', 'g-lords', 'e-lords-w2', 'item-lords-rare', 'c-lords-a', 'recorded'),
  ('loot-hit-hunt-a', 'g-hit', 'e-hit-hunt-a', 'item-hit-unknown', 'c-hit-a', 'recorded');

INSERT INTO opening_balances (opening_id, guild_id, character_id, amount_minor, currency, status) VALUES
  ('open-zeus', 'g-zeus', NULL, NULL, 'synthetic-coin', 'unresolved'),
  ('open-lords', 'g-lords', NULL, NULL, 'synthetic-coin', 'unresolved');

INSERT INTO settlement_runs (
  run_id, guild_id, event_id, policy_version_id, budget_minor, remainder_minor, currency, status,
  idempotency_key, created_by, approved_by
) VALUES
  ('run-lords-w2', 'g-lords', 'e-lords-w2', 'p-lords-posted', 40, 0, 'synthetic-coin', 'posted', 'post-lords-w2', 'u-lords-op', 'u-lords-ap'),
  ('run-hit-w3', 'g-hit', 'e-hit-w3', 'p-hit-posted', 20, 0, 'synthetic-coin', 'posted', 'post-hit-w3', 'u-hit-op', 'u-hit-ap');

INSERT INTO settlement_lines (line_id, run_id, character_id, amount_minor) VALUES
  ('line-lords-a', 'run-lords-w2', 'c-lords-a', 10),
  ('line-lords-c', 'run-lords-w2', 'c-lords-c', 10),
  ('line-lords-d', 'run-lords-w2', 'c-lords-d', 10),
  ('line-lords-e', 'run-lords-w2', 'c-lords-e', 10),
  ('line-hit-a', 'run-hit-w3', 'c-hit-a', 10),
  ('line-hit-b', 'run-hit-w3', 'c-hit-b', 10);

INSERT INTO ledger_entries (entry_id, run_id, guild_id, character_id, amount_minor, kind, idempotency_key) VALUES
  ('led-lords-a', 'run-lords-w2', 'g-lords', 'c-lords-a', 10, 'credit', 'post-lords-w2'),
  ('led-lords-c', 'run-lords-w2', 'g-lords', 'c-lords-c', 10, 'credit', 'post-lords-w2'),
  ('led-lords-d', 'run-lords-w2', 'g-lords', 'c-lords-d', 10, 'credit', 'post-lords-w2'),
  ('led-lords-e', 'run-lords-w2', 'g-lords', 'c-lords-e', 10, 'credit', 'post-lords-w2'),
  ('led-hit-a', 'run-hit-w3', 'g-hit', 'c-hit-a', 10, 'credit', 'post-hit-w3'),
  ('led-hit-b', 'run-hit-w3', 'g-hit', 'c-hit-b', 10, 'credit', 'post-hit-w3');
