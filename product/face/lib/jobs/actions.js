// What each intake job item means and what the operator can do about it (B4). Pure.
// An item is one ingest issue row of the newest job. It is "open" while it still keeps something out of the guild
// (pending, blocked, original view only); an open item always carries one action, and every action goes through a
// route that already checks the session: the rerun form (POST /g/<guild>/jobs/<id>/rerun, A19), the upload form of
// this screen (POST /g/<guild>/intake), or a link to a screen (원본 보기, 분배 비율). Nothing here approves an amount.
import { BANK_TABS_ALL, faceHref, guildTabsFor } from "../query.js";
import { canRerun } from "./rerun.js";
import { powerColumnText } from "../roster-power.js";
import { NO_ADJUSTABLE_RATIO_CELLS } from "../ratio/sheet-fact.js";
import { bindingStoreFailed } from "./db-view.js";

// kind -> [what it means for the operator, the action kind]. Action kinds: rerun (when the contract allows it, else
// upload), source (원본 보기), ratio (분배 비율), upload (fix the sheet and upload again), none.
export const KIND_TEXT = {
  wrong_cell: ["시트에 저장된 값과 다시 계산한 값이 다른 칸이 있어요. 이 탭은 적용하지 않고 원본 보기로만 뒀어요.", "source"],
  rejected_function: ["서비스가 계산하지 않는 함수를 쓰는 탭이에요. 적용하지 않고 원본 보기로만 뒀어요.", "source"],
  uncomparable_cell: ["저장된 값이 없는 칸이 있어 비교하지 못했어요. 구글 시트에서 xlsx로 다시 내려받아 올리면 돼요.", "upload"],
  missing_tab_ref: ["수식이 이 파일에 없는 탭을 가리켜요. 구글 시트 규칙대로 계산해 적용했어요.", "none"],
  external_value: ["시트 밖에서 값을 가져오는 칸은 올린 날 값으로 고정해 계산했어요.", "none"],
  view_only_tab: ["검사기와 100% 맞기 전인 탭이라 원본 보기로만 뒀어요.", "source"],
  unresolved_item: ["이 탭이 무엇을 기록하는지 아직 정하지 못했어요. 정해지기 전에는 적용하지 않아요.", "source"],
  model_failed: ["AI 분류 호출이 실패해 규칙 분류로 대신 뒀어요.", "rerun"],
  classification_failed: ["AI 분류가 모든 묶음에서 실패해 규칙 분류만 남았어요. 확정하지 않았어요.", "rerun"],
  // The fact is said once here (the same sentence 분배 비율 uses); what is left to do goes in the state line below it.
  policy_unresolved: [`${NO_ADJUSTABLE_RATIO_CELLS} 시트의 분배 계산은 시트 그대로 저장했어요.`, "ratio"],
  power_unresolved: ["시트에서 전투력 열을 정하지 못했어요. 나머지는 적용했고 전투력만 비워 뒀어요.", "upload"],
  policy_text_conflict: ["시트 설명 글과 입력 칸의 분배 비율이 달라요. 입력 칸 값을 따랐어요.", "ratio"],
  sibling_slot_mismatch: ["같은 모양의 탭들이 서로 다른 자리로 나뉘었어요. 같은 자리로 정해지기 전에는 확정하지 않아요.", "source"],
  model_rejected: ["AI 제안 일부가 허용 값 밖이라 버리고 규칙 분류를 남겼어요.", "source"],
  review_rejected: ["검토 결과가 서버 검증을 통과하지 못해 적용하지 않았어요.", "upload"],
  review_missing: ["검토 결과가 없어 아직 적용하지 않았어요.", "upload"],
  confirm_refused: ["확정 조건을 채우지 못해 확정하지 않았어요.", "upload"],
  chain_mismatch: ["저장된 계산과 다시 계산한 값이 달라 적용을 멈췄어요.", "upload"],
  artifact_rejected: ["단계 검사에서 멈췄어요. 적용하지 않았어요.", "upload"],
  workbook_unreadable: ["올린 파일을 엑셀 파일로 읽지 못했어요.", "upload"],
  reupload_changed_tab: ["다시 올린 시트에서 지난 확정본과 구조가 달라진 탭이에요. 바뀐 탭만 다시 검토해요.", "place"],
  reupload_unchanged: ["지난번에 확정한 시트와 같아요. 다시 적용하지 않았어요.", "none"],
  service_input_drift: ["서비스에서 바꾼 입력이 새 시트와 달라 서비스 값을 따랐어요.", "place"],
  suspicious_label: ["지시문처럼 보이는 탭 이름이나 머리글이 있어 AI에게 보내지 않았어요. 원본은 그대로예요.", "source"],
  labels_capped: ["원본 보기용 이름·머리글 칸이 한도를 넘어 일부를 저장하지 않았어요. 빠진 줄의 구성원은 원본 보기에서 자기 줄을 못 찾을 수 있어요. 쓰지 않는 탭을 줄여 다시 올려 주세요.", "upload"],
  unknown: ["분류되지 않은 오류가 났어요. 적용하지 않았어요.", "upload"],
};

// A screen name of the operator guide ("은행관리 › 분배") -> the face area and tab it lives on.
const AREA_ID = { 길드관리: "guild", 은행관리: "bank", 기타메모: "memo" };
export const SCREEN_TAB = {
  명단: "roster", "참여 기록": "raids", 기여: "contribution", "원본 보기": "source", "분배 비율": "ratio",
  분배: "split", "분배(공성)": "split", "개인 은행": "personal", "판매·입찰": "sales", 입출금: "ledger", 검산: "checks", 길드창고: "warehouse",
};

// The tab name a viewer of this job panel (operator or approver) sees on the tab itself. The stored guide may call a
// tab by an older or shorter name ("참여 기록", "분배"); the link must say what the tab is called (QA 2026-11-30:
// "참여 기록 열기" opened the "명단 기록" tab).
function visibleTabName(areaId, tab) {
  const list = areaId === "guild" ? guildTabsFor("operator") : areaId === "bank" ? BANK_TABS_ALL : [];
  return list.find(([id]) => id === tab)?.[1] || "";
}

export function screenTarget(screen) {
  const [area, ...parts] = String(screen || "").split(" › ");
  const areaId = AREA_ID[area.trim()];
  if (!areaId) return null;
  const rest = parts.join(" › ");
  const written = rest.split(" › ")[0].split(" · ")[0].trim();
  const tab = SCREEN_TAB[written] || "";
  const shown = visibleTabName(areaId, tab);
  const label = shown && shown !== written ? `${area.trim()} › ${rest.replace(written, shown)}` : String(screen);
  return { area: areaId, tab: areaId === "memo" ? "" : tab, label };
}

function placeOf(job, issue) {
  if (!issue?.tab_index) return null;
  const tab = (job?.guide?.tabs || []).find((row) => row.tab_index === issue.tab_index);
  for (const screen of tab?.screens || []) {
    const target = screenTarget(screen);
    if (target) return target;
  }
  return null;
}

const OPEN_APPLY = new Set(["pending", "blocked", "tab_view_only"]);
const DONE_JOB = new Set(["confirmed", "unchanged"]);

// Three groups by what is true now (QA 2026-11-30 item 5; before, "done" and "info only" were one list):
//   todo  - something still keeps part of the sheet out of the guild; one action each.
//   info  - the service already applied the sheet the way the sentence says; nothing is waiting, but the operator may
//           want to know (or to follow the link).
//   done  - a step that waited for a person (review of a changed tab, a model retry) and ended with the confirmed job.
// What happened, in words, per applied kind. "적용됐어요" alone did not say what was applied.
const APPLIED_TEXT = {
  missing_tab_ref: "구글 시트 규칙대로 계산해서 적용됐어요",
  external_value: "올린 날 값으로 고정해서 적용됐어요",
  // the sentence depends on whether the operator applied the ratio yet (ratioApplied, below)
  policy_unresolved: "분배 비율 적용은 분배 비율에서 확인해요",
  policy_text_conflict: "입력 칸 값으로 적용됐어요. 설명 글은 그대로 뒀어요",
  reupload_unchanged: "바뀐 것이 없어서 다시 적용하지 않았어요",
  service_input_drift: "서비스에서 바꾼 값으로 적용됐어요",
  suspicious_label: "원본은 그대로 두고 AI에게만 보내지 않았어요",
};
const APPLIED_DEFAULT = "서비스에 적용됐어요. 따로 할 일은 없어요";

// 2026-12-01 hosted walkthrough: right after confirm the item said "서비스가 이미 적용했어요… 분배 금액은 시트 계산대로
// 적용됐어요" while the operator had not applied the ratio. What is true: confirm stores the sheet's own calculation; the
// ratio is applied only when the operator presses 적용해요 on 분배 비율, alone (D95).
//   ratioApplied  true: the operator applied it · false: not yet · null: not known here (the count line, a store without it)
const RATIO_TEXT = {
  false: "분배 비율은 아직 적용하지 않았어요. 분배 비율에서 총무가 적용해요",
  true: "분배 비율은 총무가 적용했어요",
};
export const RATIO_LINK = { false: "분배 비율에서 적용해요", true: "분배 비율 보기" };

function appliedText(kind, ratioApplied) {
  if (kind === "policy_unresolved" && typeof ratioApplied === "boolean") return RATIO_TEXT[ratioApplied];
  return APPLIED_TEXT[kind] || APPLIED_DEFAULT;
}

// A done item must not keep a future-tense sentence ("바뀐 탭만 다시 검토해요") once the review is over.
const DONE_MEANING = {
  reupload_changed_tab: "다시 올린 시트에서 지난 확정본과 구조가 달라진 탭이에요. 바뀐 탭을 검토했어요.",
  unresolved_item: "이 탭이 무엇을 기록하는지 검토에서 정했어요.",
  classification_failed: "AI 분류가 실패해 규칙 분류로 검토를 마쳤어요.",
  sibling_slot_mismatch: "같은 모양의 탭들을 검토에서 같은 자리로 정했어요.",
  review_missing: "검토를 마쳤어요.",
};

export const GROUP_ORDER = ["todo", "info", "done"];

function itemState(job, issue, ratioApplied = null) {
  const apply = issue?.guild_apply || "pending";
  if (apply === "applied") return { group: "info", open: false, text: appliedText(issue?.kind, ratioApplied) };
  // A pending step (review of a changed tab, a model retry) is over once the job itself is confirmed.
  if (apply === "pending" && DONE_JOB.has(job?.status)) return { group: "done", open: false, text: "검토를 마치고 확정에 넣었어요" };
  if (apply === "tab_view_only") return { group: "todo", open: true, text: "원본 보기로만 둠" };
  if (apply === "blocked") return { group: "todo", open: true, text: "적용 안 함" };
  const open = OPEN_APPLY.has(apply);
  return { group: open ? "todo" : "info", open, text: job?.status === "failed" ? "멈춤" : "확인 전" };
}

function promptFor(job, issue) {
  const rows = job?.guide?.issues || [];
  const match = rows.find((row) => row.kind === issue.kind && (row.tab_index ?? null) === (issue.tab_index ?? null))
    || rows.find((row) => row.kind === issue.kind);
  return match ? { tabName: match.tab_name || "", prompt: match.fix_prompt || "" } : { tabName: "", prompt: "" };
}

export function actionFor(kind, { job, guild, role, rerunEnabled, issue = null, ratioApplied = null }) {
  const link = (label, opts) => ({ type: "link", label, href: faceHref(guild, { role, ...opts }) });
  const upload = { type: "upload", label: "시트를 고쳐 다시 올려요", href: "#intake-file" };
  switch (kind) {
    case "place": {
      // the screen the tab went to (from the guide); without one, the original view
      const place = placeOf(job, issue);
      return place ? link(`${place.label} 열기`, { area: place.area, tab: place.tab }) : link("원본 보기에서 탭 열기", { area: "guild", tab: "source" });
    }
    case "rerun":
      return canRerun(job) && rerunEnabled
        ? { type: "rerun", label: "다시 분류해요", action: `/g/${guild}/jobs/${job.job_id}/rerun` }
        : upload;
    case "source":
      return link("원본 보기에서 탭 열기", { area: "guild", tab: "source" });
    case "ratio":
      return link(RATIO_LINK[ratioApplied] || "분배 비율에서 정하기", { area: "guild", tab: "ratio" });
    case "upload":
      return upload;
    default:
      return null;
  }
}

// 2026-12-01 walkthrough #3: one sentence for the case the row's code names (power_unresolved: empty / none /
// ambiguous), the same words 명단 and 내 현황 use (lib/roster-power.js). "" when the code adds nothing.
function codeMeaning(issue) {
  if (issue?.kind === "power_unresolved") {
    const text = powerColumnText(issue.code);
    return text ? `${text} 나머지는 적용했고 전투력만 비워 뒀어요.` : "";
  }
  return "";
}

// Every issue row of the job -> one item with a plain sentence, where it is, its state and (when open) an action.
// 060 (preview 2026-12-02): the job is confirmed but its sheet never reached the screens (binding_store failed). One
// open item on top, so the panel does not stop at a plain 확정됨. The code is the work server's short code.
export const BINDING_STORE_FAILED = "binding_store_failed";

function bindingStoreItem(job) {
  const store = job.binding_store || {};
  const code = [store.code, store.constraint].filter(Boolean).join(" · ");
  return {
    key: BINDING_STORE_FAILED,
    kind: BINDING_STORE_FAILED,
    severity: "block",
    meaning: "시트는 확정됐지만 화면에 싣지 못했어요. 화면은 그 전에 실은 시트 그대로예요.",
    where: code ? `오류 코드 ${code}` : "",
    group: "todo",
    open: true,
    stateText: "다시 시도하거나 총무가 확인해 주세요",
    ratioPending: false,
    prompt: "",
    action: { type: "upload", label: "시트를 다시 올려요", href: "#intake-file" },
  };
}

export function jobItems(job, { guild, role, rerunEnabled = false, ratioApplied = null } = {}) {
  if (!job || job.unfinished) return [];
  const head = bindingStoreFailed(job) ? [bindingStoreItem(job)] : [];
  return head.concat((job.issues || []).map((issue, index) => {
    const [kindMeaning, kindAction] = KIND_TEXT[issue.kind] || KIND_TEXT.unknown;
    const meaning = codeMeaning(issue) || kindMeaning;
    const state = itemState(job, issue, ratioApplied);
    const { tabName, prompt } = promptFor(job, issue);
    let action = actionFor(kindAction, { job, guild, role, rerunEnabled, issue, ratioApplied });
    if (state.open && !action) action = actionFor("upload", { job, guild, role, rerunEnabled, issue });
    const where = [];
    if (tabName) where.push(`‘${tabName}’ 탭`);
    else if (issue.tab_index) where.push(`탭 순번 ${issue.tab_index}`);
    if (issue.cells?.length) where.push(`칸 ${issue.cells.length}개`);
    if (issue.count > 1) where.push(`${issue.count}건`);
    return {
      key: `${issue.kind}-${issue.tab_index ?? "x"}-${index}`,
      kind: issue.kind,
      severity: issue.severity || "",
      meaning: state.group === "done" ? DONE_MEANING[issue.kind] || meaning : meaning,
      where: where.join(" · "),
      group: state.group,
      open: state.open,
      stateText: state.text,
      // the ratio is still waiting for the operator (the panel says so under 알아 둘 것)
      ratioPending: issue.kind === "policy_unresolved" && state.group === "info" && ratioApplied === false,
      prompt,
      action,
    };
  }));
}

// The three groups of one job's items, from the same list (jobItems) the panel body is drawn from.
export function splitItems(items) {
  const list = Array.isArray(items) ? items : [];
  return {
    todo: list.filter((item) => item.group === "todo"),
    info: list.filter((item) => item.group === "info"),
    done: list.filter((item) => item.group === "done"),
  };
}

// The header's count. It says what the N lines are (the job's recorded lines) and splits them the way the body
// does (QA 2026-12-01: the header said "오류 줄 4개" while the body said "처리할 것이 없어요"). "" while a job is
// unfinished (no lines yet) or has none.
export function itemCountsLine(job) {
  const items = jobItems(job, {});
  if (!items.length) return "";
  const { todo, info, done } = splitItems(items);
  const parts = [`처리할 것 ${todo.length}개`];
  if (info.length) parts.push(`알아 둘 것 ${info.length}개`);
  if (done.length) parts.push(`끝난 것 ${done.length}개`);
  return `기록 ${items.length}줄: ${parts.join(" · ")}`;
}

// proposal -> review -> confirmed counts as one sentence (service_binding.json is the proposal before review).
const DECISION_WORD = { keep: "그대로", combine: "기능에 묶음", discard: "버림", unresolved: "미정" };

function countsText(counts) {
  return Object.entries(counts || {})
    .filter(([, n]) => n)
    .map(([key, n]) => `${DECISION_WORD[key] || key} ${n}`)
    .join(", ");
}

export function decisionsLine(decisions) {
  if (!decisions || !decisions.proposed) return "";
  const parts = [`자동 제안: ${countsText(decisions.proposed) || "없음"}`];
  if (Number.isInteger(decisions.review_changes)) parts.push(`검토에서 바꾼 항목 ${decisions.review_changes}개`);
  if (decisions.confirmed) parts.push(`확정본: ${countsText(decisions.confirmed) || "없음"}`);
  return parts.join(" → ");
}
