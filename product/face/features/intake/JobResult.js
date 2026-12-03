import { jobItems, splitItems } from "../../lib/jobs/actions.js";
import styles from "../../components/IntakeScreen.module.css";
import { CopyPrompt } from "./CopyPrompt.js";

export function ItemAction({ action, guild, role }) {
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

function tabPrefix(item) {
  const match = String(item?.where || "").match(/^‘([^’]+)’ 탭/);
  return match ? `‘${match[1]}’ 탭: ` : "";
}

function withStop(text) {
  const value = String(text || "").trim();
  if (!value) return "";
  return /[.요]$/.test(value) ? value : `${value}.`;
}

export function noteSentence(item) {
  const body = [item?.meaning, item?.stateText].filter(Boolean).join(" ");
  return `${tabPrefix(item)}${withStop(body)}`;
}

function TodoList({ items, guild, role }) {
  if (!items.length) return null;
  return (
    <section id="intake-todo" aria-label="처리할 것">
      <h3>{`처리할 것 ${items.length}개`}</h3>
      <ul className={`jobs-issues ${styles.issueList}`}>
        {items.map((item) => (
          <li key={item.key} className={styles.issueRow} data-kind={item.kind} data-open="1">
            <p>{item.meaning}</p>
            {item.where ? <p className="sub">{item.where}</p> : null}
            {item.action ? (
              <div className={styles.issueAction}>
                <ItemAction action={item.action} guild={guild} role={role} />
              </div>
            ) : null}
            {item.prompt ? <CopyPrompt text={item.prompt} /> : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

function FailedBody({ onRefetch }) {
  return (
    <div id="intake-failed">
      <p>이 시트를 끝까지 읽지 못했어요.</p>
      {onRefetch ? (
        <button className="btn" type="button" onClick={onRefetch}>
          다시 해요
        </button>
      ) : (
        <a className="btn" href="#intake-file">
          다시 해요
        </a>
      )}
      <p className="sub">자세한 내용은 아래 기록에 있어요.</p>
    </div>
  );
}

function NotesList({ items, guild, role }) {
  if (!items.length) return null;
  return (
    <section id="intake-notes" aria-label="알아 둘 것">
      <h3>알아 둘 것</h3>
      <ul className={styles.issueList}>
        {items.map((item) => (
          <li key={item.key} className={styles.issueRow} data-kind={item.kind} data-group="info">
            <p>{noteSentence(item)}</p>
            {item.action && !item.ratioPending ? (
              <div className={styles.issueAction}>
                <ItemAction action={item.action} guild={guild} role={role} />
              </div>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function JobResult({ job, guild, role, linkEnabled = false, onRefetch = null, ratioApplied = null }) {
  if (!job || job.status === "queued" || job.status === "running") return null;
  const items = jobItems(job, { guild, role, rerunEnabled: linkEnabled, ratioApplied });
  const { todo, info } = splitItems(items);
  const failed = job.status === "failed";
  if (failed || todo.length) {
    return (
      <>
        {failed ? <FailedBody onRefetch={onRefetch} /> : null}
        <TodoList items={todo} guild={guild} role={role} />
      </>
    );
  }
  const headline = job.guide?.headline || "시트를 넣었어요.";
  const next = job.guide?.next_steps || [];
  return (
    <>
      <p className="jobs-guide">{headline}</p>
      {next.length ? (
        <ol id="intake-next">
          {next.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      ) : null}
      <NotesList items={info} guild={guild} role={role} />
    </>
  );
}
