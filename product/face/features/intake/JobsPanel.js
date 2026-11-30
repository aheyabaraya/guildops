import { canRerun } from "../../lib/jobs/rerun.js";
import { issueSentence } from "../../lib/record/engine-reasons.js";

// 접수 작업 (B4). Staff only: the page never loads this for members.
const STATUS_TEXT = {
  queued: "대기 중",
  running: "분석 중",
  confirmed: "확정됨",
  needs_review: "검토 대기",
  unchanged: "변경 없음",
  failed: "실패",
};
const APPLY_TEXT = {
  applied: "길드에 적용됨",
  pending: "확인 전",
  blocked: "적용 안 함",
  tab_view_only: "원본 보기만",
};
const GATE_TEXT = [
  ["confirmed_ok", "확정 조건"],
  ["strict_pass", "엄격 검사"],
  ["verify_pass", "검증 통과"],
];

export function jobStatusLabel(job) {
  return STATUS_TEXT[job?.status] || "진행 중";
}

export function JobsPanel({ guild, role, job, rerunEnabled }) {
  if (!job) {
    return (
      <section className="card jobs-panel" id="jobs-panel" aria-label="접수 작업">
        <h2>접수 작업</h2>
        <p className="sub">아직 접수한 시트가 없어요.</p>
      </section>
    );
  }
  const showRerun = canRerun(job) && rerunEnabled;
  const unfinished = job.status === "queued" || job.status === "running";
  return (
    <section className="card jobs-panel" id="jobs-panel" aria-label="접수 작업">
      <header className="bound-head">
        <h2>접수 작업</h2>
        <span className="badge">{STATUS_TEXT[job.status] || "진행 중"}</span>
      </header>
      {job.guide?.headline ? <p className="jobs-guide">{job.guide.headline}</p> : <p className="sub">운영 안내는 아직 없어요.</p>}
      {unfinished ? null : (
      <ul className="jobs-gates">
        {GATE_TEXT.map(([key, label]) => (
          <li key={key}>
            {label}: {job.gates?.[key] ? "통과" : "미통과"}
          </li>
        ))}
      </ul>
      )}
      {job.status === "running" && job.step ? <p className="sub" id="jobs-step">{`지금 단계: ${job.step}`}</p> : null}
      {job.status === "queued" ? <p className="sub" id="jobs-step">작업 서버가 가져가기를 기다려요. 화면을 새로 고치면 다시 깨워요.</p> : null}
      {job.steps?.length ? <p className="sub">단계: {job.steps.join(" → ")}</p> : null}
      {job.issues?.length ? (
        <ul className="jobs-issues" id="jobs-issues">
          {job.issues.map((issue, index) => (
            <li key={`${issue.kind}-${index}`} data-kind={issue.kind}>
              <p>{issueSentence(issue.code, issue.message)}</p>
              <p className="sub">
                {APPLY_TEXT[issue.guild_apply] || "확인 전"}
                {issue.tab_index ? ` · 탭 순번 ${issue.tab_index}` : ""}
                {issue.cells?.length ? ` · 칸 ${issue.cells.length}개` : ""}
                {issue.count ? ` · ${issue.count}건` : ""}
              </p>
            </li>
          ))}
        </ul>
      ) : unfinished ? null : (
        <p className="sub">오류 줄이 없어요.</p>
      )}
      {showRerun ? (
        <form data-refusal-form method="post" action={`/g/${guild}/jobs/${job.job_id}/rerun`}>
          <input type="hidden" name="role" value={role} />
          <button className="btn" type="submit">
            다시 분류해요
          </button>
        </form>
      ) : (
        <p className="sub">{rerunEnabled ? "다시 분류는 검토 대기이고 분류 실패가 있을 때만 보여요." : "작업 서버가 꺼져 있어 다시 분류 버튼이 없어요."}</p>
      )}
    </section>
  );
}
