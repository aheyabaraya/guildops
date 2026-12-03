import { randomUUID } from "node:crypto";

import { ScreenshotDrop } from "../../components/ScreenshotDrop";
import { PrimaryButton } from "../../components/ui/Button";
import { ContentKindField } from "../../components/ui/ContentKindField";
import { EvidencePanel } from "../../components/ui/EvidencePanel";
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
import { RewardEntry } from "./client/RewardEntry";
import { readRecordLayout } from "../../lib/record/engine-client.js";
import css from "./Staff.module.css";

export function PlaceholderArea({ title }) {
  return (
    <section className="card rules-placeholder" id="rules-placeholder">
      <h1>{title}</h1>
      <p className="sub">아직 열리지 않았어요</p>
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
      <PageHeader title="보상 등록" />
      {isResult ? (
        <>
          <StepIndicator steps={RAID_STEPS} current={3} />
          <SplitPreviewBlock preview={preview} roster={extras?.roster} />
          {calculated ? (
            <p id="draft-note" className="draft-note">
              은행 반영은 승인자가 해요
            </p>
          ) : (
            <p id="draft-note" className="draft-note" data-state="no-draft">
              분배 초안이 없어요. 은행에 넣지 않아요.
            </p>
          )}
          {Number(extras?.auctionFailed) > 0 ? (
            <p id="auction-open-failed">{`경매를 열지 못한 아이템 ${Number(extras.auctionFailed)}개`}</p>
          ) : null}
          <RosterNext guild={guild} role={role} period={period} eventId={extras?.recordEvent} calculated={calculated} />
          <p>
            <a href={faceHref(guild, { role, area: "raid", period })}>새 보상 등록</a>
          </p>
        </>
      ) : (
        <RewardEntry
          initial={readDisabled ? "manual" : "photo"}
          photo={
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
          }
          manual={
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
                  <p className={`dim ${css.bankNote}`}>은행 반영은 승인자가 해요</p>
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
              </section>
            </section>
          }
        />
      )}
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
      <PageHeader title="전투력 올리기" />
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
