function classNames(parts) {
  return parts.filter(Boolean).join(" ");
}

export function DetailPanel({ title, action, children, id, className }) {
  return (
    <aside className={classNames(["card", "ui-detail", className])} id={id}>
      {title ? (
        <h2>
          {title}
          {action ? <span>{action}</span> : null}
        </h2>
      ) : null}
      <div className="ui-detail-body">{children}</div>
    </aside>
  );
}
