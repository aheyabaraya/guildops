// POST /g/[guild]/ratio, without the HTTP wrapper (the route maps the result to a response). Testable with the fixture.
// propose: the operator saves a draft from what the guild has (lib/ratio/draft.js draftStart; the store decides again).
// apply (D94, min 2026-12-01): the operator applies ratios alone, in one press. With no waiting draft the form's ratios
// become one first; a sheet draft is applied on the work server (POST /policy/lift and /policy/apply), a template draft
// has nothing there; then the store records the version (050 apply_ratio_draft, audit ratio_applied). No second
// approver for ratios. Money keeps its second approver (settlements, bank postings), which this file never touches.
// Nothing here computes an amount. The preview amount never reaches this handler (it stays in the browser form).
import { draftAppliedOnServer } from "./approve-flow.js";
import { applyDraftOnServer } from "./approve.js";
import { draftStart, readDraftFields } from "./draft.js";
import { applySheetDefault } from "./work-server.js";

export const RATIO_MESSAGES = {
  pct_not_100: "비율의 합이 100%가 아니에요. 다시 맞춰 주세요.",
  bad_percent: "퍼센트는 0부터 100까지의 정수로 적어 주세요.",
  not_adjustable: "이 비율은 조정할 수 없어요. 시트의 공식 안 숫자이거나, 고른 방식에 비율이 없어요.",
  derived_rate: "판매 합계에서 계산되는 비율은 직접 바꿀 수 없어요.",
  ratios_missing: "조정할 비율을 모두 적어 주세요.",
  duplicate_key: "같은 비율이 두 번 들어왔어요. 화면을 새로 고쳐 주세요.",
  draft_exists: "적용하지 못한 초안이 있어요. 먼저 그 초안을 적용해 주세요.",
  method_unknown: "고를 수 있는 방식은 엔빵, 전투력, 참여·전투력 비율이에요.",
  method_fixed_by_sheet: "이 길드의 방식은 시트가 정해요. 비율만 조정할 수 있어요.",
  bad_sheet: "작업 서버의 시트 정책을 읽지 못했어요. 화면을 새로 고쳐 주세요.",
  cannot_draft: "지금은 초안을 만들 수 없어요.",
  no_policy: "아직 적용된 분배 비율이 없어요.",
  not_a_draft: "적용할 초안이 없어요. 화면을 새로 고쳐 주세요.",
  no_calc_store: "작업 서버에 계산 정의가 없어요. 시트를 먼저 넣어 주세요.",
  no_change: "바뀐 비율이 없어요.",
};

function sayFor(err, fallback) {
  const code = err?.code || String(err?.message || "");
  const key = Object.keys(RATIO_MESSAGES).find((k) => code.includes(k));
  return key ? RATIO_MESSAGES[key] : fallback;
}

const denied = () => ({ ok: false, kind: "denied" });
const bad = (message) => ({ ok: false, kind: "bad", message });

// The form's ratios -> a stored draft (the same start the page showed; the work server's sheet policy is read here, on
// the server, with its token). -> {ok: true} | {ok: false, kind, message}
async function proposeFromForm({ store, guild, actorId, form, read, env, fetchImpl }) {
  const ratio = await applySheetDefault(read || {}, guild, { staff: true, env, fetchImpl });
  const start = draftStart(ratio);
  if (!start.canDraft) return bad(start.reason);
  const fields = readDraftFields(start, form);
  if (!fields.ok) {
    if (fields.code === "pct_not_100") return bad(`비율의 합이 ${fields.total}%예요. 100%로 맞춰 주세요.`);
    return bad(RATIO_MESSAGES[fields.code] || RATIO_MESSAGES.bad_percent);
  }
  try {
    await store.proposeRatioDraft({
      guildId: guild,
      actorId,
      note: String(form.get("note") || "").slice(0, 200),
      method: fields.method,
      ratios: fields.ratios,
      sheet: start.basis === "sheet_server" ? ratio.sheet_doc || null : null,
    });
  } catch (err) {
    if (err?.code === "not_operator" || String(err?.message || "").includes("not_operator")) return denied();
    return bad(sayFor(err, "초안을 만들지 못했어요."));
  }
  return { ok: true };
}

// {store, guild, role, actorId, form, backend, env, fetchImpl} -> {ok: true} | {ok: false, kind, message?, status?}
export async function handleRatioPost({ store, guild, role, actorId, form, backend, env = process.env, fetchImpl = fetch }) {
  const action = String(form?.get?.("action") || "");
  if (action === "propose") {
    if (role !== "operator") return denied();
    const read = await store.distributionPolicyRead({ guildId: guild, userId: actorId });
    if (read?.draft) return bad(RATIO_MESSAGES.draft_exists);
    const made = await proposeFromForm({ store, guild, actorId, form, read, env, fetchImpl });
    return made.ok ? { ok: true } : made;
  }
  if (action === "apply" || action === "approve") {
    // An approver (or a member) does not apply ratios any more: the operator does (D94).
    if (role !== "operator") return denied();
    let read = await store.distributionPolicyRead({ guildId: guild, userId: actorId });
    if (!read?.draft) {
      // The usual press: the reviewed ratios in the form become the draft that is applied right after.
      const made = await proposeFromForm({ store, guild, actorId, form, read, env, fetchImpl });
      if (!made.ok) return made;
      read = await store.distributionPolicyRead({ guildId: guild, userId: actorId });
    }
    // Otherwise a draft is left from a press whose work-server step failed: that draft is applied as it is.
    const draft = read?.draft;
    if (!draft) return bad(RATIO_MESSAGES.not_a_draft);
    // A template draft (no sheet) has no policy file on the work server: nothing to lift or apply there.
    if (backend !== "fixture" && (draft.origin || "sheet") === "sheet") {
      const applied = await applyDraftOnServer({
        guild,
        actorId,
        ratios: draft.ratios.filter((row) => row.adjustable).map((row) => ({ key: row.key, pct: row.pct })),
        env,
        fetchImpl,
      });
      if (!applied.ok) return { ok: false, kind: "refusal", status: applied.status, message: applied.message };
    }
    try {
      await store.applyRatioDraft({ guildId: guild, actorId, policyId: String(draft.id) });
    } catch (err) {
      if (err?.code === "not_operator" || String(err?.message || "").includes("not_operator")) return denied();
      return bad(sayFor(err, "적용하지 못했어요."));
    }
    return { ok: true };
  }
  return bad("알 수 없는 작업이에요.");
}

// GET /g/[guild]/ratio?view=state (QA 2026-12-01 #4): what the approve button reads again after a lost answer or a
// reload mid-way. Staff only (the route checks the role). No amounts and no ratios: the waiting draft's id and version,
// whether the work server already has its ratios, and the approved version.
export async function ratioState({ store, guild, userId, env = process.env, fetchImpl = fetch }) {
  const read = await store.distributionPolicyRead({ guildId: guild, userId });
  const draft = read?.draft || null;
  let applied = false;
  if (draft && (draft.origin || "sheet") === "sheet") {
    const ratio = await applySheetDefault(read, guild, { staff: true, env, fetchImpl });
    applied = draftAppliedOnServer(ratio);
  }
  return {
    ok: true,
    draft: draft ? { id: String(draft.id), version: draft.version, applied_on_server: applied } : null,
    approved_version: read?.approved?.version ?? null,
  };
}
