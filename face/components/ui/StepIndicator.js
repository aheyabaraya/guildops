export function StepIndicator({ steps, current }) {
  return (
    <ol className="ui-steps">
      {(steps || []).map((label, index) => {
        const active = index === current;
        return (
          <li key={label} className={active ? "is-current" : undefined} aria-current={active ? "step" : undefined}>
            <span className="ui-step-index">{index + 1}</span>
            {label}
          </li>
        );
      })}
    </ol>
  );
}
