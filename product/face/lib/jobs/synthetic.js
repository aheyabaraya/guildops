// Synthetic intake job for the fixture screens and the screenshots (B ratio PR). Only shown when
// GUILDOPS_FACE_BACKEND=fixture and GUILDOPS_FACE_SYNTH_JOB=1, for staff. Never real data.
// GUILDOPS_FACE_SYNTH_JOB=3 is a job that is running its third minute of one step (the running display).
// GUILDOPS_FACE_SYNTH_JOB=2 is the confirmed re-upload of the 2026-11-30 walkthrough (three reviewed tabs, one applied
// ratio notice), used for the before/after screens of the six small UI items.
export function syntheticJob(mode = "1") {
  if (String(mode) === "2") return confirmedJob();
  if (String(mode) === "3") return runningJob();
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

function runningJob() {
  return {
    run_id: null,
    status: "running",
    origin: "job",
    job_id: "synth-job-0003",
    at: "12-01 10:00",
    runner: "local",
    ran_on: null,
    step: "evidence",
    step_seconds: 120,
    // the step began two minutes before the page was drawn; the panel's clock keeps counting from here
    step_started_at: new Date(Date.now() - 120000).toISOString(),
    unfinished: true,
    rerun_of: null,
    gates: {},
    steps: [],
    issues: [],
    can_rerun: false,
    guide: null,
  };
}

function confirmedJob() {
  const changed = (tab) => ({
    kind: "reupload_changed_tab", severity: "info", guild_apply: "pending", retry: false,
    message: "m", code: "reupload_changed_tab", tab_index: tab, cells: [], count: 1,
  });
  return {
    run_id: "synth-run-0002",
    status: "confirmed",
    origin: "job",
    job_id: "synth-job-0002",
    at: "11-30 15:21",
    runner: "local",
    ran_on: "local",
    rerun_of: null,
    gates: { confirmed_ok: true, strict_pass: true, verify_pass: true },
    steps: ["load", "classify", "review", "confirm"],
    issues: [
      changed(1),
      changed(2),
      changed(3),
      {
        kind: "policy_unresolved", severity: "warn", guild_apply: "applied", retry: false,
        message: "m", code: "policy_unresolved", tab_index: 4, cells: [], count: 1,
      },
    ],
    issue_total: 4,
    can_rerun: false,
    guide: {
      headline: "시트를 그대로 옮겼어요. 합성 안내 문장입니다.",
      next_steps: ["보탐이 끝날 때마다 ‘보탐 기록’에 스샷을 올려요."],
      issues: [
        { kind: "reupload_changed_tab", tab_index: 1, tab_name: "길드원", fix_prompt: "" },
        { kind: "reupload_changed_tab", tab_index: 2, tab_name: "보스참여", fix_prompt: "" },
        { kind: "reupload_changed_tab", tab_index: 3, tab_name: "분배", fix_prompt: "" },
      ],
      tabs: [
        { tab_index: 1, area: "길드관리", screens: ["길드관리 › 명단"] },
        { tab_index: 2, area: "길드관리", screens: ["길드관리 › 참여 기록"] },
        { tab_index: 3, area: "은행관리", screens: ["은행관리 › 분배"] },
      ],
      bundles: [],
    },
  };
}
