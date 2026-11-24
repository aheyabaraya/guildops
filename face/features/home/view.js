import { AskRow } from "../../components/AskRow";
import { badgeClass } from "../../lib/fixture";
import { chipCount, combatText, figureMinor, stateLabel } from "../../lib/display";

function EmptyCard(text) {
  return <p className="sub">{text}</p>;
}

function chipValue(value, emptyFrame, emptyText) {
  if (emptyFrame && !value) return emptyText;
  return String(value);
}

export function HomeArea({ data, emptyFrame }) {
  const combat = combatText(data.combat);
  return (
    <section>
      <h1>내 현황</h1>
      <p className="sub">반영된 금액만 숫자로 보여 줘요. 계산 중인 건 따로 표시해요.</p>
      <p id="combat" className="combat">{`전투력 · ${combat}`}</p>
      <div id="my-chips" className="chips">
        <div className="chip">
          <div className="k">기간 내 몫</div>
          <div className="v">{chipValue(data.chips.share_minor, emptyFrame, "아직 없어요")}</div>
        </div>
        <div className="chip">
          <div className="k">내 은행</div>
          <div className="v">{chipValue(data.chips.bank_minor, emptyFrame, "아직 없어요")}</div>
        </div>
        <div className="chip">
          <div className="k">기간 내 참여</div>
          <div className="v">{chipCount(data.chips.attend_count, "회")}</div>
        </div>
        <div className="chip">
          <div className="k">진행 중 입찰</div>
          <div className="v">{chipCount(data.chips.open_bids, "건")}</div>
        </div>
      </div>
      <div className="grid2">
        <div className="card">
          <h2>
            내 참여 <span>왜 이 숫자예요? 줄을 눌러요</span>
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
                    <span className={badgeClass(status)}>{status}</span>
                    <span className="num">{posted ? figureMinor(row.share_minor) : "—"}</span>
                    <AskRow event={row.boss} />
                  </div>
                );
              })
            ) : (
              EmptyCard("참여가 아직 없어요.")
            )}
          </div>
        </div>
        <div>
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
                EmptyCard("아이템이 아직 없어요.")
              )}
            </div>
          </div>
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
                EmptyCard("반영된 줄만 있어요.")
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
