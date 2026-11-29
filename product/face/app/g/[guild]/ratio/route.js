import { invalidateGuild } from "../../../../lib/cache";
import { badRequestResponse, deniedResponse, gateWrite, redirectFace, refusalResponse } from "../../../../lib/http";
import { parsePct, sumCheck } from "../../../../lib/ratio/shares.js";
import { backendName } from "../../../../lib/data/session.js";
import { approveDraftOnServer } from "../../../../lib/ratio/approve.js";
import { checkNomination, cutRowFor, nominationInput } from "../../../../lib/ratio/evidence.js";

// 분배 비율 (B ratio). The operator proposes adjustments; a different approver approves; the approval
// records only after the work server applied the ratios (POST /policy/apply). Members never write.
const BACK = (guild) => `/g/${guild}?area=guild&tab=ratio`;
const MESSAGES = {
  pct_not_100: "비율의 합이 100%가 아니에요. 다시 맞춰 주세요.",
  bad_percent: "퍼센트는 0부터 100까지의 정수로 적어 주세요.",
  not_adjustable: "이 비율은 조정할 수 없어요. 시트의 공식 안 숫자예요.",
  ratios_missing: "조정할 비율을 적어 주세요.",
  draft_exists: "이미 검토 중인 초안이 있어요. 먼저 그 초안을 승인해 주세요.",
  no_policy: "아직 승인된 분배 비율이 없어요.",
  not_a_draft: "승인할 초안이 없어요. 화면을 새로 고쳐 주세요.",
  approver_must_differ: "초안을 만든 사람은 승인할 수 없어요. 다른 승인자가 승인해요.",
  no_calc_store: "작업 서버에 계산 정의가 없어요. 시트를 먼저 넣어 주세요.",
  no_change: "바뀐 비율이 없어요.",
  bad_evidence: "이 칸은 이 그룹의 근거로 맞지 않아요. 칸을 다시 골라 주세요.",
};
function sayFor(err, fallback) {
  const code = err?.code || String(err?.message || "");
  const key = Object.keys(MESSAGES).find((k) => code.includes(k));
  return key ? MESSAGES[key] : fallback;
}

export async function POST(request, context) {
  const { guild } = await context.params;
  const gated = await gateWrite(request, guild, ["operator", "approver"]);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  const action = String(fields.action || "");
  const role = access.role;
  const store = access.store;
  const actorId = access.session?.userId;

  if (action === "propose") {
    if (role !== "operator") return deniedResponse();
    const ratios = [];
    for (const [key, value] of fields.form.entries()) {
      if (!key.startsWith("pct_")) continue;
      const parsed = parsePct(value);
      if (!parsed.ok) return badRequestResponse(MESSAGES.bad_percent, BACK(guild));
      ratios.push({ key: key.slice(4), pct: parsed.pct });
    }
    // A's rule: only the adjustable pct counts, and it must be exactly 100.
    const check = sumCheck(ratios.map((row) => ({ pct: row.pct })));
    if (!check.ok) return badRequestResponse(`비율의 합이 ${check.total}%예요. 100%로 맞춰 주세요.`, BACK(guild));
    try {
      await store.proposeDistributionVersion({ guildId: guild, actorId, note: String(fields.note || ""), ratios });
    } catch (err) {
      if (err?.code === "not_operator") return deniedResponse();
      return badRequestResponse(sayFor(err, "초안을 만들지 못했어요."), BACK(guild));
    }
  } else if (action === "approve") {
    if (role !== "approver") return deniedResponse();
    const who = await store.distributionPolicyRead({ guildId: guild, userId: actorId });
    const draft = who?.draft;
    if (!draft) return badRequestResponse(MESSAGES.not_a_draft, BACK(guild));
    if (draft.created_by_me) return badRequestResponse(MESSAGES.approver_must_differ, BACK(guild));
    if (backendName() !== "fixture") {
      // A nomination is adopted first, then the derived numbers are lifted (proposer proposes, this approver approves), then apply.
      const applied = await approveDraftOnServer({
        guild,
        proposerId: draft.created_by,
        approverId: actorId,
        ratios: draft.ratios.filter((row) => row.adjustable).map((row) => ({ key: row.key, pct: row.pct })),
        evidence: draft.evidence || null,
        workbookRef: draft.evidence?.workbook_ref || "",
      });
      if (!applied.ok) return refusalResponse(applied.status, applied.message, BACK(guild));
    }
    try {
      await store.approveDistributionVersion({ guildId: guild, actorId, policyId: String(draft.id) });
    } catch (err) {
      if (err?.code === "not_approver") return deniedResponse();
      return badRequestResponse(sayFor(err, "승인하지 못했어요."), BACK(guild));
    }
  } else if (action === "evidence_check" || action === "evidence_request") {
    // A person names the cells the formula number came from (POST /rates/evidence). The check is the server's dry run;
    // a request stores the nomination as a draft, and only the other approver's approval adopts it.
    if (role !== "operator") return deniedResponse();
    const nomination = nominationInput({
      group: fields.form.get("group"),
      tabIndex: fields.form.get("tab_index"),
      totalCell: fields.form.get("total_cell"),
      distributeCell: fields.form.get("distribute_cell"),
    });
    if (!nomination.ok) return badRequestResponse(nomination.message, BACK(guild));
    const workbookRef = await store.latestWorkbookRef({ guildId: guild, actorId });
    const checked = await checkNomination({ guild, workbookRef, nomination: nomination.value, actor: actorId });
    const cells = { ev_group: nomination.value.group, ev_tab: String(nomination.value.tab_index), ev_total: nomination.value.total_cell, ev_dist: nomination.value.distribute_cell };
    if (!checked.ok) {
      return redirectFace(request, guild, { role, area: "guild", tab: "ratio", ev: "refused", ev_code: checked.code, ...cells });
    }
    const cut = Number(checked.result?.cut);
    if (action === "evidence_request") {
      const ratio = cutRowFor(checked.result, nomination.value);
      try {
        await store.proposeEvidenceDraft({
          guildId: guild,
          actorId,
          note: "근거 칸 지정",
          ratio,
          evidence: { ...nomination.value, cut, cut_key: ratio.key, workbook_ref: workbookRef },
        });
      } catch (err) {
        if (err?.code === "not_operator") return deniedResponse();
        return badRequestResponse(sayFor(err, "근거 칸 요청을 만들지 못했어요."), BACK(guild));
      }
      return redirectFace(request, guild, { role, area: "guild", tab: "ratio", ev: "requested", ...cells });
    }
    return redirectFace(request, guild, { role, area: "guild", tab: "ratio", ev: "ok", ev_cut: String(cut), ev_key: String(checked.result?.cut_key || ""), ...cells });
  } else {
    return badRequestResponse("알 수 없는 작업이에요.", BACK(guild));
  }
  await invalidateGuild(guild);
  return redirectFace(request, guild, { role, area: "guild", tab: "ratio", notice: "ok" });
}
