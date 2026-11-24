import { SourceTabs } from "../../components/SourceTabs";
import { badgeClass } from "../../lib/fixture";
import { GUILD_TABS } from "../../lib/query";
import { TabNav } from "../shell/TabNav";
import { RosterTable } from "./client/RosterSort";

function EmptyCard(text) {
  return <p className="sub">{text}</p>;
}

export function GuildArea({ guild, state, data, tab }) {
  const sourceTabs = (data.tabs || []).map((row) => ({
    id: row.tab_id,
    tabName: row.name,
    area: row.area,
    calcRole: row.calc_role,
  }));
  return (
    <section>
      <h1>길드관리</h1>
      <p className="sub">정렬은 보기만 바꿔요. 금액은 바뀌지 않아요.</p>
      <div className="card">
        <TabNav guild={guild} state={state} tabs={GUILD_TABS} current={tab} />
        {tab === "roster" ? <RosterTable rows={data.rows || []} sort={state.sort} /> : null}
        {tab === "raids" ? (
          <div id="raid-log">
            {(data.rows || []).length ? (
              data.rows.map((row) => (
                <div className="row" key={row.event_id}>
                  <span className="dim">{row.date}</span>
                  <span className="main">{row.boss}</span>
                  <span className={badgeClass("반영됨")}>{row.attendees}명</span>
                </div>
              ))
            ) : (
              EmptyCard("참여 기록이 아직 없어요.")
            )}
          </div>
        ) : null}
        {tab === "contribution" ? (
          <div className="tablewrap">
            <table id="contribution-table">
              <thead>
                <tr>
                  <th>이름</th>
                  <th>포인트</th>
                </tr>
              </thead>
              <tbody>
                {(data.rows || []).map((row) => (
                  <tr key={row.character_id}>
                    <td>{row.name}</td>
                    <td>{row.share_minor ? String(row.share_minor) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
        {tab === "source" ? <SourceTabs guild={guild} tabs={sourceTabs} /> : null}
      </div>
    </section>
  );
}
