// 059 초대로 구성원↔캐릭터 연결 (min 2026-12-02). A member sees their own share, bank and sheet rows only when they own
// a roster character. The operator picks the character on the invite, or links a member later on 명단. Never by name
// (D93): the operator chooses both sides.

export const INVITE_CHARACTER_REFUSALS = {
  missing: { status: 404, message: "이 길드 명단에 없는 캐릭터예요. 화면을 새로 고쳐 다시 골라요. 초대는 만들지 않았어요." },
  taken: { status: 409, message: "이 캐릭터는 이미 다른 사람과 연결됐어요. 다른 캐릭터를 고르거나 「나중에 연결」로 만들어요. 초대는 만들지 않았어요." },
};

export const LINK_NOTICE_BY_CODE = {
  link_not_member: "member-link-missing",
  link_member_has_character: "member-link-has",
  link_character_missing: "member-link-missing",
  link_character_taken: "member-link-taken",
  link_character_unowned: "member-link-unowned",
};

// The invite route's check before the write (the database checks again, 059). Empty = 나중에 연결.
export async function inviteCharacterCheck(store, { guildId, userId, characterId }) {
  const wanted = String(characterId || "").trim();
  if (!wanted) return { ok: true, characterId: null };
  const lists = typeof store.memberLinkRead === "function" ? await store.memberLinkRead({ guildId, userId }) : null;
  if (!lists) return { ok: false, reason: "missing" };
  if (lists.unowned.some((row) => row.characterId === wanted)) return { ok: true, characterId: wanted };
  if (lists.linked.some((row) => row.characterId === wanted)) return { ok: false, reason: "taken" };
  return { ok: false, reason: "missing" };
}

const ROLE_LABEL = { member: "구성원", approver: "승인자", operator: "총무" };

export function roleLabel(role) {
  return ROLE_LABEL[role] || "구성원";
}

// How the operator tells a member apart: users have no names here, so role and when they joined.
export function memberLabel(row) {
  const role = ROLE_LABEL[row.role] || "구성원";
  if (!row.joinedAt) return `${role} · 들어온 때 모름`;
  const at = new Date(row.joinedAt);
  if (Number.isNaN(at.getTime())) return `${role} · 들어온 때 모름`;
  const parts = new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false,
  }).formatToParts(at);
  const get = (type) => parts.find((part) => part.type === type)?.value || "";
  return `${role} · ${get("month")}월 ${get("day")}일 ${get("hour")}:${get("minute")} 들어옴`;
}

export function characterLabel(row) {
  return row.power === null || row.power === undefined || !Number.isFinite(Number(row.power))
    ? row.name
    : `${row.name} · 전투력 ${Number(row.power).toLocaleString("ko-KR")}`;
}
