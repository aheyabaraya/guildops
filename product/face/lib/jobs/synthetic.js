// Synthetic intake job for the fixture screens and the screenshots (B ratio PR). Only shown when
// GUILDOPS_FACE_BACKEND=fixture and GUILDOPS_FACE_SYNTH_JOB=1, for staff. Never real data.
export function syntheticJob() {
  return {
    run_id: "synth-run-0001",
    status: "needs_review",
    origin: "job",
    job_id: "synth-job-0001",
    rerun_of: null,
    gates: { confirmed_ok: false, strict_pass: true, verify_pass: true },
    steps: ["load", "classify", "review", "confirm"],
    issues: [
      {
        kind: "classification_failed",
        severity: "block",
        guild_apply: "pending",
        retry: true,
        message: "분류를 끝내지 못했습니다.",
        code: "model_timeout",
        tab_index: 3,
        cells: ["A1", "B2"],
        count: 1,
      },
      {
        kind: "missing_tab_ref",
        severity: "warn",
        guild_apply: "applied",
        retry: false,
        message: "수식이 이 시트에 없는 탭을 참조합니다.",
        code: "missing_tab",
        tab_index: null,
        cells: [],
        count: 2,
      },
    ],
    issue_total: 2,
    can_rerun: true,
    guide: { headline: "합성 안내 문장입니다. 실제 시트가 아닙니다.", bundles: [] },
  };
}
