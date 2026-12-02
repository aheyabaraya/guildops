import { blocksForScreen, evidenceCells, memberNote } from "../../lib/binding/blocks.js";

// 근거 (058, D96): staff see the item's cells; a member sees only the cells of their own rows (or group), never
// another member's name or value. Anything but cell references is dropped (evidenceCells).
function Evidence({ block }) {
  const cells = evidenceCells(block.cells);
  const long = block.truncated ? " 너무 길어 앞부분만 보여요." : "";
  if (block.own) {
    return (
      <p className="sub">
        원본 탭 <b>{block.tab}</b>
        {cells ? (
          <>
            , 내 칸 <code>{cells}</code>
          </>
        ) : null}
        . 내 캐릭터 칸만 보여요. 다른 길드원 칸은 보여 주지 않아요.{long}
      </p>
    );
  }
  return (
    <p className="sub">
      원본 탭 <b>{block.tab}</b>
      {cells ? (
        <>
          , 칸 <code>{cells}</code>
        </>
      ) : null}
      . 검사 통과 칸만 보여요.{long}
    </p>
  );
}

// UI redesign 2026-12-03 P0-2/P0-3 (D110): the 길드관리 screens (명단, 참여 기록, 기여, 원본 보기) draw no sheet-result
// cards. 원본 보기 shows each tab as one sheet grid (components/SourceTabs.js) and the other screens link to it
// (「원본에서 보기」). The bank screens keep their cards until wave 2 moves them the same way.
export function sheetCardsShown(screen) {
  return !(typeof screen === "string" && (screen === "guild" || screen.startsWith("guild/")));
}

// Sheet results drawn under the fixed area content (B3). Same markup for every guild; only data differs.
// memberScope (D96, SQL 051): null for staff; for a member, the database already sent only their own rows, and the
// note says so (or that no character is linked yet).
export function BoundSheets({ blocks, screen, sourceOnly = [], memberScope = null }) {
  if (!sheetCardsShown(screen)) return null;
  const mine = blocksForScreen(blocks, screen);
  const note = memberNote(memberScope, screen, mine.length);
  if (!mine.length && !sourceOnly.length && !note) return null;
  return (
    <section className="bound-sheets" id="bound-sheets" aria-label="시트 결과">
      {note ? <p className="sub bound-member-note">{note}</p> : null}
      {mine.map((block, index) => (
        <article className="card bound-sheet" key={`${block.id}-${index}`} data-slot={block.id}>
          <header className="bound-head">
            <h2>{block.tab}</h2>
            <span className="badge b-ok">시트 결과</span>
          </header>
          <div className="bound-scroll">
            <table>
              {block.header.length ? (
                <thead>
                  <tr>
                    {block.header.map((cell, i) => (
                      <th key={i} scope="col">{String(cell)}</th>
                    ))}
                  </tr>
                </thead>
              ) : null}
              <tbody>
                {block.rows.map((row, r) => (
                  <tr key={r}>
                    {row.map((cell, c) => (
                      <td key={c}>{String(cell)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <details className="bound-evidence">
            <summary>근거</summary>
            <Evidence block={block} />
          </details>
        </article>
      ))}
      {sourceOnly.length ? (
        <p className="sub bound-source-only">원본 보기만: {sourceOnly.length}개 탭은 결과로 그리지 않아요.</p>
      ) : null}
    </section>
  );
}
