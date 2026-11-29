import { SourceTabs } from "../../components/SourceTabs";
import { DataTable } from "../../components/ui/DataTable";
import { PageHeader } from "../../components/ui/PageHeader";
import { publicRosterRows } from "../../lib/roster-filter";
import { PERIODS, guildTabsFor } from "../../lib/query";
import { MemberParticipation, StaffRoster } from "./participation";
import { TabNav } from "../shell/TabNav";
import { RosterTable } from "./client/RosterSort";
import { RatioPanel } from "./RatioPanel";

function sourceTabList(tabs) {
  return (tabs || []).map((row) => ({
    id: row.tab_id,
    tabName: row.name,
    area: row.area,
    calcRole: row.calc_role,
  }));
}

export function GuildArea({ guild, role, state, data, tab, people, ratio, ratioResults, budget, nominable, evidence }) {
  const sourceTabs = sourceTabList(data.tabs);
  const staff = role === "operator" || role === "approver";
  const periodLabel = PERIODS[state?.period]?.label || "7일";
  return (
    <section>
      <PageHeader title="길드관리" description="정렬은 보기만 바꿔요. 금액은 바뀌지 않아요." />
      <div className="card">
        <TabNav guild={guild} state={state} tabs={guildTabsFor(role)} current={tab} />
        {tab === "roster" ? <RosterTable rows={publicRosterRows(data.rows)} sort={state.sort} /> : null}
        {tab === "raids" ? (
          staff ? (
            <StaffRoster guild={guild} role={role} state={state} data={data} people={people} periodLabel={periodLabel} />
          ) : (
            <MemberParticipation data={data} periodLabel={periodLabel} />
          )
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
      {tab === "ratio" ? <RatioPanel guild={guild} role={role} ratio={ratio} ratioResults={ratioResults} budget={budget} nominable={nominable || []} evidence={evidence || null} /> : null}
    </section>
  );
}
