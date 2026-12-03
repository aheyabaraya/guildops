import css from "./MoreRows.module.css";

export function MoreRows({ rest, label = "더 보기", children }) {
  if (!Array.isArray(rest) || rest.length === 0) return null;
  const n = rest.length;
  return (
    <details className={css.more} data-more>
      <summary className={css.foot}>
        <span className={css.moreOpen}>{`${label} (${n})`}</span>
        <span className={css.moreClose}>접기</span>
      </summary>
      {children}
    </details>
  );
}
