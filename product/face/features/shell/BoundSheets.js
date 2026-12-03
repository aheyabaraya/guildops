import { blocksForScreen, memberNote } from "../../lib/binding/blocks.js";

// UI redesign 2026-12-03 P0-3 (D110, ui-20): no screen draws sheet-result cards. Sheet tables live only on
// 원본 보기 (components/SourceTabs.js). Bank split/sales cards link there with 「원본에서 보기」.
export function sheetCardsShown(_screen) {
  return false;
}

// D96: a member still reads the scope note on screens that used to have tables (the bank), without the cards.
// Guild screens already say this on 원본 보기; BoundSheets stays quiet there.
export function BoundSheets({ blocks, screen, sourceOnly = [], memberScope = null }) {
  void sourceOnly;
  if (typeof screen === "string" && (screen === "guild" || screen.startsWith("guild/"))) return null;
  const mine = blocksForScreen(blocks, screen);
  const note = memberNote(memberScope, screen, mine.length);
  if (!note) return null;
  return (
    <p className="sub bound-member-note" id="bound-member-note">
      {note}
    </p>
  );
}
