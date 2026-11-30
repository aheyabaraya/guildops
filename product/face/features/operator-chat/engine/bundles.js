// D84 common management bundles. Proposals are suggestions (D81): the chat
// asks the operator to settle unresolved tabs, and money tabs cannot be dropped.
import { normalizeVocabToken } from "./redact.js";

export const BUNDLES = [
  {
    id: "joint_content",
    label: "① 공동 콘텐츠 보상·분배 (보탐·공성)",
    short: "공동 콘텐츠",
    words: [
      "보스", "보탐", "보스타임", "보스참여", "월드보스", "인터보스", "공성", "쟁", "게릴라쟁",
      "드랍", "루팅", "전리품", "아이템", "아이템명", "낙찰", "입찰", "분배", "분배금",
      "분배다이아", "배분", "포인트", "세금", "세율", "등급", "내판", "시세", "가격",
      "사냥템", "스킬북", "신화", "전설", "영웅", "희귀",
    ],
  },
  {
    id: "participation",
    label: "② 참여 기록",
    short: "참여",
    words: [
      "참여", "참여자", "참여율", "참여몫", "출석", "횟수", "명단", "길드원", "소속",
      "클래스", "클래스별", "전투력", "순번", "순번표", "대기자", "메인캐릭", "메인캐릭터",
      "연합원", "군단", "성장도",
    ],
  },
  {
    id: "bank",
    label: "③ 길드 은행 자산",
    short: "은행",
    words: [
      "은행", "입금", "지급", "지급현황", "입출금", "잔액", "정산", "정산내역", "거래",
      "거래내역", "거래내용", "거래일자", "길드창고", "창고", "개인", "미거래", "구매자",
      "복구비",
    ],
  },
  {
    id: "other",
    label: "기타",
    short: "기타",
    words: ["메모", "메모장", "규칙", "스케줄", "특이사항", "비고", "오타체크", "그래프", "작업시트", "사본"],
  },
];

export const DISCARD = { id: "discard", label: "버림 (원본 보기만)", short: "버림" };
export const CHOICES = [...BUNDLES.map(({ id, label }) => ({ id, label })), { id: DISCARD.id, label: DISCARD.label }];
export const CHOICE_IDS = new Set(CHOICES.map((choice) => choice.id));

const MONEY_WORDS = new Set(
  ["금액", "분배금", "분배다이아", "잔액", "다이아", "입금", "지급", "정산", "세금", "가격", "내판", "시세", "입출금", "복구비"].map(
    normalizeVocabToken,
  ),
);

const WORD_TO_BUNDLE = new Map();
for (const bundle of BUNDLES) {
  for (const word of bundle.words) {
    const key = normalizeVocabToken(word);
    if (!WORD_TO_BUNDLE.has(key)) WORD_TO_BUNDLE.set(key, []);
    WORD_TO_BUNDLE.get(key).push(bundle.id);
  }
}

export function bundleLabel(id) {
  return CHOICES.find((choice) => choice.id === id)?.label || "미정";
}

export function hasMoneyWord(tokens) {
  return tokens.some((token) => MONEY_WORDS.has(normalizeVocabToken(token)));
}

// tokens: allowlisted word tokens from the masked tab label and headers.
export function proposeBundle(tokens) {
  const scores = new Map(BUNDLES.map((bundle) => [bundle.id, 0]));
  const basis = [];
  for (const token of tokens) {
    const hits = WORD_TO_BUNDLE.get(normalizeVocabToken(token));
    if (!hits) continue;
    basis.push(token);
    for (const id of hits) scores.set(id, scores.get(id) + 1);
  }
  const ranked = [...scores.entries()].sort((a, b) => b[1] - a[1]);
  const [topId, top] = ranked[0];
  const second = ranked[1][1];
  if (top >= 2 && top - second >= 1) {
    return { bundle: topId, status: "proposed", basis: [...new Set(basis)], scores: Object.fromEntries(scores) };
  }
  return {
    bundle: null,
    status: "unresolved",
    basis: [...new Set(basis)],
    scores: Object.fromEntries(scores),
    candidates: ranked.filter(([, score]) => score > 0 && score === top).map(([id]) => id),
  };
}
