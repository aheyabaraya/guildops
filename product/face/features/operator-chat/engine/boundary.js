// The face's copy of the operator-chat boundary lists (ax-agent/feature-context/features/operator-chat/boundary.json,
// D92). The face bundle cannot read outside product/face on Vercel, so the file is copied next to this module and a test
// (operator-chat.test.mjs) fails when the two differ. The job server holds the norms and runs the output checks; the face
// uses these lists to mask instruction-like labels before anything leaves, and to map suggestions to cards.
// Static JSON import: the bundler builds it into the function (a runtime require was missing on Vercel, 2026-12-01).
import BOUNDARY_JSON from "./boundary.json" with { type: "json" };

export const BOUNDARY = BOUNDARY_JSON;

const SUSPICIOUS = BOUNDARY.suspicious_patterns.map((p) => new RegExp(p, "i"));

export function isSuspicious(text) {
  const raw = String(text || "");
  return SUSPICIOUS.some((re) => re.test(raw));
}

export const SAFE_SENTENCE = BOUNDARY.safe_sentence;

// suggestion id (job server, fixed list) -> card type (client/OperatorChat.js) and the state that allows it
export const SUGGESTION_CARDS = {
  open_stages: "stages",
  open_result: "result",
  open_questions: "questions",
  open_confirm: "confirm",
  download_csv: "summary",
};
