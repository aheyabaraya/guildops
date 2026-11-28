// 403·400 거절 화면에서 사람이 읽을 사유 한 문장을 꺼낸다.
// 클라이언트 모달(RefusalGuard)이 같은 HTML을 받아 쓴다. 서버 상태 코드와 원장은 그대로다.
const REFUSAL_STATUS = new Set([400, 403, 404, 409, 503]);
const ENTITIES = { "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'" };

export function isRefusalStatus(status) {
  return REFUSAL_STATUS.has(Number(status));
}

export function refusalMessage(html) {
  const match = /<main\b[^>]*\bid="(?:denied|bad-request|not-found-job|conflict|unavailable)"[^>]*>\s*<p>([\s\S]*?)<\/p>/.exec(String(html || ""));
  if (!match) return null;
  const text = match[1].replace(/&(amp|lt|gt|quot|#39);/g, (entity) => ENTITIES[entity]).trim();
  return text || null;
}
