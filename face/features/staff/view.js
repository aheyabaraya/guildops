import { ScreenshotDrop } from "../../components/ScreenshotDrop";
import { ACTOR, DRAFT_SALE } from "../../lib/fixture";
import { SPLIT_METHODS } from "../../lib/data/splits";

export function PlaceholderArea({ title }) {
  return (
    <section className="card">
      <h1>{title}</h1>
      <p className="sub">아직 열리지 않았어요</p>
    </section>
  );
}

export function RaidArea({ guild, role, people, extras }) {
  const splitMethod = extras?.splitMethod || "equal_split";
  const preview = extras?.splitPreview;
  const period = extras?.period || "7d";
  const rows = people || extras?.roster || [];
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
            {rows.length ? (
              rows.map((row) => (
                <div className="person-row" key={row.id}>
                  <label>
                    <input type="checkbox" name="participant" value={row.id} /> {row.name}
                  </label>
                  <span className="dim">{row.attend || ""}</span>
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
