import { randomUUID } from "node:crypto";

import { ScreenshotDrop } from "../../components/ScreenshotDrop";
import { PrimaryButton, SecondaryButton } from "../../components/ui/Button";
import { ContentKindField } from "../../components/ui/ContentKindField";
import { EvidencePanel } from "../../components/ui/EvidencePanel";
import { KindBadge } from "../../components/ui/KindBadge";
import { PageHeader } from "../../components/ui/PageHeader";
import { StepIndicator } from "../../components/ui/StepIndicator";
import { ACTOR, DRAFT_SALE } from "../../lib/fixture";
import { personLabel } from "../../lib/labels";
import { SPLIT_METHODS } from "../../lib/data/splits";
import { rewardMethods } from "../../lib/ratio/reward.js";
import { RAID_STEPS } from "../../lib/raid-wizard.js";
import { screenshotBackend } from "../../lib/screenshot/limits.js";
import { GAMES, categoryNames, gradeNames, loadGameProfile } from "../../lib/screenshot/profile.js";
import { faceHref } from "../../lib/query";
import { RaidWizard } from "./client/RaidWizard";
import { readRecordLayout } from "../../lib/record/engine-client.js";

export function PlaceholderArea({ title }) {
  return (
    <section className="card rules-placeholder" id="rules-placeholder">
      <h1>{title}</h1>
      <p className="sub">아직 열리지 않았어요</p>
      <p>이 화면은 안내만 있어요. 규칙을 고치는 동작은 다음 단계에서 열려요.</p>
    </section>
  );
}

function raidProfile(game) {
  const slug = GAMES.has(game) ? game : "zeus";
  return loadGameProfile(slug);
}

// A draft is "계산됨" only when it has at least one person's share. No preview, or a preview with no share line,
// is not a calculation (QA 2026-11-30: a 0-person reward was labelled 계산됨).
export function hasDraftShares(preview) {
  return Boolean(preview?.lines?.some((line) => line.kind === "credit"));
}

function SplitPreviewBlock({ preview, roster }) {
  if (!hasDraftShares(preview)) return null;
  const nameOf = (id) => (roster || []).find((row) => String(row.id) === String(id))?.name || "";
  return (
    <EvidencePanel title="계산 결과" source="계산됨 · 승인 전">
      <div id="split-preview" className="split-preview">
        <p>계산됨 · 승인 전</p>
        {preview.basisLabel ? <p id="split-preview-basis" className="dim">{`분배 ${preview.basisLabel}`}</p> : null}
        {preview.lines
          .filter((line) => line.kind === "credit")
          .map((line, index) => (
            <div className="row" key={`${line.characterId || "row"}-${index}`}>
              {/* 받는 사람 이름. 이름이 없으면 빈 칸 대신 확인 전이라고 쓴다. */}
              <span className="main">{nameOf(line.characterId) || "확인 전 캐릭터"}</span>
              <span className="num">{line.amount}</span>
            </div>
          ))}
        <p className="dim">{`길드 잔여 ${preview.remainder}`}</p>
      </div>
    </EvidencePanel>
  );
}

// 보상 결과 → 그 기록의 명단. 승인자는 명단이 확정된 기록만 승인하므로(roster_not_confirmed), 결과 화면에서 바로
// 확정하거나 그 기록의 명단 줄을 열 수 있게 한다. 확정은 기존 POST /g/[guild]/roster (action=confirm)이고, 확정 뒤에는 고칠 수 없다.
export function RosterNext({ guild, role, period, eventId, calculated }) {
  const listHref = `${faceHref(guild, { role, area: "guild", tab: "raids", period, record_event: eventId || "" })}${eventId ? `#roster-${eventId}` : ""}`;
  if (!eventId) {
    return (
      <p id="roster-confirm-hint">
        승인 전에 <a href={listHref}>명단 기록</a>에서 명단을 확정해요
      </p>
    );
  }
  return (
    <section id="roster-next" className="card roster-next">
      <h2>다음: 이 기록의 명단 확정</h2>
      <p id="roster-confirm-hint" className="dim">
        다른 승인자가 승인하려면 이 기록의 명단이 확정돼 있어야 해요. 확정한 명단은 고치지 않아요.
      </p>
      <div className="roster-next-actions">
        {calculated ? (
          <form method="post" action={`/g/${guild}/roster`} id="roster-next-confirm">
            <input type="hidden" name="role" value={role} />
            <input type="hidden" name="action" value="confirm" />
            <input type="hidden" name="event_id" value={eventId} />
            <input type="hidden" name="period" value={period} />
            <PrimaryButton type="submit">명단 확정해요</PrimaryButton>
          </form>
        ) : null}
        <a className="btn ghost" id="roster-next-open" href={listHref}>
          명단 먼저 보기
        </a>
      </div>
    </section>
  );
}

export async function RaidArea({ guild, role, people, extras }) {
  // The record layout (groups) is read from the work server for staff each time; the screen never stores group ids.
  const layout = role === "operator" || role === "approver" ? await readRecordLayout(guild) : { status: "no_layout" };
  const splitMethod = extras?.splitMethod || "equal_split";
  // 043: an approved 참여·전투력 ratio is its own method (listed first, the default); the others never read it.
  const methods = rewardMethods(SPLIT_METHODS, extras?.ratioWeights || null);
  const preview = extras?.splitPreview;
  const period = extras?.period || "7d";
  const rows = people || extras?.roster || [];
  const isResult = extras?.notice === "draft-preview";
  const calculated = hasDraftShares(preview);
  const profile = raidProfile(extras?.game);
  const readDisabled = screenshotBackend() === "off";
  return (
    <section id="raid-area" className="raid-area">
      <PageHeader title="보상 등록" description="보탐·공성 모두 사진을 올려 줄을 확인하거나, 사진 없이 직접 적어요. 몫은 시스템이 계산하고 은행에는 넣지 않아요." />
      {isResult ? (
        <>
          <StepIndicator steps={RAID_STEPS} current={3} />
          <SplitPreviewBlock preview={preview} roster={extras?.roster} />
          {calculated ? (
            <p id="draft-note" className="draft-note">
              계산됨 · 승인 전. 은행에 넣지 않아요.
            </p>
          ) : (
            <p id="draft-note" className="draft-note" data-state="no-draft">
              분배 초안이 없어요. 은행에 넣지 않아요.
            </p>
          )}
          {Number(extras?.auctionFailed) > 0 ? (
            <p id="auction-open-failed">{`경매를 열지 못한 아이템 ${Number(extras.auctionFailed)}개`}</p>
          ) : null}
          <p className="raid-wizard-hint">다른 승인자가 승인하면 은행에 반영돼요</p>
          <RosterNext guild={guild} role={role} period={period} eventId={extras?.recordEvent} calculated={calculated} />
        </>
      ) : null}
      <div id="reward-entry" className="reward-entry">
        <fieldset className="reward-entry-choice">
          <legend>보상을 적는 방법</legend>
          <label className="reward-entry-option">
            <input type="radio" name="reward_entry" value="photo" defaultChecked={!readDisabled} />
            <span className="reward-entry-title">사진으로 올리기</span>
            <span className="reward-entry-hint">화면 사진을 읽어 줄을 채워요</span>
          </label>
          <label className="reward-entry-option">
            <input type="radio" name="reward_entry" value="manual" defaultChecked={readDisabled} />
            <span className="reward-entry-title">직접 적기</span>
            <span className="reward-entry-hint">사진 없이 보스·내판가·참석자를 적어요</span>
          </label>
        </fieldset>
        <div className="reward-entry-photo">
          {isResult ? (
            <p>
              <a href={faceHref(guild, { role, area: "raid", period })}>새 사진 올리기</a>
            </p>
          ) : (
            <RaidWizard
              guild={guild}
              role={role}
              period={period}
              people={rows}
              splitMethod={splitMethod}
              methods={methods}
              grades={gradeNames(profile)}
              categories={categoryNames(profile)}
              readDisabled={readDisabled}
              layout={layout}
            />
          )}
        </div>
        <section id="tonight-manual" className="tonight-manual reward-entry-manual">
          <section id="tonight" className="card">
            <p className="sr-only">참석 명단이 본문</p>
            <form method="post" action={`/g/${guild}/tonight`}>
              <input type="hidden" name="role" value={role} />
              {/* G2 (SQL 045): one key per rendered form, so a resend of this same press writes nothing. */}
              <input type="hidden" name="once" value={randomUUID()} />
              <input type="hidden" name="actor" value={ACTOR.operator} />
              <ContentKindField idPrefix="manual-content-kind" />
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
                    {methods.map((item) => (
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
                <PrimaryButton type="submit">이 시스템에 참석을 적어요</PrimaryButton>
              </div>
              <div className="people">
                {rows.length ? (
                  rows.map((row) => (
                    <div className="person-row" key={row.id}>
                      <label>
                        <input type="checkbox" name="participant" value={row.id} aria-label={personLabel(row)} /> {personLabel(row)}
                      </label>
                      <span className="dim">{row.attend || ""}</span>
                    </div>
                  ))
                ) : (
                  <p>명단에 적힌 이름이 아직 없어요.</p>
                )}
              </div>
            </form>
            {isResult ? null : <SplitPreviewBlock preview={preview} />}
            {isResult || !calculated ? null : (
              <p id="draft-note" className="draft-note">
                계산됨 · 승인 전. 은행에 넣지 않아요.
              </p>
            )}
          </section>
        </section>
      </div>
    </section>
  );
}

export function PowerArea({ guild, role, extras }) {
  const period = extras?.period || "7d";
  const snapshots = extras?.powerSnapshots || [];
  const roster = extras?.roster || [];
  const names = Object.fromEntries(roster.map((row) => [row.id, row.name]));
  return (
    <section className="power-area" id="power-area">
      <PageHeader title="전투력 올리기" description="사진을 올리면 줄로 읽어요." />
      <StepIndicator steps={["사진 올리기", "줄 확인", "스냅샷 확인"]} current={0} />
      <div id="screenshot-drop" className="drops">
        <ScreenshotDrop guild={guild} role={role} kindHint="combat_power" title="전투력 사진" period={period} />
      </div>
      {snapshots.length ? (
        <EvidencePanel title="남긴 스냅샷" source="확인한 줄">
          <div id="power-snapshots">
            {snapshots.map((row) => (
              <div className="row" key={`${row.characterId}-${row.id}`}>
                <span className="main">{names[row.characterId] || "누구인지 몰라요"}</span>
                <span className="num">{row.value}</span>
              </div>
            ))}
          </div>
        </EvidencePanel>
      ) : null}
      <p className="sub" id="power-empty" hidden={snapshots.length > 0}>
        아직 연결 전
      </p>
    </section>
  );
}

function runIdOf(run) {
  return run?.id || run?.runId || run?.run_id || "";
}

function bossOf(run) {
  return run?.boss || run?.event || "이름 없는 기록";
}

function methodOf(run) {
  // 043: the method and ratio version that made the draft ("참여 60 / 전투력 40, 비율 버전 1", "엔빵").
  if (run?.basisLabel) return run.basisLabel;
  const found = SPLIT_METHODS.find((item) => item.id === run?.method);
  return found?.label || run?.method || "";
}

function createdByMeOf(run) {
  return Boolean(run?.createdByMe || run?.createdBy === "me");
}

function ApproveEvidence({ run }) {
  const draft = "승인 대기";
  const total = run.totalMinor ?? run.budget;
  const remainder = run.remainderMinor ?? run.remainder;
  return (
    <div id="approve-evidence">
    <EvidencePanel title="승인 근거" source={`상태 초안 · ${draft}`}>
      <dl className="ui-detail-fields">
        <div>
          <dt>보스</dt>
          <dd>{bossOf(run)}</dd>
        </div>
        {run.date ? (
          <div>
            <dt>날짜</dt>
            <dd>{run.date}</dd>
          </div>
        ) : null}
        {methodOf(run) ? (
          <div>
            <dt>분배</dt>
            <dd>{methodOf(run)}</dd>
          </div>
        ) : null}
        {total == null || total === "" ? null : (
          <div>
            <dt>초안 합계</dt>
            <dd>{total}</dd>
          </div>
        )}
        {remainder == null || remainder === "" ? null : (
          <div>
            <dt>길드 잔여</dt>
            <dd>{remainder}</dd>
          </div>
        )}
        <div>
          <dt>작성</dt>
          <dd>{createdByMeOf(run) ? "내가 만든 초안" : "다른 사람이 만든 초안"}</dd>
        </div>
      </dl>
      <p className="dim">계산됨 · 승인 전. 이 화면에서 한 건만 반영해요.</p>
    </EvidencePanel>
    </div>
  );
}

// QA 2026-12-01 #3: a distribution-ratio draft waits on the same desk. It is approved on 길드관리 › 분배 비율.
function RatioDraftRows({ guild, drafts }) {
  return (
    <ul id="approve-ratio-list" className="approve-list">
      {drafts.map((draft) => (
        <li key={draft.id} className="approve-item" data-kind="ratio">
          <div className="row">
            <div className="main">
              <strong>분배 비율 버전 {draft.version} 초안</strong>
              <div className="dim">
                {["상태 초안 · 승인 대기", draft.method, draft.proposer, draft.createdAt ? `${draft.createdAt} 만듦` : ""].filter(Boolean).join(" · ")}
              </div>
            </div>
            {draft.createdByMe ? (
              <span className="dim">내가 만든 초안이라 승인할 수 없어요</span>
            ) : (
              <a className="ui-button ui-button-secondary" id="approve-ratio-link" href={`/g/${guild}?role=approver&area=guild&tab=ratio`}>
                분배 비율에서 승인해요
              </a>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}

export function ApproveArea({ guild, extras }) {
  const pending = extras?.pendingRuns || [];
  const ratioDrafts = extras?.ratioDrafts || [];
  // Select the newest run whose roster is confirmed; unconfirmed rosters cannot be approved.
  // The author's own draft is never offered (SQL approve_settlement refuses it too: approver_must_differ).
  const approvable = pending.filter((run) => run.rosterStatus !== "draft" && !createdByMeOf(run));
  const current = approvable[approvable.length - 1] || pending[pending.length - 1];
  return (
    <section id="approve-desk" className="card approve-desk">
      <PageHeader title="반영 대기" description="초안을 만든 사람은 승인할 수 없어요" />
      {pending.length ? (
        <ul id="approve-list" className="approve-list">
          {pending.map((run) => {
            const selected = runIdOf(run) === runIdOf(current);
            const draft = "승인 대기";
            const rosterNote = run.rosterStatus === "draft" ? " · 명단 확정 전" : "";
            return (
              <li
                key={runIdOf(run)}
                className={selected ? "approve-item selected" : "approve-item"}
                data-selected={selected ? "true" : "false"}
              >
                <div className="row">
                  <div className="main">
                    <strong>
                      <KindBadge kind={run.contentKind || "boss"} />
                      {bossOf(run)}
                    </strong>
                    <div className="dim">{`상태 초안 · ${draft}${rosterNote}`}</div>
                  </div>
                  {selected && run.rosterStatus === "draft" ? (
                    <span className="dim" id="approve-roster-draft">
                      명단 확정 전이라 승인할 수 없어요
                    </span>
                  ) : selected && createdByMeOf(run) ? (
                    <span className="dim" id="approve-own-draft">
                      내가 만든 초안이라 승인할 수 없어요
                    </span>
                  ) : selected ? (
                    <form method="post" action={`/g/${guild}/approve`} className="approve-apply-form">
                      <input type="hidden" name="role" value="approver" />
                      <input type="hidden" name="actor" value={ACTOR.approver} />
                      <input type="hidden" name="run_id" value={runIdOf(run)} />
                      <PrimaryButton type="submit">은행에 반영해요</PrimaryButton>
                    </form>
                  ) : null}
                  {selected && run.rosterStatus !== "draft" && !createdByMeOf(run) ? (
                    <form method="post" action={`/g/${guild}/reject`} data-refusal-form id="reject-draft-form" className="reject-form">
                      <input type="hidden" name="role" value="approver" />
                      <input type="hidden" name="actor" value={ACTOR.approver} />
                      <input type="hidden" name="run_id" value={runIdOf(run)} />
                      <input type="text" name="reason" maxLength={200} required placeholder="반려 이유" aria-label="반려 이유" />
                      <SecondaryButton type="submit">반려해요</SecondaryButton>
                    </form>
                  ) : null}
                </div>
                {selected ? (
                  <details className="ui-fold approve-fold">
                    <summary>
                      승인 근거 보기 <span className="ui-fold-meta">{[bossOf(run), methodOf(run)].filter(Boolean).join(" · ")}</span>
                    </summary>
                    <ApproveEvidence run={run} />
                  </details>
                ) : null}
              </li>
            );
          })}
        </ul>
      ) : null}
      {ratioDrafts.length ? <RatioDraftRows guild={guild} drafts={ratioDrafts} /> : null}
      {!pending.length && !ratioDrafts.length ? <p className="sub">대기 중인 초안이 없어요.</p> : null}
    </section>
  );
}
