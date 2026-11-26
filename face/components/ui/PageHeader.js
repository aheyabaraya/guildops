export function PageHeader({ title, description, children }) {
  return (
    <header className="ui-page-header">
      <h1>{title}</h1>
      {description ? <p className="sub">{description}</p> : null}
      {children}
    </header>
  );
}
