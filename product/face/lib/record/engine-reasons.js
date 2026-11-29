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
};

const DEFAULT = "시트 계산과 맞지 않아 초안을 만들지 않았어요. 참석은 남아요. 은행에 넣지 않아요.";

export function reasonSentence(code) {
  return SENTENCES[code] || DEFAULT;
}

export const REASON_CODES = Object.keys(SENTENCES);
