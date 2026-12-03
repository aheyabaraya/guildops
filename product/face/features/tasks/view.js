import Link from "next/link";

import { MoreRows } from "../../components/ui/MoreRows";
import { PrimaryButton } from "../../components/ui/Button";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatNumber } from "../../lib/display";
import { ACTOR } from "../../lib/fixture";
import { splitVisibleRows } from "../../lib/home-groups";
import { faceHref } from "../../lib/query";
import {
  approveSummary,
  authorLine,
  characterName,
  createdByMeOf,
  creditsFor,
  runIdOf,
  todoGroups,
} from "./todo-items";
import css from "./Tasks.module.css";

function periodOf(state) {
  return state?.period || "7d";
}

function withAuthor(runs, userId) {
  return (runs || []).map((run) => ({
    ...run,
    createdByMe: createdByMeOf(run) || Boolean(userId && run.createdBy && run.createdBy === userId),
  }));
}

function GroupList({ items, renderRow, listId }) {
  const { visible, rest } = splitVisibleRows(items, 5);
  return (
    <>
      <ul className={css.list} id={listId}>
        {visible.map((item, index) => renderRow(item, index, false))}
      </ul>
      <MoreRows rest={rest}>
        <ul className={css.list}>
          {rest.map((item, index) => renderRow(item, visible.length + index, true))}
        </ul>
      </MoreRows>
    </>
  );
}

function ApprovalFacts({ run, credits, roster }) {
  return (
    <>
      <p className={css.meta}>{authorLine(run)}</p>
      <h3 className={css.title}>{`${run.boss || run.event || "이름 없는 기록"} 보상`}</h3>
      <p className={css.summary} data-approve-summary="">
        {approveSummary(run, credits)}
      </p>
      {credits ? (
        <ul className={css.people} data-approve-people="">
          {credits.map((line, index) => (
            <li key={`${line.characterId || "row"}-${index}`}>
              <span>{characterName(roster, line.characterId)}</span>
              <span>{formatNumber(line.amount)}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </>
  );
}

function ApproveActions({ guild, run, firstRoster, firstOwn, firstReject }) {
  if (run.rosterStatus === "draft") {
    return (
      <div className={css.actions} data-approve-actions="">
        <p id={firstRoster ? "approve-roster-draft" : undefined}>명단 확정 전이라 아직 반영할 수 없어요</p>
      </div>
    );
  }
  if (createdByMeOf(run)) {
    return (
      <div className={css.actions} data-approve-actions="">
        <p id={firstOwn ? "approve-own-draft" : undefined}>직접 만든 초안은 다른 승인자가 반영해요</p>
      </div>
    );
  }
  const runId = runIdOf(run);
  return (
    <div className={css.actions} data-approve-actions="">
      <form method="post" action={`/g/${guild}/approve`} className="approve-apply-form">
        <input type="hidden" name="role" value="approver" />
        <input type="hidden" name="actor" value={ACTOR.approver} />
        <input type="hidden" name="run_id" value={runId} />
        <PrimaryButton type="submit">은행에 반영해요</PrimaryButton>
      </form>
      <details className={css.reject} data-reject="">
        <summary>돌려보내요</summary>
        <form
          method="post"
          action={`/g/${guild}/reject`}
          data-refusal-form=""
          id={firstReject ? "reject-draft-form" : undefined}
        >
          <input type="hidden" name="role" value="approver" />
          <input type="hidden" name="actor" value={ACTOR.approver} />
          <input type="hidden" name="run_id" value={runId} />
          <input name="reason" required maxLength={200} aria-label="돌려보내는 이유" placeholder="돌려보내는 이유" />
          <button className="btn ghost" type="submit">
            돌려보내요
          </button>
        </form>
      </details>
    </div>
  );
}

function WaitingActions({ guild, role, state, run }) {
  const period = periodOf(state);
  if (run.rosterStatus === "draft") {
    return (
      <div className={css.actions} data-approve-actions="">
        <Link href={faceHref(guild, { role, area: "guild", tab: "raids", period })}>명단 확정하러 가기</Link>
      </div>
    );
  }
  return (
    <div className={css.actions} data-approve-actions="">
      <p>{createdByMeOf(run) ? "직접 만든 초안은 다른 승인자가 반영해요" : "승인자가 반영해요"}</p>
    </div>
  );
}

function renderApproveRow({ guild, run, credits, roster, index, flags }) {
  const firstRoster = run.rosterStatus === "draft" && flags.roster;
  const firstOwn = createdByMeOf(run) && run.rosterStatus !== "draft" && flags.own;
  const canAct = run.rosterStatus !== "draft" && !createdByMeOf(run);
  const firstReject = canAct && flags.reject;
  if (firstRoster) flags.roster = false;
  if (firstOwn) flags.own = false;
  if (firstReject) flags.reject = false;
  return (
    <li key={runIdOf(run) || index} className={`approve-item ${css.row}`} data-todo-kind="approval" data-run={runIdOf(run)}>
      <ApprovalFacts run={run} credits={credits} roster={roster} />
      <ApproveActions guild={guild} run={run} firstRoster={firstRoster} firstOwn={firstOwn} firstReject={firstReject} />
    </li>
  );
}

function renderWaitingRow({ guild, role, state, run, credits, roster, index }) {
  return (
    <li key={runIdOf(run) || index} className={css.row} data-todo-kind="waiting" data-run={runIdOf(run)}>
      <ApprovalFacts run={run} credits={credits} roster={roster} />
      <WaitingActions guild={guild} role={role} state={state} run={run} />
    </li>
  );
}

function renderConfirmRow({ guild, role, state, item }) {
  const period = periodOf(state);
  if (item.kind === "withdrawal") {
    const row = item.row;
    return (
      <li key={`w-${row.id}`} className={css.row} data-withdrawal={row.id}>
        <b>{`출금 · ${row.name}`}</b>
        <span>{formatNumber(row.amount_minor)}</span>
        {row.processed_by_me ? (
          <p className={css.note}>처리한 사람은 확인할 수 없어요</p>
        ) : (
          <form data-refusal-form method="post" action={`/g/${guild}/withdrawals`}>
            <input type="hidden" name="role" value={role} />
            <input type="hidden" name="action" value="confirm" />
            <input type="hidden" name="item_id" value={row.id} />
            <input type="hidden" name="period" value={period} />
            <PrimaryButton type="submit">확인했어요</PrimaryButton>
          </form>
        )}
      </li>
    );
  }
  const row = item.row;
  return (
    <li key={`d-${row.id}`} className={css.row} data-delivery={row.id}>
      <b>{`전달 · ${row.item} → ${row.winner}`}</b>
      {row.delivered_by_me ? (
        <p className={css.note}>처리한 사람은 확인할 수 없어요</p>
      ) : (
        <form data-refusal-form method="post" action={`/g/${guild}/deliveries`}>
          <input type="hidden" name="role" value={role} />
          <input type="hidden" name="action" value="confirm" />
          <input type="hidden" name="item_id" value={row.id} />
          <input type="hidden" name="period" value={period} />
          <PrimaryButton type="submit">확인했어요</PrimaryButton>
        </form>
      )}
    </li>
  );
}

function renderOpeningRow({ guild, role, state, row }) {
  const period = periodOf(state);
  return (
    <li key={row.id} className={css.row} data-opening={row.id}>
      <b>{`${row.source === "sheet" ? "시트" : "직접"} · ${row.lines}명 · ${formatNumber(row.total_minor)}`}</b>
      {row.created_by_me ? (
        <p className={css.note}>만든 사람은 승인할 수 없어요</p>
      ) : (
        <span className={css.actions}>
          <form data-refusal-form method="post" action={`/g/${guild}/opening`}>
            <input type="hidden" name="role" value={role} />
            <input type="hidden" name="action" value="approve" />
            <input type="hidden" name="item_id" value={row.id} />
            <input type="hidden" name="period" value={period} />
            <PrimaryButton type="submit">승인</PrimaryButton>
          </form>
          <form data-refusal-form method="post" action={`/g/${guild}/opening`}>
            <input type="hidden" name="role" value={role} />
            <input type="hidden" name="action" value="reject" />
            <input type="hidden" name="item_id" value={row.id} />
            <input type="hidden" name="period" value={period} />
            <button className="btn ghost" type="submit">
              거절
            </button>
          </form>
        </span>
      )}
    </li>
  );
}

function renderWithdrawalRow({ guild, role, state, row }) {
  const period = periodOf(state);
  return (
    <li key={row.id} className={css.row} data-withdrawal={row.id}>
      <b>{`${row.name} → ${row.receive_name}`}</b>
      <span>{formatNumber(row.amount_minor)}</span>
      <p className={css.note}>게임 안에서 준 뒤 눌러요</p>
      <div className={css.actions}>
        <form data-refusal-form method="post" action={`/g/${guild}/withdrawals`}>
          <input type="hidden" name="role" value={role} />
          <input type="hidden" name="action" value="process" />
          <input type="hidden" name="item_id" value={row.id} />
          <input type="hidden" name="period" value={period} />
          <PrimaryButton type="submit">줬어요</PrimaryButton>
        </form>
        <details className={css.reject}>
          <summary>거절</summary>
          <form data-refusal-form method="post" action={`/g/${guild}/withdrawals`}>
            <input type="hidden" name="role" value={role} />
            <input type="hidden" name="action" value="reject" />
            <input type="hidden" name="item_id" value={row.id} />
            <input type="hidden" name="period" value={period} />
            <label>
              이유
              <input type="text" name="reason" maxLength={200} required />
            </label>
            <button className="btn ghost" type="submit">
              거절하기
            </button>
          </form>
        </details>
      </div>
    </li>
  );
}

function renderDeliveryRow({ guild, role, state, item }) {
  const period = periodOf(state);
  if (item.kind === "open") {
    const row = item.row;
    return (
      <li key={row.auction_id} className={css.row} data-auction={row.auction_id}>
        <b>{`${row.item} → ${row.winner}`}</b>
        <form data-refusal-form method="post" action={`/g/${guild}/deliveries`}>
          <input type="hidden" name="role" value={role} />
          <input type="hidden" name="action" value="done" />
          <input type="hidden" name="auction_id" value={row.auction_id} />
          <input type="hidden" name="period" value={period} />
          <PrimaryButton type="submit">전달했어요</PrimaryButton>
        </form>
      </li>
    );
  }
  const row = item.row;
  return (
    <li key={row.id} className={css.row} data-delivery={row.id}>
      <b>{`${row.item} → ${row.winner}`}</b>
      <span className={`badge b-wait ${css.badge}`}>전달함 · 확인 전</span>
      <form data-refusal-form method="post" action={`/g/${guild}/deliveries`}>
        <input type="hidden" name="role" value={role} />
        <input type="hidden" name="action" value="undo" />
        <input type="hidden" name="item_id" value={row.id} />
        <input type="hidden" name="period" value={period} />
        <button className="btn ghost" type="submit">
          되돌리기
        </button>
      </form>
    </li>
  );
}

function groupIdOf(group) {
  if (group.key === "approve") return "approve-desk";
  if (group.key === "waiting") return "todo-waiting";
  if (group.key === "withdrawals") return "tasks-withdrawals";
  if (group.key === "deliveries") return "tasks-deliveries";
  if (group.key === "auctions") return "tasks-auctions";
  if (group.key === "confirm") return "post-confirm";
  if (group.key === "opening") return "opening-batches";
  return undefined;
}

function GroupBody({ guild, role, state, group, runLines, roster }) {
  const flags = { roster: true, own: true, reject: true };
  if (group.key === "approve") {
    return (
      <GroupList
        items={group.items}
        listId="approve-list"
        renderRow={(run, index) =>
          renderApproveRow({ guild, run, credits: creditsFor(runLines, runIdOf(run)), roster, index, flags })
        }
      />
    );
  }
  if (group.key === "waiting") {
    return (
      <GroupList
        items={group.items}
        renderRow={(run, index) =>
          renderWaitingRow({
            guild,
            role,
            state,
            run,
            credits: creditsFor(runLines, runIdOf(run)),
            roster,
            index,
          })
        }
      />
    );
  }
  if (group.key === "confirm") {
    return <GroupList items={group.items} renderRow={(item) => renderConfirmRow({ guild, role, state, item })} />;
  }
  if (group.key === "opening") {
    return <GroupList items={group.items} renderRow={(row) => renderOpeningRow({ guild, role, state, row })} />;
  }
  if (group.key === "withdrawals") {
    return <GroupList items={group.items} renderRow={(row) => renderWithdrawalRow({ guild, role, state, row })} />;
  }
  if (group.key === "deliveries") {
    return <GroupList items={group.items} renderRow={(item) => renderDeliveryRow({ guild, role, state, item })} />;
  }
  if (group.key === "auctions") {
    const period = periodOf(state);
    return (
      <GroupList
        items={group.items}
        renderRow={(row) => (
          <li key={row.auction_id} className={css.row}>
            <b>{row.item}</b>
            <Link href={faceHref(guild, { role, area: "bid", period })}>마감하러 가기</Link>
          </li>
        )}
      />
    );
  }
  if (group.key === "candidates") {
    const period = periodOf(state);
    const n = group.items[0]?.n || group.count;
    return (
      <ul className={css.list} id="todo-candidates">
        <li className={css.row}>
          <b>{`시트에서 온 명단 후보 ${n}명`}</b>
          <p className={css.note}>확인하면 캐릭터가 생겨요</p>
          <Link href={faceHref(guild, { role, area: "guild", tab: "roster", period })}>확인하기</Link>
        </li>
      </ul>
    );
  }
  return null;
}

export function TodoList({ guild, role, state, inbox, pendingRuns, candidates, runLines, roster }) {
  if (role !== "operator" && role !== "approver") return null;
  const groups = todoGroups({ role, inbox, pendingRuns, candidates });
  return (
    <section id="tasks-area" className={css.wrap}>
      <PageHeader title="할 일" />
      {groups.length ? (
        <div className={css.groups}>
          {groups.map((group) => (
            <section
              key={group.key}
              className={`${css.group}${group.key === "approve" ? ` ${css.approve}` : ""}`}
              data-todo-group={group.key}
              id={groupIdOf(group)}
            >
              <h2>{`${group.title} ${group.count}`}</h2>
              <GroupBody guild={guild} role={role} state={state} group={group} runLines={runLines} roster={roster} />
            </section>
          ))}
        </div>
      ) : (
        <p id="todo-empty" className={css.empty}>
          할 일이 없어요
        </p>
      )}
    </section>
  );
}

export async function TasksArea({ guild, role, state, live, extras }) {
  if (live) {
    return (
      <section id="tasks-area" className={css.wrap}>
        <PageHeader title="할 일" />
        <p className="dim">실제 데이터 화면에는 처리할 요청이 아직 없어요.</p>
      </section>
    );
  }
  const { cookies } = await import("next/headers");
  const { resolveGuildAccess } = await import("../../lib/data/access");
  const { sessionCookieName } = await import("../../lib/data/session");
  const jar = await cookies();
  const access = await resolveGuildAccess({
    guildId: guild,
    roleHint: role,
    cookieValue: jar.get(sessionCookieName())?.value || "",
  });
  const userId = access.session?.userId || extras?.userId || "";
  let inbox = null;
  if (access.ok && userId && typeof access.store.operatorInbox === "function") {
    try {
      inbox = await access.store.operatorInbox(guild, userId);
    } catch {
      inbox = null;
    }
  }
  let candidates = [];
  if (role === "operator" && userId && typeof access.store.sheetCandidates === "function") {
    try {
      candidates = (await access.store.sheetCandidates({ guildId: guild, userId })) || [];
    } catch {
      candidates = [];
    }
  }
  const pendingRuns = withAuthor(extras?.pendingRuns, userId);
  const draftIds = pendingRuns.filter((run) => run.status !== "approved").map(runIdOf).filter(Boolean);
  let runLines = [];
  if (draftIds.length && userId && typeof access.store.runLinesRead === "function") {
    try {
      runLines = (await access.store.runLinesRead({ guildId: guild, userId, runIds: draftIds })) || [];
    } catch {
      runLines = [];
    }
  }
  return (
    <TodoList
      guild={guild}
      role={role}
      state={state}
      inbox={inbox}
      pendingRuns={pendingRuns}
      candidates={candidates}
      runLines={runLines}
      roster={extras?.roster || []}
    />
  );
}
