import Link from "next/link";

import { AskRow } from "../../components/AskRow";
import { EmptyState } from "../../components/ui/EmptyState";
import { MetricCard } from "../../components/ui/MetricCard";
import { PowerColumnNote } from "../../components/PowerColumnNote";
import { PageHeader } from "../../components/ui/PageHeader";
import { StatusLabel } from "../../components/ui/StatusLabel";
import { chipCount, combatText, figureMinor, formatMeasuredAt, raidStateLabel } from "../../lib/display";
import { splitVisibleRows } from "../../lib/home-groups";
import { itemStatusLabel, ledgerKindLabel } from "../../lib/labels";
import { faceHref } from "../../lib/query";
import { powerColumnNote } from "../../lib/roster-power.js";
import { HomeGroupTabs } from "./client/HomeGroupTabs";

function chipValue(value, emptyFrame, emptyText) {
  if (value === null || value === undefined || value === "") return emptyText;
  if (emptyFrame && !Number(value)) return emptyText;
  return String(value);
}

export function combatLine(combat) {
  const text = combatText(combat);
  const hasValue = combat && combat.value !== null && combat.value !== undefined;
  const when = hasValue ? formatMeasuredAt(combat.measured_at) : "";
  if (when) return `전투력 · ${text} · ${when} 기준`;
  return `전투력 · ${text}`;
}

function HomeRows({ id, rows, empty, renderRow }) {
  const list = Array.isArray(rows) ? rows : [];
  if (!list.length) {
    return (
      <div id={id}>
        <EmptyState>{empty}</EmptyState>
      </div>
    );
  }
  const { visible, rest } = splitVisibleRows(list);
  return (
    <div id={id}>
      {visible.map(renderRow)}
      {rest.length ? (
        <details className="home-more">
          <summary>더 보기 ({rest.length})</summary>
          {rest.map(renderRow)}
        </details>
      ) : null}
    </div>
  );
}

export function HomeArea({ guild, role, state, data, emptyFrame, sheetPower }) {
  const bidHref = guild && state ? faceHref(guild, { ...state, area: "bid", tab: "", sort: "" }) : "";
  const bank = chipValue(data.chips.bank_minor, emptyFrame, "아직 없어요");
  const share = chipValue(data.chips.share_minor, emptyFrame, "아직 없어요");
  const attend = chipCount(data.chips.attend_count, "회");
  const bids = chipCount(data.chips.open_bids, "건");
  const tabs = [
    { id: "bank", tabId: "home-tab-bank", panelId: "home-group-bank", label: `은행 ${bank}` },
    { id: "attend", tabId: "home-tab-attend", panelId: "home-group-attend", label: `참여 ${attend}` },
    { id: "bids", tabId: "home-tab-bids", panelId: "home-group-bids", label: `입찰 ${bids}` },
  ];
  return (
    <section className="home-dashboard">
      <PageHeader title="내 현황" description="반영된 금액만 숫자로 보여 줘요. 계산 중인 건 따로 표시해요." />
      <p id="combat" className="combat">{combatLine(data.combat)}</p>
      <PowerColumnNote
        note={powerColumnNote(sheetPower, role)}
        href={guild && state ? faceHref(guild, { ...state, area: "power", tab: "", sort: "" }) : ""}
      />
      <HomeGroupTabs tabs={tabs}>
        <article
          className="card home-group home-activity-bank"
          id="home-group-bank"
          data-group="bank"
          role="tabpanel"
          aria-labelledby="home-tab-bank"
        >
          <div id="home-metric-bank" className="home-group-metric">
            <div className="chip ui-metric home-balance">
              <div className="k">내 은행</div>
              <div className="home-scope">지금 잔액</div>
              <div className="v">{bank}</div>
              <div className="home-share">
                <div className="k">기간 내 몫</div>
                <div className="home-scope">이 기간 반영 합</div>
                <div className="v">{share}</div>
              </div>
            </div>
          </div>
          <h2>내 은행 내역</h2>
          <HomeRows
            id="my-bank"
            rows={data.bank_lines}
            empty="반영된 줄만 있어요."
            renderRow={(row) => (
              <div className="row" key={`${row.date}-${row.label}`}>
                <span className="main">{ledgerKindLabel(row.label)}</span>
                <span className="num">{row.amount_minor >= 0 ? `+${row.amount_minor}` : String(row.amount_minor)}</span>
              </div>
            )}
          />
        </article>
        <article
          className="card home-group home-activity-raids"
          id="home-group-attend"
          data-group="attend"
          role="tabpanel"
          aria-labelledby="home-tab-attend"
        >
          <div className="home-group-metric">
            <MetricCard id="home-metric-attend" className="home-participation" label="기간 내 참여" value={attend} />
          </div>
          <h2>
            최근 참여 <span>왜 이 숫자예요? 줄을 눌러요</span>
          </h2>
          <HomeRows
            id="my-raids"
            rows={data.raids}
            empty="참여가 아직 없어요."
            renderRow={(row) => {
              const label = raidStateLabel(row.state);
              const posted = row.state === "posted" && row.share_minor != null;
              return (
                <div className="row" key={row.event_id}>
                  <span className="dim">{(row.date || "").slice(5)}</span>
                  <span className="main">{row.boss}</span>
                  <StatusLabel status={label.status}>{label.text}</StatusLabel>
                  <span className="num">{posted ? figureMinor(row.share_minor) : "—"}</span>
                  <AskRow event={row.boss} />
                </div>
              );
            }}
          />
        </article>
        <article
          className="card home-group home-activity-items"
          id="home-group-bids"
          data-group="bids"
          role="tabpanel"
          aria-labelledby="home-tab-bids"
        >
          <div className="home-group-metric">
            <MetricCard id="home-metric-bids" className="home-bids" label="진행 중 입찰" value={bids}>
              {bidHref ? (
                <Link className="home-bid-cta" href={bidHref}>
                  입찰해요
                </Link>
              ) : null}
            </MetricCard>
          </div>
          <h2>내 아이템·입찰</h2>
          <HomeRows
            id="my-items"
            rows={data.items}
            empty="아이템이 아직 없어요."
            renderRow={(item) => (
              <div className="row" key={item.auction_id}>
                <span className="main">{item.item}</span>
                <span className="dim">{itemStatusLabel(item.status)}</span>
              </div>
            )}
          />
        </article>
      </HomeGroupTabs>
    </section>
  );
}
