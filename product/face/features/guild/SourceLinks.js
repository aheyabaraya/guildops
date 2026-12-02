import { sourceHash } from "./sheet-grid.js";
import styles from "./guild.module.css";

// 「원본에서 보기」 (P0-3): a screen that draws sheet values shows its service numbers and one link per sheet tab it
// reads, which opens 원본 보기 at that tab's cells (`#sheet=<tab>&range=A1:C5`). `links` from sheet-grid.js
// screenSourceLinks; `sourceHref` is the 원본 보기 address of this guild.
export function SourceLinks({ id, links, sourceHref }) {
  if (!Array.isArray(links) || !links.length || !sourceHref) return null;
  return (
    <p className={styles.sourceLinks} id={id}>
      {links.map((link) => (
        <a key={link.tab} className={styles.sourceLink} href={`${sourceHref}${sourceHash(link.tab, link.range)}`} data-sheet={link.tab}>
          원본에서 보기
          <span className={styles.sourceWhere}>
            {link.tab}
            {link.range ? ` ${link.range}` : ""}
          </span>
        </a>
      ))}
    </p>
  );
}
