// Export kinds, their Korean headers and column types (B5 plan). Pure.
// Members get their own rows only; the store filters by role before the rows reach the route.
export const EXPORT_KINDS = {
  participation: [
    { key: "date", label: "날짜", type: "text" },
    { key: "content", label: "콘텐츠", type: "text" },
    { key: "boss", label: "보스", type: "text" },
    { key: "character", label: "캐릭터", type: "text" },
    { key: "present", label: "참여", type: "num" },
  ],
  splits: [
    { key: "date", label: "날짜", type: "text" },
    { key: "content", label: "콘텐츠", type: "text" },
    { key: "boss", label: "보스", type: "text" },
    { key: "method", label: "분배 방식", type: "text" },
    { key: "character", label: "캐릭터", type: "text" },
    { key: "amount", label: "금액", type: "num" },
    { key: "status", label: "상태", type: "text" },
  ],
  ledger: [
    { key: "date", label: "날짜", type: "text" },
    { key: "kind", label: "종류", type: "text" },
    { key: "character", label: "캐릭터", type: "text" },
    { key: "amount", label: "금액", type: "num" },
    { key: "confirmed", label: "확인", type: "text" },
  ],
  balances: [
    { key: "character", label: "캐릭터", type: "text" },
    { key: "balance", label: "잔액", type: "num" },
    { key: "requested", label: "요청 중 출금", type: "num" },
  ],
};

export function isExportKind(kind) {
  return Object.prototype.hasOwnProperty.call(EXPORT_KINDS, kind);
}
