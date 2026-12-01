import Link from "next/link";

import { ContentKindField } from "../../components/ui/ContentKindField";
import { EmptyState } from "../../components/ui/EmptyState";
import { KindBadge } from "../../components/ui/KindBadge";
import { MetricCard } from "../../components/ui/MetricCard";
import { PrimaryButton } from "../../components/ui/Button";
import { personLabel } from "../../lib/labels";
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
              {row.roster_status === "draft" ? <span className="dim">작성 중</span> : null}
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
                  <input type="checkbox" name="participant" value={row.id} aria-label={personLabel(row)} /> {personLabel(row)}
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

function RosterStatus({ status }) {
  return status === "confirmed" ? (
    <span className="badge b-ok" data-roster="confirmed">확정</span>
  ) : (
    <span className="badge b-wait" data-roster="draft">작성 중</span>
  );
}

function RosterEdit({ guild, role, state, row, people }) {
  const present = new Set((row.roster || []).map((person) => person.character_id));
  return (
    <div className="roster-edit" id={`roster-edit-${row.event_id}`}>
      <form method="post" action={`/g/${guild}/roster`}>
        <input type="hidden" name="role" value={role} />
        <input type="hidden" name="action" value="set" />
        <input type="hidden" name="event_id" value={row.event_id} />
        <input type="hidden" name="period" value={state.period || "7d"} />
        <div className="people">
          {(people || []).map((person) => (
            <div className="person-row" key={person.id}>
              <label>
                <input
                  type="checkbox"
                  name="participant"
                  value={person.id}
                  aria-label={personLabel(person)}
                  defaultChecked={present.has(String(person.id))}
                />{" "}
                {personLabel(person)}
              </label>
            </div>
          ))}
        </div>
        <button className="btn ghost" type="submit">
          명단 저장
        </button>
      </form>
      <form method="post" action={`/g/${guild}/roster`} className="roster-confirm">
        <input type="hidden" name="role" value={role} />
        <input type="hidden" name="action" value="confirm" />
        <input type="hidden" name="event_id" value={row.event_id} />
        <input type="hidden" name="period" value={state.period || "7d"} />
        <PrimaryButton type="submit">명단 확정</PrimaryButton>
        <span className="dim">확정하면 고치지 않아요. 분배 승인은 확정 뒤에만 돼요.</span>
      </form>
    </div>
  );
}

const SOURCE_LABEL = { screenshot: "사진에서 읽음", sheet: "시트에서 읽음", manual: "직접 올림" };

function sourceText(row) {
  const label = SOURCE_LABEL[row.source] || SOURCE_LABEL.manual;
  return row.source === "sheet" && row.sheet_tab ? `${label} · ${row.sheet_tab}!${row.sheet_cell}` : label;
}

// One pending candidate list. The 명단 기록 tab (raids) shows every pending candidate with a manual add form; the 명단
// tab (roster, 048) shows the names read from a confirmed sheet with 모두 추가. Only the operator decides (D93).
// 053 (D97): under the sheet names, the operator sees the names excluded before (folded) and can put one back.
export function Candidates({ guild, role, state, candidates, excluded = null, back = "raids", sheet = false }) {
  if (!Array.isArray(candidates)) return null;
  const excludedRows = sheet && role === "operator" && Array.isArray(excluded) ? excluded : [];
  if (sheet && !candidates.length && !excludedRows.length) return null;
  const hidden = (action, id) => (
    <>
      <input type="hidden" name="role" value={role} />
      <input type="hidden" name="action" value={action} />
      {id != null ? <input type="hidden" name="candidate_id" value={id} /> : null}
      <input type="hidden" name="period" value={state.period || "7d"} />
      <input type="hidden" name="tab" value={back} />
    </>
  );
  return (
    <section id={sheet ? "sheet-candidates" : "roster-candidates"} className="roster-candidates">
      <h3 className="sub">{sheet ? "시트에서 읽은 이름" : "신규 인원 후보"}</h3>
      {sheet ? (
        <p className="dim">
          확정한 시트에 있지만 아직 명단에 없는 이름이에요. AI는 사람을 만들지 않아요. 총무가 추가해야 명단에 들어가요.
        </p>
      ) : null}
      {sheet && role === "operator" && candidates.length ? (
        <form method="post" action={`/g/${guild}/roster`} className="candidate-all" id="candidate-all">
          {hidden("approve_sheet_all", null)}
          <PrimaryButton type="submit">{`모두 추가 (${candidates.length}명)`}</PrimaryButton>
        </form>
      ) : null}
      {candidates.length ? (
        <ul className="candidate-list">
          {candidates.map((row) => (
            <li key={row.candidate_id} className="row" data-candidate={row.candidate_id}>
              <span className="main">{row.name}</span>
              <span className="dim">{sourceText(row)}</span>
              {role === "operator" ? (
                <span className="candidate-actions">
                  <form method="post" action={`/g/${guild}/roster`}>
                    {hidden("approve_candidate", row.candidate_id)}
                    {sheet ? (
                      <button className="btn ghost" type="submit">
                        추가
                      </button>
                    ) : (
                      <PrimaryButton type="submit">명단에 넣기</PrimaryButton>
                    )}
                  </form>
                  <form method="post" action={`/g/${guild}/roster`}>
                    {hidden("reject_candidate", row.candidate_id)}
                    <button className="btn ghost" type="submit">
                      {sheet ? "제외" : "빼기"}
                    </button>
                  </form>
                </span>
              ) : (
                <span className="dim">총무 승인 대기</span>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="dim">기다리는 후보가 없어요.</p>
      )}
      {excludedRows.length ? (
        <details className="ui-fold excluded-names" id="excluded-sheet-names">
          <summary>{`제외한 이름 ${excludedRows.length}`}</summary>
          <p className="dim">제외한 이름은 다음 시트 업로드에서도 다시 후보로 올리지 않아요. 다시 후보로 돌리면 총무가 추가해야 명단에 들어가요.</p>
          <ul className="candidate-list">
            {excludedRows.map((row) => (
              <li key={row.candidate_id} className="row" data-excluded={row.candidate_id}>
                <span className="main">{row.name}</span>
                <span className="dim">{sourceText(row)}</span>
                <span className="candidate-actions">
                  <form method="post" action={`/g/${guild}/roster`}>
                    {hidden("restore_candidate", row.candidate_id)}
                    <button className="btn ghost" type="submit">
                      다시 후보로
                    </button>
                  </form>
                </span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      {sheet ? null : (
      <form method="post" action={`/g/${guild}/roster`} className="candidate-form" id="candidate-form">
        <input type="hidden" name="role" value={role} />
        <input type="hidden" name="action" value="candidate" />
        <input type="hidden" name="period" value={state.period || "7d"} />
        <label>
          새 인원 이름
          <input type="text" name="candidate_name" maxLength={40} required />
        </label>
        <button className="btn ghost" type="submit">
          후보로 올리기
        </button>
        <span className="dim">총무가 승인해야 명단에 들어가요.</span>
      </form>
      )}
    </section>
  );
}

export function StaffRoster({ guild, role, state, data, people, periodLabel, openEvent }) {
  const rows = data.rows || [];
  return (
    <div id="roster-log">
      <Summary summary={data.summary} periodLabel={periodLabel} staff />
      {role === "operator" ? <RosterForm guild={guild} role={role} state={state} people={people} /> : null}
      <Candidates guild={guild} role={role} state={state} candidates={data.candidates} />
      <div id="raid-log">
        {rows.length ? (
          rows.map((row) => (
            <details className="roster-event" key={row.event_id} id={`roster-${row.event_id}`} open={Boolean(openEvent) && String(openEvent) === String(row.event_id)}>
              <summary className="row">
                <span className="dim">{row.date}</span>
                <span className="main">
                  <KindBadge kind={row.content_kind} />
                  {row.boss}
                </span>
                <RosterStatus status={row.roster_status} />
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
              {row.roster_status === "draft" && role === "operator" ? (
                <RosterEdit guild={guild} role={role} state={state} row={row} people={people} />
              ) : null}
              {row.roster_status === "confirmed" ? <p className="dim">확정한 명단은 고치지 않아요.</p> : null}
            </details>
          ))
        ) : (
          <EmptyState>명단 기록이 아직 없어요.</EmptyState>
        )}
      </div>
    </div>
  );
}
