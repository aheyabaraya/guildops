import { AskRow } from "./AskRow";
import { ScreenshotDrop } from "./ScreenshotDrop";
import { ACTOR, DRAFT_SALE, REVIEWS, badgeClass } from "../lib/fixture";
import { SPLIT_METHODS } from "../lib/data/splits";
import { GUILD_TABS, PERIODS, bankTabsFor, faceHref } from "../lib/query";

function TabNav({ guild, state, tabs, current }) {
  return (
    <nav className="tabs" id="tab-nav">
      {tabs.map(([id, label]) => (
        <a key={id} href={faceHref(guild, { ...state, tab: id })} aria-current={current === id ? "page" : undefined}>
          {label}
        </a>
      ))}
    </nav>
  );
}

function EmptyCard(text) {
  return <p className="sub">{text}</p>;
}

export function HomeArea({ model }) {
  return (
    <section>
      <h1>내 현황</h1>
      <p className="sub">반영된 금액만 숫자로 보여 줘요. 계산 중인 건 따로 표시해요.</p>
      <p id="combat" className="combat">{`전투력 · ${model.combat}`}</p>
      <div id="my-chips" className="chips">
        <div className="chip">
          <div className="k">기간 내 몫</div>
          <div className="v">{model.chips.share}</div>
        </div>
        <div className="chip">
          <div className="k">내 은행</div>
          <div className="v">{model.chips.bank}</div>
        </div>
        <div className="chip">
          <div className="k">기간 내 참여</div>
          <div className="v">{model.chips.attendance}</div>
        </div>
        <div className="chip">
          <div className="k">진행 중 입찰</div>
          <div className="v">{model.chips.bids}</div>
        </div>
      </div>
      <div className="grid2">
        <div className="card">
          <h2>
            내 참여 <span>왜 이 숫자예요? 줄을 눌러요</span>
          </h2>
          <div id="my-raids">
            {model.raids.length ? (
              model.raids.map((row) => (
                <div className="row" key={`${row.event}-${row.date}`}>
                  <span className="dim">{row.date.slice(5)}</span>
                  <span className="main">{row.event}</span>
                  <span className={badgeClass(row.status)}>{row.status}</span>
                  <span className="num">{row.posted ? row.share : "—"}</span>
                  <AskRow event={row.event} />
                </div>
              ))
            ) : (
              EmptyCard("참여가 아직 없어요.")
            )}
          </div>
        </div>
        <div>
          <div className="card">
            <h2>내 아이템·입찰</h2>
            <div id="my-items">
              {model.items.length ? (
                model.items.map((item) => (
                  <div className="row" key={item.name}>
                    <span className="main">{item.name}</span>
                    <span className="dim">{item.note}</span>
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
              {model.bankLines.length ? (
                model.bankLines.map((row) => (
                  <div className="row" key={row.label}>
                    <span className="main">{row.label}</span>
                    <span className="num">{row.value}</span>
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

export function GuildArea({ guild, state, model, tab }) {
  return (
    <section>
      <h1>길드관리</h1>
      <p className="sub">정렬은 보기만 바꿔요. 금액은 바뀌지 않아요.</p>
      <div className="card">
        <TabNav guild={guild} state={state} tabs={GUILD_TABS} current={tab} />
        {tab === "roster" ? (
          <>
            <nav className="tabs" id="sort-nav">
              <a href={faceHref(guild, { ...state, tab: "roster", sort: "power" })} aria-current={state.sort === "power" ? "true" : undefined}>
                투력순
              </a>
              <a href={faceHref(guild, { ...state, tab: "roster", sort: "attend" })} aria-current={state.sort === "attend" ? "true" : undefined}>
                참여율순
              </a>
            </nav>
            <div className="tablewrap">
              <table id="roster-table">
                <thead>
                  <tr>
                    <th>캐릭터</th>
                    <th>클래스·역할</th>
                    <th>전투력</th>
                    <th>기간 출석</th>
                  </tr>
                </thead>
                <tbody>
                  {model.roster.map((row) => (
                    <tr key={row.id}>
                      <td>{row.name}</td>
                      <td>{row.klass}</td>
                      <td>{row.combat}</td>
                      <td>{row.rate}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : null}
        {tab === "raids" ? (
          <div id="raid-log">
            {model.raids.length ? (
              model.raids.map((row) => (
                <div className="row" key={`${row.event}-${row.date}`}>
                  <span className="dim">{row.date}</span>
                  <span className="main">{row.event}</span>
                  <span className={badgeClass(row.status)}>{row.status}</span>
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
                {model.contribution.map((row) => (
                  <tr key={row.name}>
                    <td>{row.name}</td>
                    <td>{row.points}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
        {tab === "source" ? (
          <div id="source-sheets">
            {model.sources.length ? (
              <ul>
                {model.sources.map((name) => (
                  <li key={name}>{name}</li>
                ))}
              </ul>
            ) : (
              EmptyCard("열린 시트가 아직 없어요.")
            )}
          </div>
        ) : null}
      </div>
    </section>
  );
}

export function BankArea({ guild, state, model, tab, frame }) {
  const tabs = bankTabsFor(frame);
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
                {model.splits.length ? (
                  model.splits.map((row) => (
                    <tr key={`${row.event}-${row.date}`}>
                      <td>{row.event}</td>
                      <td>
                        <span className={badgeClass(row.status)}>{row.status}</span>
                      </td>
                      <td>{row.status === "반영됨" ? row.amount : "—"}</td>
                    </tr>
                  ))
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
            {model.ledger.length ? (
              model.ledger.map((row) => (
                <div className="row" key={row.label}>
                  <span className="main">{row.label}</span>
                  <span className="num">{row.value}</span>
                </div>
              ))
            ) : (
              EmptyCard("입출금이 아직 없어요.")
            )}
          </div>
        ) : null}
        {tab === "support" ? (
          <div id="support-list">
            {model.support.length ? (
              model.support.map((row) => (
                <div className="row" key={row.event}>
                  <span className="main">{row.event}</span>
                  <span className="num">{row.amount}</span>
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
            {model.checks.length ? (
              model.checks.map((row) => (
                <div className="row" key={row.event}>
                  <span className="main">{row.event}</span>
                  <span className="dim">{row.sheet}</span>
                </div>
              ))
            ) : (
              EmptyCard("검산 시트가 아직 없어요.")
            )}
          </section>
        ) : null}
        {tab === "warehouse" ? (
          <div id="warehouse-list">
            {model.warehouse.length ? (
              model.warehouse.map((row) => (
                <div className="row" key={row.event}>
                  <span className="main">{row.event}</span>
                  <span className="num">{row.amount}</span>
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

export function MemoArea({ model }) {
  return (
    <section>
      <h1>기타메모</h1>
      <p className="sub">금액은 없어요.</p>
      <div className="grid2">
        <div className="card">
          <h2>메모</h2>
          <div id="memo-list">
            {model.memos.length ? (
              model.memos.map((row) => (
                <div className="row" key={row.title}>
                  <span className="main">{row.title}</span>
                  <span className="badge b-acc">{row.visibility}</span>
                </div>
              ))
            ) : (
              EmptyCard("메모가 아직 없어요.")
            )}
          </div>
        </div>
        <section id="review" className="card">
          <h2>검토</h2>
          <ul>
            {REVIEWS.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </section>
      </div>
    </section>
  );
}

export function RaidArea({ guild, role, model, extras }) {
  const splitMethod = extras?.splitMethod || "equal_split";
  const preview = extras?.splitPreview;
  const period = extras?.period || "7d";
  return (
    <section>
      <h1>보탐 기록</h1>
      <p className="sub">총무는 사진을 올리고 줄을 확인한 뒤 등급과 내판가만 적어요. 몫은 시스템이 계산하고 은행에는 넣지 않아요.</p>
      <div id="screenshot-drop" className="drops">
        <ScreenshotDrop guild={guild} role={role} kindHint="participation" title="참여 사진" period={period} />
        <ScreenshotDrop guild={guild} role={role} kindHint="loot" title="아이템 사진" period={period} />
      </div>
      <section id="tonight" className="card">
        <p className="sr-only">참석 명단이 본문</p>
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
            <label>
              분배 방식
              <select name="split_method" defaultValue={splitMethod}>
                {SPLIT_METHODS.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              비율
              <input type="text" name="split_pcts" placeholder="40,40,20" />
            </label>
            <button className="btn" type="submit">
              이 시스템에 참석을 적어요
            </button>
          </div>
          <div className="people">
            {model.people.length ? (
              model.people.map((row) => (
                <div className="person-row" key={row.id}>
                  <label>
                    <input type="checkbox" name="participant" value={row.id} /> {row.name}
                  </label>
                  <span className="dim">{row.attend}</span>
                </div>
              ))
            ) : (
              <p>명단에 적힌 이름이 아직 없어요.</p>
            )}
          </div>
        </form>
        {preview ? (
          <div id="split-preview" className="split-preview">
            <p>계산됨 · 승인 전</p>
            {preview.lines
              .filter((line) => line.kind === "credit")
              .map((line, index) => (
                <div className="row" key={`${line.characterId || "row"}-${index}`}>
                  <span className="main">몫</span>
                  <span className="num">{line.amount}</span>
                </div>
              ))}
            <p className="dim">{`길드 잔여 ${preview.remainder}`}</p>
          </div>
        ) : null}
        <p id="draft-note" className="draft-note">
          계산됨 · 승인 전. 은행에 넣지 않아요.
        </p>
      </section>
    </section>
  );
}

export function IntakeArea({ guild, role }) {
  return (
    <section id="connect" className="card">
      <h1>시트 넣기</h1>
      <p className="sub">원본 칸은 바꾸지 않아요</p>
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
        <button className="btn" type="submit">
          시트를 이 시스템으로 옮겨요
        </button>
      </form>
    </section>
  );
}

export function PlaceholderArea({ title }) {
  return (
    <section className="card">
      <h1>{title}</h1>
      <p className="sub">아직 열리지 않았어요</p>
    </section>
  );
}

export function PowerArea({ guild, role, extras }) {
  const period = extras?.period || "7d";
  const snapshots = extras?.powerSnapshots || [];
  const roster = extras?.roster || [];
  const names = Object.fromEntries(roster.map((row) => [row.id, row.name]));
  return (
    <section>
      <h1>전투력 올리기</h1>
      <p className="sub">사진을 올리면 줄로 읽어 보여 줘요. 확인한 줄만 스냅샷으로 남기고 사진은 저장하지 않아요.</p>
      <div id="screenshot-drop" className="drops">
        <ScreenshotDrop guild={guild} role={role} kindHint="combat_power" title="전투력 사진" period={period} />
      </div>
      {snapshots.length ? (
        <div id="power-snapshots" className="card">
          <h2>남긴 스냅샷</h2>
          {snapshots.map((row) => (
            <div className="row" key={`${row.characterId}-${row.id}`}>
              <span className="main">{names[row.characterId] || "누구인지 몰라요"}</span>
              <span className="num">{row.value}</span>
            </div>
          ))}
        </div>
      ) : (
        <p className="sub">아직 연결 전</p>
      )}
    </section>
  );
}

export function ApproveArea({ guild, extras }) {
  const pending = extras?.pendingRuns || [];
  const current = pending[pending.length - 1];
  return (
    <section id="approve-desk" className="card">
      <h1>반영 대기</h1>
      {current ? (
        <div className="row">
          <div className="main">
            <strong>침공</strong>
            <div className="dim">{`상태 초안 · ${current.status === "approved" ? "승인됨" : "승인 전"}`}</div>
          </div>
          <form method="post" action={`/g/${guild}/approve`}>
            <input type="hidden" name="role" value="approver" />
            <input type="hidden" name="actor" value={ACTOR.approver} />
            <input type="hidden" name="run_id" value={current.id || current.runId || ""} />
            <button className="btn" type="submit">
              은행에 반영해요
            </button>
          </form>
        </div>
      ) : (
        <p className="sub">대기 중인 초안이 없어요.</p>
      )}
      <div className="row">
        <span className="main">작성 나</span>
        <span className="dim">초안을 만든 사람은 승인할 수 없어요</span>
      </div>
    </section>
  );
}

export function PeriodNav({ guild, state }) {
  return (
    <nav id="period" className="seg">
      {Object.values(PERIODS).map((item) => (
        <a key={item.key} href={faceHref(guild, { ...state, period: item.key })} aria-current={state.period === item.key ? "true" : undefined}>{item.label}</a>
      ))}
    </nav>
  );
}
