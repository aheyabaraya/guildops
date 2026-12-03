import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { PageHeader } from "../../components/ui/PageHeader";
import { StatusLabel } from "../../components/ui/StatusLabel";
import { evidenceDisplay, fieldOrMissing, publicBankRows } from "../../lib/bank-display";
import {
  groupMemoNotes,
  memoHeadline,
  memoSourceLabel,
  noteBody,
  reviewBadgeClass,
  reviewKindLabel,
  reviewSource,
  stateLabel,
  visibilityLabel,
  visibleMemoNotes,
} from "../../lib/display";

function sheetGroupId(source) {
  const key = String(source || "").trim();
  if (!key) return "memo-group-none";
  return `memo-group-${key.replace(/\s+/g, "-")}`;
}

function NoteRow({ row }) {
  const body = noteBody(row);
  return (
    <article className="memo-item">
      <div className="row">
        <span className="main">{memoHeadline(row)}</span>
        <span className="badge b-acc">{visibilityLabel(row.visibility)}</span>
      </div>
      <p className="memo-item-source">{memoSourceLabel(row)}</p>
      {body ? <p className="memo-item-body">{body}</p> : null}
    </article>
  );
}

function SheetGroup({ group }) {
  const more = group.folded.length;
  return (
    <section className="memo-sheet-group" id={sheetGroupId(group.source)} data-source={group.label}>
      <h3 className="memo-sheet-title">{group.heading}</h3>
      {group.visible.map((row, index) => (
        <NoteRow key={`visible-${index}`} row={row} />
      ))}
      {more ? (
        <details className="memo-more">
          <summary>더 보기 ({more})</summary>
          {group.folded.map((row, index) => (
            <NoteRow key={`folded-${index}`} row={row} />
          ))}
        </details>
      ) : null}
    </section>
  );
}

function ChecksPanel({ rows }) {
  const shown = publicBankRows(rows, { includeAmounts: false });
  return (
    <section id="checks">
      <h3>검산</h3>
      <p className="note">검산은 원장이 아니에요</p>
      <DataTable
        wrapClassName="bank-check-wrap"
        columns={[
          {
            key: "state",
            label: "상태",
            render: (row) => <StatusLabel status={stateLabel(row.state)} />,
          },
          {
            key: "date",
            label: "날짜",
            hideOnMobile: true,
            render: (row) => fieldOrMissing(row.date),
          },
          {
            key: "label",
            label: "항목",
          },
          {
            key: "note",
            label: "근거",
            hideOnMobile: true,
            render: (row) => evidenceDisplay(row),
          },
        ]}
        rows={shown}
        empty="검산 시트가 아직 없어요."
      />
    </section>
  );
}

export function MemoArea({ data, role }) {
  const notes = visibleMemoNotes(data?.notes, role);
  const groups = groupMemoNotes(notes);
  const reviews = data?.reviews || [];
  const staff = role === "operator" || role === "approver";
  const showChecks = staff && Array.isArray(data?.checks);
  return (
    <section className="memo-area" id="memo-area">
      <PageHeader title="기타메모" />
      <div className="grid2">
        <div className="card">
          <h2>메모</h2>
          <div id="memo-list">
            {groups.length ? (
              groups.map((group) => <SheetGroup key={group.label} group={group} />)
            ) : (
              <EmptyState>메모가 아직 없어요.</EmptyState>
            )}
          </div>
        </div>
        <section id="review" className="card">
          <h2>검토</h2>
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
          {showChecks ? <ChecksPanel rows={data.checks} /> : null}
        </section>
      </div>
    </section>
  );
}
