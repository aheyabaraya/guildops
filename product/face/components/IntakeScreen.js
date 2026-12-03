"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { PrimaryButton, SecondaryButton } from "./ui/Button";
import { EmptyState } from "./ui/EmptyState";
import { Field } from "./ui/Field";
import { PageHeader } from "./ui/PageHeader";
import { StepIndicator } from "./ui/StepIndicator";
import styles from "./IntakeScreen.module.css";
import { JobLine } from "../features/intake/JobLine";
import { JobResult } from "../features/intake/JobResult";
import { INTAKE_STEPS, intakeStep } from "../features/intake/steps";
import { ONE_REQUEST_MAX, progressLabel, uploadInChunks } from "../features/intake/chunked-upload";
import { splitVisibleRows } from "../lib/home-groups.js";
import { fetchedAtLabel, parseSheetLink } from "../lib/intake/sheet-link.js";
import { elapsedText } from "../lib/jobs/db-view.js";
import { rosterProposalLabel } from "../lib/labels.js";
import { wakeNotice } from "../lib/jobs/wake-notice.js";

const AREA_LABEL = {
  guild: "길드관리",
  bank: "은행관리",
  memo: "기타메모",
  source: "원본 보기",
  unplaced: "자리 없음",
};

const AREA_OPTIONS = [
  { id: "guild", label: "길드관리" },
  { id: "bank", label: "은행관리" },
  { id: "memo", label: "기타메모" },
  { id: "source", label: "원본 보기" },
];

const ROLE_LABEL = {
  input: "입력",
  result: "검산",
  ledger: "원장",
  none: "무관",
};

const NOTICE_TEXT = {
  intake_file_rejected: "이 파일은 xlsx가 아니거나 올리지 못해요.",
  intake_unplaced_tabs: "자리 없는 탭이 있어 넣지 못해요.",
  intake_not_operator: "이 세션은 이 작업을 할 수 없어요.",
  intake_forbidden: "이 세션은 이 작업을 할 수 없어요.",
  intake_not_found: "이 시트를 찾지 못했어요.",
  intake_not_preview: "이미 넣은 시트예요.",
  intake_failed: "올리지 못했어요.",
  intake_job_active: "이미 진행 중인 접수 작업이 있어요. 끝난 뒤 다시 올려 주세요.",
  intake_too_many_files: "보관 중인 시트가 많아요. 하루 뒤 다시 올려 주세요.",
  intake_runner_unset: "작업 서버 설정이 맞지 않아 접수하지 않았어요. 운영자에게 알려 주세요.",
  intake_too_many_uploads: "이 길드에서 올리는 중인 파일이 많아요. 잠시 뒤 다시 올려 주세요.",
  intake_upload_unknown: "올리던 파일이 만료됐어요. 처음부터 다시 올려 주세요.",
  intake_upload_incomplete: "파일 일부가 오지 않았어요. 다시 올려 주세요.",
  intake_upload_corrupt: "받은 파일이 보낸 파일과 달라요. 다시 올려 주세요.",
  intake_upload_bad_chunk: "파일 조각을 받지 못했어요. 다시 올려 주세요.",
  intake_upload_retry: "연결이 불안정해 파일을 다 보내지 못했어요. 다시 올려 주세요.",
  intake_upload_network: "연결이 끊겨 파일을 다 보내지 못했어요. 다시 올려 주세요.",
  // 068 (D108): a Google Sheets link
  intake_sheet_link_bad: "구글 시트 링크가 아니에요. docs.google.com/spreadsheets/d/… 링크를 붙여 넣어 주세요.",
  intake_sheet_not_shared: "시트를 열 수 없어요. 링크가 있는 사람 보기로 공유해 주세요.",
  intake_sheet_not_found: "시트를 찾지 못했어요. 링크를 다시 확인해 주세요.",
  intake_sheet_link_missing: "가져온 시트 링크가 없어요. 링크를 붙여 넣어 주세요.",
  intake_sheet_too_big: "시트가 10MB보다 커서 가져오지 못해요.",
  intake_sheet_not_xlsx: "이 시트를 xlsx로 내려받지 못했어요. 구글 시트 링크인지 확인해 주세요.",
  intake_sheet_fetch_failed: "시트를 가져오지 못했어요. 잠시 뒤 다시 해 주세요.",
  intake_sheet_server: "작업 서버에 닿지 못했어요. 잠시 뒤 다시 해 주세요.",
  intake_sheet_link_off: "여기서는 링크로 가져올 수 없어요. 파일로 올려 주세요.",
};

const UNCHANGED_TEXT = "시트가 바뀌지 않았어요. 마지막 결과를 그대로 써요.";

const SEND_MAX_SECONDS = 55;

function useOptionalRouter() {
  try {
    return useRouter();
  } catch {
    return null;
  }
}

function evidenceLine(tab) {
  const parts = [];
  const feeds = tab.feeds || [];
  if (feeds.length) parts.push(`${feeds[0]}이 이 탭을 읽어요`);
  const formulaCells = tab.formulaCells ?? tab.formula_cells ?? 0;
  if (formulaCells) parts.push(`수식 ${formulaCells}칸`);
  const nameEv = (tab.evidence || []).find((item) => String(item).startsWith("name:"));
  if (nameEv) parts.push(`이름: ${String(nameEv).slice(5)}`);
  return parts.join(" · ");
}

function hasConflict(tab) {
  return (tab.flags || []).includes("name_conflict");
}

function noticeMessage(body, fallback) {
  const code = body?.code || "";
  if (code && NOTICE_TEXT[code]) return NOTICE_TEXT[code];
  if (typeof body?.message === "string" && body.message) return body.message; // D107 showcase refusals carry their words
  if (code) return code;
  return fallback;
}

function orderedTabs(tabs) {
  const list = Array.isArray(tabs) ? tabs : [];
  return [...list.filter((tab) => tab.area === "unplaced"), ...list.filter((tab) => tab.area !== "unplaced")];
}

function roleQuery() {
  if (typeof window === "undefined") return "";
  return new URLSearchParams(window.location.search).get("role") || "";
}

async function readJson(res) {
  const text = await res.text();
  try {
    return { status: res.status, body: JSON.parse(text) };
  } catch {
    return { status: res.status, body: { ok: false, error: text } };
  }
}

function AreaPick({ tab, busy, onPlace }) {
  const current = tab.area === "unplaced" ? "" : tab.area;
  return (
    <div className={`${styles.areaPick} intake-area-pick`} role="group" aria-label={`${tab.tabName} 자리`}>
      {AREA_OPTIONS.map((option) => {
        const on = current === option.id;
        return (
          <button
            key={option.id}
            type="button"
            className={`intake-area-btn ${styles.areaBtn} ${on ? styles.areaBtnOn : ""}`}
            aria-pressed={on}
            disabled={busy || on}
            data-area={option.id}
            onClick={() => onPlace(tab.tabIndex, option.id)}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

function TabRow({ tab, busy, onPlace }) {
  const evidence = evidenceLine(tab);
  const unplaced = tab.area === "unplaced";
  return (
    <li
      className={`intake-tab-row ${styles.tabRow} ${unplaced ? styles.tabRowUnplaced : ""}`}
      data-calc-role={tab.calcRole || "none"}
      data-area={tab.area || "unplaced"}
    >
      <span className={styles.tabName}>{tab.tabName}</span>
      <AreaPick tab={tab} busy={busy} onPlace={onPlace} />
      <span className={styles.statusCol}>
        <span className={unplaced ? styles.chipWarn : styles.chip}>{AREA_LABEL[tab.area] || AREA_LABEL.unplaced}</span>
        <span className={styles.roleChip}>{ROLE_LABEL[tab.calcRole] || tab.calcRole}</span>
      </span>
      {evidence ? <p className={styles.evidence}>{evidence}</p> : null}
      {hasConflict(tab) ? <p className={styles.conflict}>이름은 메모인데 계산에 쓰여요</p> : null}
      {tab.truncated ? <p className={styles.hint}>이 탭은 앞에서 잘랐어요</p> : null}
      {unplaced ? <p className={styles.hint}>자리를 골라 주세요</p> : null}
    </li>
  );
}

function MoreRows({ rest, children }) {
  if (!rest.length) return null;
  return (
    <details className={styles.more}>
      <summary>
        <span className={styles.moreOpen}>{`더 보기 (${rest.length})`}</span>
        <span className={styles.moreClose}>접기</span>
      </summary>
      {children}
    </details>
  );
}

export function IntakeScreen({ guild, role, job, sheetLink = null, linkEnabled = false, initialPreview = null }) {
  const router = useOptionalRouter();
  const [preview, setPreview] = useState(initialPreview);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(null);
  const [sendKind, setSendKind] = useState(null);
  const [sendAt, setSendAt] = useState(null);
  const [now, setNow] = useState(null);
  const unplaced = preview?.unplacedCount || 0;
  const committed = preview?.status === "committed";
  const sending = sendKind === "link" || sendKind === "file";
  const step = intakeStep({ preview, job, sending });

  const actionUrl = useMemo(() => `/g/${guild}/intake`, [guild]);

  useEffect(() => {
    if (!sendAt) {
      setNow(null);
      return undefined;
    }
    setNow(Date.now());
    const clock = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(clock);
  }, [sendAt]);

  async function send(form) {
    form.set("role", role || roleQuery());
    setBusy(true);
    try {
      const res = await fetch(actionUrl, { method: "POST", body: form, credentials: "same-origin" });
      return readJson(res);
    } finally {
      setBusy(false);
    }
  }

  // 052: the file goes in 1 MiB pieces with a progress line; once finish answers, the job is in the database and the
  // job line below reads it from there (closing the window after that loses nothing). No chunked path -> one request.
  async function sendChunked(file) {
    setBusy(true);
    setNotice("");
    try {
      return await uploadInChunks({ file, guild, role: role || roleQuery(), onProgress: setProgress, oneRequestMax: ONE_REQUEST_MAX });
    } catch {
      return { status: 0, body: { ok: false, code: "intake_upload_network" } };
    } finally {
      setBusy(false);
      setProgress(null);
    }
  }

  async function onUpload(event) {
    event.preventDefault();
    const file = event.target.file?.files?.[0];
    if (!file) return;
    setSendKind("file");
    try {
      let result = await sendChunked(file);
      if (result.fallback) {
        const form = new FormData();
        form.set("file", file);
        result = await send(form);
      }
      const { body } = result;
      if (!body?.ok) {
        setNotice(noticeMessage(body, "올리지 못했어요."));
        return;
      }
      if (body.queued) {
        // Plan 23: the job server reads the sheet; the job panel shows its status from the database.
        setPreview(null);
        setNotice(wakeNotice(body.wake));
        router?.refresh();
        return;
      }
      setNotice("");
      setPreview(body.preview);
    } finally {
      setSendKind(null);
    }
  }

  // 068 (D108): the job server fetches the sheet and queues the job, the same answer as a file upload. A link that is
  // not a Google Sheets link is refused here, before anything is sent.
  async function sendLink(payload) {
    setBusy(true);
    setSendKind("link");
    setNotice("");
    setSendAt(Date.now());
    try {
      const query = new URLSearchParams({ role: role || roleQuery() });
      const res = await fetch(`/g/${guild}/intake/sheet-link?${query}`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(payload),
        credentials: "same-origin",
      });
      return await readJson(res);
    } catch {
      return { status: 0, body: { ok: false, code: "intake_sheet_server" } };
    } finally {
      setBusy(false);
      setSendKind(null);
      setSendAt(null);
    }
  }

  function afterLink(body) {
    if (!body?.ok) {
      setNotice(noticeMessage(body, "시트를 가져오지 못했어요."));
      return;
    }
    setPreview(null);
    setNotice(body.unchanged ? UNCHANGED_TEXT : wakeNotice(body.wake));
    router?.refresh();
  }

  async function onLink(event) {
    event.preventDefault();
    const text = event.target.url?.value || "";
    if (!parseSheetLink(text)) {
      setNotice(NOTICE_TEXT.intake_sheet_link_bad);
      return;
    }
    const { body } = await sendLink({ url: text.trim() });
    if (body?.ok) event.target.reset?.();
    afterLink(body);
  }

  async function onRefetch() {
    const { body } = await sendLink({ refetch: true });
    afterLink(body);
  }

  async function onPlace(tabIndex, area) {
    if (!preview || committed) return;
    const form = new FormData();
    form.set("action", "place");
    form.set("intake_id", preview.id);
    form.set("tab_index", String(tabIndex));
    form.set("area", area);
    const { body } = await send(form);
    if (!body?.ok) {
      setNotice(noticeMessage(body, "자리를 바꾸지 못했어요."));
      return;
    }
    setNotice("");
    setPreview(body.preview);
  }

  async function onCommit() {
    if (!preview || unplaced > 0 || committed) return;
    const form = new FormData();
    form.set("action", "commit");
    form.set("intake_id", preview.id);
    const { body } = await send(form);
    if (!body?.ok) {
      setNotice(noticeMessage(body, "넣지 못했어요."));
      return;
    }
    setPreview(body.preview);
    setNotice("넣었어요.");
  }

  async function onRoster(id, accept) {
    const form = new FormData();
    form.set("action", "decide");
    form.set("proposal_id", String(id));
    form.set("accept", accept ? "1" : "0");
    const { body } = await send(form);
    if (!body?.ok) {
      setNotice(noticeMessage(body, "명단을 바꾸지 못했어요."));
      return;
    }
    if (preview) {
      setPreview({
        ...preview,
        roster: (preview.roster || []).map((row) =>
          row.id === id
            ? { ...row, status: accept ? "accepted" : "rejected", characterId: body.characterId || null }
            : row,
        ),
      });
    }
  }

  async function onTemplate() {
    const form = new FormData();
    form.set("action", "template");
    const { body } = await send(form);
    if (!body?.ok) {
      setNotice(noticeMessage(body, "틀을 만들지 못했어요."));
      return;
    }
    const next = new URL(`/g/${guild}`, window.location.origin);
    if (role) next.searchParams.set("role", role);
    window.location.assign(next.toString());
  }

  const linkForm = (
    <form id="intake-link-form" method="post" className={styles.linkRow} onSubmit={onLink}>
      <Field label="구글 시트 링크">
        <input
          id="intake-link"
          type="url"
          name="url"
          inputMode="url"
          autoComplete="off"
          spellCheck={false}
          placeholder="https://docs.google.com/spreadsheets/d/…"
        />
      </Field>
      <p className={styles.linkHint}>구글 시트 링크를 붙여 넣어요 · 링크가 있는 사람 보기 공유</p>
      <PrimaryButton type="submit" disabled={busy}>
        가져와요
      </PrimaryButton>
    </form>
  );

  const fileFold = (
    <details id="intake-file-fold" className={styles.fileFold} open={!linkEnabled}>
      <summary>파일로 올리기</summary>
      <form className={styles.fileRow} onSubmit={onUpload}>
        <Field label="xlsx 파일">
          <input id="intake-file" type="file" name="file" accept=".xlsx" />
        </Field>
        <PrimaryButton type="submit" disabled={busy}>
          올려요
        </PrimaryButton>
      </form>
    </details>
  );

  const tabs = orderedTabs(preview?.tabs);
  const { visible, rest } = splitVisibleRows(tabs, 5);
  const sendSeconds = sendAt ? Math.min(SEND_MAX_SECONDS, Math.max(0, Math.floor(((now ?? sendAt) - sendAt) / 1000))) : 0;
  const jobLive = job?.status === "queued" || job?.status === "running";

  let stepBody = null;
  if (step === 0) {
    stepBody = (
      <>
        <div id="intake-empty">
          <EmptyState>아직 연결 전</EmptyState>
        </div>
        <SecondaryButton id="intake-template" type="button" disabled={busy} onClick={onTemplate}>
          기본 틀로 시작해요
        </SecondaryButton>
      </>
    );
  } else if (step === 1) {
    stepBody = (
      <>
        {progress ? (
          <div id="intake-progress" className={styles.progress} role="status" aria-live="polite">
            <progress max={progress.total || 1} value={progress.sent} />
            <span>{`보내는 중 ${progressLabel(progress)} · 다 보낼 때까지 창을 닫지 마세요`}</span>
          </div>
        ) : null}
        {sendAt && !progress ? (
          <>
            <p id="intake-sending" className={styles.sending}>{`시트를 가져오는 중 · ${elapsedText(sendSeconds)}`}</p>
            <EmptyState loading lines={3}>
              불러오는 중
            </EmptyState>
          </>
        ) : null}
        {!progress && !sendAt && jobLive ? (
          <>
            <JobLine job={job} guild={guild} role={role} />
            <p className="sub">이 화면을 떠나도 읽기는 계속돼요.</p>
            <EmptyState loading lines={3}>
              불러오는 중
            </EmptyState>
          </>
        ) : null}
        {!progress && !sendAt && !jobLive ? (
          <EmptyState loading lines={3}>
            불러오는 중
          </EmptyState>
        ) : null}
      </>
    );
  } else if (step === 2) {
    stepBody = (
      <>
        {preview ? (
          <>
            <p
              id="unplaced-count"
              className={`${styles.counter} ${unplaced > 0 ? styles.counterWarn : ""}`}
            >{`자리 없는 탭 ${unplaced}개`}</p>
            <div id="intake-tabs" className={styles.tabs}>
              <div className={styles.listHead}>
                <span>원본 시트</span>
                <span>자리</span>
                <span>상태</span>
              </div>
              <ul className={styles.tabList}>
                {visible.map((tab) => (
                  <TabRow key={tab.tabIndex} tab={tab} busy={busy || committed} onPlace={onPlace} />
                ))}
              </ul>
              <MoreRows rest={rest}>
                <ul className={styles.tabList}>
                  {rest.map((tab) => (
                    <TabRow key={tab.tabIndex} tab={tab} busy={busy || committed} onPlace={onPlace} />
                  ))}
                </ul>
              </MoreRows>
            </div>
            <div className={styles.confirm}>
              <PrimaryButton
                id="intake-commit"
                type="button"
                disabled={busy || !preview || unplaced > 0 || committed}
                onClick={onCommit}
              >
                넣어요
              </PrimaryButton>
            </div>
          </>
        ) : null}
        <JobResult
          job={job}
          guild={guild}
          role={role}
          linkEnabled={linkEnabled}
          onRefetch={sheetLink ? onRefetch : null}
          ratioApplied={null}
        />
      </>
    );
  } else {
    stepBody = (
      <>
        {committed ? (
          <p id="intake-done" className={styles.done}>
            넣었어요.
          </p>
        ) : null}
        {preview?.roster?.length ? (
          <section id="intake-roster" className={styles.roster}>
            <h2>명단에 넣을 이름</h2>
            <ul className={styles.rosterList}>
              {preview.roster.map((row) => (
                <li key={row.id} className={styles.rosterRow}>
                  <span>{row.name}</span>
                  <span>{rosterProposalLabel(row.status)}</span>
                  {row.status === "proposed" ? (
                    <span className={styles.rosterActions}>
                      <PrimaryButton type="button" onClick={() => onRoster(row.id, true)}>
                        추가해요
                      </PrimaryButton>
                      <SecondaryButton type="button" onClick={() => onRoster(row.id, false)}>
                        빼요
                      </SecondaryButton>
                    </span>
                  ) : null}
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        <JobResult
          job={job}
          guild={guild}
          role={role}
          linkEnabled={linkEnabled}
          onRefetch={sheetLink ? onRefetch : null}
          ratioApplied={null}
        />
      </>
    );
  }

  return (
    <section
      id="connect"
      className={`card intake-area ${styles.wrap}`}
      data-intake-step={String(step)}
      data-intake-status={preview?.status || job?.status || "empty"}
    >
      <PageHeader title="시트 넣기" description="구글 시트 링크를 넣으면 탭을 읽어요." />
      {notice ? (
        <p id="intake-notice" className={styles.notice}>
          {notice}
        </p>
      ) : null}
      <div className={styles.board}>
        <div id="intake-source" className={styles.source}>
          <h2 className={styles.title}>{sheetLink ? "지금 쓰는 시트" : "시트 가져오기"}</h2>
          {sheetLink ? (
            <>
              <p className={styles.linkHint}>
                {`구글 시트 링크 · 마지막으로 가져온 때 ${fetchedAtLabel(sheetLink.fetchedAt)}`}
                {sheetLink.lastResult === "unchanged" ? " · 바뀐 것 없음" : ""}
              </p>
              <PrimaryButton id="intake-refetch" type="button" disabled={busy} onClick={onRefetch}>
                다시 가져오기
              </PrimaryButton>
              <details id="intake-link-fold" className={styles.fileFold}>
                <summary>다른 시트 링크 넣기</summary>
                {linkForm}
              </details>
            </>
          ) : (
            linkForm
          )}
          {fileFold}
        </div>
        <div id="intake-steps" className={styles.steps}>
          <StepIndicator steps={INTAKE_STEPS} current={step}>
            {stepBody}
          </StepIndicator>
        </div>
      </div>
    </section>
  );
}
