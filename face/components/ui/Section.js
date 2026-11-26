export function Section({ title, meta, children, id }) {
  return (
    <section className="card ui-section" id={id}>
      {title ? (
        <h2>
          {title}
          {meta ? <span>{meta}</span> : null}
        </h2>
      ) : null}
      {children}
    </section>
  );
}
