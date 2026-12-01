// 반영 대기 (QA 2026-12-01 #3): the desk listed settlement drafts only, so it said "대기 중인 초안이 없어요" while a
// distribution-ratio draft waited for an approver. The waiting ratio draft is listed too (version, method, who made it,
// when), with a link to 길드관리 › 분배 비율, where it is approved. Pure: the page passes what the store returned.
import { formatMeasuredAt } from "../display.js";
import { METHOD_LABEL } from "./shares.js";
import { methodLabel } from "./draft.js";

// brief: 050 ratio_draft_brief (null without 050); draft: distribution_policy_read's draft (the fallback).
export function pendingRatioDrafts(brief, draft) {
  const row = brief && brief.version != null ? brief : draft && draft.version != null ? draft : null;
  if (!row) return [];
  const mine = Boolean(row.created_by_me);
  const proposer = mine ? "내가 만든 초안" : row.proposer ? `${String(row.proposer).slice(0, 40)} 님이 만든 초안` : "다른 사람이 만든 초안";
  return [
    {
      id: String(row.id ?? `v${row.version}`),
      version: Number(row.version),
      method: methodLabel(row.method, row.origin, METHOD_LABEL),
      proposer,
      createdAt: formatMeasuredAt(typeof row.created_at === "string" ? row.created_at : ""),
      createdByMe: mine,
    },
  ];
}
