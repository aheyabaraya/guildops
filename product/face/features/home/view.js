import Link from "next/link";

import { PowerColumnNote } from "../../components/PowerColumnNote";
import { PageHeader } from "../../components/ui/PageHeader";
import { StatusLabel } from "../../components/ui/StatusLabel";
import { combatText, formatMeasuredAt, raidStateLabel } from "../../lib/display";
import { splitVisibleRows } from "../../lib/home-groups";
import { itemStatusLabel } from "../../lib/labels";
import { faceHref } from "../../lib/query";
import { powerColumnNote } from "../../lib/roster-power.js";
import { balanceNote, homeLedger, signedWon, won } from "./ledger.js";
import css from "./Home.module.css";

export function combatLine(combat) {
  const text = combatText(combat);
  const hasValue = combat && combat.value !== null && combat.value !== undefined;
  const when = hasValue ? formatMeasuredAt(combat.measured_at) : "";
  const shown = hasValue && Number.isFinite(Number(combat.value)) ? won(combat.value) : text;
  if (when) return `전투력 · ${shown} · ${when} 기준`;
  return `전투력 · ${shown}`;
}

function shortDate(date) {
  const text = String(date || "");
  return /^\d{4}-\d{2}-\d{2}$/.test(text) ? text.slice(5) : text;
}

function LineHead({ line }) {
  const label = raidStateLabel(line.state);
  return (
    <>
      <span className={css.date}>{shortDate(line.date)}</span>
      <span className={css.title}>{line.title}</span>
      <span className={css.state}>
        <StatusLabel status={label.status}>{label.text}</StatusLabel>
      </span>
      <span className={css.amount}>{line.amount === null ? "" : signedWon(line.amount)}</span>
    </>
  );
}

function LineDetail({ line }) {
  const detail = line.detail;
  const facts = [];
  if (detail.attendees) facts.push(`참여 ${detail.attendees}명`);
  if (line.state === "posted") {
    return (
      <div className={css.detail} data-line-detail="">
        {detail.formula ? (
          <p className={css.formula} data-formula="">
            {detail.formula}
          </p>
        ) : null}
        {!detail.formula && detail.parts.length ? <p>{detail.parts.join(" · ")}</p> : null}
        {facts.length ? <p>{facts.join(" · ")}</p> : null}
        {detail.remainder ? <p>나누고 남은 금액({won(detail.remainder)})은 길드 잔여로 갔어요</p> : null}
        <p className={css.muted}>{detail.approval}</p>
      </div>
    );
  }
  return (
    <div className={css.detail} data-line-detail="">
      {facts.length ? <p>{facts.join(" · ")}</p> : null}
      <p className={css.muted}>
        {line.state === "calculated" ? "계산은 끝났고 승인을 기다려요. 승인 전 금액은 보이지 않아요." : "아직 분배 전이에요."}
      </p>
    </div>
  );
}

function LedgerLine({ line }) {
  if (!line.detail) {
    return (
      <li className={css.line} data-line={line.key}>
        <div className={css.head}>
          <LineHead line={line} />
          <span className={css.chevron} aria-hidden="true" />
        </div>
      </li>
    );
  }
  return (
    <li className={css.line} data-line={line.key}>
      <details className={css.fold}>
        <summary className={css.head}>
          <LineHead line={line} />
          <span className={css.chevron} aria-hidden="true">
            ›
          </span>
        </summary>
        <LineDetail line={line} />
      </details>
    </li>
  );
}

function MoreRows({ rest, children }) {
  if (!rest.length) return null;
  return (
    <details className={css.more}>
      <summary className={css.foot}>
        <span className={css.moreOpen}>더 보기 ({rest.length})</span>
        <span className={css.moreClose}>접기</span>
      </summary>
      {children}
    </details>
  );
}

function Ledger({ lines }) {
  if (!lines.length) {
    return (
      <p id="my-ledger" className={css.empty}>
        이 기간에 반영된 몫이 없어요
      </p>
    );
  }
  const { visible, rest } = splitVisibleRows(lines, 5);
  return (
    <div id="my-ledger" className={css.body}>
      <ul className={css.lines}>
        {visible.map((line) => (
          <LedgerLine key={line.key} line={line} />
        ))}
      </ul>
      <MoreRows rest={rest}>
        <ul className={css.lines}>
          {rest.map((line) => (
            <LedgerLine key={line.key} line={line} />
          ))}
        </ul>
      </MoreRows>
    </div>
  );
}

function ItemRow({ item }) {
  return (
    <li>
      <span className={css.title}>{item.item}</span>
      <span className={css.muted}>{itemStatusLabel(item.status)}</span>
    </li>
  );
}

function ItemList({ items }) {
  if (!items.length) {
    return <p className={css.empty}>아직 낙찰한 아이템이 없어요</p>;
  }
  const { visible, rest } = splitVisibleRows(items, 5);
  return (
    <div className={css.body}>
      <ul className={css.items}>
        {visible.map((item) => (
          <ItemRow key={item.auction_id} item={item} />
        ))}
      </ul>
      <MoreRows rest={rest}>
        <ul className={css.items}>
          {rest.map((item) => (
            <ItemRow key={item.auction_id} item={item} />
          ))}
        </ul>
      </MoreRows>
    </div>
  );
}

// 내 현황 (P0-4, D110 §3.1, ui-13): my balance once, one list of this period's lines (each opens to its calculation),
// an open bids card only when I have one, my character, and my items (empty state kept so the second row's right cell
// is never blank). Ledger and items show five rows then 「더 보기」. Every role sees the same screen; a member's payload
// holds only their own lines (D96, face_read).
export function HomeArea({ guild, role, state, data, emptyFrame, sheetPower }) {
  const chips = data?.chips || {};
  const bank = Number(chips.bank_minor) || 0;
  const share = chips.share_minor ?? null;
  const unset = Boolean(emptyFrame) && !bank;
  const note = unset ? "" : balanceNote(bank, share);
  const lines = homeLedger(data);
  const openBids = Number(chips.open_bids) || 0;
  const items = Array.isArray(data?.items) ? data.items : [];
  const openItems = items.filter((item) => item?.status === "open" || item?.status === "sealed");
  const doneItems = items.filter((item) => !(item?.status === "open" || item?.status === "sealed"));
  const attend = Number(chips.attend_count) || 0;
  const bidHref = guild && state ? faceHref(guild, { ...state, area: "bid", tab: "", sort: "" }) : "";
  return (
    <section className="home-dashboard">
      <PageHeader title="내 현황" />
      <PowerColumnNote
        note={powerColumnNote(sheetPower, role)}
        href={guild && state ? faceHref(guild, { ...state, area: "power", tab: "", sort: "" }) : ""}
      />
      <div id="my-home" className={openBids > 0 ? `${css.board} ${css.withBids}` : css.board}>
        <article
          id="home-metric-bank"
          className={`${css.card} ${css.bank}`}
          data-balance-minor={unset ? "" : String(bank)}
          data-share-minor={share === null ? "" : String(share)}
        >
          <h2 className={css.k}>내 잔액</h2>
          <p id="home-balance" className={css.balance}>
            {unset ? "아직 없어요" : won(bank)}
          </p>
          {note ? (
            <p id="home-balance-note" className={css.note}>
              {note}
            </p>
          ) : null}
        </article>
        <article id="home-ledger" className={`${css.card} ${css.ledger}`} aria-labelledby="home-ledger-title">
          <h2 id="home-ledger-title" className={css.k}>
            이 기간 내역
          </h2>
          <Ledger lines={lines} />
        </article>
        {openBids > 0 ? (
          <article id="home-bids" className={`${css.card} ${css.bids}`}>
            <h2 className={css.k}>열린 입찰 {openBids}건</h2>
            {openItems.length ? (
              <ul className={css.items}>
                {openItems.map((item) => (
                  <li key={item.auction_id}>{item.item}</li>
                ))}
              </ul>
            ) : null}
            {bidHref ? (
              <Link className={css.cta} href={bidHref}>
                입찰해요
              </Link>
            ) : null}
          </article>
        ) : null}
        <article id="home-character" className={`${css.card} ${css.character}`}>
          <h2 className={css.k}>내 캐릭터</h2>
          <p id="combat" className={css.fact}>
            {combatLine(data?.combat)}
          </p>
          <p id="home-attend" className={css.fact}>
            이 기간 참여 {won(attend)}회
          </p>
        </article>
        <article id="my-items" className={`${css.card} ${css.mine}`}>
          <h2 className={css.k}>내 아이템</h2>
          <ItemList items={doneItems} />
        </article>
      </div>
    </section>
  );
}
