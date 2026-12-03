import Link from "next/link";

import { MetricCard } from "../../components/ui/MetricCard";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatNumber } from "../../lib/display";
import { hasBankTotals, publicBankRows } from "../../lib/bank-display";
import { BANK_CHIPS, BANK_TABS, bankChipsFor, bankScreenTab, faceHref } from "../../lib/query";
import { SourceLinks } from "../guild/SourceLinks";
import { screenSourceLinks } from "../guild/sheet-grid";
import { TabNav } from "../shell/TabNav";
import { BankTable } from "./client/BankTable";
import { PersonalBank } from "./personal";
import { weeklyResetFor } from "../../lib/games/calendar";
import { WEEK_UNVERIFIED_NOTE, weekRange } from "../../lib/games/week";
import css from "./Bank.module.css";

const CHIP_TABLE = {
  split: { id: "bank-table", empty: "정산 내역이 아직 없어요.", wrapId: null },
  sales: { id: "sales-table", empty: "판매 내역이 아직 없어요.", wrapId: null },
  ledger: { id: "ledger-table", empty: "입출금이 아직 없어요.", wrapId: "ledger" },
  support: { id: "support-table", empty: "지원 시트가 아직 없어요.", wrapId: "support-list" },
  warehouse: { id: "warehouse-table", empty: "길드창고 시트가 아직 없어요.", wrapId: "warehouse-list" },
};

function BankTotals({ totals }) {
  if (!hasBankTotals(totals)) return null;
  return (
    <div id="bank-totals" className={`chips ${css.span}`}>
      <MetricCard
        id="bank-guild-balance"
        className="bank-balance"
        label="길드 보유금"
        scope="지금 잔액"
        value={formatNumber(totals.guild_bank_minor)}
      />
      <MetricCard
        id="bank-remainder"
        className="bank-remainder"
        label="길드 잔여"
        scope="길드에 남은 값"
        value={formatNumber(totals.remainder_minor)}
      />
      <MetricCard
        id="bank-posted-range"
        className="bank-posted"
        label="기간 확정 분배"
        scope="이 기간 반영 합"
        value={formatNumber(totals.posted_in_range_minor)}
      />
    </div>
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

function GuildBank({ guild, game, state, data, tab, frame, bound }) {
  const chips = bankChipsFor(frame);
  const base = publicBankRows(data?.rows, { includeAmounts: true });
  const weekly = tab === "split" ? withWeeks(base, game) : { rows: base, unverified: false };
  const spec = CHIP_TABLE[tab] || CHIP_TABLE.split;
  const chipLabel = (BANK_CHIPS.find(([id]) => id === tab) || BANK_CHIPS[0])[1];
  const sourceHref = faceHref(guild, { ...state, area: "guild", tab: "source", sort: "" });
  const sourceScreen = tab === "split" || tab === "sales" ? `bank/${tab}` : "";
  const sourceLinks = sourceScreen ? (
    <SourceLinks id={`bank-${tab}-source-links`} links={screenSourceLinks(bound, sourceScreen)} sourceHref={sourceHref} />
  ) : null;
  const table = <BankTable id={spec.id} rows={weekly.rows} empty={spec.empty} />;
  const body = spec.wrapId ? (
    <div id={spec.wrapId} className={css.body}>
      {table}
    </div>
  ) : (
    table
  );
  return (
    <>
      <nav id="bank-chips" className={css.chips} aria-label="은행 줄 종류">
        {chips.map(([id, label]) => (
          <Link
            key={id}
            href={faceHref(guild, { ...state, tab: id })}
            prefetch={false}
            data-nav="chip"
            aria-current={tab === id ? "page" : undefined}
          >
            {label}
          </Link>
        ))}
      </nav>
      <div className={`${css.board} ${css.guild}`}>
        <BankTotals totals={data?.totals} />
        <article className={css.card}>
          <div className={css.titleRow}>
            <h2 className={css.k}>{chipLabel}</h2>
            {sourceLinks}
            {tab === "split" && weekly.unverified ? (
              <details id="week-unverified" className={css.info}>
                <summary>ⓘ</summary>
                <p>{WEEK_UNVERIFIED_NOTE}</p>
              </details>
            ) : null}
          </div>
          {body}
        </article>
      </div>
    </>
  );
}

export function BankArea({ guild, role, game, state, data, tab, frame, bound = null }) {
  return (
    <section className={`bank-area ${css.area}`} id="bank-area">
      <PageHeader title="은행관리" />
      <TabNav guild={guild} state={state} tabs={BANK_TABS} current={bankScreenTab(tab)} />
      {tab === "personal" ? (
        <PersonalBank guild={guild} role={role} state={state} live={Boolean(frame)} />
      ) : (
        <GuildBank guild={guild} game={game} state={state} data={data} tab={tab} frame={frame} bound={bound} />
      )}
    </section>
  );
}
