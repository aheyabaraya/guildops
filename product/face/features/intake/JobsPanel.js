import { canRerun } from "../../lib/jobs/rerun.js";
import { decisionsLine, jobItems, splitItems } from "../../lib/jobs/actions.js";
import { jobBadgeText, jobStatusText, runnerLine } from "../../lib/jobs/db-view.js";
import { splitVisibleRows } from "../../lib/home-groups.js";
import { JobLive } from "./JobLive.js";
import { ItemAction } from "./JobResult.js";
import css from "./JobsPanel.module.css";

// 접수 작업 (B4). Staff only: the page never loads this for members. Technical words live here, in 기록.
const GATE_TEXT = [
  ["confirmed_ok", "확정 조건"],
  ["strict_pass", "엄격 검사"],
  ["verify_pass", "검증 통과"],
];

export function jobStatusLabel(job) {
  return jobStatusText(job?.status);
}

function JobRow({ guild, role, row }) {
  return (
    <li data-job={row.job_id} data-status={row.status}>
      <a
        href={`/g/${guild}?role=${role}&area=intake&job=${row.job_id}`}
        aria-current={row.selected ? "true" : undefined}
      >
        <span className="jobs-list-at">{row.at || "시각 없음"}</span>
        <span className="badge">{row.status_text}</span>
        <span className="sub">{`보낸 곳 ${row.runner || "지정 없음"} · ${row.ran_on_text}${row.rerun ? " · 다시 분류" : ""}`}</span>
      </a>
    </li>
  );
}

function JobList({ guild, role, list, missing }) {
  if (!Array.isArray(list) || list.length < 1) return null;
  const { visible, rest } = splitVisibleRows(list, 5);
  const restOpen = rest.some((row) => row.selected);
  return (
    <nav className={`jobs-list ${css.list}`} id="jobs-list" aria-label="접수 작업 목록">
      <h3 className="jobs-sub">{`최근 작업 ${list.length}개`}</h3>
      {missing ? <p className="sub" id="jobs-missing">고른 작업은 이 길드 목록에 없어요. 가장 최근 작업을 보여 줘요.</p> : null}
      <ol>
        {visible.map((row) => (
          <JobRow key={row.job_id} guild={guild} role={role} row={row} />
        ))}
      </ol>
      {rest.length ? (
        <details className={css.more} open={restOpen || undefined}>
          <summary>
            <span className={css.moreOpen}>{`더 보기 (${rest.length})`}</span>
            <span className={css.moreClose}>접기</span>
          </summary>
          <ol>
            {rest.map((row) => (
              <JobRow key={row.job_id} guild={guild} role={role} row={row} />
            ))}
          </ol>
        </details>
      ) : null}
    </nav>
  );
}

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
  const { done } = splitItems(items);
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
      <ul className="jobs-gates">
        {GATE_TEXT.map(([key, label]) => (
          <li key={key}>
            {label}: {job.gates?.[key] ? "통과" : "미통과"}
          </li>
        ))}
      </ul>
      {decisions ? <p className="sub" id="jobs-decisions">{`분류: ${decisions}`}</p> : null}
      {job.steps?.length ? <p className="sub">단계: {job.steps.join(" → ")}</p> : null}
      {!unfinished && !rerunShown && !rerunEnabled && canRerun(job) ? (
        <p className="sub">작업 서버가 꺼져 있어 다시 분류 버튼이 없어요. 시트를 다시 올려 주세요.</p>
      ) : null}
    </section>
  );
}
