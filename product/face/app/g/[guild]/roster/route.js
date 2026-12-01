import { invalidateGuild } from "../../../../lib/cache";
import { parseContentKind } from "../../../../lib/content-kind";
import { badRequestResponse, deniedResponse, gateWrite, redirectFace } from "../../../../lib/http";

// 명단 기록 (D84 ②).
// - record: operator writes who was present without a reward (event + participation, no draft).
// - set: operator edits a draft roster; unapproved drafts are recalculated the same way.
// - confirm: operator locks the roster. Approval of that event's settlement needs this.
// - candidate: operator or approver proposes a new member (no character yet).
// - approve_candidate / reject_candidate: only the operator decides; approval creates the character.
// - approve_sheet_all (048 모두 추가): the operator adds every pending name read from a confirmed sheet at once.
//   The AI only proposed them (D93); this press is what creates the characters, and their sheet power comes along.
// - restore_candidate (053 다시 후보로, D97): a sheet name the operator excluded stays out of later uploads until the
//   operator puts it back here. It becomes a pending candidate again; it never creates a character.
const OPERATOR_ACTIONS = new Set(["record", "set", "confirm", "approve_candidate", "reject_candidate", "approve_sheet_all", "restore_candidate"]);
// Where a decision returns: 명단 (sheet candidates) or 명단 기록 (the default).
const BACK_TABS = new Set(["roster", "raids"]);
const STAFF_ACTIONS = new Set(["candidate"]);

const NOTICE_BY_CODE = {
  roster_confirmed: "roster-locked",
  roster_not_draft: "roster-locked",
  settlement_not_draft: "roster-locked",
  candidate_already_member: "candidate-member",
  candidate_already_pending: "candidate-pending",
  calc_unresolved: "roster-calc-unresolved",
  reward_awaits_roster: "roster-awaits-people",
  missing_power: "roster-missing-power",
  not_template_weights: "ratio-not-approved",
};

function codeOf(err) {
  const code = err?.code || "";
  if (code) return code;
  const text = String(err?.message || "");
  return Object.keys(NOTICE_BY_CODE).find((key) => text.includes(key)) || "";
}

export async function POST(request, context) {
  const { guild } = await context.params;
  const peek = await request.clone().formData();
  const action = String(peek.get("action") || "record");
  if (!OPERATOR_ACTIONS.has(action) && !STAFF_ACTIONS.has(action)) {
    return badRequestResponse("알 수 없는 작업이에요.");
  }
  const roles = OPERATOR_ACTIONS.has(action) ? ["operator"] : ["operator", "approver"];
  const gated = await gateWrite(request, guild, roles);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  if (!roles.includes(access.role)) return deniedResponse();
  const store = access.store;
  const actorId = access.session?.userId;
  const back = (notice) =>
    redirectFace(request, guild, {
      role: access.role,
      area: "guild",
      tab: BACK_TABS.has(fields.tab) ? fields.tab : "raids",
      period: fields.period,
      notice,
    });
  const participants = [...new Set((fields.participant || []).filter(Boolean))];

  try {
    if (action === "record") {
      const contentKind = parseContentKind(fields.content_kind);
      if (!contentKind) return badRequestResponse("보탐 또는 공성만 고를 수 있어요.");
      if (!participants.length) return badRequestResponse("참석한 사람을 한 명 이상 골라 주세요.");
      const roster = typeof store.listRoster === "function" ? await store.listRoster(guild) : [];
      const known = new Set(roster.map((row) => String(row.id)));
      if (participants.some((id) => !known.has(String(id)))) {
        return badRequestResponse("명단에 없는 사람은 기록할 수 없어요.");
      }
      const name = String(fields.boss_name || "").trim().slice(0, 40) || "침공";
      await store.recordAttendance({
        guildId: guild,
        actorId,
        boss: name,
        contentKind,
        participants,
        saleMinor: "",
        loot: [],
        rosterOnly: true,
      });
      await invalidateGuild(guild);
      return back("roster-saved");
    }
    if (action === "set") {
      if (!fields.event_id) return badRequestResponse("행사를 골라 주세요.");
      if (!participants.length) return badRequestResponse("참석한 사람을 한 명 이상 골라 주세요.");
      const result = await store.setRoster({
        guildId: guild,
        actorId,
        eventId: fields.event_id,
        characterIds: participants,
      });
      await invalidateGuild(guild);
      // Say what happened to the draft: made from the waiting reward, recalculated, dropped, or none at all.
      // 043: a 참여·전투력 비율 draft with a present member lacking combat power is not made (never 0).
      if (result?.ratioUnresolved) return back("roster-ratio-missing-power");
      if (result?.fromTerms) return back("roster-drafted");
      if (result?.droppedCustom) return back("roster-updated-custom");
      return back(Number(result?.recalculated) > 0 ? "roster-updated" : "roster-updated-nodraft");
    }
    if (action === "confirm") {
      if (!fields.event_id) return badRequestResponse("행사를 골라 주세요.");
      await store.confirmRoster({ guildId: guild, actorId, eventId: fields.event_id });
      await invalidateGuild(guild);
      return back("roster-confirmed");
    }
    if (action === "candidate") {
      const name = String(fields.candidate_name || "").trim();
      if (name.length < 1 || name.length > 40) return badRequestResponse("이름은 1–40자로 적어 주세요.");
      await store.proposeCandidate({
        guildId: guild,
        actorId,
        name,
        source: "manual",
        eventId: fields.event_id || null,
      });
      await invalidateGuild(guild);
      return back("candidate-added");
    }
    if (action === "approve_sheet_all") {
      const out = await store.approveSheetCandidates({ guildId: guild, actorId });
      await invalidateGuild(guild);
      if (!out?.approved) return back(out?.skippedMember ? "candidate-member" : "candidates-none");
      return back("candidates-approved-all");
    }
    if (!fields.candidate_id) return badRequestResponse("후보를 골라 주세요.");
    if (action === "restore_candidate") {
      await store.restoreCandidate({ guildId: guild, actorId, candidateId: fields.candidate_id });
      await invalidateGuild(guild);
      return back("candidate-restored");
    }
    const approve = action === "approve_candidate";
    const decided = await store.decideCandidate({ guildId: guild, actorId, candidateId: fields.candidate_id, approve });
    await invalidateGuild(guild);
    // A sheet name excluded on 명단 stays out of later uploads (D97); 명단 기록's 빼기 is only this candidate.
    if (!approve) return back(fields.tab === "roster" ? "candidate-excluded" : "candidate-rejected");
    // The guild roster always gains the member; a record's attendance only when the candidate came from that record.
    return back(decided?.addedToEvent ? "candidate-approved-event" : "candidate-approved");
  } catch (err) {
    const code = codeOf(err);
    if (NOTICE_BY_CODE[code]) return back(NOTICE_BY_CODE[code]);
    if (["unknown_character", "participants_required", "event_missing", "candidate_not_pending", "candidate_not_excluded", "candidate_name_invalid"].includes(code)) {
      return badRequestResponse("요청 값을 확인해 주세요.");
    }
    throw err;
  }
}
