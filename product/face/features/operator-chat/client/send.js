// 보내기 한 번의 흐름(화면 없이 시험할 수 있게 순수 함수로 둔다). 2026-12-01: 배포 화면에서 보내기가 500으로 실패하면
// 쓴 글이 사라졌다. 서버가 총무의 메시지를 받아 저장했다는 신호(role "user"의 message 이벤트)가 오기 전에는 쓴 글과
// 파일을 입력창에 되돌리고, 무엇이 안 됐는지 한국어로 말한다. 날것의 500은 보이지 않는다.

export const KEPT_NOTE = "쓴 글은 입력창에 그대로 두었어요.";
export const SEND_FAILED = "보내지 못했어요. 잠시 뒤 다시 보내 주세요.";
export const CREATE_FAILED = "대화를 만들지 못했어요. 잠시 뒤 다시 보내 주세요.";

// A refused response: the server's own Korean message when it gave one, else a plain sentence (never the status text).
export async function failureMessage(res, fallback = SEND_FAILED) {
  try {
    const body = await res.json();
    if (body && typeof body.message === "string" && body.message && body.message !== body.error) return body.message;
  } catch {
    /* not JSON (a platform error page) */
  }
  return fallback;
}

export function withKeptNote(message) {
  const text = String(message || SEND_FAILED);
  return text.includes(KEPT_NOTE) ? text : `${text} ${KEPT_NOTE}`;
}

// deps: createConversation(kind) -> conv|null, sendTurn(fields, convId, report) -> bool (sets report.echoed when the
// server echoed the user's message), setText, clearFile, restoreFile, setNotice (value or updater).
export async function runSubmit({ text, file, conv, createConversation, sendTurn, setText, clearFile, restoreFile, setNotice }) {
  const typed = String(text || "");
  const trimmed = typed.trim();
  if (!trimmed && !file) return { sent: false, kept: false };
  let target = conv;
  if (!target) target = await createConversation("sheet");
  if (!target) {
    // nothing was cleared yet; say the text stayed
    setNotice((n) => withKeptNote(n || CREATE_FAILED));
    return { sent: false, kept: true };
  }
  const fields = { action: "message", text: trimmed };
  if (file) fields.file = file;
  setText("");
  clearFile();
  const report = { echoed: false };
  await sendTurn(fields, target.id, report);
  if (report.echoed) return { sent: true, kept: false };
  setText(typed);
  if (file) restoreFile(file);
  setNotice((n) => withKeptNote(n || SEND_FAILED));
  return { sent: false, kept: true };
}
