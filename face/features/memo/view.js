import { EmptyState } from "../../components/ui/EmptyState";
import { PageHeader } from "../../components/ui/PageHeader";
import {
  isStaffNote,
  noteBody,
  reviewBadgeClass,
  reviewKindLabel,
  reviewSource,
  visibilityLabel,
  visibleMemoNotes,
} from "../../lib/display";

function NoteRow({ row }) {
  const body = noteBody(row);
  return (
    <article className="memo-item">
      <div className="row">
        <span className="main">{row.title}</span>
        <span className="badge b-acc">{visibilityLabel(row.visibility)}</span>
      </div>
      {body ? <p className="memo-item-body">{body}</p> : null}
    </article>
  );
}

function NoteGroup({ label, rows }) {
  if (!rows.length) return null;
  return (
    <div className="memo-group">
      <p className="memo-group-label">{label}</p>
      {rows.map((row) => (
        <NoteRow key={row.title} row={row} />
      ))}
    </div>
  );
}

export function MemoArea({ data, role }) {
  const notes = visibleMemoNotes(data?.notes, role);
  const publicNotes = notes.filter((row) => !isStaffNote(row));
  const staffNotes = notes.filter((row) => isStaffNote(row));
  const reviews = data?.reviews || [];
  return (
    <section className="memo-area" id="memo-area">
      <PageHeader title="기타메모" description="금액은 없어요." />
      <div className="grid2">
        <div className="card">
          <h2>
            메모 <span>공개 범위</span>
          </h2>
          <div id="memo-list">
            {notes.length ? (
              <>
                <NoteGroup label="공개" rows={publicNotes} />
                <NoteGroup label="운영진" rows={staffNotes} />
              </>
            ) : (
              <EmptyState>메모가 아직 없어요.</EmptyState>
            )}
          </div>
        </div>
        <section id="review" className="card">
          <h2>
            검토 <span>출처만 보여 줘요</span>
          </h2>
          {reviews.length ? (
            <ul className="review-list">
              {reviews.map((item) => {
                const kind = reviewKindLabel(item.severity);
                const source = reviewSource(item);
                return (
                  <li key={item.title}>
                    <div className="row">
                      {kind ? <span className={reviewBadgeClass(item.severity)}>{kind}</span> : null}
                      <span className="main">{item.title}</span>
                    </div>
                    {source ? <p className="review-source">{source}</p> : null}
                  </li>
                );
              })}
            </ul>
          ) : (
            <EmptyState>검토할 줄이 아직 없어요.</EmptyState>
          )}
        </section>
      </div>
    </section>
  );
}
