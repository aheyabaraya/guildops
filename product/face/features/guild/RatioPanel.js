import { DataTable, Field, Section, StatusLabel } from "../../components/ui";
import { METHOD_LABEL, ORIGIN_LABEL, REMAINDER_NOTE, SCOPE_NOTE, memberView } from "../../lib/ratio/shares.js";
import { draftStart, methodLabel } from "../../lib/ratio/draft.js";
import { NO_ADJUSTABLE_RATIO_CELLS } from "../../lib/ratio/sheet-fact.js";
import { draftAppliedOnServer } from "../../lib/ratio/approve-flow.js";
import { RatioApply } from "./client/RatioApply";
import { RatioMethods } from "./client/RatioMethods";
import {
  approvedPair,
  currentMethod,
  methodCards,
  particleRo,
  previewPeople,
  rowName,
  weightPair,
} from "./ratio-preview.js";
import css from "./ratio.module.css";

// 분배 방식 (B ratio, 총무 길드관리 탭). The operator picks a method card; the preview below updates in the browser.
// Members see the applied method sentence and a nameless preview (D96). draftStart(ratio) still decides whether a
// draft form is offered. POST field names stay action=apply, ratio_method, pct_<key>, note.
function nameOf(row) {
  return rowName(row);
}

const ORIGIN_TEXT = { ...ORIGIN_LABEL, template: "기본 방식" };
const STATUS_LABEL = { draft: "적용 전", approved: "적용됨", superseded: "이전 판" };
const CUSTOM_NOTE = "기타 %는 보상 등록에서 보상마다 골라요.";
const APPLY_NOTE = {
  template: "적용하면 다음 보상부터 이 방식이 먼저 골라져요.",
  sheet: "적용하면 작업 서버가 시트를 다시 계산해요(큰 시트는 1–2분).",
};

function basisOf(row) {
  if (row.adjusted) return "조정됨";
  return ORIGIN_TEXT[row.origin] || row.origin;
}
const label = (method, origin) => methodLabel(method, origin, METHOD_LABEL);

function pctText(pct) {
  return pct == null ? "—" : `${pct}%`;
}

const SHEET_SOURCE_NOTE = {
  work_server: "기본값은 작업 서버의 정책 파일(GET /policy)에서 읽었어요.",
  db_first_version: "기본값은 DB에 남은 첫 시트 판이에요.",
};
const FALLBACK_REASON = {
  off: "작업 서버 연결 설정이 없어서요.",
  no_policy: "작업 서버에 정책 파일이 아직 없어서요.",
  unavailable: "작업 서버에 지금 연결하지 못해서요.",
};

function isDerived(row) {
  return Boolean(row && (row.derived_by || row.derivedBy));
}

function sheetPreviewRows(ratio, start) {
  const rows = start?.rows?.length ? start.rows : ratio?.approved?.ratios || [];
  return rows
    .filter((row) => row.pct != null && (row.group || "weights") !== "cut" && !isDerived(row))
    .map((row) => ({ key: row.key, label: nameOf(row), pct: row.start ?? row.pct }));
}

function sectionMeta(seen) {
  if (!seen) return "";
  const parts = [];
  if (seen.version != null) parts.push(`버전 ${seen.version}`);
  if (seen.approved_at) parts.push(`${String(seen.approved_at).slice(0, 10)} 적용`);
  return parts.join(" · ");
}

export function RatioPanel({ guild, role, ratio, ratioResults, rows, me }) {
  const staff = role === "operator" || role === "approver";
  const member = role === "member";
  const seen = memberView(ratio);
  const approved = ratio?.approved || null;
  const draft = ratio?.draft || null;
  const conflicts = approved?.text_conflicts?.length || 0;
  const sheet = ratio?.sheet_default || null;
  const sheetRows = sheet?.ratios || [];
  const isAdjusted = Boolean(approved && sheet && sheet.version != null && approved.version > sheet.version);
  const start = staff && role === "operator" && !draft ? draftStart(ratio) : null;
  const shownCount = (ratioResults || []).filter((row) => row.status === "반영됨").length;
  const appliedOnServer = staff && draft ? draftAppliedOnServer(ratio) : false;
  const current = currentMethod(ratio);
  const cards = methodCards(start, current);
  const canEdit = Boolean(start?.canDraft);
  const startPair = weightPair(start);
  // The edit slider stays the start pair. A read-only preview uses the approved weights when start is missing
  // (approver/member, or the operator with a waiting draft).
  const pair = canEdit ? startPair : startPair || approvedPair(approved);
  const peopleView = previewPeople(rows, { member });
  const headlineLabel = current.label;
  const readonlyChips = !canEdit && seen?.ratios?.length;

  const methods = (
    <RatioMethods
      cards={cards}
      pair={pair}
      fields={start?.rows || []}
      people={peopleView.people}
      peopleBasis={peopleView.basis}
      sheetRows={sheetPreviewRows(ratio, start)}
      editable={canEdit}
      member={member}
      initialMethod={cards.find((card) => card.chosen)?.key || current.key}
    >
      {canEdit ? (
        <Field label="메모(선택)">
          <input type="text" name="note" maxLength={200} />
        </Field>
      ) : null}
    </RatioMethods>
  );

  return (
    <div className="ratio-panel" id="ratio-panel">
      <Section title="분배 방식" id="ratio-current" meta={sectionMeta(seen)}>
        <p id="ratio-headline" className={css.headline}>
          이 길드는 <strong>{headlineLabel}</strong>
          {particleRo(headlineLabel)} 나눠요
        </p>
        {readonlyChips ? (
          <ul className="ratio-chips" aria-label="적용 중인 비율">
            {seen.ratios.map((row) => (
              <li key={row.key} data-group={row.group || ""}>
                <span>{row.group === "cut" ? "뗄 비율" : nameOf(row)}</span>
                <strong>{isDerived(row) ? "판매 합계에서 계산됨" : pctText(row.pct)}</strong>
              </li>
            ))}
          </ul>
        ) : null}
        {staff && draft ? (
          <div className="ratio-action-row" id="ratio-approve-row">
            <p className="sub">
              버전 {draft.version} · {label(draft.method, draft.origin)}{" "}
              {appliedOnServer ? <StatusLabel status="확인 중">작업 서버 적용됨 · 기록 확인 중</StatusLabel> : <StatusLabel status="적용 전" />}
            </p>
            {role === "operator" ? (
              <RatioApply guild={guild} role={role} draftId={String(draft.id)} approvedVersion={approved?.version ?? null} appliedOnServer={appliedOnServer} />
            ) : (
              <p className="sub">분배 비율은 총무가 적용해요.</p>
            )}
          </div>
        ) : null}
      </Section>

      {canEdit ? (
        <RatioApply
          guild={guild}
          role={role}
          approvedVersion={approved?.version ?? null}
          formId="ratio-new-form"
          className={css.board}
          submitLabel="이 방식으로 적용해요"
          note={start.basis === "template" ? APPLY_NOTE.template : APPLY_NOTE.sheet}
        >
          {methods}
        </RatioApply>
      ) : (
        <div className={css.board}>
          {start && !start.canDraft ? <p className="sub">{start.reason}</p> : null}
          {methods}
        </div>
      )}

      {!staff ? (
        <details className="ratio-fold" id="ratio-results">
          <summary>
            내 분배 결과 <span className="ratio-fold-meta">반영된 것 {shownCount}건</span>
          </summary>
          <DataTable
            id="ratio-results-table"
            columns={[
              { key: "date", label: "날짜" },
              { key: "content", label: "콘텐츠" },
              { key: "method", label: "방식", render: (row) => METHOD_LABEL[row.method] || row.method },
              { key: "amount", label: "내 몫", align: "end" },
              { key: "basis", label: "근거", render: () => (approved ? `적용 판 ${approved.version} · ${basisOf({ origin: approved.origin, adjusted: isAdjusted })}` : "—") },
            ]}
            rows={(ratioResults || []).filter((row) => row.status === "반영됨")}
            empty="반영된 분배 결과가 아직 없어요."
          />
        </details>
      ) : null}

      {staff && (approved || sheet) ? (
        <details className="ratio-fold" id="ratio-evidence">
          <summary>
            근거와 시트 기본값 <span className="ratio-fold-meta">총무·승인자에게만 보여요</span>
          </summary>
          {approved && approved.ratios.length ? (
          <DataTable
            id="ratio-evidence-table"
            columns={[
              { key: "label", label: "비율" },
              { key: "where", label: "입력 칸" },
            ]}
            rows={approved.ratios.map((row) => ({
              label: nameOf(row),
              where: row.source?.cell ? `탭 ${row.source.tab_index} · ${row.source.cell}` : row.source?.kind === "template" ? "기본 방식" : "—",
            }))}
          />
          ) : null}
          {conflicts > 0 ? (
            <p className="sub">시트 글과 입력 칸이 다른 곳이 {conflicts}군데 있어요. 입력 칸 값을 따랐어요.</p>
          ) : null}
          {sheet && sheetRows.length ? (
            <div id="ratio-sheet-default">
              <p className="sub">
                시트 기본값 {sheet.version != null ? `· 버전 ${sheet.version}` : "· 작업 서버 정책"}
              </p>
              <DataTable
                id="ratio-sheet-default-table"
                columns={[
                  { key: "label", label: "비율" },
                  { key: "pct", label: "퍼센트", align: "end", render: (row) => pctText(row.pct) },
                  { key: "where", label: "입력 칸" },
                ]}
                rows={sheetRows.map((row) => ({
                  label: nameOf(row),
                  pct: row.pct,
                  where: row.source?.cell ? `탭 ${row.source.tab_index} · ${row.source.cell}` : "—",
                }))}
              />
              <p className="sub">{SHEET_SOURCE_NOTE[ratio?.sheetSource] || ""}{ratio?.sheetSource === "db_first_version" ? ` ${FALLBACK_REASON[ratio?.sheetSourceReason] || ""}` : ""}</p>
              <p className="sub">시트 비율을 조정하는 초안의 첫 값은 이 시트 기본값이에요.</p>
            </div>
          ) : sheet ? (
            <p className="sub" id="ratio-sheet-default-empty">
              {`${NO_ADJUSTABLE_RATIO_CELLS} 이 길드의 초안은 기본 방식(엔빵·전투력·참여·전투력 비율)에서 시작해요.`}
            </p>
          ) : (
            <p className="sub" id="ratio-sheet-default-none">시트 기본값이 없어요. 초안은 기본 방식에서 시작해요.</p>
          )}
        </details>
      ) : null}

      {staff && draft ? (
        <details className="ratio-fold" id="ratio-draft" open>
          <summary>
            적용 전 초안 <span className="ratio-fold-meta">버전 {draft.version} · 적용 전</span>
          </summary>
          <p className="sub">
            {label(draft.method, draft.origin)} · {ORIGIN_TEXT[draft.origin] || "시트 기준"}
            {draft.note ? ` · 메모: ${draft.note}` : ""}
          </p>
          {draft.ratios.length ? (
            <DataTable
              id="ratio-draft-table"
              columns={[
                { key: "label", label: "비율" },
                { key: "pct", label: "퍼센트", align: "end", render: (row) => pctText(row.pct) },
              ]}
              rows={draft.ratios.map((row) => ({ label: nameOf(row), pct: row.pct }))}
            />
          ) : (
            <p className="sub">이 방식은 조정할 비율이 없어요. 적용하면 보상 초안의 기본 방식만 바뀌어요.</p>
          )}
        </details>
      ) : null}

      {staff ? (
        <details className="ratio-fold" id="ratio-history">
          <summary>
            이력 {(ratio?.history || []).length}건 · 이 화면이 다루지 않는 것
          </summary>
          <DataTable
            id="ratio-history-table"
            columns={[
              { key: "version", label: "버전", align: "end" },
              { key: "method", label: "방식", render: (row) => label(row.method, row.origin) },
              { key: "basis", label: "근거", render: (row) => basisOf(row) },
              { key: "approver", label: "적용", render: (row) => (row.approved_by ? `${row.approved_by} 적용` : "—") },
              { key: "status", label: "상태", render: (row) => STATUS_LABEL[row.status] || row.status },
            ]}
            rows={ratio?.history || []}
            empty="아직 이력이 없어요."
          />
          {start?.reason && !String(start.reason).includes(NO_ADJUSTABLE_RATIO_CELLS) ? <p className="sub">{start.reason}</p> : null}
          <p className="sub">{SCOPE_NOTE}</p>
          <p className="sub">{REMAINDER_NOTE}</p>
          <p className="sub">{CUSTOM_NOTE}</p>
        </details>
      ) : (
        <details className="ratio-fold" id="ratio-notes">
          <summary>이 화면이 다루지 않는 것</summary>
          <p className="sub">{SCOPE_NOTE}</p>
          <p className="sub">{REMAINDER_NOTE}</p>
          <p className="sub">{CUSTOM_NOTE}</p>
        </details>
      )}
    </div>
  );
}
