import { cookies } from "next/headers";

import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { MetricCard } from "../../components/ui/MetricCard";
import { PrimaryButton } from "../../components/ui/Button";
import { resolveGuildAccess } from "../../lib/data/access";
import { sessionCookieName } from "../../lib/data/session";
import { figureMinor } from "../../lib/display";
import { entryKindLabel, requestStatusLabel } from "../../lib/personal-bank";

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
  const me = bank.me;
  const readOnly = Boolean(access.readOnly);
  return (
    <div id="bank-personal">
      {me ? (
        <>
          <div className="chips">
            <MetricCard
              id="my-personal-balance"
              label="내 잔액"
              scope={me.name}
              value={figureMinor(me.balance_minor)}
            />
            <MetricCard
              id="my-open-request"
              label="요청 중 출금"
              scope="처리 전"
              value={figureMinor(me.open_request_minor)}
            />
          </div>
          <DataTable
            id="my-personal-entries"
            columns={[
              { key: "date", label: "날짜" },
              { key: "kind", label: "내역", render: (row) => entryKindLabel(row.kind) },
              { key: "amount_minor", label: "금액", align: "end", render: (row) => figureMinor(row.amount_minor) },
              {
                key: "confirmed",
                label: "확인",
                render: (row) =>
                  row.confirmed ? <span className="badge b-ok">확인됨</span> : <span className="badge b-wait">미확인</span>,
              },
            ]}
            rows={me.entries || []}
            empty="내역이 아직 없어요."
          />
          {readOnly ? null : (
            <form data-refusal-form method="post" action={`/g/${guild}/withdrawals`} id="withdraw-form" className="card withdraw-form">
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
          )}
          <section id="my-withdrawals">
            <h3 className="sub">내 출금 요청</h3>
            {(bank.requests || []).length ? (
              <ul className="request-list">
                {bank.requests.map((row) => (
                  <li key={row.id} className="row" data-status={row.status}>
                    <span className="dim">{row.date}</span>
                    <span className="main">{`${figureMinor(row.amount_minor)} → ${row.receive_name}`}</span>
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
                  </li>
                ))}
              </ul>
            ) : (
              <p className="dim">요청이 아직 없어요.</p>
            )}
          </section>
        </>
      ) : (
        <EmptyState>내 캐릭터가 아직 연결되지 않았어요.</EmptyState>
      )}
      {Array.isArray(bank.members) ? (
        <DataTable
          id="bank-members"
          columns={[
            { key: "name", label: "구성원" },
            { key: "balance_minor", label: "잔액", align: "end", render: (row) => figureMinor(row.balance_minor) },
            {
              key: "open_request_minor",
              label: "요청 중",
              align: "end",
              render: (row) => figureMinor(row.open_request_minor),
            },
          ]}
          rows={bank.members}
          empty="구성원이 아직 없어요."
        />
      ) : null}
    </div>
  );
}
