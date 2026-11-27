import { SourceTabs } from "../../components/SourceTabs";
import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { KindBadge } from "../../components/ui/KindBadge";
import { PageHeader } from "../../components/ui/PageHeader";
import { StatusLabel } from "../../components/ui/StatusLabel";
import { publicRosterRows } from "../../lib/roster-filter";
import { GUILD_TABS } from "../../lib/query";
import { TabNav } from "../shell/TabNav";
import { RosterTable } from "./client/RosterSort";

function sourceTabList(tabs) {
  return (tabs || []).map((row) => ({
    id: row.tab_id,
    tabName: row.name,
    area: row.area,
    calcRole: row.calc_role,
  }));
}

export function GuildArea({ guild, state, data, tab }) {
  const sourceTabs = sourceTabList(data.tabs);
  return (
    <section>
      <PageHeader title="길드관리" description="정렬은 보기만 바꿔요. 금액은 바뀌지 않아요." />
      <div className="card">
        <TabNav guild={guild} state={state} tabs={GUILD_TABS} current={tab} />
        {tab === "roster" ? <RosterTable rows={publicRosterRows(data.rows)} sort={state.sort} /> : null}
        {tab === "raids" ? (
          <div id="raid-log">
            {(data.rows || []).length ? (
              data.rows.map((row) => (
                <div className="row" key={row.event_id}>
                  <span className="dim">{row.date}</span>
                  <span className="main">
                    <KindBadge kind={row.content_kind} />
                    {row.boss}
                  </span>
                  <StatusLabel status="반영됨">{row.attendees}명</StatusLabel>
                </div>
              ))
            ) : (
              <EmptyState>참여 기록이 아직 없어요.</EmptyState>
            )}
          </div>
        ) : null}
        {tab === "contribution" ? (
          <DataTable
            id="contribution-table"
            columns={[
              { key: "name", label: "이름" },
              {
                key: "share_minor",
                label: "포인트",
                align: "end",
                render: (row) => (row.share_minor ? String(row.share_minor) : "—"),
              },
            ]}
            rows={(data.rows || []).map((row) => ({
              character_id: row.character_id,
              name: row.name,
              share_minor: row.share_minor,
            }))}
          />
        ) : null}
        {tab === "source" ? <SourceTabs guild={guild} tabs={sourceTabs} /> : null}
      </div>
    </section>
  );
}
