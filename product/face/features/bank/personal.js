import { cookies } from "next/headers";

import { EmptyState } from "../../components/ui/EmptyState";
import { MetricCard } from "../../components/ui/MetricCard";
import { PrimaryButton } from "../../components/ui/Button";
import { resolveGuildAccess } from "../../lib/data/access";
import { sessionCookieName } from "../../lib/data/session";
import { formatNumber } from "../../lib/display";
import { entryKindLabel, requestStatusLabel } from "../../lib/personal-bank";
import { Fold } from "./client/Fold";
import { WithdrawSheet } from "./client/WithdrawSheet";
import css from "./Bank.module.css";

function EntryLine({ row }) {
  return (
    <div className={css.line}>
      <span className={css.date}>{row.date}</span>
      <span>{entryKindLabel(row.kind)}</span>
      <span className={css.amt}>{formatNumber(row.amount_minor)}</span>
      {row.confirmed ? <span className="badge b-ok">확인됨</span> : <span className="badge b-wait">미확인</span>}
    </div>
  );
}

function RequestLine({ row, guild, role, readOnly }) {
  return (
    <div className={css.line} data-status={row.status}>
      <span className={css.date}>{row.date}</span>
      <span>{`${formatNumber(row.amount_minor)} → ${row.receive_name}`}</span>
      <span className={row.status === "processed" ? "badge b-ok" : row.status === "rejected" ? "badge b-warn" : "badge b-calc"}>
        {requestStatusLabel(row)}
      </span>
      {row.status === "rejected" && row.reason ? <span className="dim">{row.reason}</span> : null}
      {row.status === "requested" && !readOnly ? (
        <form data-refusal-form method="post" action={`/g/${guild}/withdrawals`}>
          <input type="hidden" name="role" value={role} />
          <input type="hidden" name="action" value="cancel" />
          <input type="hidden" name="item_id" value={row.id} />
          <button className="btn ghost" type="submit">
            취소
          </button>
        </form>
      ) : null}
    </div>
  );
}

function MemberLine({ row }) {
  return (
    <div className={css.member}>
      <span>{row.name}</span>
      <span className={css.amt}>{formatNumber(row.balance_minor)}</span>
      <span className={css.date}>요청 중 {formatNumber(row.open_request_minor)}</span>
    </div>
  );
}

function WithdrawForm({ guild, role, state, bank, me }) {
  return (
    <form data-refusal-form method="post" action={`/g/${guild}/withdrawals`} id="withdraw-form" className="withdraw-form">
      <input type="hidden" name="role" value={role} />
      <input type="hidden" name="action" value="request" />
      <input type="hidden" name="period" value={state.period || "7d"} />
      <label>
        금액
        <input type="text" inputMode="numeric" name="amount_minor" required />
      </label>
      <label>
        받을 캐릭터
        <select name="receive_character" defaultValue={me.character_id}>
          {(bank.receivable || []).map((row) => (
            <option key={row.character_id} value={row.character_id}>
              {row.name}
            </option>
          ))}
        </select>
      </label>
      <PrimaryButton type="submit">출금 요청</PrimaryButton>
      <span className="dim">총무가 게임 안에서 준 뒤 처리해요.</span>
    </form>
  );
}

export function PersonalBankView({ guild, role, state, bank, readOnly }) {
  const me = bank?.me;
  const entries = me?.entries || [];
  const requests = bank?.requests || [];
  return (
    <div id="bank-personal" className={css.board}>
      {me ? (
        <>
          <article className={css.card}>
            <MetricCard
              id="my-personal-balance"
              className={css.balanceMetric}
              label="내 잔액"
              value={formatNumber(me.balance_minor)}
            />
            <p id="my-open-request" className={css.note}>
              {`요청 중 출금 ${formatNumber(me.open_request_minor)} · 처리 전`}
            </p>
            {readOnly ? null : (
              <WithdrawSheet>
                <WithdrawForm guild={guild} role={role} state={state} bank={bank} me={me} />
              </WithdrawSheet>
            )}
          </article>
          <article id="my-personal-entries" className={css.card}>
            <h2 className={css.k}>내역</h2>
            {entries.length ? (
              <Fold>
                {entries.map((row, index) => (
                  <EntryLine key={row.id ?? index} row={row} />
                ))}
              </Fold>
            ) : (
              <p className={css.empty}>내역이 아직 없어요.</p>
            )}
          </article>
          <article id="my-withdrawals" className={css.card}>
            <h2 className={css.k}>내 출금 요청</h2>
            {requests.length ? (
              <Fold>
                {requests.map((row) => (
                  <RequestLine key={row.id} row={row} guild={guild} role={role} readOnly={readOnly} />
                ))}
              </Fold>
            ) : (
              <p className={css.empty}>요청이 아직 없어요.</p>
            )}
          </article>
        </>
      ) : (
        <article className={css.card}>
          <EmptyState>내 캐릭터가 아직 연결되지 않았어요.</EmptyState>
        </article>
      )}
      {Array.isArray(bank?.members) ? (
        <article id="bank-members" className={css.card}>
          <h2 className={css.k}>구성원 잔액</h2>
          {bank.members.length ? (
            <Fold>
              {bank.members.map((row) => (
                <MemberLine key={row.character_id} row={row} />
              ))}
            </Fold>
          ) : (
            <p className={css.empty}>구성원이 아직 없어요.</p>
          )}
        </article>
      ) : null}
    </div>
  );
}

// 개인 은행 (F3, D76). Members see only their own balance, history and requests.
// Operator/approver also see every member's balance. Withdrawals are requested here and
// processed by the operator after paying in game.
export async function PersonalBank({ guild, role, state, live }) {
  if (live) {
    return (
      <div id="bank-personal">
        <EmptyState>실제 데이터 화면에는 개인 은행 원장이 아직 없어요. 시트 결과 연결 뒤에 보여요.</EmptyState>
      </div>
    );
  }
  const jar = await cookies();
  const access = await resolveGuildAccess({
    guildId: guild,
    roleHint: role,
    cookieValue: jar.get(sessionCookieName())?.value || "",
  });
  const userId = access.session?.userId || "";
  let bank = null;
  if (access.ok && userId && typeof access.store.bankPersonal === "function") {
    try {
      bank = await access.store.bankPersonal(guild, userId);
    } catch {
      bank = null;
    }
  }
  if (!bank) {
    return (
      <div id="bank-personal">
        <EmptyState>이 화면은 길드에 들어온 사람만 봐요.</EmptyState>
      </div>
    );
  }
  return (
    <PersonalBankView
      guild={guild}
      role={role}
      state={state}
      bank={bank}
      readOnly={Boolean(access.readOnly)}
    />
  );
}
