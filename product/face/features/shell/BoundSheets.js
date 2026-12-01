import { blocksForScreen, memberNote } from "../../lib/binding/blocks.js";

// Sheet results drawn under the fixed area content (B3). Same markup for every guild; only data differs.
// memberScope (D94, SQL 051): null for staff; for a member, the database already sent only their own rows, and the
// note says so (or that no character is linked yet).
export function BoundSheets({ blocks, screen, sourceOnly = [], memberScope = null }) {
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
            <p className="sub">
              원본 탭 <b>{block.tab}</b>, 칸 <code>{block.cells}</code>. 검사 통과 칸만 보여요.
              {block.truncated ? " 너무 길어 앞부분만 보여요." : ""}
            </p>
          </details>
        </article>
      ))}
      {sourceOnly.length ? (
        <p className="sub bound-source-only">원본 보기만: {sourceOnly.length}개 탭은 결과로 그리지 않아요.</p>
      ) : null}
    </section>
  );
}
