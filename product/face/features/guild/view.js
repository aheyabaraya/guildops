import { PowerColumnNote } from "../../components/PowerColumnNote";
import { SourceTabs } from "../../components/SourceTabs";
import { powerColumnNote, withSheetPowerStatus, withoutExcludedNames } from "../../lib/roster-power.js";
import { DataTable } from "../../components/ui/DataTable";
import { PageHeader } from "../../components/ui/PageHeader";
import { publicRosterRows } from "../../lib/roster-filter";
import { PERIODS, faceHref, guildTabsFor } from "../../lib/query";
import { Candidates, MemberParticipation, StaffRoster } from "./participation";
import { TabNav } from "../shell/TabNav";
import { RosterTable } from "./client/RosterSort";
import { RatioPanel } from "./RatioPanel";
import { MemberLinks } from "./MemberLinks.js";
import { SourceLinks } from "./SourceLinks.js";
import { screenSourceLinks, sheetGrids, sheetHasScreen } from "./sheet-grid.js";
import styles from "./guild.module.css";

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

// P2-3: 기여 is a tab only when the confirmed sheet has a points/contribution column (a block for guild/contribution,
// or one kept from a member, D96). Its numbers are the service's (참여, 반영된 몫); the sheet's own column opens in
// 원본 보기. The old 「포인트」 column showed the posted share under the wrong name.
function Contribution({ rows, links, sourceHref, shown, rosterHref }) {
  if (!shown) {
    return (
      <div className={styles.emptyLine} id="contribution-none">
        <p>이 길드 시트에는 기여·포인트 열이 없어요.</p>
        <a href={rosterHref}>명단으로</a>
      </div>
    );
  }
  return (
    <>
      <DataTable
        id="contribution-table"
        columns={[
          { key: "name", label: "캐릭터" },
          {
            key: "attend_n",
            label: "이 기간 참여",
            align: "end",
            render: (row) => (row.attend_n == null ? "—" : `${row.attend_n}회`),
          },
          {
            key: "share_minor",
            label: "반영된 몫",
            align: "end",
            render: (row) => (row.share_minor ? Number(row.share_minor).toLocaleString("ko-KR") : "—"),
          },
        ]}
        rows={(rows || []).map((row) => ({
          character_id: row.character_id,
          name: row.name,
          attend_n: row.attend_n,
          share_minor: row.share_minor,
        }))}
      />
      <SourceLinks id="contribution-source-links" links={links} sourceHref={sourceHref} />
    </>
  );
}

export function GuildArea({ guild, role, state, data, tab, people, ratio, ratioResults, openEvent, bound, sheetPower, memberLinks = null }) {
  const sourceTabs = sourceTabList(data.tabs);
  const staff = role === "operator" || role === "approver";
  const unmatched = withoutExcludedNames(data.power_unmatched, data.excluded_sheet_names);
  const periodLabel = PERIODS[state?.period]?.label || "7일";
  const sourceHref = faceHref(guild, { ...state, area: "guild", tab: "source", sort: "" });
  const contributionShown = sheetHasScreen(bound, "guild/contribution");
  const raidLinks = <SourceLinks id="raids-source-links" links={screenSourceLinks(bound, "guild/raids")} sourceHref={sourceHref} />;
  const tabs = guildTabsFor(role).filter(([id]) => id !== "contribution" || contributionShown);
  return (
    <section>
      <PageHeader title="길드관리" />
      <div className="card">
        <TabNav guild={guild} state={state} tabs={tabs} current={tab} />
        {tab === "roster" ? (
          <PowerColumnNote note={powerColumnNote(sheetPower, role)} href={faceHref(guild, { ...state, area: "power", tab: "", sort: "" })} />
        ) : null}
        {tab === "roster" ? (
          <RosterTable rows={withSheetPowerStatus(publicRosterRows(data.rows), sheetPower)} sort={state.sort} sourceHref={sourceHref} />
        ) : null}
        {tab === "roster" ? <SourceLinks id="roster-source-links" links={screenSourceLinks(bound, "guild/roster")} sourceHref={sourceHref} /> : null}
        {tab === "roster" && staff ? (
          <Candidates guild={guild} role={role} state={state} candidates={data.sheet_candidates} excluded={data.excluded_sheet_names} back="roster" sheet />
        ) : null}
        {tab === "roster" && staff && unmatched.length ? <UnmatchedPower rows={unmatched} /> : null}
        {tab === "roster" ? <MemberLinks guild={guild} role={role} state={state} links={memberLinks} /> : null}
        {tab === "raids" ? (
          staff ? (
            <StaffRoster guild={guild} role={role} state={state} data={data} people={people} periodLabel={periodLabel} openEvent={openEvent} sourceLinks={raidLinks} />
          ) : (
            <MemberParticipation data={data} periodLabel={periodLabel} sourceLinks={raidLinks} />
          )
        ) : null}
        {tab === "contribution" ? (
          <Contribution
            rows={data.rows}
            links={screenSourceLinks(bound, "guild/contribution")}
            sourceHref={sourceHref}
            shown={contributionShown}
            rosterHref={faceHref(guild, { ...state, area: "guild", tab: "roster" })}
          />
        ) : null}
        {tab === "source" ? (
          <SourceTabs
            guild={guild}
            tabs={sourceTabs}
            grids={sheetGrids(bound, { staff })}
            memberScope={staff ? null : bound?.memberScope || null}
            intakeHref={role === "operator" ? faceHref(guild, { ...state, area: "intake", tab: "", sort: "" }) : ""}
          />
        ) : null}
      </div>
      {tab === "ratio" ? <RatioPanel guild={guild} role={role} ratio={ratio} ratioResults={ratioResults} rows={data.rows} me={data.me} /> : null}
    </section>
  );
}
