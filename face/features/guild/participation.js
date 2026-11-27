import Link from "next/link";

import { ContentKindField } from "../../components/ui/ContentKindField";
import { EmptyState } from "../../components/ui/EmptyState";
import { KindBadge } from "../../components/ui/KindBadge";
import { MetricCard } from "../../components/ui/MetricCard";
import { PrimaryButton } from "../../components/ui/Button";
import { ratioText } from "../../lib/participation";
import { faceHref } from "../../lib/query";

// D84 ② 참여 기록. Same tab, two faces: members see their own 참여 내역,
// operator/approver see 명단 기록 (who was present per event). Counts only, no amounts.

function Summary({ summary, periodLabel, staff }) {
  if (!summary) return null;
  if (staff) {
    return (
      <div className="chips" id="participation-summary">
        <MetricCard id="participation-events" label="이 기간 기록" scope={periodLabel} value={`${summary.events}건`} />
        <MetricCard id="participation-events-all" label="전체 기록" scope="누적" value={`${summary.events_all}건`} />
      </div>
    );
  }
  return (
    <div className="chips" id="participation-summary">
      <MetricCard
        id="participation-period"
        label="이 기간 참여"
        scope={periodLabel}
        value={ratioText(summary.attended_me, summary.events)}
      />
      <MetricCard
        id="participation-all"
        label="전체 누적"
        scope="처음부터"
        value={ratioText(summary.attended_me_all, summary.events_all)}
      />
    </div>
  );
}

export function MemberParticipation({ data, periodLabel }) {
  const rows = data.rows || [];
  return (
    <div id="my-participation">
      <Summary summary={data.summary} periodLabel={periodLabel} staff={false} />
      <p className="note">미체크는 불참이 아니에요</p>
      <div id="raid-log">
        {rows.length ? (
          rows.map((row) => (
            <div className="row" key={row.event_id} data-attended={row.attended_me ? "true" : "false"}>
              <span className="dim">{row.date}</span>
              <span className="main">
                <KindBadge kind={row.content_kind} />
                {row.boss}
              </span>
              {row.attended_me ? (
                <span className="badge b-ok">참석</span>
              ) : (
                <span className="badge b-calc">미체크</span>
              )}
            </div>
          ))
        ) : (
          <EmptyState>참여 내역이 아직 없어요.</EmptyState>
        )}
      </div>
    </div>
  );
}

function RosterForm({ guild, role, state, people }) {
  return (
    <details id="roster-record" className="roster-record">
      <summary>명단 기록하기</summary>
      <form method="post" action={`/g/${guild}/roster`} className="card">
        <input type="hidden" name="role" value={role} />
        <input type="hidden" name="period" value={state.period || "7d"} />
        <ContentKindField idPrefix="roster-content-kind" />
        <label className="roster-boss">
          이름
          <input type="text" name="boss_name" defaultValue="침공" maxLength={40} />
        </label>
        <div className="people">
          {(people || []).length ? (
            people.map((row) => (
              <div className="person-row" key={row.id}>
                <label>
                  <input type="checkbox" name="participant" value={row.id} /> {row.name}
                </label>
              </div>
            ))
          ) : (
            <p>명단에 적힌 이름이 아직 없어요.</p>
          )}
        </div>
        <p className="dim">보상이 없으면 분배 초안은 만들지 않아요.</p>
        <div className="actionbar">
          <PrimaryButton type="submit">명단 기록하기</PrimaryButton>
          <Link href={faceHref(guild, { role, area: "raid", period: state.period })}>사진으로 올리기</Link>
        </div>
      </form>
    </details>
  );
}

export function StaffRoster({ guild, role, state, data, people, periodLabel }) {
  const rows = data.rows || [];
  return (
    <div id="roster-log">
      <Summary summary={data.summary} periodLabel={periodLabel} staff />
      {role === "operator" ? <RosterForm guild={guild} role={role} state={state} people={people} /> : null}
      <div id="raid-log">
        {rows.length ? (
          rows.map((row) => (
            <details className="roster-event" key={row.event_id} id={`roster-${row.event_id}`}>
              <summary className="row">
                <span className="dim">{row.date}</span>
                <span className="main">
                  <KindBadge kind={row.content_kind} />
                  {row.boss}
                </span>
                <span className="badge b-ok">{`${row.attendees}명`}</span>
              </summary>
              {(row.roster || []).length ? (
                <ul className="roster-names">
                  {row.roster.map((person) => (
                    <li key={person.character_id}>{person.name}</li>
                  ))}
                </ul>
              ) : (
                <p className="dim">참석으로 적힌 사람이 없어요.</p>
              )}
            </details>
          ))
        ) : (
          <EmptyState>명단 기록이 아직 없어요.</EmptyState>
        )}
      </div>
    </div>
  );
}
