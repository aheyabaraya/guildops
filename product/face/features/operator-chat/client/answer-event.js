// Whether a server event means the assistant said something new (for the unread dot on the AI launcher).
export function isAnswerEvent(type, data) {
  if (type === "delta") return Boolean(data?.text);
  if (type === "message" || type === "message_update") return data?.role === "assistant" && Boolean(data?.text);
  return false;
}
