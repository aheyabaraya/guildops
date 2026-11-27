export const MEMBER_INVITE_ROLE = { value: "member", label: "구성원" };

export const STAFF_INVITE_ROLES = [
  { value: "approver", label: "승인자" },
  { value: "operator", label: "총무" },
];

export function inviteRoleOptions(isAdmin) {
  return isAdmin ? [MEMBER_INVITE_ROLE, ...STAFF_INVITE_ROLES] : [MEMBER_INVITE_ROLE];
}

export function inviteRoleAllowed(role, isAdmin) {
  if (role === "member") return true;
  return Boolean(isAdmin) && (role === "approver" || role === "operator");
}
