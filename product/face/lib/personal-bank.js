// 개인 은행 labels. Amounts are shown as stored; nothing is computed here.
import { ledgerKindLabel } from "./labels.js";

export function entryKindLabel(kind) {
  return ledgerKindLabel(kind);
}

export function requestStatusLabel(row) {
  if (row?.status === "processed") return row.confirmed ? "처리됨" : "처리됨 · 미확인";
  if (row?.status === "rejected") return "거절됨";
  if (row?.status === "cancelled") return "취소됨";
  return "요청됨";
}
