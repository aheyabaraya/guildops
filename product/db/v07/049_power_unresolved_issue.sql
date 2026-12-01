-- 049: the combat power column is answered by the first analysis (D94, 2026-12-01) on project ax-guildops only.
-- Forbidden target: aheyabaraya_prod. Do not alter public or any schema other than guildops_v07.
-- Idempotent. Not applied remotely in this change (the supervisor applies it after merge).
--
-- A guild sheet always has a combat power measure (장비점수, 스펙, 아이템 레벨 ... D94). The graph's structure node
-- now says which column it is (the column the distribution formula weights by 전투력 비중, else a power header, else
-- the model on headers only). When it finds none, the run records the issue kind `power_unresolved` (severity warn,
-- guild_apply blocked: the rest of the sheet is applied, combat power stays out) instead of a quiet `none`, so the
-- operator sees it under 처리할 것. This file only widens the ingest_issues kind list (039 + power_unresolved).

alter table guildops_v07.ingest_issues drop constraint if exists ingest_issues_kind_check;
alter table guildops_v07.ingest_issues add constraint ingest_issues_kind_check check (kind in (
  'artifact_rejected', 'chain_mismatch', 'classification_failed', 'confirm_refused', 'external_value',
  'missing_tab_ref', 'model_failed', 'model_rejected', 'policy_text_conflict', 'policy_unresolved',
  'power_unresolved',
  'rejected_function', 'reupload_changed_tab', 'reupload_unchanged', 'review_missing', 'review_rejected',
  'service_input_drift', 'sibling_slot_mismatch', 'suspicious_label', 'uncomparable_cell', 'unknown', 'unresolved_item',
  'view_only_tab', 'workbook_unreadable', 'wrong_cell'));
