// D109 (min 2026-12-03): one AI chat modal for every guild screen. What it can do depends on the session's role, and
// the server decides that role (resolveWriteAccess / face_read). This table only names the scope; it never grants one.
//   operator → 총무 AI: sheet guide, navigation, the operator-chat backend (D92), sheet attach (D100)
//   approver → the same assistant without attach (D100)
//   member   → explains their own numbers from their own 내 현황 read (D96: only their own rows reach them)
export const ASSISTANT_SCOPES = Object.freeze(["operator", "approver", "member"]);

export const ASSISTANT_NAME = Object.freeze({
  operator: "총무 AI",
  approver: "승인자 AI",
  member: "내 현황 AI",
});

export function assistantScope(role) {
  return ASSISTANT_SCOPES.includes(role) ? role : null;
}

// Which backend answers a scope. The operator's sheet conversation stays on operator-chat routes.
// Approver and member questions go to /g/<guild>/chat (role assistant). Without a job server a member
// still gets the code answer (member_numbers).
export function assistantBackend(scope) {
  if (scope === "operator") return "operator_chat";
  if (scope === "approver") return "role_assistant";
  if (scope === "member") return "role_assistant";
  return null;
}

export function launcherLabel(scope, unread = false) {
  const name = ASSISTANT_NAME[scope] || "AI";
  return unread ? `${name} 열기 (새 답 있음)` : `${name} 열기`;
}
