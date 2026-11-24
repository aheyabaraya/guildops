import { AskRow } from "./AskRow";
import { ChatLauncher } from "./ChatLauncher";
import { Sidebar } from "./Sidebar";
import {
  ACTOR,
  BANK_LINES,
  COMBAT,
  DRAFT_SALE,
  GAMES,
  HISTORY,
  MEMBER,
  REVIEWS,
  ENTER_LABEL,
  ROLE_LABEL,
  ROLES,
  ROSTER,
  WEEK,
  ZEUS,
  faceHref,
  one,
  replyText,
  noticeText,
  rowFact,
} from "../lib/fixture";

function TopBar({ who, children }) {
  return (
    <header className="topbar" id="app-topbar">
      <a className="brand" href="/">
        <span className="mark" aria-hidden="true" />
        GuildOps
      </a>
      {children}
      <span className="top-spacer" />
      {who ? <span className="who">{who}</span> : null}
    </header>
  );
}

function RolePick({ guild }) {
  const game = GAMES.find((item) => item.id === guild);
  return (
    <div className="app">
      <TopBar />
      <main className="canvas" id="entry">
        <h1>{game ? game.label : "길드"} 역할을 고르고 들어가요.</h1>
        {ROLES.map((role) => (
          <div className="entry-row" key={role}>
            <span>{ROLE_LABEL[role]}</span>
            <a href={faceHref(guild, role)}>{ENTER_LABEL[role]}</a>
          </div>
        ))}
      </main>
    </div>
  );
}

function EmptyGuild() {
  return (
    <div className="app">
      <TopBar />
      <main className="canvas">
        <h1>이 길드 칸은 아직 이 면에 없어요.</h1>
        <p className="back">
          <a href="/">입장으로 돌아가요</a>
        </p>
      </main>
    </div>
  );
}

function Balance() {
  return (
    <section id="recap" className="balance">
      <div>
        <h2>이번 주 몫</h2>
        <div id="balance-chart" className="chart">
          <div className="chart-col">
            <b className="bar share">{MEMBER.share}</b>
            <span>내 몫</span>
          </div>
          <div className="figure" aria-hidden="true" />
          <div className="chart-col right">
            <b className="bar bank">{MEMBER.bank}</b>
            <span>내 은행</span>
          </div>
        </div>
        <p className="total">
          이번 주 참여는 {MEMBER.attendance}회예요. 내 은행은 <b className="plus">{MEMBER.bank}</b>이에요.
        </p>
      </div>
    </section>
  );
}

function WeekList() {
  return (
    <section id="why">
      <h1>이번 주</h1>
      <p id="week-range" className="summary">
        {`이번 주 ${WEEK.start}부터 ${WEEK.end}까지예요.`}
      </p>
      <div id="week-raids" className="expense-list">
        <div className="month">2026년 11월</div>
        {HISTORY.map((row) => (
          <details className="expense" key={row.event}>
            <summary className="expense-summary">
              <div className="date">
                <b>{row.day}</b>
                <span>{row.month}</span>
              </div>
              <div>
                <strong>{row.event}</strong>
                <div className="sub">
                  {row.attend} · {row.status}
                </div>
              </div>
              <div className="paid">내 몫</div>
              <div className={row.tone}>{row.share}</div>
            </summary>
            <p className="row-fact">{rowFact(row.event)}</p>
            <AskRow event={row.event} />
          </details>
        ))}
      </div>
    </section>
  );
}

function RosterTable() {
  return (
    <section>
      <h1>명단</h1>
      <table id="roster-table" className="ledger">
        <thead>
          <tr>
            <th>이름</th>
            <th>전투력</th>
            <th>클래스</th>
          </tr>
        </thead>
        <tbody>
          {ROSTER.map((row) => (
            <tr key={row.id}>
              <td>{row.name}</td>
              <td>{COMBAT}</td>
              <td>—</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function ContributionTable() {
  return (
    <section>
      <h1>기여</h1>
      <table id="contribution-table" className="ledger">
        <thead>
          <tr>
            <th>이름</th>
            <th>포인트</th>
          </tr>
        </thead>
        <tbody>
          {ROSTER.map((row) => (
            <tr key={row.id}>
              <td>{row.name}</td>
              <td>{COMBAT}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function BankTable() {
  return (
    <section>
      <h1>은행</h1>
      <table id="bank-table" className="ledger">
        <thead>
          <tr>
            <th>항목</th>
            <th>반영된 값</th>
          </tr>
        </thead>
        <tbody>
          {BANK_LINES.map((row) => (
            <tr key={row.label}>
              <td>{row.label}</td>
              <td className="plus">{row.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Tonight({ guild, role }) {
  return (
    <section id="tonight">
      <h1>오늘 보탐</h1>
      <p className="sr-only">참석 명단이 본문</p>
      <p className="summary">총무는 초안을 만들지 않아요. 시트가 없으면 이 시스템에 참석을 적어요. 시트가 있으면 그 시트를 이 시스템으로 옮겨요.</p>
      <form method="post" action={`/g/${guild}/tonight`}>
        <input type="hidden" name="role" value={role} />
        <input type="hidden" name="actor" value={ACTOR.operator} />
        <div className="actionbar">
          <label>
            보스
            <input type="text" name="boss_name" defaultValue="침공" />
          </label>
          <label>
            내판가
            <input type="text" name="sale_minor" defaultValue={DRAFT_SALE} />
          </label>
          <button className="cta" type="submit">
            이 시스템에 참석을 적어요
          </button>
        </div>
        <div className="people">
          {ROSTER.map((row) => (
            <div className="person-row" key={row.id}>
              <span className="avatar" aria-hidden="true">
                {(row.name.split("-").pop() || "?").slice(0, 1).toUpperCase()}
              </span>
              <label>
                <input type="checkbox" name="participant" value={row.id} /> {row.name}
              </label>
              <span className="check">{row.attend}</span>
            </div>
          ))}
        </div>
      </form>
      <p id="draft-note" className="draft-note">
        {`참석은 시스템에 남아요. 내판가 ${DRAFT_SALE}은 시스템이 읽을 입력이에요. 총무는 초안을 만들지 않아요. 은행에 넣지 않아요.`}
      </p>
      <form id="convert" method="post" action={`/g/${guild}/connect`}>
        <input type="hidden" name="role" value={role} />
        <h2>시트가 있을 때</h2>
        <label>
          xlsx 경로
          <input type="text" name="workbook_path" />
        </label>
        <button className="cta" type="submit">
          시트를 이 시스템으로 옮겨요
        </button>
      </form>
    </section>
  );
}

function Connect({ guild, role }) {
  return (
    <section id="connect">
      <h1>플레이시트를 연결해요</h1>
      <form className="connect-form" method="post" action={`/g/${guild}/connect`}>
        <input type="hidden" name="role" value={role} />
        <label>
          xlsx 경로
          <input type="text" name="workbook_path" />
        </label>
        <label>
          시트 id
          <input type="text" name="sheet_id" />
        </label>
        <button className="cta" type="submit">
          시트를 연결해요
        </button>
      </form>
    </section>
  );
}

function ApproveDesk({ guild }) {
  return (
    <section id="approve-desk" className="expense-list">
      <h1>승인 대기</h1>
      <div className="expense">
        <div className="date">
          <b>23</b>
          <span>11월</span>
        </div>
        <div>
          <strong>침공</strong>
          <div className="sub">{`내판가 ${DRAFT_SALE} · 상태 초안 · 승인해도 은행 숫자는 바뀌지 않아요. 게시는 은행 반영이 아니에요.`}</div>
        </div>
        <form method="post" action={`/g/${guild}/approve`}>
          <input type="hidden" name="role" value="approver" />
          <input type="hidden" name="actor" value={ACTOR.approver} />
          <button className="cta" type="submit">
            승인해요
          </button>
        </form>
      </div>
    </section>
  );
}

function figure(amount) {
  if (amount === null || amount === undefined || amount === "") return "—";
  return String(amount);
}

function FrameLines({ rows, empty, id }) {
  return (
    <div id={id} className="expense-list">
      {rows.length ? (
        rows.map((row, index) => (
          <div className="expense" key={`${row.sheet}-${row.label}-${index}`}>
            <div>
              <strong>{row.label}</strong>
              <div className="sub">
                {row.sheet}
                {row.day ? ` · ${row.day}` : ""}
                {row.note && !row.note.startsWith("frame:") ? ` · ${row.note}` : ""}
              </div>
            </div>
            <div>{figure(row.amount)}</div>
          </div>
        ))
      ) : (
        <p className="summary">{empty}</p>
      )}
    </div>
  );
}

function tally(rows) {
  const count = (rows || []).length;
  return count ? `${count}줄` : "아직 없어요";
}

function liveActive(tab, role, sheet) {
  if (role === "operator" && sheet === "off") return "connect";
  if (tab === "week" || tab === "tonight") return "week";
  if (tab === "bank" || tab === "support" || tab === "contribution" || tab === "warehouse") return "bank";
  if (tab === "memo") return "memo";
  if (tab === "guild" || tab === "roster" || tab === "sheets") return "guild";
  if (role === "operator") return "week";
  return "home";
}

function MiniRows({ rows, id, empty, cols }) {
  const list = rows || [];
  const lines = Math.max(1, Math.ceil(list.length / cols));
  if (!list.length) {
    return (
      <div id={id} className="mini-grid">
        <p className="summary">{empty}</p>
      </div>
    );
  }
  return (
    <div
      id={id}
      className="mini-grid"
      style={{
        gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`,
        gridTemplateRows: `repeat(${lines}, minmax(0, 1fr))`,
      }}
    >
      {list.map((row, index) => (
        <div className="mini-cell" key={`${row.sheet}-${row.label}-${index}`} title={row.sheet || ""}>
          <strong>{row.label}</strong>
          <span>{figure(row.amount)}</span>
        </div>
      ))}
    </div>
  );
}

function LiveFace({ guild, role, query, frame }) {
  const tab = one(query.tab);
  const sheet = one(query.sheet);
  const notice = noticeText(one(query.notice), one(query.loaded), one(query.records));
  const reply = replyText(one(query.reply), one(query.event));
  const active = liveActive(tab, role, sheet);
  const people = (frame.roster || []).map((row, index) => ({ id: `live-${index}`, name: row.label }));
  const share = frame.posted_share === null || frame.posted_share === undefined ? "아직 없어요" : String(frame.posted_share);
  const bank = frame.posted_bank === null || frame.posted_bank === undefined ? "아직 없어요" : String(frame.posted_bank);
  const zones = [
    ["guild", "길드", tally(frame.roster), "명단과 원본 시트"],
    ["bank", "은행", tally(frame.bank), "중앙 관리"],
    ["week", "자기 현황", tally(frame.self_status), "참여와 분배"],
    ["memo", "메모", tally(frame.memo), "기타"],
  ];

  return (
    <div className="app">
      <TopBar who={`${frame.game_label || "길드"} · ${ROLE_LABEL[role]}`} />
      <div className="app-body">
        <Sidebar guild={guild} role={role} active={active === "home" ? "" : active} tab={active === "home" ? "" : active} live />
        <main className="canvas live-canvas">
          {notice ? <p id="notice" className="notice">{notice}</p> : null}
          <div className="live-stage">
            <p className="kicker">{`${frame.game_label || "길드"} · ${ROLE_LABEL[role]}`}</p>
            {frame.empty_frame ? <p id="empty-frame">시트가 없어도 같은 틀이에요.</p> : null}
            {(frame.gaps || []).map((item) => (
              <p key={item} className="gap-line">{item}</p>
            ))}
            {active === "home" ? (
              <>
                <section id="recap" className="balance">
                  <div id="balance-chart" className="chart">
                    <div className="chart-col">
                      <b className="bar share">{share}</b>
                      <span>내 몫</span>
                    </div>
                    <div className="figure" aria-hidden="true" />
                    <div className="chart-col right">
                      <b className="bar bank">{bank}</b>
                      <span>내 은행</span>
                    </div>
                  </div>
                  <p className="total">원장에 반영된 값만 여기 있어요. 게시는 은행 반영이 아니에요. 검산은 더하지 않아요.</p>
                </section>
                <p id="combat" className="combat">{`전투력 · ${frame.combat || "아직 연결 전"}`}</p>
                <div id="hud-board" className="hud-board">
                  {zones.map(([id, title, detail, hint]) => (
                    <a key={id} className="plate" href={faceHref(guild, role, id)}>
                      <strong>{title}</strong>
                      <em>{detail}</em>
                      <span>{hint}</span>
                    </a>
                  ))}
                </div>
                <p className="summary">검산은 은행 옆이고 원장이 아니에요. 원본 시트는 길드 안에 있어요.</p>
              </>
            ) : (
              <div className="stage-body">
                {active === "connect" ? <Connect guild={guild} role={role} /> : null}
                {active === "week" ? (
                  <section id="why" className="detail-fill">
                    <h1>자기 현황</h1>
                    {role === "operator" ? (
                      <section id="tonight">
                        <p className="sr-only">참석 명단이 본문</p>
                        <p className="summary">총무는 초안을 만들지 않아요. 시트가 없으면 이 시스템에 참석을 적어요. 시트가 있으면 그 시트를 이 시스템으로 옮겨요.</p>
                        <form method="post" action={`/g/${guild}/tonight`}>
                          <input type="hidden" name="role" value={role} />
                          <input type="hidden" name="actor" value={ACTOR.operator} />
                          <div className="actionbar">
                            <label>
                              보스
                              <input type="text" name="boss_name" defaultValue="침공" />
                            </label>
                            <label>
                              내판가
                              <input type="text" name="sale_minor" defaultValue={DRAFT_SALE} />
                            </label>
                            <button className="cta" type="submit">이 시스템에 참석을 적어요</button>
                          </div>
                          <div className="people people-grid">
                            {people.length ? (
                              people.map((row) => (
                                <label className="person-chip" key={row.id}>
                                  <input type="checkbox" name="participant" value={row.id} /> {row.name}
                                </label>
                              ))
                            ) : (
                              <p>명단에 적힌 이름이 아직 없어요.</p>
                            )}
                          </div>
                        </form>
                        <p id="draft-note" className="draft-note">참석은 시스템에 남아요. 총무는 초안을 만들지 않아요. 은행에 넣지 않아요.</p>
                        <form id="convert" className="convert-row" method="post" action={`/g/${guild}/connect`}>
                          <input type="hidden" name="role" value={role} />
                          <label>
                            xlsx 경로
                            <input type="text" name="workbook_path" />
                          </label>
                          <button className="cta" type="submit">시트를 이 시스템으로 옮겨요</button>
                        </form>
                      </section>
                    ) : null}
                    <MiniRows id="week-raids" rows={frame.self_status} empty="참여와 아이템이 아직 없어요." cols={4} />
                  </section>
                ) : null}
                {active === "bank" ? (
                  <section id="central" className="detail-fill">
                    <h1>중앙 관리</h1>
                    <p className="summary">검산은 은행 옆이고 원장이 아니에요.</p>
                    <div className="quad-grid">
                      <article className="quad">
                        <h2>은행</h2>
                        <MiniRows id="bank-table" rows={frame.bank} empty="은행 시트가 아직 없어요." cols={2} />
                      </article>
                      <article className="quad">
                        <h2>지원</h2>
                        <MiniRows id="support-list" rows={frame.support} empty="지원 시트가 아직 없어요." cols={2} />
                      </article>
                      <article className="quad">
                        <h2>검산</h2>
                        <MiniRows id="contribution-table" rows={frame.checks} empty="검산 시트가 아직 없어요." cols={2} />
                      </article>
                      <article className="quad">
                        <h2>길드창고</h2>
                        <MiniRows id="warehouse-list" rows={frame.warehouse} empty="길드창고 시트가 아직 없어요." cols={2} />
                      </article>
                    </div>
                  </section>
                ) : null}
                {active === "guild" ? (
                  <section className="detail-fill">
                    <h1>길드</h1>
                    <p id="combat" className="combat">{`전투력 · ${frame.combat || "아직 연결 전"}`}</p>
                    <div className="guild-split">
                    <div
                      id="roster-table"
                      className="mini-grid"
                      style={(frame.roster || []).length ? {
                        gridTemplateColumns: "repeat(6, minmax(0, 1fr))",
                        gridTemplateRows: `repeat(${Math.max(1, Math.ceil(frame.roster.length / 6))}, minmax(0, 1fr))`,
                      } : undefined}
                    >
                      {(frame.roster || []).length ? (
                        frame.roster.map((row, index) => (
                          <div className="mini-cell" key={`${row.label}-${index}`}>
                            <strong>{row.label}</strong>
                            <span>{row.combat || "아직 연결 전"}</span>
                          </div>
                        ))
                      ) : (
                        <p className="summary">아직 없어요</p>
                      )}
                    </div>
                    <section id="sheet-reader">
                      <h2>원본 시트</h2>
                      <p className="summary">첫 화면이 아니에요. 시트 이름만 열어요.</p>
                      {(frame.sheets || []).length ? (
                        <ul className="sheet-chips">
                          {frame.sheets.map((name) => (
                            <li key={name}>{name}</li>
                          ))}
                        </ul>
                      ) : (
                        <p>열린 시트가 아직 없어요.</p>
                      )}
                    </section>
                    </div>
                  </section>
                ) : null}
                {active === "memo" ? (
                  <section id="review" className="detail-fill review">
                    <h1>메모</h1>
                    <MiniRows rows={frame.memo} empty="메모가 아직 없어요." cols={3} />
                    <ul>
                      {REVIEWS.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </section>
                ) : null}
              </div>
            )}
          </div>
        </main>
      </div>
      <ChatLauncher
        action={`/g/${guild}/chat`}
        role={role}
        tab={active === "tonight" || active === "connect" ? "" : active}
        reply={reply}
        event={one(query.event)}
        defaultOpen={Boolean(reply)}
      />
    </div>
  );
}

function Panel({ active, guild, role }) {
  if (active === "connect") return <Connect guild={guild} role={role} />;
  if (active === "tonight") return <Tonight guild={guild} role={role} />;
  if (active === "roster") return <RosterTable />;
  if (active === "contribution") return <ContributionTable />;
  if (active === "bank") return <BankTable />;
  return <WeekList />;
}

export function GuildFace({ guild, query, frame }) {
  const role = one(query.role);
  const tab = one(query.tab);
  const sheet = one(query.sheet);
  const notice = noticeText(one(query.notice), one(query.loaded), one(query.records));
  const reply = replyText(one(query.reply), one(query.event));

  if (!ROLES.includes(role)) return <RolePick guild={guild} />;
  if (frame && frame.ok) return <LiveFace guild={guild} role={role} query={query} frame={frame} />;
  if (guild !== ZEUS) return <EmptyGuild />;

  const unconnected = role === "operator" && sheet === "off";
  let active = "week";
  if (unconnected) active = "connect";
  else if (tab === "roster" || tab === "contribution" || tab === "bank" || tab === "week") active = tab;
  else if (role === "operator") active = "tonight";

  const explicit = tab === "roster" || tab === "contribution" || tab === "bank" || tab === "week";
  const showRecap = !unconnected && !explicit && active !== "connect";
  const showCombatLine = showRecap || active === "connect";

  return (
    <div className="app">
      <TopBar who={`제우스 · ${ROLE_LABEL[role]}`}>
        <a href={faceHref(guild, role, "week")} aria-current={tab === "week" ? "page" : undefined}>
          이번 주
        </a>
        <a href={faceHref(guild, role, "roster")} aria-current={tab === "roster" ? "page" : undefined}>
          명단
        </a>
        <a href={faceHref(guild, role, "contribution")} aria-current={tab === "contribution" ? "page" : undefined}>
          기여
        </a>
        <a href={faceHref(guild, role, "bank")} aria-current={tab === "bank" ? "page" : undefined}>
          은행
        </a>
      </TopBar>
      <div className="app-body">
        <Sidebar guild={guild} role={role} active={active} tab={explicit ? tab : ""} />
        <main className="canvas">
          {notice ? <p id="notice" className="notice">{notice}</p> : null}
          <p className="kicker">{`제우스 · ${ROLE_LABEL[role]} · ${WEEK.short}`}</p>
          {showRecap ? <Balance /> : null}
          {showCombatLine ? <p id="combat" className="combat">{`전투력 · ${COMBAT}`}</p> : null}
          {role === "approver" ? <ApproveDesk guild={guild} /> : null}
          <Panel active={active} guild={guild} role={role} />
          <section id="review" className="review">
            <h2>검토</h2>
            <ul>
              {REVIEWS.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </section>
        </main>
      </div>
      <ChatLauncher
        action={`/g/${guild}/chat`}
        role={role}
        tab={active === "tonight" || active === "connect" ? "" : active}
        reply={reply}
        event={one(query.event)}
        defaultOpen={Boolean(reply)}
      />
    </div>
  );
}
