import { cookies } from "next/headers";
import Link from "next/link";

import { EmptyState } from "../../components/ui/EmptyState";
import { PageHeader } from "../../components/ui/PageHeader";
import { PrimaryButton } from "../../components/ui/Button";
import { resolveGuildAccess } from "../../lib/data/access";
import { sessionCookieName } from "../../lib/data/session";
import { figureMinor } from "../../lib/display";
import { faceHref } from "../../lib/query";

async function inboxFor(guild, role) {
  const jar = await cookies();
  const access = await resolveGuildAccess({
    guildId: guild,
    roleHint: role,
    cookieValue: jar.get(sessionCookieName())?.value || "",
  });
  const userId = access.session?.userId || "";
  if (!access.ok || !userId || typeof access.store.operatorInbox !== "function") return null;
  try {
    return await access.store.operatorInbox(guild, userId);
  } catch {
    return null;
  }
}

// 처리함 (operator). Pay or hand over in game first, then press the button. No bulk action.
export async function TasksArea({ guild, role, state, live }) {
  if (live) {
    return (
      <section id="tasks-area" className="tasks-area">
        <PageHeader title="처리함" />
        <EmptyState>실제 데이터 화면에는 처리할 요청이 아직 없어요.</EmptyState>
      </section>
    );
  }
  const inbox = await inboxFor(guild, role);
  if (!inbox) return <EmptyState>처리함은 총무만 봐요.</EmptyState>;
  const period = state.period || "7d";
  const unconfirmed = (inbox.withdrawals_unconfirmed || []).length;
  return (
    <section id="tasks-area" className="tasks-area">
      <PageHeader title="처리함" />
      <p className="dim" id="tasks-unconfirmed">{`미확인 ${unconfirmed}건`}</p>
      <section className="card" id="tasks-withdrawals">
        <h2 className="sub">출금 요청</h2>
        <p className="note">게임 안에서 먼저 준 뒤 눌러요.</p>
        {(inbox.withdrawals_open || []).length ? (
          <ul className="task-list">
            {inbox.withdrawals_open.map((row) => (
              <li key={row.id} className="row task-row" data-withdrawal={row.id}>
                <span className="main">{`${row.name} → ${row.receive_name}`}</span>
                <span className="num">{figureMinor(row.amount_minor)}</span>
                <span className="dim">{row.date}</span>
                <form data-refusal-form method="post" action={`/g/${guild}/withdrawals`}>
                  <input type="hidden" name="role" value={role} />
                  <input type="hidden" name="action" value="process" />
                  <input type="hidden" name="item_id" value={row.id} />
                  <input type="hidden" name="period" value={period} />
                  <PrimaryButton type="submit">처리함</PrimaryButton>
                </form>
                <details className="task-reject">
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
              </li>
            ))}
          </ul>
        ) : (
          <p className="dim">기다리는 출금 요청이 없어요.</p>
        )}
      </section>
      <section className="card" id="tasks-deliveries">
        <h2 className="sub">아이템 전달</h2>
        {(inbox.deliveries_open || []).length ? (
          <ul className="task-list">
            {inbox.deliveries_open.map((row) => (
              <li key={row.auction_id} className="row task-row" data-auction={row.auction_id}>
                <span className="main">{`${row.item} → ${row.winner}`}</span>
                <form data-refusal-form method="post" action={`/g/${guild}/deliveries`}>
                  <input type="hidden" name="role" value={role} />
                  <input type="hidden" name="action" value="done" />
                  <input type="hidden" name="auction_id" value={row.auction_id} />
                  <input type="hidden" name="period" value={period} />
                  <PrimaryButton type="submit">전달함</PrimaryButton>
                </form>
              </li>
            ))}
          </ul>
        ) : (
          <p className="dim">전달할 아이템이 없어요.</p>
        )}
        {(inbox.deliveries_done || []).filter((row) => !row.confirmed).length ? (
          <ul className="task-list task-done">
            {inbox.deliveries_done
              .filter((row) => !row.confirmed)
              .map((row) => (
                <li key={row.id} className="row task-row" data-delivery={row.id}>
                  <span className="main">{`${row.item} → ${row.winner}`}</span>
                  <span className="badge b-wait">전달함 · 미확인</span>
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
              ))}
          </ul>
        ) : null}
      </section>
      <section className="card" id="tasks-auctions">
        <h2 className="sub">경매</h2>
        {(inbox.auctions_to_close || []).length ? (
          <ul className="task-list">
            {inbox.auctions_to_close.map((row) => (
              <li key={row.auction_id} className="row">
                <span className="main">{row.item}</span>
                <Link href={faceHref(guild, { role, area: "bid", period })}>마감하러 가기</Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="dim">마감할 경매가 없어요.</p>
        )}
      </section>
    </section>
  );
}

// 사후 확인 (approver): processed withdrawals, delivered items, opening-balance drafts.
// The person who processed or proposed something cannot confirm it.
export async function PostConfirm({ guild, role, state, live }) {
  if (role !== "approver" || live) return null;
  const inbox = await inboxFor(guild, role);
  if (!inbox) return null;
  const period = state.period || "7d";
  const withdrawals = inbox.withdrawals_unconfirmed || [];
  const deliveries = (inbox.deliveries_done || []).filter((row) => !row.confirmed);
  const batches = inbox.opening_batches || [];
  // Nothing waiting: one line, not two empty cards.
  if (!withdrawals.length && !deliveries.length && !batches.length) {
    return (
      <section id="post-confirm" className="card post-confirm post-confirm-empty">
        <h2 className="sub">사후 확인</h2>
        <p className="dim">확인할 처리와 기다리는 시작 잔액이 없어요.</p>
      </section>
    );
  }
  return (
    <>
    <section id="post-confirm" className="card post-confirm">
      <h2 className="sub">사후 확인</h2>
      {!withdrawals.length && !deliveries.length ? <p className="dim">확인할 처리가 없어요.</p> : null}
      <ul className="task-list">
        {withdrawals.map((row) => (
          <li key={`w-${row.id}`} className="row" data-withdrawal={row.id}>
            <span className="main">{`출금 · ${row.name}`}</span>
            <span className="num">{figureMinor(row.amount_minor)}</span>
            {row.processed_by_me ? (
              <span className="dim">처리한 사람은 확인할 수 없어요</span>
            ) : (
              <form data-refusal-form method="post" action={`/g/${guild}/withdrawals`}>
                <input type="hidden" name="role" value={role} />
                <input type="hidden" name="action" value="confirm" />
                <input type="hidden" name="item_id" value={row.id} />
                <input type="hidden" name="period" value={period} />
                <PrimaryButton type="submit">확인</PrimaryButton>
              </form>
            )}
          </li>
        ))}
        {deliveries.map((row) => (
          <li key={`d-${row.id}`} className="row" data-delivery={row.id}>
            <span className="main">{`전달 · ${row.item} → ${row.winner}`}</span>
            {row.delivered_by_me ? (
              <span className="dim">처리한 사람은 확인할 수 없어요</span>
            ) : (
              <form data-refusal-form method="post" action={`/g/${guild}/deliveries`}>
                <input type="hidden" name="role" value={role} />
                <input type="hidden" name="action" value="confirm" />
                <input type="hidden" name="item_id" value={row.id} />
                <input type="hidden" name="period" value={period} />
                <PrimaryButton type="submit">확인</PrimaryButton>
              </form>
            )}
          </li>
        ))}
      </ul>
    </section>
    <section className="card post-confirm-opening">
      <div id="opening-batches">
        <h3 className="sub">시작 잔액</h3>
        {batches.length ? (
          <ul className="task-list">
            {batches.map((row) => (
              <li key={row.id} className="row" data-opening={row.id}>
                <span className="main">{`${row.source === "sheet" ? "시트" : "직접"} · ${row.lines}명`}</span>
                <span className="num">{figureMinor(row.total_minor)}</span>
                {row.created_by_me ? (
                  <span className="dim">만든 사람은 승인할 수 없어요</span>
                ) : (
                  <span className="candidate-actions">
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
            ))}
          </ul>
        ) : (
          <p className="dim">기다리는 시작 잔액이 없어요.</p>
        )}
      </div>
    </section>
    </>
  );
}
