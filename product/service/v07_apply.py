"""Apply product/db/v07 to linked ax-guildops only. Does not touch public."""

from __future__ import annotations

import subprocess
import sys

from product.service.store import (
    ALLOWED_REMOTE_PROJECT,
    ROOT,
    SUPABASE_WORKDIR,
    linked_project_ref,
    remote_project,
    run_linked_sql,
)

V07_DIR = ROOT / "product" / "db" / "v07"
APPLY_FILES = (
    V07_DIR / "001_tenancy.sql",
    V07_DIR / "002_rls.sql",
    V07_DIR / "003_seed_synthetic.sql",
    V07_DIR / "004_demo_and_invites.sql",
    V07_DIR / "005_app_role.sql",
    V07_DIR / "006_usage_admin_only.sql",
    V07_DIR / "007_profiles_and_splits.sql",
    V07_DIR / "008_seed_profiles.sql",
    V07_DIR / "009_screenshot_writes.sql",
    V07_DIR / "010_auctions.sql",
    V07_DIR / "011_sheet_tabs.sql",
    V07_DIR / "012_app_crypto_grants.sql",
    V07_DIR / "013_auction_fixes.sql",
    V07_DIR / "014_sheet_tab_calc_role.sql",
    V07_DIR / "015_guild_slugs.sql",
    V07_DIR / "016_read_models.sql",
    V07_DIR / "017_face_read.sql",
    V07_DIR / "018_login_role_default.sql",
    V07_DIR / "019_hardening.sql",
    V07_DIR / "022_sheet_calc.sql",
    V07_DIR / "023_content_kind.sql",
    V07_DIR / "024_roster_states.sql",
    V07_DIR / "025_personal_bank.sql",
    V07_DIR / "026_calc_rules.sql",
    V07_DIR / "027_ingest_jobs.sql",
    V07_DIR / "028_binding_and_export.sql",
    V07_DIR / "029_images_loot_memo.sql",
    V07_DIR / "029b_distribution_policy.sql",
    V07_DIR / "029c_auction_photos.sql",
    V07_DIR / "030_ingest_files_and_worker.sql",
    V07_DIR / "031_calc_draft.sql",
    V07_DIR / "032_reject_draft.sql",
    V07_DIR / "033_export_status_remainder.sql",
    V07_DIR / "034_approved_ratio_weights.sql",
    V07_DIR / "035_ratio_shapes.sql",
    V07_DIR / "036_sheet_formula_engine_only.sql",
    V07_DIR / "037_draft_proposer.sql",
    V07_DIR / "038_upload_queue.sql",
    V07_DIR / "039_operator_chat.sql",
    V07_DIR / "040_reward_waits_roster.sql",
    V07_DIR / "041_ratio_draft_any_guild.sql",
    V07_DIR / "042_auction_close_reasons.sql",
    V07_DIR / "043_ratio_in_reward_drafts.sql",
    V07_DIR / "044_job_runner.sql",
    V07_DIR / "045_write_once.sql",
    V07_DIR / "046_sheet_combat_power.sql",
    V07_DIR / "047_guild_uuid_case.sql",
    V07_DIR / "048_sheet_binding_store.sql",
    V07_DIR / "049_power_unresolved_issue.sql",
    V07_DIR / "050_after_confirm_reads.sql",  # 049 is another stream's
    V07_DIR / "051_member_own_sheet_rows.sql",
    V07_DIR / "052_upload_chunks.sql",
    V07_DIR / "053_excluded_sheet_names.sql",  # 052 is another stream's
    V07_DIR / "054_power_side_by_side.sql",  # 052 and 053 are other streams'
    V07_DIR / "055_excluded_names_power_list.sql",
    V07_DIR / "056_binding_labels_own_rows.sql",
    V07_DIR / "057_pipeline_model_usage.sql",
    V07_DIR / "058_member_side_by_side_groups.sql",
    V07_DIR / "059_invite_character_link.sql",
    V07_DIR / "060_reupload_binding_store.sql",
    V07_DIR / "061_member_contribution_ledger_own.sql",
    V07_DIR / "062_auction_balance_required.sql",  # 063-065 are other streams'
    V07_DIR / "063_operator_only_upload.sql",  # 062 is another stream's
    V07_DIR / "064_job_write_guard_binding_retry.sql",
    V07_DIR / "065_screenshot_read_worker.sql",
    V07_DIR / "066_labels_capped_issue.sql",
    V07_DIR / "068_sheet_link_intake.sql",  # 067 (showcase) is applied with its own seed; 068 needs 052, 063, 064
    V07_DIR / "069_pending_author_name.sql",
)


def _payload_rows(payload) -> list:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        rows = payload.get("rows")
        if isinstance(rows, list):
            return rows
        if "table_count" in payload:
            return [payload]
    return []


def apply_v07() -> dict:
    remote_project(ALLOWED_REMOTE_PROJECT)
    linked_project_ref()
    for path in APPLY_FILES:
        result = subprocess.run(
            ["supabase", "db", "query", "--linked", "--agent=yes", "--workdir", str(SUPABASE_WORKDIR), "--file", str(path)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise ValueError("remote_sql_failed")
    payload = run_linked_sql(
        "select count(*)::int as table_count "
        "from information_schema.tables "
        "where table_schema = 'guildops_v07' and table_type = 'BASE TABLE';"
    )
    rows = _payload_rows(payload)
    count = 0
    if rows and isinstance(rows[0], dict):
        count = int(rows[0].get("table_count") or 0)
    return {
        "project": ALLOWED_REMOTE_PROJECT,
        "schema": "guildops_v07",
        "table_count": count,
        "files": [path.name for path in APPLY_FILES],
    }


def main() -> int:
    try:
        report = apply_v07()
    except ValueError as exc:
        sys.stdout.write("guildops-v07-apply\nstatus: FAIL\nreason: " + str(exc) + "\n")
        return 1
    sys.stdout.write(
        "guildops-v07-apply\n"
        f"project: {report['project']}\n"
        f"schema: {report['schema']}\n"
        f"tables: {report['table_count']}\n"
        "status: OK\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
