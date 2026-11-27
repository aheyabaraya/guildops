// 개인 은행 labels. Amounts are shown as stored; nothing is computed here.
const ENTRY_LABELS = {
  credit: "분배",
  adjustment: "정정",
  withdrawal: "출금",
  opening: "시작 잔액",
};

export function entryKindLabel(kind) {
  return ENTRY_LABELS[kind] || "기타";
}

export function requestStatusLabel(row) {
  if (row?.status === "processed") return row.confirmed ? "처리됨" : "처리됨 · 미확인";
  if (row?.status === "rejected") return "거절됨";
  if (row?.status === "cancelled") return "취소됨";
  return "요청됨";
}
