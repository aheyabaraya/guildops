import { PowerColumnNote } from "../../components/PowerColumnNote";
import { SourceTabs } from "../../components/SourceTabs";
import { powerColumnNote, withSheetPowerStatus, withoutExcludedNames } from "../../lib/roster-power.js";
import { DataTable } from "../../components/ui/DataTable";
import { PageHeader } from "../../components/ui/PageHeader";
import { publicRosterRows } from "../../lib/roster-filter";
import { bindingSourceTabs, screenLabel } from "../../lib/binding/blocks.js";
import { PERIODS, faceHref, guildTabsFor } from "../../lib/query";
import { Candidates, MemberParticipation, StaffRoster } from "./participation";
import { TabNav } from "../shell/TabNav";
import { RosterTable } from "./client/RosterSort";
import { RatioPanel } from "./RatioPanel";
import { MemberLinks } from "./MemberLinks.js";

function sourceTabList(tabs) {
  return (tabs || []).map((row) => ({
    id: row.tab_id,
    tabName: row.name,
    area: row.area,
    calcRole: row.calc_role,
  }));
}

// 046: names in the newest sheet's power column that match no character of this guild. Never stored as a power.
function UnmatchedPower({ rows }) {
  return (
    <div className="roster-power-unmatched" id="roster-power-unmatched">
      <p className="sub">시트의 전투력 열에 있지만 명단에 없는 이름이에요. 전투력으로 넣지 않았어요.</p>
      <ul>
        {rows.map((row, index) => (
          <li key={`${row.name}-${index}`}>
            {row.name}
            {row.text ? ` · ${row.text}` : ""}
          </li>
        ))}
      </ul>
    </div>
  );
}

// The confirmed binding's tabs for 원본 보기, each with the screens that draw it (links; this screen is "아래 표").
// A member's own rows are drawn below on this screen too (D96, QA 2026-12-01 #2), so every tab is "아래 표" for them.
// Only with a member scope (the database read, 051): the local packet path has none and draws per screen as before.
function bindingTabList(guild, state, bound, staff) {
  const own = !staff && Boolean(bound?.memberScope);
  return bindingSourceTabs(bound, { staff }).map((row) => {
    const places = row.screens
      .filter((screen) => !own || screen !== "guild/source")
      .map((screen) => {
        const [area, tab = ""] = screen.split("/");
        return { label: screenLabel(screen), here: screen === "guild/source", href: faceHref(guild, { ...state, area, tab, sort: "" }) };
      });
    return { tab: row.tab, kind: row.kind, places: own ? [{ label: "아래 표", here: true }, ...places] : places };
  });
}

export function GuildArea({ guild, role, state, data, tab, people, ratio, ratioResults, openEvent, bound, sheetPower, memberLinks = null }) {
  const sourceTabs = sourceTabList(data.tabs);
  const staff = role === "operator" || role === "approver";
  const unmatched = withoutExcludedNames(data.power_unmatched, data.excluded_sheet_names);
  const periodLabel = PERIODS[state?.period]?.label || "7일";
  return (
    <section>
      <PageHeader title="길드관리" description="정렬은 보기만 바꿔요. 금액은 바뀌지 않아요." />
      <div className="card">
        <TabNav guild={guild} state={state} tabs={guildTabsFor(role)} current={tab} />
        {tab === "roster" ? (
          <PowerColumnNote note={powerColumnNote(sheetPower, role)} href={faceHref(guild, { ...state, area: "power", tab: "", sort: "" })} />
        ) : null}
        {tab === "roster" ? <RosterTable rows={withSheetPowerStatus(publicRosterRows(data.rows), sheetPower)} sort={state.sort} /> : null}
        {tab === "roster" && staff ? (
          <Candidates guild={guild} role={role} state={state} candidates={data.sheet_candidates} excluded={data.excluded_sheet_names} back="roster" sheet />
        ) : null}
        {tab === "roster" && staff && unmatched.length ? <UnmatchedPower rows={unmatched} /> : null}
        {tab === "roster" ? <MemberLinks guild={guild} role={role} state={state} links={memberLinks} /> : null}
        {tab === "raids" ? (
          staff ? (
            <StaffRoster guild={guild} role={role} state={state} data={data} people={people} periodLabel={periodLabel} openEvent={openEvent} />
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
        {tab === "source" ? (
          <SourceTabs
            guild={guild}
            tabs={sourceTabs}
            bindingTabs={bindingTabList(guild, state, bound, staff)}
            memberScope={staff ? null : bound?.memberScope || null}
          />
        ) : null}
      </div>
      {tab === "ratio" ? <RatioPanel guild={guild} role={role} ratio={ratio} ratioResults={ratioResults} /> : null}
    </section>
  );
}
