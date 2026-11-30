// 모델 글의 가벼운 마크다운(제목·목록·구분선·굵게)을 블록으로 나눈다.
// HTML로 바꾸지 않는다: 화면은 이 블록을 React 요소로만 그린다(주입 없음).

const HEADING = /^\s{0,3}#{1,6}\s+(.*)$/;
const RULE = /^\s{0,3}([-*_])(\s*\1){2,}\s*$/;
const BULLET = /^\s{0,3}[-*•]\s+(.*)$/;
const NUMBERED = /^\s{0,3}(\d{1,3})[.)]\s+(.*)$/;

export function markdownBlocks(text) {
  const blocks = [];
  let para = null;
  let list = null;
  const closePara = () => {
    if (para) blocks.push({ type: "p", text: para.join("\n") });
    para = null;
  };
  const closeList = () => {
    if (list) blocks.push(list);
    list = null;
  };
  for (const line of String(text || "").split("\n")) {
    if (!line.trim()) {
      closePara();
      closeList();
      continue;
    }
    if (RULE.test(line)) {
      closePara();
      closeList();
      blocks.push({ type: "hr" });
      continue;
    }
    const heading = HEADING.exec(line);
    if (heading) {
      closePara();
      closeList();
      blocks.push({ type: "h", text: heading[1].trim() });
      continue;
    }
    const bullet = BULLET.exec(line);
    const numbered = bullet ? null : NUMBERED.exec(line);
    if (bullet || numbered) {
      closePara();
      const type = bullet ? "ul" : "ol";
      if (!list || list.type !== type) {
        closeList();
        list = { type, items: [], start: numbered ? Number(numbered[1]) : undefined };
      }
      list.items.push(bullet ? bullet[1] : numbered[2]);
      continue;
    }
    if (list) closeList();
    (para ||= []).push(line);
  }
  closePara();
  closeList();
  return blocks;
}

// "**굵게**" → [{text, strong}]. Unpaired markers stay as text (a reply still streaming).
export function inlineSpans(text) {
  const spans = [];
  const re = /\*\*([^*\n]+)\*\*/g;
  let last = 0;
  let m;
  const s = String(text || "");
  while ((m = re.exec(s))) {
    if (m.index > last) spans.push({ text: s.slice(last, m.index), strong: false });
    spans.push({ text: m[1], strong: true });
    last = re.lastIndex;
  }
  if (last < s.length) spans.push({ text: s.slice(last), strong: false });
  return spans;
}
