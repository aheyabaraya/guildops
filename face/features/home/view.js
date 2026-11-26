import Link from "next/link";

import { AskRow } from "../../components/AskRow";
import { EmptyState } from "../../components/ui/EmptyState";
import { MetricCard } from "../../components/ui/MetricCard";
import { PageHeader } from "../../components/ui/PageHeader";
import { StatusLabel } from "../../components/ui/StatusLabel";
import { chipCount, combatText, figureMinor, stateLabel } from "../../lib/display";
import { faceHref } from "../../lib/query";

function chipValue(value, emptyFrame, emptyText) {
  if (value === null || value === undefined || value === "") return emptyText;
  if (emptyFrame && !Number(value)) return emptyText;
  return String(value);
}

function combatLine(combat) {
  const text = combatText(combat);
  const hasValue = combat && combat.value !== null && combat.value !== undefined;
  if (hasValue && combat.measured_at) return `전투력 · ${text} · ${combat.measured_at}`;
  return `전투력 · ${text}`;
}

export function HomeArea({ guild, state, data, emptyFrame }) {
  const bidHref = guild && state ? faceHref(guild, { ...state, area: "bid", tab: "", sort: "" }) : "";
  const bank = chipValue(data.chips.bank_minor, emptyFrame, "아직 없어요");
  const share = chipValue(data.chips.share_minor, emptyFrame, "아직 없어요");
  return (
    <section className="home-dashboard">
      <PageHeader title="내 현황" description="반영된 금액만 숫자로 보여 줘요. 계산 중인 건 따로 표시해요." />
      <p id="combat" className="combat">{combatLine(data.combat)}</p>
      <div id="my-chips" className="chips">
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
        <MetricCard className="home-participation" label="기간 내 참여" value={chipCount(data.chips.attend_count, "회")} />
        <MetricCard className="home-bids" label="진행 중 입찰" value={chipCount(data.chips.open_bids, "건")}>
          {bidHref ? (
            <Link className="home-bid-cta" href={bidHref}>
              입찰해요
            </Link>
          ) : null}
        </MetricCard>
      </div>
      <div className="home-activity">
        <div className="home-activity-raids">
          <div className="card">
            <h2>
              최근 참여 <span>왜 이 숫자예요? 줄을 눌러요</span>
            </h2>
            <div id="my-raids">
              {data.raids.length ? (
                data.raids.map((row) => {
                  const status = stateLabel(row.state);
                  const posted = row.state === "posted" && row.share_minor != null;
                  return (
                    <div className="row" key={row.event_id}>
                      <span className="dim">{(row.date || "").slice(5)}</span>
                      <span className="main">{row.boss}</span>
                      <StatusLabel status={status} />
                      <span className="num">{posted ? figureMinor(row.share_minor) : "—"}</span>
                      <AskRow event={row.boss} />
                    </div>
                  );
                })
              ) : (
                <EmptyState>참여가 아직 없어요.</EmptyState>
              )}
            </div>
          </div>
        </div>
        <div className="home-activity-items">
          <div className="card">
            <h2>내 아이템·입찰</h2>
            <div id="my-items">
              {data.items.length ? (
                data.items.map((item) => (
                  <div className="row" key={item.auction_id}>
                    <span className="main">{item.item}</span>
                    <span className="dim">{item.status === "open" ? "진행 중" : item.status}</span>
                  </div>
                ))
              ) : (
                <EmptyState>아이템이 아직 없어요.</EmptyState>
              )}
            </div>
          </div>
        </div>
        <div className="home-activity-bank">
          <div className="card">
            <h2>내 은행 내역</h2>
            <div id="my-bank">
              {data.bank_lines.length ? (
                data.bank_lines.map((row) => (
                  <div className="row" key={`${row.date}-${row.label}`}>
                    <span className="main">{row.label}</span>
                    <span className="num">{row.amount_minor >= 0 ? `+${row.amount_minor}` : String(row.amount_minor)}</span>
                  </div>
                ))
              ) : (
                <EmptyState>반영된 줄만 있어요.</EmptyState>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
