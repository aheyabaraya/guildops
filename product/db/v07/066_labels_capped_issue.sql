-- 066: the sheet text the screens show is never cut without a word (2026-12-02, NEXT 2) on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not applied remotely in this change (the supervisor applies it after merge, before the Modal deploy).
--
-- The confirmed run keeps the text cells of the rows a binding shows (names, headers, totals, provisional notes; 056)
-- so a member finds their own row in 원본 보기 (051). That collection stopped at 50 000 cells and a real sheet hit it:
-- the names of the later ranges were dropped and nobody was told. ax-agent/pipeline/sheet_labels.py now keeps up to
-- 400 000 cells / 16 MB of text, and when even that is passed the run records the issue kind `labels_capped`
-- (severity warn, guild_apply applied: the calculation is applied, some names are missing from 원본 보기) so the
-- operator sees it under 처리할 것. This file only widens the ingest_issues kind list (049 + labels_capped).

alter table guildops_v07.ingest_issues drop constraint if exists ingest_issues_kind_check;
alter table guildops_v07.ingest_issues add constraint ingest_issues_kind_check check (kind in (
  'artifact_rejected', 'chain_mismatch', 'classification_failed', 'confirm_refused', 'external_value',
  'labels_capped',
  'missing_tab_ref', 'model_failed', 'model_rejected', 'policy_text_conflict', 'policy_unresolved',
  'power_unresolved',
  'rejected_function', 'reupload_changed_tab', 'reupload_unchanged', 'review_missing', 'review_rejected',
  'service_input_drift', 'sibling_slot_mismatch', 'suspicious_label', 'uncomparable_cell', 'unknown', 'unresolved_item',
  'view_only_tab', 'workbook_unreadable', 'wrong_cell'));
