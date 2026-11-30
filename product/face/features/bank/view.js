import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { MetricCard } from "../../components/ui/MetricCard";
import { PageHeader } from "../../components/ui/PageHeader";
import { StatusLabel } from "../../components/ui/StatusLabel";
import { evidenceDisplay, fieldOrMissing, hasBankTotals, publicBankRows } from "../../lib/bank-display";
import { figureMinor, stateLabel } from "../../lib/display";
import { bankTabsFor } from "../../lib/query";
import { TabNav } from "../shell/TabNav";
import { BankTable } from "./client/BankTable";
import { PersonalBank } from "./personal";
import { weeklyResetFor } from "../../lib/games/calendar";
import { WEEK_UNVERIFIED_NOTE, weekRange } from "../../lib/games/week";

function BankTotals({ totals }) {
  if (!hasBankTotals(totals)) return null;
  return (
    <div id="bank-totals" className="chips">
      <MetricCard
        id="bank-guild-balance"
        className="bank-balance"
        label="길드 보유금"
        scope="지금 잔액"
        value={figureMinor(totals.guild_bank_minor)}
      />
      <MetricCard
        id="bank-remainder"
        className="bank-remainder"
        label="길드 잔여"
        scope="길드에 남은 값"
        value={figureMinor(totals.remainder_minor)}
      />
      <MetricCard
        id="bank-posted-range"
        className="bank-posted"
        label="기간 확정 분배"
        scope="이 기간 반영 합"
        value={figureMinor(totals.posted_in_range_minor)}
      />
    </div>
  );
}

function ChecksPanel({ rows }) {
  return (
    <section id="checks">
      <p className="note">검산은 원장이 아니에요</p>
      <DataTable
        wrapClassName="bank-check-wrap"
        columns={[
          {
            key: "state",
            label: "상태",
            render: (row) => <StatusLabel status={stateLabel(row.state)} />,
          },
          {
            key: "date",
            label: "날짜",
            hideOnMobile: true,
            render: (row) => fieldOrMissing(row.date),
          },
          {
            key: "label",
            label: "항목",
          },
          {
            key: "note",
            label: "근거",
            hideOnMobile: true,
            render: (row) => evidenceDisplay(row),
          },
        ]}
        rows={rows}
        empty="검산 시트가 아직 없어요."
      />
    </section>
  );
}

// 정산 내역: each row carries the week it falls in (game weekly reset, or Monday 00:00 KST).
function withWeeks(rows, game) {
  const reset = weeklyResetFor(game);
  let unverified = false;
  const out = rows.map((row) => {
    const range = weekRange(row.date, reset);
    if (!range) return row;
    if (range.unverified) unverified = true;
    return { ...row, week_label: range.label };
  });
  return { rows: out, unverified };
}

export function BankArea({ guild, role, game, state, data, tab, frame }) {
  const tabs = bankTabsFor(frame);
  const includeAmounts = tab !== "checks";
  const base = publicBankRows(data.rows, { includeAmounts });
  const weekly = tab === "split" ? withWeeks(base, game) : { rows: base, unverified: false };
  const rows = weekly.rows;
  return (
    <section className="bank-area" id="bank-area">
      <PageHeader title="은행관리" description="누구나 봐요. 은행에 넣는 건 승인자만 해요." />
      <BankTotals totals={data.totals} />
      <div className="card">
        <TabNav guild={guild} state={state} tabs={tabs} current={tab} />
        {tab === "split" ? (
          <>
            {weekly.unverified ? (
              <p className="note" id="week-unverified">
                {WEEK_UNVERIFIED_NOTE}
              </p>
            ) : null}
            <BankTable id="bank-table" rows={rows} empty="정산 내역이 아직 없어요." />
          </>
        ) : null}
        {tab === "personal" ? <PersonalBank guild={guild} role={role} state={state} live={Boolean(frame)} /> : null}
        {tab === "sales" ? <EmptyState>판매·입찰은 다음 단계에서 열려요.</EmptyState> : null}
        {tab === "ledger" ? (
          <div id="ledger">
            <BankTable id="ledger-table" rows={rows} empty="입출금이 아직 없어요." />
          </div>
        ) : null}
        {tab === "support" ? (
          <div id="support-list">
            <BankTable id="support-table" rows={rows} empty="지원 시트가 아직 없어요." />
          </div>
        ) : null}
        {tab === "checks" ? <ChecksPanel rows={rows} /> : null}
        {tab === "warehouse" ? (
          <div id="warehouse-list">
            <BankTable id="warehouse-table" rows={rows} empty="길드창고 시트가 아직 없어요." />
          </div>
        ) : null}
      </div>
    </section>
  );
}
