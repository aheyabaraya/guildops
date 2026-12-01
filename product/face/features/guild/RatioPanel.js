import { DataTable, Field, PrimaryButton, Section, StatusLabel } from "../../components/ui";
import { METHOD_LABEL, ORIGIN_LABEL, REMAINDER_NOTE, SCOPE_NOTE, memberView } from "../../lib/ratio/shares.js";
import { draftStart, methodLabel } from "../../lib/ratio/draft.js";
import { draftAppliedOnServer } from "../../lib/ratio/approve-flow.js";
import { RatioApprove } from "./client/RatioApprove";
import { RatioPreview } from "./client/RatioPreview";

// 분배 비율 (B ratio, 총무 길드관리 탭). The rows are A's ratios (key, label, pct, adjustable).
// Members see the approved version without source cells. Staff see the source cell, the draft, the history and a
// preview of an amount under the approved and the draft ratios (computed in the browser form, never in the address).
// The operator can start a draft for every guild (lib/ratio/draft.js draftStart): from the sheet default values when
// the sheet has adjustable ratios, otherwise from the guild's default method. Each field says why it can or cannot move.
// A formula literal has no label on the sheet; show what it is, never its number.
function nameOf(row) {
  return row.label || (row.pct == null ? "시트 공식 안의 숫자" : row.key);
}

const ORIGIN_TEXT = { ...ORIGIN_LABEL, template: "기본 방식" };
const STATUS_LABEL = { draft: "검토 중", approved: "승인됨", superseded: "이전 판" };
// A version after the first sheet version is an adjustment, even though its origin stays 시트.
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

// The rows a preview can split (pct-bearing only). A method without rows (엔빵, 전투력) has none.
function previewRows(version) {
  return (version?.ratios || []).filter((row) => row.pct != null && row.group !== "cut" && !isDerived(row)).map((row) => ({ key: row.key, label: nameOf(row), pct: row.pct }));
}

export function RatioPanel({ guild, role, ratio, ratioResults }) {
  const staff = role === "operator" || role === "approver";
  const seen = memberView(ratio);
  const approved = ratio?.approved || null;
  const draft = ratio?.draft || null;
  const conflicts = approved?.text_conflicts?.length || 0;
  // A's sheet default (the first sheet-origin version) is the first value of a sheet adjustment.
  const sheet = ratio?.sheet_default || null;
  const sheetRows = sheet?.ratios || [];
  const isAdjusted = Boolean(approved && sheet && sheet.version != null && approved.version > sheet.version);
  const start = staff && role === "operator" && !draft ? draftStart(ratio) : null;
  const shownCount = (ratioResults || []).filter((row) => row.status === "반영됨").length;
  // QA 2026-12-01 #4: the work server already has this draft's ratios (an approval is being recorded): not 승인 대기.
  const appliedOnServer = staff && draft ? draftAppliedOnServer(ratio) : false;
  return (
    <div className="ratio-panel" id="ratio-panel">
      {/* One summary card: what is applied now, and the one action this role can take. The detail tables fold below. */}
      <Section title="지금 적용 중인 비율" id="ratio-current" meta={seen ? `버전 ${seen.version}${isAdjusted ? " · 조정됨" : ""}` : ""}>
        {seen ? (
          <>
            {seen.ratios.length ? (
              <ul className="ratio-chips" aria-label="적용 중인 비율">
                {seen.ratios.map((row) => (
                  <li key={row.key} data-group={row.group || ""}>
                    <span>{row.group === "cut" ? "뗄 비율" : nameOf(row)}</span>
                    <strong>{isDerived(row) ? "판매 합계에서 계산됨" : pctText(row.pct)}</strong>
                  </li>
                ))}
              </ul>
            ) : null}
            <p className="sub">
              {label(seen.method, seen.origin)} · {ORIGIN_TEXT[seen.origin] || seen.origin}
              {seen.approved_at ? ` · ${String(seen.approved_at).slice(0, 10)} 승인` : ""}
            </p>
            {seen.origin === "template" && seen.method === "sheet_formula" ? (
              // 043: the reward path splits 참여·전투력 비율 drafts by these weights (create_ratio_draft). Say exactly where it applies.
              <p className="sub ratio-scope" id="ratio-template-mix-note">
                보상 등록에서 「참여·전투력 비율」로 만드는 새 초안에 적용돼요. 참여 몫은 참석자에게 똑같이, 전투력 몫은 마지막 전투력 기록에 비례해 나누고, 남는 금액은 길드 잔여예요. 보상 등록은 이 방식에서 시작해요. 엔빵·전투력·기타 %로 만든 초안, 이미 만든 초안, 반영된 분배는 바뀌지 않아요. 전투력 기록이 없는 참석자가 있으면 0으로 치지 않고 초안을 만들지 않아요.
              </p>
            ) : seen.origin === "template" ? (
              <p className="sub ratio-scope">
                다음 보상 초안의 분배 방식이 「{label(seen.method, seen.origin)}」로 먼저 골라져 있어요. 보상마다 다른 방식을 고를 수도 있어요.
              </p>
            ) : (
              // 가중치는 시트 공식 방식에서만 쓴다(SQL split_sheet_formula, 034). 엔빵·전투력·기타 %는 이 비율을 쓰지 않는다.
              <p className="sub ratio-scope">
                이 비율은 「시트 공식」 방식으로 나누는 기록에만 적용돼요. 엔빵·전투력·기타 %는 이 비율을 쓰지 않아요.
              </p>
            )}
            {(approved?.unresolved || []).some((u) => u.reason === "weight_roles") ? (
              <p className="sub">비율의 역할 이름을 아직 정하지 못했어요. 가중치는 시트 기준 그대로 두고, 계산은 정해진 방식만 써요.</p>
            ) : null}
          </>
        ) : (
          <p className="sub">아직 승인된 분배 비율이 없어요. 보상 초안은 기본 방식(엔빵)으로 계산해요.</p>
        )}
        {staff && draft ? (
          <div className="ratio-action-row" id="ratio-approve-row">
            <p className="sub">
              버전 {draft.version} 초안 · {label(draft.method, draft.origin)}{" "}
              {appliedOnServer ? <StatusLabel status="확인 중">작업 서버 적용됨 · 기록 확인 중</StatusLabel> : <StatusLabel status="승인 대기" />}
            </p>
            {role === "approver" ? (
              draft.created_by_me ? (
                <p className="sub">초안을 만든 사람은 승인할 수 없어요. 다른 승인자가 승인해요.</p>
              ) : (
                <RatioApprove guild={guild} role={role} draftId={String(draft.id)} appliedOnServer={appliedOnServer} />
              )
            ) : (
              <p className="sub">초안을 만든 사람은 승인할 수 없어요. 다른 승인자가 승인하면 계산에 적용돼요.</p>
            )}
          </div>
        ) : null}
        {start?.canDraft ? (
          <div className="ratio-action-row">
            <p className="sub">비율을 바꾸려면 초안을 만들어요. 다른 승인자가 승인해야 적용돼요.</p>
            <a className="ui-button ui-button-secondary" href="#ratio-new">비율 초안 만들기</a>
          </div>
        ) : null}
        {!staff ? <p className="sub">{REMAINDER_NOTE}</p> : null}
      </Section>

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
              { key: "basis", label: "근거", render: () => (approved ? `승인 판 ${approved.version} · ${basisOf({ origin: approved.origin, adjusted: isAdjusted })}` : "—") },
            ]}
            rows={(ratioResults || []).filter((row) => row.status === "반영됨")}
            empty="반영된 분배 결과가 아직 없어요."
          />
          <p className="sub">내 몫은 승인된 비율과 정산 규칙으로 계산된 값이에요.</p>
        </details>
      ) : null}

      {start ? (
        <Section title="비율 초안 만들기" id="ratio-new">
          <p className="sub" id="ratio-new-basis">{start.reason}</p>
          {start.canDraft ? (
            <form data-refusal-form method="post" action={`/g/${guild}/ratio`} className="ratio-form" id="ratio-new-form">
              <input type="hidden" name="role" value={role} />
              <input type="hidden" name="action" value="propose" />
              {start.basis === "template" ? (
                <fieldset className="ratio-methods" id="ratio-methods">
                  <legend>분배 방식</legend>
                  {start.methods.map((m) => (
                    <label key={m.key} className="ratio-method">
                      <input type="radio" name="ratio_method" value={m.key} defaultChecked={m.key === start.method} />
                      <span>
                        <strong>{m.label}</strong>
                        <span className="sub">{m.note}</span>
                      </span>
                    </label>
                  ))}
                </fieldset>
              ) : (
                <p className="sub">분배 방식: {label(start.method, "sheet")} (시트가 정한 방식이에요. 여기서는 비율만 바꿔요.)</p>
              )}
              <ul className="ratio-fields" id="ratio-fields">
                {start.rows.map((row) => (
                  <li key={row.key} data-editable={row.editable ? "yes" : "no"}>
                    {row.editable ? (
                      <Field label={`${nameOf(row)} (%)`}>
                        <input
                          type="number"
                          name={`pct_${row.key}`}
                          min="0"
                          max={row.group === "weights" ? "100" : undefined}
                          step="1"
                          defaultValue={row.start}
                        />
                      </Field>
                    ) : (
                      <p className="ratio-field-fixed">
                        <strong>{nameOf(row)}</strong> {row.derived ? "" : pctText(row.pct)}
                      </p>
                    )}
                    <p className="sub ratio-field-why">{row.why}</p>
                  </li>
                ))}
              </ul>
              <Field label="메모(선택)">
                <input type="text" name="note" maxLength={200} />
              </Field>
              <div className="ratio-action-row">
                <p className="sub">
                  {start.basis === "template"
                    ? "승인되면 다음 보상 초안의 기본 방식이 돼요. 승인은 초안을 만든 사람이 아닌 승인자가 해요."
                    : "비율끼리 합은 100%여야 해요. 다른 승인자가 승인하고 작업 서버에 반영된 뒤 계산에 적용돼요."}
                </p>
                <PrimaryButton type="submit">초안을 만들어요</PrimaryButton>
              </div>
            </form>
          ) : null}
        </Section>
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
          {approved ? <p className="sub">{SCOPE_NOTE}</p> : null}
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
              시트에서 비율 칸을 찾지 못했어요(줄 0). 이 길드의 초안은 기본 방식(엔빵·전투력·참여·전투력 비율)에서 시작해요.
            </p>
          ) : (
            <p className="sub" id="ratio-sheet-default-none">시트 기본값이 없어요. 초안은 기본 방식에서 시작해요.</p>
          )}
        </details>
      ) : null}

      {staff ? (
        <details className="ratio-fold" id="ratio-draft" open={Boolean(draft) || undefined}>
          <summary>
            검토 중인 초안 <span className="ratio-fold-meta">{draft ? `버전 ${draft.version} · 승인 대기` : "없음"}</span>
          </summary>
          {draft ? (
            <>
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
                <p className="sub">이 방식은 조정할 비율이 없어요. 승인되면 보상 초안의 기본 방식만 바뀌어요.</p>
              )}
            </>
          ) : (
            <p className="sub">검토 중인 초안이 없어요.</p>
          )}
        </details>
      ) : null}

      {staff ? (
        <details className="ratio-fold" id="ratio-preview">
          <summary>
            금액 미리 보기 <span className="ratio-fold-meta">금액을 적어 보세요</span>
          </summary>
          <RatioPreview nowRows={previewRows(approved)} nextRows={draft ? previewRows(draft) : []} />
        </details>
      ) : null}

      {staff ? (
        <details className="ratio-fold" id="ratio-history">
          <summary>
            이력 보기 <span className="ratio-fold-meta">{(ratio?.history || []).length}건</span>
          </summary>
          <DataTable
            id="ratio-history-table"
            columns={[
              { key: "version", label: "버전", align: "end" },
              { key: "method", label: "방식", render: (row) => label(row.method, row.origin) },
              { key: "basis", label: "근거", render: (row) => basisOf(row) },
              { key: "approver", label: "승인", render: (row) => (row.approved_by ? `${row.approved_by} 승인` : "—") },
              { key: "status", label: "상태", render: (row) => STATUS_LABEL[row.status] || row.status },
            ]}
            rows={ratio?.history || []}
            empty="아직 이력이 없어요."
          />
        </details>
      ) : null}
    </div>
  );
}

// A multiplier the sheet explains from the sale total (derived_by is set): read-only on this screen.
function isDerived(row) {
  return Boolean(row && (row.derived_by || row.derivedBy));
}
