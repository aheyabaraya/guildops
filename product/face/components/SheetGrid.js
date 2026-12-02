import { screenLabel } from "../lib/binding/blocks.js";
import { parseRange } from "../features/guild/sheet-grid.js";
import styles from "./SheetGrid.module.css";

const NUMERIC = /^[-+]?[\d,]*\.?\d+%?$/;

function inRange(range, row, col) {
  return Boolean(range) && row >= range.r1 && row <= range.r2 && col >= range.c1 && col <= range.c2;
}

function usedTitle(screens) {
  const labels = (screens || []).map(screenLabel).filter(Boolean);
  return labels.length ? `${labels.join(", ")}에 쓰여요` : undefined;
}

// One tab of the confirmed sheet as a sheet-shaped grid (P0-2): column letters on top, row numbers on the left, the
// cells the screens use tinted, the 「원본에서 보기」 target outlined. `grid` comes from features/guild/sheet-grid.js
// sheetGrids (a member's grid holds only their own rows; the rows between are row numbers only, D96).
export function SheetGrid({ grid, target = "" }) {
  if (!grid) return null;
  const range = parseRange(target);
  const colNumbers = grid.cols.map((_, i) => i);
  const firstCol = grid.cols.length ? colIndexOf(grid.cols[0]) : 1;
  const anyUsed = grid.lines.some((line) => line.kind === "row" && line.cells.some((cell) => cell?.screens?.length));
  const meta = ["검사 통과 칸만 보여요", "원본 칸은 바꾸지 않아요"];
  if (grid.member) meta.push("내 줄만");
  else if (anyUsed) meta.push("색 칸은 화면에 쓰여요");
  return (
    <div className={styles.box}>
      <p className={styles.meta} id="source-grid-meta">{meta.join(" · ")}</p>
      {grid.approx ? <p className={styles.meta}>빈 줄을 건너뛴 표가 있어 일부 줄 번호는 원본과 다를 수 있어요.</p> : null}
      {grid.truncated ? <p className={styles.meta}>긴 표는 앞 60줄·16열까지만 가져왔어요.</p> : null}
      <div id="source-grid" className={styles.sheet} tabIndex={0} role="region" aria-label={`${grid.tab} 칸`} data-tab={grid.tab}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th className={styles.corner} aria-hidden="true" />
              {grid.cols.map((letter) => (
                <th key={letter} scope="col" className={styles.col}>
                  {letter}
                </th>
              ))}
            </tr>
            {grid.labels ? (
              <tr className={styles.labels} data-labels="true">
                <th scope="row" className={styles.rn}>머리</th>
                {grid.labels.map((label, i) => (
                  <td key={i}>{label}</td>
                ))}
              </tr>
            ) : null}
          </thead>
          <tbody>
            {grid.lines.map((line) =>
              line.kind === "gap" ? (
                <tr key={`gap-${line.from}`} className={styles.gap} data-gap={`${line.from}-${line.to}`}>
                  <th scope="row" className={styles.rn}>
                    {line.from === line.to ? line.from : `${line.from}–${line.to}`}
                  </th>
                  <td colSpan={Math.max(grid.cols.length, 1)}>
                    {grid.member ? "다른 길드원 줄은 운영진만 봐요" : "화면에 쓰지 않는 줄"}
                  </td>
                </tr>
              ) : (
                <tr
                  key={`row-${line.n}`}
                  data-row={line.n}
                  className={[line.header ? styles.header : "", line.own ? styles.mine : ""].filter(Boolean).join(" ") || undefined}
                >
                  <th scope="row" className={styles.rn}>
                    {line.n}
                  </th>
                  {colNumbers.map((i) => {
                    const cell = line.cells[i];
                    const col = firstCol + i;
                    const address = `${grid.cols[i]}${line.n}`;
                    const hit = inRange(range, line.n, col);
                    const used = Boolean(cell?.screens?.length);
                    const cls = [
                      used ? styles.used : "",
                      hit ? styles.target : "",
                      cell && NUMERIC.test(cell.v) ? styles.num : "",
                    ].filter(Boolean);
                    return (
                      <td
                        key={address}
                        data-cell={address}
                        data-target={hit ? "true" : undefined}
                        className={cls.join(" ") || undefined}
                        title={used ? usedTitle(cell.screens) : undefined}
                      >
                        {cell ? cell.v : ""}
                      </td>
                    );
                  })}
                </tr>
              ),
            )}
          </tbody>
        </table>
      </div>
      {grid.unplaced ? <p className={styles.meta}>{`칸 주소가 없는 내 줄 ${grid.unplaced}개는 그리지 않았어요.`}</p> : null}
    </div>
  );
}

function colIndexOf(letters) {
  let n = 0;
  for (const ch of letters) n = n * 26 + (ch.charCodeAt(0) - 64);
  return n;
}
