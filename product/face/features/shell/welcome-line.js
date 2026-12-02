// D110 (P2-5): the one line on the first screen after joining by invite. Guild · role · character (D98), the three
// facts the invite landing cannot name before the invite is used.
const ROLE_WORD = { member: "구성원", operator: "총무", approver: "승인자" };

const NOT_LINKED = new Set(["", "아직 연결 전"]);

// 으로 after a final consonant other than ㄹ, else 로 (latin and digits read as 로: "alpha로").
export function withRo(word) {
  const text = String(word || "");
  const code = text.charCodeAt(text.length - 1);
  if (code >= 0xac00 && code <= 0xd7a3) {
    const final = (code - 0xac00) % 28;
    return `${text}${final !== 0 && final !== 8 ? "으로" : "로"}`;
  }
  return `${text}로`;
}

export function welcomeLine({ character = "", guildName = "", role = "member" } = {}) {
  const who = ROLE_WORD[role] || ROLE_WORD.member;
  const where = guildName ? `${guildName} · ` : "";
  const name = String(character || "").trim();
  if (NOT_LINKED.has(name)) {
    return {
      lead: `${where}${withRo(who)} 들어왔어요.`,
      rest: role === "member" ? " 총무가 캐릭터를 연결하면 내 몫이 여기에 보여요." : "",
    };
  }
  return {
    lead: `${withRo(name)} 들어왔어요.`,
    rest: ` ${where}${who}${role === "member" ? " · 반영된 몫이 여기에 보여요." : ""}`,
  };
}
