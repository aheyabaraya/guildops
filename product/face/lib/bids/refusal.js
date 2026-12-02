// 입찰·정정 규칙 거절 코드 → 사람이 읽는 사유. 서버는 이 문장을 403/400 화면에 싣고,
// 클라이언트 모달이 그 문장을 보여 준다. 상태 코드는 바꾸지 않는다.
import { bidNotEligibleText } from "./eligibility.js";

const MESSAGES = [
  ["bid_min_over_max", "최소 금액이 최대 금액보다 커요. 다시 적어 주세요."],
  ["bid_below_start", "시작가보다 낮게 적을 수 없어요."],
  ["bid_not_eligible", null],
  ["auction_closed", "이 경매는 이미 마감했어요."],
  ["event_missing", "경매를 열 보스 일정이 아직 없어요. 보스 기록을 먼저 올려 주세요."],
  ["result_missing", "정정할 낙찰을 찾지 못했어요."],
];

// context.bidEligibility: 길드의 입찰 자격 정책. 모르면 DB 기본값(participants)의 문장을 쓴다.
// context.hasCharacter: false면 「캐릭터가 아직 연결되지 않았어요」를 붙인다.
export function refusalFor(err, fallback, context = {}) {
  const text = `${err?.code || ""} ${String(err?.message || "")}`;
  const hit = MESSAGES.find(([code]) => text.includes(code));
  if (!hit) return fallback;
  if (hit[0] === "bid_not_eligible") {
    return bidNotEligibleText(context.bidEligibility, { hasCharacter: context.hasCharacter !== false });
  }
  return hit[1];
}
