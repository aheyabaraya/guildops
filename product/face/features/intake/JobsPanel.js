import { canRerun } from "../../lib/jobs/rerun.js";
import { decisionsLine, jobItems, splitItems } from "../../lib/jobs/actions.js";
import { jobBadgeText, jobStatusText, runnerLine } from "../../lib/jobs/db-view.js";
import { JobLive } from "./JobLive.js";
import { CopyPrompt } from "./CopyPrompt.js";

// 접수 작업 (B4). Staff only: the page never loads this for members.
const GATE_TEXT = [
  ["confirmed_ok", "확정 조건"],
  ["strict_pass", "엄격 검사"],
  ["verify_pass", "검증 통과"],
];

export function jobStatusLabel(job) {
  return jobStatusText(job?.status);
}

// H3 (run 5, shot 91): older jobs disappeared. The short list (newest first, this guild only) links each job's details.
function JobList({ guild, role, list, missing }) {
  if (!Array.isArray(list) || list.length < 1) return null;
  return (
    <nav className="jobs-list" id="jobs-list" aria-label="접수 작업 목록">
      <h3 className="jobs-sub">{`최근 작업 ${list.length}개`}</h3>
      {missing ? <p className="sub" id="jobs-missing">고른 작업은 이 길드 목록에 없어요. 가장 최근 작업을 보여 줘요.</p> : null}
      <ol>
        {list.map((row) => (
          <li key={row.job_id} data-job={row.job_id} data-status={row.status}>
            <a
              href={`/g/${guild}?role=${role}&area=intake&job=${row.job_id}`}
              aria-current={row.selected ? "true" : undefined}
            >
              <span className="jobs-list-at">{row.at || "시각 없음"}</span>
              <span className="badge">{row.status_text}</span>
              <span className="sub">{`보낸 곳 ${row.runner || "지정 없음"} · ${row.ran_on_text}${row.rerun ? " · 다시 분류" : ""}`}</span>
            </a>
          </li>
        ))}
      </ol>
    </nav>
  );
}

function ItemAction({ action, guild, role }) {
  if (!action) return null;
  if (action.type === "rerun") {
    return (
      <form data-refusal-form method="post" action={action.action} className="jobs-action">
        <input type="hidden" name="role" value={role} />
        <button className="btn" type="submit">
          {action.label}
        </button>
      </form>
    );
  }
  return (
    <a className="btn jobs-action" href={action.href} data-action={action.type}>
      {action.label}
    </a>
  );
}

// One list of items in a group; the group name says what is true (info = applied by the service, done = finished review).
function ItemGroup({ id, group, title, note, items, guild, role }) {
  return (
    <section id={id} aria-label={title} data-group={group}>
      <h3 className="jobs-sub">{title}</h3>
      <p className="sub">{note}</p>
      <ul className="jobs-issues">
        {items.map((item) => (
          <li key={item.key} data-kind={item.kind} data-open="0" data-group={group}>
            <p>{item.meaning}</p>
            <p className="sub">
              {item.stateText}
              {item.where ? ` · ${item.where}` : ""}
            </p>
            <ItemAction action={item.action} guild={guild} role={role} />
          </li>
        ))}
      </ul>
    </section>
  );
}

export function JobsPanel({ guild, role, job, list = null, missing = false, rerunEnabled, ratioApplied = null }) {
  if (!job) {
    return (
      <section className="card jobs-panel" id="jobs-panel" aria-label="접수 작업">
        <h2>접수 작업</h2>
        <p className="sub">아직 접수한 시트가 없어요.</p>
        <JobList guild={guild} role={role} list={list} missing={missing} />
      </section>
    );
  }
  const unfinished = job.status === "queued" || job.status === "running";
  const items = jobItems(job, { guild, role, rerunEnabled, ratioApplied });
  const { todo: open, info, done } = splitItems(items);
  const rerunShown = items.some((item) => item.action?.type === "rerun");
  const decisions = decisionsLine(job.decisions);
  return (
    <section className="card jobs-panel" id="jobs-panel" aria-label="접수 작업">
      <header className="bound-head">
        <h2>접수 작업</h2>
        <span className="badge" data-binding-store={job.binding_store?.status || ""}>{jobBadgeText(job)}</span>
      </header>
      <JobList guild={guild} role={role} list={list} missing={missing} />
      {Array.isArray(list) && list.length ? (
        <p className="sub" id="jobs-selected" data-job={job.job_id}>{`이 작업: ${job.at || "시각 없음"} · ${jobBadgeText(job)}`}</p>
      ) : null}
      {job.guide?.headline ? (
        <div id="jobs-guide">
          <p className="jobs-guide">{job.guide.headline}</p>
          {job.guide.next_steps?.length ? (
            <ol className="jobs-next" id="jobs-next">
              {job.guide.next_steps.map((step) => (
                <li key={step}>{step}</li>
              ))}
            </ol>
          ) : null}
        </div>
      ) : unfinished ? null : (
        <p className="sub" id="jobs-guide-missing">이 작업에는 운영 안내가 저장되지 않았어요. 시트를 다시 올리면 새 안내가 생겨요.</p>
      )}
      <p className="sub" id="jobs-runner" data-runner={job.runner || ""} data-ran-on={job.ran_on || ""}>
        {runnerLine(job)}
      </p>
      {unfinished ? (
        <JobLive
          guild={guild}
          role={role}
          jobId={job.job_id}
          status={job.status}
          step={job.step}
          startedAt={job.status === "queued" ? job.queued_started_at : job.step_started_at}
          initialSeconds={job.status === "queued" ? job.queued_seconds : job.step_seconds}
        />
      ) : null}
      {unfinished ? null : open.length ? (
        <section id="jobs-open" aria-label="처리할 것">
          <h3 className="jobs-sub">{`처리할 것 ${open.length}개`}</h3>
          <ul className="jobs-issues">
            {open.map((item) => (
              <li key={item.key} data-kind={item.kind} data-open="1">
                <p>{item.meaning}</p>
                <p className="sub">
                  {item.stateText}
                  {item.where ? ` · ${item.where}` : ""}
                </p>
                <ItemAction action={item.action} guild={guild} role={role} />
                {item.prompt ? <CopyPrompt text={item.prompt} /> : null}
              </li>
            ))}
          </ul>
        </section>
      ) : (
        <p className="sub" id="jobs-open-none">처리할 것이 없어요.</p>
      )}
      {!unfinished && info.length ? (
        <ItemGroup
          id="jobs-info"
          group="info"
          title={`알아 둘 것 ${info.length}개`}
          note={`시트를 저장하며 서비스가 처리한 것이에요. 꼭 할 일은 아니고, 알아 두면 돼요.${info.some((item) => item.ratioPending) ? " 분배 비율은 총무가 적용해야 반영돼요." : ""}`}
          items={info}
          guild={guild}
          role={role}
        />
      ) : null}
      {!unfinished && done.length ? (
        <ItemGroup
          id="jobs-done"
          group="done"
          title={`끝난 것 ${done.length}개`}
          note="사람이 볼 차례였던 것이고, 확정에 넣으며 끝났어요."
          items={done}
          guild={guild}
          role={role}
        />
      ) : null}
      {unfinished ? null : (
        <details className="ui-fold jobs-detail">
          <summary>검사와 단계</summary>
          <ul className="jobs-gates">
            {GATE_TEXT.map(([key, label]) => (
              <li key={key}>
                {label}: {job.gates?.[key] ? "통과" : "미통과"}
              </li>
            ))}
          </ul>
          {decisions ? <p className="sub" id="jobs-decisions">{`분류: ${decisions}`}</p> : null}
          {job.steps?.length ? <p className="sub">단계: {job.steps.join(" → ")}</p> : null}
        </details>
      )}
      {!unfinished && !rerunShown && !rerunEnabled && canRerun(job) ? (
        <p className="sub">작업 서버가 꺼져 있어 다시 분류 버튼이 없어요. 시트를 다시 올려 주세요.</p>
      ) : null}
    </section>
  );
}
