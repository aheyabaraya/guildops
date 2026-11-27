// Store error code → notice for bank writes (withdrawals, deliveries, opening balances).
const NOTICE_BY_CODE = {
  insufficient_balance: "insufficient-balance",
  amount_invalid: "amount-invalid",
  reason_required: "reason-required",
  withdrawal_not_open: "not-open",
  withdrawal_not_processed: "not-open",
  delivery_not_open: "not-open",
  opening_not_draft: "not-open",
  approver_must_differ: "same-person",
  task_not_ready: "task-not-ready",
  opening_already_posted: "opening-exists",
};

const DENIED = new Set(["not_operator", "not_approver", "not_own_character", "receive_not_linked", "not_member", "not_staff"]);

export function bankErrorCode(err) {
  const code = err?.code || "";
  const text = `${code} ${String(err?.message || "")}`;
  return [...Object.keys(NOTICE_BY_CODE), ...DENIED].find((key) => text.includes(key)) || "";
}

export function bankNotice(code) {
  return NOTICE_BY_CODE[code] || "";
}

export function isDenied(code) {
  return DENIED.has(code);
}
