import styles from "./EmptyState.module.css";

const LINE_WIDTH = ["100%", "80%", "60%"];

export function EmptyState({ children, loading = false, lines = 3 }) {
  if (!loading) {
    return <p className="sub ui-empty">{children}</p>;
  }
  const count = Number.isFinite(lines) && lines > 0 ? Math.floor(lines) : 3;
  return (
    <div className={`ui-empty ui-skeleton ${styles.box}`} aria-busy="true" role="status">
      {Array.from({ length: count }, (_, index) => (
        <span
          key={index}
          data-skeleton-line
          className={styles.line}
          style={{ width: LINE_WIDTH[index % LINE_WIDTH.length] }}
        />
      ))}
      <span className={styles.sr}>{children}</span>
    </div>
  );
}
