import styles from "./StepIndicator.module.css";

function stateOf(index, current) {
  if (index < current) return "done";
  if (index === current) return "current";
  return "todo";
}

export function StepIndicator({ steps, current, children }) {
  const list = steps || [];
  const open = children != null && children !== false;
  return (
    <ol className={styles.list}>
      {list.map((label, index) => {
        const active = index === current;
        const state = stateOf(index, current);
        return (
          <li
            key={label}
            data-step={index}
            data-state={state}
            className={`${styles.item}${active ? " is-current" : ""}`}
            aria-current={active ? "step" : undefined}
          >
            <span className={styles.head}>
              <span className="ui-step-index">{state === "done" ? "✓" : index + 1}</span>
              {label}
            </span>
            {open && active ? (
              <div className={styles.open} data-step-open="1">
                {children}
              </div>
            ) : null}
          </li>
        );
      })}
    </ol>
  );
}
