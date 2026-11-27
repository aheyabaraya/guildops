function classNames(parts) {
  return parts.filter(Boolean).join(" ");
}

export function MetricCard({ label, value, id, className, scope, children }) {
  return (
    <div className={classNames(["chip", "ui-metric", className])} id={id}>
      <div className="k">{label}</div>
      {scope ? <div className="ui-metric-scope">{scope}</div> : null}
      <div className="v">{value}</div>
      {children}
    </div>
  );
}
