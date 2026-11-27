export function EvidencePanel({ title, source, time, preview, children }) {
  const meta = [source, time].filter(Boolean).join(" · ");
  return (
    <section className="card ui-evidence">
      {title ? <h2>{title}</h2> : null}
      {meta ? <p className="dim">{meta}</p> : null}
      {preview ? <div className="ui-evidence-preview">{preview}</div> : null}
      {children}
    </section>
  );
}
