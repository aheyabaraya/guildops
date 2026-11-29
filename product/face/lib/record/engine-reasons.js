// The Korean sentence for each reason the record engine (or the screen's own check) refuses a record with.
// Every reason leaves nothing written and makes no equal split: the attendance stays and the page says why.
// Codes come from the work server (A's contract, distribution-policy v0.2 and record_layout) and from the screen.
const SENTENCES = {
  rate_unexplained: "이 그룹은 시트가 수식 안 숫자를 판매 합계로 설명하지 않아요. 판매 합계로는 계산할 수 없어요.",
  total_not_accepted: "이 그룹은 판매 합계를 받지 않아요. 판매 합계 칸을 비우고 다시 기록해 주세요.",
  rate_not_lifted: "이 수는 아직 승인된 lift가 없어요. 승인자가 먼저 승인해야 판매 합계로 계산할 수 있어요.",
  bad_total: "판매 합계는 0보다 큰 숫자로 적어 주세요.",
  total_missing: "판매 합계를 적어 주세요.",
  bad_value: "점수는 0 이상의 숫자로 적어 주세요.",
  value_sum_zero: "점수가 모두 0이에요. 점수를 하나 이상 적어 주세요.",
  no_values: "점수를 하나 이상 적어 주세요.",
  no_policy: "작업 서버에 분배 정책이 없어요. 시트를 먼저 넣어 주세요.",
  no_cut: "뗄 비율(cut)이 정책에 없어요. 비율을 먼저 정해 주세요.",
  bad_cut: "뗄 비율은 0 이상 100 미만이어야 해요.",
  rate_zero: "이 판매 합계와 점수로는 수가 0이 돼요. 판매 합계나 점수를 확인해 주세요.",
  layout_field: "그룹에 없는 칸이 들어 있어요. 화면을 새로 고쳐 다시 골라 주세요.",
  group_ambiguous: "그룹을 골라 주세요.",
  group_unknown: "고른 그룹을 찾지 못했어요. 목록을 다시 불러 골라 주세요.",
  budget_missing: "예산(판매 금액)을 적어 주세요.",
  name_not_on_layout: "명단의 구성원이 이 그룹에 없어요. 명단을 확인해 주세요.",
  name_not_on_roster: "시트의 이름이 명단과 맞지 않아요. 초안을 만들지 않았어요.",
  engine_off: "작업 서버가 꺼져 있어 초안을 만들지 않았어요. 참석은 남아요.",
  engine_unavailable: "작업 서버에 연결하지 못해 초안을 만들지 않았어요. 참석은 남아요.",
  engine_missing: "작업 서버에 이 기능이 아직 없어 초안을 만들지 않았어요. 참석은 남아요.",
  engine_failed: "작업 서버가 답하지 못해 초안을 만들지 않았어요. 참석은 남아요.",
  no_layout: "이 길드의 기록 배치가 아직 없어요. 초안을 만들지 않았어요. 참석은 남아요.",
  calc_off: "계산이 꺼져 있어 초안을 만들지 않았어요. 참석은 남아요.",
  // Where a group's number came from (A's rate evidence, PR #40). A group's reason is shown as it is: never quietly replaced.
  rate_no_evidence: "시트에서 이 수의 근거를 찾지 못했어요. 근거 칸을 지정하면 다시 확인해 볼 수 있어요.",
  rate_literals: "이 수는 시트에서 고정된 숫자로만 적혀 있어요. 근거 칸을 지정하면 확인해 볼 수 있어요.",
  rate_values_empty: "점수 칸이 비어 있어 근거를 확인하지 못했어요.",
  rate_ambiguous: "같은 수를 설명하는 칸 조합이 둘 이상이라 하나로 고르지 못했어요. 근거 칸을 직접 지정해 주세요.",
  rate_search_limit: "근거를 찾는 범위를 넘었어요. 근거 칸을 직접 지정해 주세요.",
  rate_drift: "다시 올린 시트에서 이전 근거가 맞지 않아요. 확인 전까지 판매 합계 기록을 막아요.",
  amount_not_whole: "이 그룹의 몫이 원 단위로 떨어지지 않아 초안을 만들지 않았어요. 참석은 남아요. 시트를 확인해 주세요.",
  rate_proof_diff: "근거 칸으로 다시 계산한 수가 시트의 수와 맞지 않아요. 근거 칸을 다시 지정해 주세요.",
  // Nominating cells (POST /rates/evidence). The screen shows the sentence; nothing is adopted on a refusal.
  rate_named_no_evidence: "지정한 칸에서 수를 설명하지 못했어요. 합계 칸과 분배 칸을 다시 골라 주세요.",
  rate_named_proof_diff: "지정한 칸으로 다시 계산한 수가 시트의 수와 맞지 않아요. 채택하지 않았어요.",
  rate_named_ambiguous: "지정한 칸으로 설명할 수 있는 조합이 둘 이상이에요. 채택하지 않았어요.",
  already_derived: "이 그룹은 이미 판매 합계로 계산돼요.",
  no_facts: "이 그룹은 수식 한 계열로 된 수가 아니라서 칸을 지정할 수 없어요.",
  workbook_changed: "시트 파일이 바뀌었어요. 같은 시트를 다시 올린 뒤 지정해 주세요.",
  no_workbook_hash: "이 시트의 기록 배치에 파일 확인 값이 없어요. 시트를 다시 넣어 주세요.",
  bad_tab: "고른 탭 순번을 시트에서 찾지 못했어요.",
  no_group: "고른 그룹을 찾지 못했어요. 목록을 다시 불러 골라 주세요.",
  bad_workbook: "이 길드의 시트 파일을 작업 서버에서 찾지 못했어요.",
  evidence_changed: "승인하는 사이 뗄 비율의 칸이 바뀌었어요. 다시 확인하고 요청해 주세요.",
};

// The sentence for a formula-number issue the work server raised (ingest issue `code`), shown in the intake result.
const ISSUE_SENTENCES = {
  rate_unexplained: "시트가 수식 안 숫자를 설명하지 않는 그룹이 있어요. 근거 칸을 지정하거나 시트를 확인해 주세요.",
  rate_drift: "다시 올린 시트에서 이전 근거가 맞지 않아요. 확인 전까지 판매 합계 기록을 막아요.",
};

export function issueSentence(code, fallback = "") {
  return ISSUE_SENTENCES[code] || fallback;
}

const DEFAULT = "시트 계산과 맞지 않아 초안을 만들지 않았어요. 참석은 남아요. 은행에 넣지 않아요.";

export function reasonSentence(code) {
  return SENTENCES[code] || DEFAULT;
}

export const REASON_CODES = Object.keys(SENTENCES);
