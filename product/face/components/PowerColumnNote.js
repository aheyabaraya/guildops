import { sheetRefTarget, sourceHash } from "../features/guild/sheet-grid.js";
import styles from "./PowerColumnNote.module.css";

// QA 2026-12-01 #5: the guild's newest confirmed sheet had no combat power column. 명단 and 내 현황 say so in one line;
// the operator gets the link to the 전투력 사진 칸 (전투력 올리기). `note` is lib/roster-power.js powerColumnNote().
export function PowerColumnNote({ note, href }) {
  if (!note) return null;
  return (
    <p className="notice power-column-note" id="power-column-note">
      {note.text}
      {note.link && href ? (
        <>
          {" "}
          <a href={href}>{note.action}</a>에서 넣어 주세요.
        </>
      ) : null}
    </p>
  );
}

function popoverId(key) {
  return `power-src-${String(key ?? "").replace(/[^A-Za-z0-9_-]/g, "") || "row"}`;
}

// P2-1 (UI redesign 2026-12-03): the power's source sits behind the number (dotted underline) instead of a line under
// every row: "시트 · 길드원!C2 (장비 점수)", or why the sheet left it open ("시트 칸이 비어 있어요 · 길드원!C3"), and a
// 「원본에서 보기」 link to that cell. `source`/`gap` are the strings lib/roster-power.js wrote; nothing new is claimed.
export function PowerSource({ rowKey, display, source = "", gap = "", hint = "", measured = "", sourceHref = "" }) {
  const lines = [source, gap].filter(Boolean);
  if (!lines.length) return <span>{display}</span>;
  const id = popoverId(rowKey);
  const target = sheetRefTarget(gap) || sheetRefTarget(source);
  return (
    <>
      <button type="button" className={styles.value} popoverTarget={id} aria-label={`${display} · 출처 보기`}>
        {display}
      </button>
      <div popover="auto" id={id} className={styles.pop} role="dialog" aria-label="전투력 출처">
        {lines.map((line) => (
          <p key={line} className={styles.line}>
            {line}
          </p>
        ))}
        {hint ? <p className={styles.meta}>{hint}</p> : null}
        {measured ? <p className={styles.meta}>{measured}</p> : null}
        {target && sourceHref ? (
          <a className={styles.link} href={`${sourceHref}${sourceHash(target.tab, target.range)}`}>
            원본에서 보기
          </a>
        ) : null}
      </div>
    </>
  );
}
