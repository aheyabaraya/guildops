import { visibilityLabel } from "../../lib/display";

function EmptyCard(text) {
  return <p className="sub">{text}</p>;
}

export function MemoArea({ data }) {
  return (
    <section>
      <h1>기타메모</h1>
      <p className="sub">금액은 없어요.</p>
      <div className="grid2">
        <div className="card">
          <h2>메모</h2>
          <div id="memo-list">
            {(data.notes || []).length ? (
              data.notes.map((row) => (
                <div className="row" key={row.title}>
                  <span className="main">{row.title}</span>
                  <span className="badge b-acc">{visibilityLabel(row.visibility)}</span>
                </div>
              ))
            ) : (
              EmptyCard("메모가 아직 없어요.")
            )}
          </div>
        </div>
        <section id="review" className="card">
          <h2>검토</h2>
          <ul>
            {(data.reviews || []).map((item) => (
              <li key={item.title}>{item.title}</li>
            ))}
          </ul>
        </section>
      </div>
    </section>
  );
}
