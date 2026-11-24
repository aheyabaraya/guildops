import { badgeClass } from "../../lib/fixture";
import { bankTabsFor } from "../../lib/query";
import { figureMinor, stateLabel } from "../../lib/display";
import { TabNav } from "../shell/TabNav";

function EmptyCard(text) {
  return <p className="sub">{text}</p>;
}

export function BankArea({ guild, state, data, tab, frame }) {
  const tabs = bankTabsFor(frame);
  const rows = data.rows || [];
  return (
    <section>
      <h1>은행관리</h1>
      <p className="sub">누구나 봐요. 은행에 넣는 건 승인자만 해요.</p>
      <div className="card">
        <TabNav guild={guild} state={state} tabs={tabs} current={tab} />
        {tab === "split" ? (
          <div className="tablewrap">
            <table id="bank-table">
              <thead>
                <tr>
                  <th>항목</th>
                  <th>상태</th>
                  <th>반영된 값</th>
                </tr>
              </thead>
              <tbody>
                {rows.length ? (
                  rows.map((row) => {
                    const status = stateLabel(row.state);
                    return (
                      <tr key={row.id}>
                        <td>{row.label}</td>
                        <td>
                          <span className={badgeClass(status)}>{status}</span>
                        </td>
                        <td>{row.state === "posted" ? figureMinor(row.amount_minor) : "—"}</td>
                      </tr>
                    );
                  })
                ) : (
                  <tr>
                    <td colSpan={3}>분배 줄이 아직 없어요.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        ) : null}
        {tab === "sales" ? EmptyCard("판매·입찰은 다음 단계에서 열려요.") : null}
        {tab === "ledger" ? (
          <div id="ledger">
            {rows.length ? (
              rows.map((row) => (
                <div className="row" key={row.id}>
                  <span className="main">{row.label}</span>
                  <span className="num">{figureMinor(row.amount_minor)}</span>
                </div>
              ))
            ) : (
              EmptyCard("입출금이 아직 없어요.")
            )}
          </div>
        ) : null}
        {tab === "support" ? (
          <div id="support-list">
            {rows.length ? (
              rows.map((row) => (
                <div className="row" key={row.id}>
                  <span className="main">{row.label}</span>
                  <span className="num">{figureMinor(row.amount_minor)}</span>
                </div>
              ))
            ) : (
              EmptyCard("지원 시트가 아직 없어요.")
            )}
          </div>
        ) : null}
        {tab === "checks" ? (
          <section id="checks">
            <p className="note">검산은 원장이 아니에요</p>
            {rows.length ? (
              rows.map((row) => (
                <div className="row" key={row.id}>
                  <span className="main">{row.label}</span>
                  <span className="dim">{row.note}</span>
                </div>
              ))
            ) : (
              EmptyCard("검산 시트가 아직 없어요.")
            )}
          </section>
        ) : null}
        {tab === "warehouse" ? (
          <div id="warehouse-list">
            {rows.length ? (
              rows.map((row) => (
                <div className="row" key={row.id}>
                  <span className="main">{row.label}</span>
                  <span className="num">{figureMinor(row.amount_minor)}</span>
                </div>
              ))
            ) : (
              EmptyCard("길드창고 시트가 아직 없어요.")
            )}
          </div>
        ) : null}
      </div>
    </section>
  );
}
