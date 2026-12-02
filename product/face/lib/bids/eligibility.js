// 누가 입찰할 수 있는지: 길드 정책 `guild_policies.bid_eligibility`(SQL 010, 019 place_bid).
// - participants(기본): 그 경매가 속한 보상(보스 기록)에 참석(present)으로 적힌 캐릭터만.
// - members: 길드에 내 캐릭터가 있는 구성원 누구나.
// 카드는 입찰 전에 규칙 문장을 보여 주고, 거절(bid_not_eligible)은 같은 규칙으로 이유를 말한다.
// SQL은 캐릭터가 없을 때와 참석하지 않았을 때 모두 bid_not_eligible을 낸다. 화면은 내 캐릭터가 연결됐는지로 둘을 가른다.
export const BID_ELIGIBILITY = ["participants", "members"];

export function bidEligibilityOf(value) {
  return value === "members" ? "members" : "participants";
}

const RULE = {
  participants: "이 경매는 그 보상에 참석한 사람만 입찰할 수 있어요.",
  members: "이 경매는 길드에 내 캐릭터가 있는 구성원이면 누구나 입찰할 수 있어요.",
};

const WHY = {
  participants: "내 캐릭터가 그 보상의 참석 기록에 없어요.",
  members: "내 캐릭터로는 이 길드에서 입찰할 수 없어요.",
};

const NO_CHARACTER = "내 캐릭터가 아직 연결되지 않았어요. 총무에게 캐릭터 연결을 부탁해 주세요.";

export function bidRuleText(value) {
  return RULE[bidEligibilityOf(value)];
}

export function bidNotEligibleText(value, { hasCharacter = true } = {}) {
  const policy = bidEligibilityOf(value);
  return `이 입찰은 할 수 없어요. ${RULE[policy]} ${hasCharacter ? WHY[policy] : NO_CHARACTER}`;
}
