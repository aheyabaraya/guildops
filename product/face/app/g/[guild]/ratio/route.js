import { invalidateGuild } from "../../../../lib/cache";
import { badRequestResponse, deniedResponse, gateWrite, redirectFace, refusalResponse } from "../../../../lib/http";
import { parsePct, sumCheck } from "../../../../lib/ratio/shares.js";
import { backendName } from "../../../../lib/data/session.js";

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
};
const SERVER_MESSAGES = {
  pct_not_100: "작업 서버가 합계를 100%로 받지 않았어요.",
  bad_percent: MESSAGES.bad_percent,
  not_adjustable: MESSAGES.not_adjustable,
  no_policy: "작업 서버에 정책 파일이 없어요.",
  no_calc_store: MESSAGES.no_calc_store,
  no_change: MESSAGES.no_change,
};

function sayFor(err, fallback) {
  const code = err?.code || String(err?.message || "");
  const key = Object.keys(MESSAGES).find((k) => code.includes(k));
  return key ? MESSAGES[key] : fallback;
}

// The work server call. In the fixture backend there is no server; the approval still goes through
// the same checks (the store) and no request leaves this machine.
async function applyOnServer(ratios, guild, actor) {
  const base = process.env.GUILDOPS_JOB_URL || "";
  const token = process.env.GUILDOPS_JOB_TOKEN || "";
  if (!base || !token) return { ok: false, status: 503, message: "작업 서버가 꺼져 있어 반영할 수 없어요." };
  let res;
  try {
    res = await fetch(`${base}/policy/apply`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-job-token": token },
      body: JSON.stringify({ guild, ratios, actor }),
      cache: "no-store",
    });
  } catch {
    return { ok: false, status: 503, message: "작업 서버에 연결하지 못했어요. 지금은 반영할 수 없어요." };
  }
  if (res.status === 200) return { ok: true };
  let detail = "";
  try {
    detail = String((await res.json())?.detail || "");
  } catch {
    detail = "";
  }
  const key = Object.keys(SERVER_MESSAGES).find((k) => detail.includes(k));
  return { ok: false, status: res.status === 400 || res.status === 404 ? res.status : 503, message: key ? SERVER_MESSAGES[key] : "반영하지 못했어요." };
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
    // The fixed rows (not adjustable, with a pct) count in the 100 too.
    const now = await store.distributionPolicyRead({ guildId: guild, userId: actorId });
    const fixed = (now?.approved?.ratios || []).filter((row) => !row.adjustable && row.pct != null);
    const check = sumCheck([...ratios, ...fixed].map((row) => ({ pct: row.pct })));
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
      const applied = await applyOnServer(
        draft.ratios.filter((row) => row.adjustable).map((row) => ({ key: row.key, pct: row.pct })),
        guild,
        actorId,
      );
      if (!applied.ok) return refusalResponse(applied.status, applied.message, BACK(guild));
    }
    try {
      await store.approveDistributionVersion({ guildId: guild, actorId, policyId: String(draft.id) });
    } catch (err) {
      if (err?.code === "not_approver") return deniedResponse();
      return badRequestResponse(sayFor(err, "승인하지 못했어요."), BACK(guild));
    }
  } else {
    return badRequestResponse("알 수 없는 작업이에요.", BACK(guild));
  }
  await invalidateGuild(guild);
  return redirectFace(request, guild, { role, area: "guild", tab: "ratio", notice: "ok" });
}
