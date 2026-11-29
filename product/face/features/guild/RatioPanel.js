import { DataTable, Field, PrimaryButton, SecondaryButton, Section, StatusLabel } from "../../components/ui";
import { METHOD_LABEL, ORIGIN_LABEL, REMAINDER_NOTE, SCOPE_NOTE, amountsByRatio, memberView } from "../../lib/ratio/shares.js";
import { evidenceSentence, nominationSummary } from "../../lib/ratio/evidence.js";

// 분배 비율 (B ratio, 총무 길드관리 탭). The rows are A's ratios (key, label, pct, adjustable).
// Members see the approved version without source cells. Staff see the source cell, the draft,
// the preview of a budget under the approved and the draft ratios, and the history.
// A formula literal has no label on the sheet; show what it is, never its number.
function nameOf(row) {
  return row.label || (row.pct == null ? "시트 공식 안의 숫자" : row.key);
}

const STATUS_LABEL = { draft: "검토 중", approved: "승인됨", superseded: "이전 판" };
// A version after the first sheet version is an adjustment, even though its origin stays 시트.
function basisOf(row) {
  if (row.adjusted) return "조정됨";
  return ORIGIN_LABEL[row.origin] || row.origin;
}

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

export function RatioPanel({ guild, role, ratio, ratioResults, budget, nominable = [], evidence = null }) {
  const staff = role === "operator" || role === "approver";
  const seen = memberView(ratio);
  const approved = ratio?.approved || null;
  const draft = ratio?.draft || null;
  const preview = /^\d{1,12}$/.test(String(budget || "")) ? String(budget) : "";
  const now = approved ? amountsByRatio(preview || "0", approved.ratios) : null;
  const next = draft ? amountsByRatio(preview || "0", draft.ratios) : null;
  const conflicts = approved?.text_conflicts?.length || 0;
  // A's sheet default (the first sheet-origin version) is the first value of the adjustment form.
  const sheet = ratio?.sheet_default || null;
  const isAdjusted = Boolean(approved && sheet && sheet.version != null && approved.version > sheet.version);
  const sheetPct = (key) => sheet?.ratios?.find((row) => row.key === key)?.pct;
  const shownCount = (ratioResults || []).filter((row) => row.status === "반영됨").length;
  return (
    <div className="ratio-panel" id="ratio-panel">
      {/* One summary card: what is applied now, and the one action this role can take. The detail tables fold below. */}
      <Section title="지금 적용 중인 비율" id="ratio-current" meta={seen ? `버전 ${seen.version}${isAdjusted ? " · 조정됨" : ""}` : ""}>
        {seen ? (
          <>
            <ul className="ratio-chips" aria-label="적용 중인 비율">
              {seen.ratios.map((row) => (
                <li key={row.key} data-group={row.group || ""}>
                  <span>{row.group === "cut" ? "뗄 비율" : nameOf(row)}</span>
                  <strong>{isDerived(row) ? "판매 합계에서 계산됨" : pctText(row.pct)}</strong>
                </li>
              ))}
            </ul>
            <p className="sub">
              {METHOD_LABEL[seen.method] || seen.method} · {ORIGIN_LABEL[seen.origin] || seen.origin}
              {seen.approved_at ? ` · ${String(seen.approved_at).slice(0, 10)} 승인` : ""}
              {staff ? "" : " · 시트 공식 기록에 이 비율을 써요"}
            </p>
            {/* 가중치는 시트 공식 방식에서만 쓴다(SQL split_sheet_formula, 034). 엔빵·전투력·기타 %는 이 비율을 쓰지 않는다. */}
            <p className="sub ratio-scope">
              이 비율은 「시트 공식」 방식으로 나누는 기록에만 적용돼요. 엔빵·전투력·기타 %는 이 비율을 쓰지 않아요.
            </p>
            {(approved?.unresolved || []).some((u) => u.reason === "weight_roles") ? (
              <p className="sub">비율의 역할 이름을 아직 정하지 못했어요. 가중치는 시트 기준 그대로 두고, 계산은 정해진 방식만 써요.</p>
            ) : null}
          </>
        ) : (
          <p className="sub">아직 승인된 분배 비율이 없어요. 기본 방식으로 계산해요.</p>
        )}
        {staff && draft ? (
          <div className="ratio-action-row">
            <p className="sub">
              버전 {draft.version} 초안 <StatusLabel status="승인 대기" />
            </p>
            {role === "approver" ? (
              draft.created_by_me ? (
                <p className="sub">초안을 만든 사람은 승인할 수 없어요. 다른 승인자가 승인해요.</p>
              ) : (
                <form data-refusal-form method="post" action={`/g/${guild}/ratio`}>
                  <input type="hidden" name="role" value={role} />
                  <input type="hidden" name="action" value="approve" />
                  <PrimaryButton type="submit">승인해요</PrimaryButton>
                </form>
              )
            ) : (
              <p className="sub">다른 승인자가 승인하면 계산에 적용돼요.</p>
            )}
            {draft.evidence ? <p className="sub" id="draft-evidence">근거 칸 지정: {nominationSummary(draft.evidence)}</p> : null}
          </div>
        ) : null}
        {staff && role === "operator" && approved && !draft ? (
          <div className="ratio-action-row">
            <p className="sub">비율을 바꾸려면 초안을 만들어요. 다른 승인자가 승인해야 적용돼요.</p>
            <a className="ui-button ui-button-secondary" href="#ratio-new">비율 조정하기</a>
          </div>
        ) : null}
        {!staff ? <p className="sub">{REMAINDER_NOTE}</p> : null}
      </Section>

      {staff && role === "operator" ? (
        <Section title="근거 칸 지정" id="ratio-nominate" meta={nominable.length ? `근거를 못 찾은 그룹 ${nominable.length}개` : ""}>
          <p className="sub">시트에서 수식 안 숫자의 근거를 못 찾은 그룹에, 합계 칸과 분배 칸을 직접 적어 확인해 볼 수 있어요. 다른 승인자가 승인해야 채택돼요.</p>
          {evidence?.status === "ok" ? (
            <p className="sub" id="evidence-ok">
              확인했어요. {evidence.group} 그룹은 탭 {evidence.tab}의 합계 칸 {evidence.total}, 분배 칸 {evidence.dist}로 설명돼요. 뗄 비율 {Math.round(Number(evidence.cut) * 100 * 1e6) / 1e6}%.
            </p>
          ) : null}
          {evidence?.status === "refused" ? <p className="sub" id="evidence-refused">{evidenceSentence(evidence.code)}</p> : null}
          {evidence?.status === "requested" ? <p className="sub" id="evidence-requested">승인 요청을 만들었어요. 다른 승인자가 승인하면 채택해요.</p> : null}
          {nominable.length ? (
            <form method="post" action={`/g/${guild}/ratio`} className="ratio-nominate-form" data-refusal-form>
              <input type="hidden" name="role" value={role} />
              <label>
                그룹
                <select name="group" defaultValue={evidence?.group || nominable[0].id}>
                  {nominable.map((row) => (
                    <option key={row.id} value={row.id}>{`${row.tab} (그룹 ${row.id})`}</option>
                  ))}
                </select>
              </label>
              <label>
                탭 순번
                <input type="number" name="tab_index" min="1" max="500" inputMode="numeric" required defaultValue={evidence?.tab || ""} />
              </label>
              <label>
                판매 합계 칸
                <input type="text" name="total_cell" placeholder="예: E2" required defaultValue={evidence?.total || ""} />
              </label>
              <label>
                분배 칸
                <input type="text" name="distribute_cell" placeholder="예: F2" required defaultValue={evidence?.dist || ""} />
              </label>
              <button className="ui-button ui-button-secondary" type="submit" name="action" value="evidence_check">확인해 보기</button>
            </form>
          ) : (
            <p className="sub">근거를 못 찾은 그룹이 없어요.</p>
          )}
          {evidence?.status === "ok" ? (
            <form method="post" action={`/g/${guild}/ratio`} className="ratio-action-row" data-refusal-form>
              <input type="hidden" name="role" value={role} />
              <input type="hidden" name="group" value={evidence.group} />
              <input type="hidden" name="tab_index" value={evidence.tab} />
              <input type="hidden" name="total_cell" value={evidence.total} />
              <input type="hidden" name="distribute_cell" value={evidence.dist} />
              <button className="ui-button" type="submit" name="action" value="evidence_request">승인 요청해요</button>
            </form>
          ) : null}
        </Section>
      ) : null}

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

      {staff && (approved || sheet) ? (
        <details className="ratio-fold" id="ratio-evidence">
          <summary>
            근거와 시트 기본값 <span className="ratio-fold-meta">총무·승인자에게만 보여요</span>
          </summary>
          {approved ? (
          <DataTable
            id="ratio-evidence-table"
            columns={[
              { key: "label", label: "비율" },
              { key: "where", label: "입력 칸" },
            ]}
            rows={approved.ratios.map((row) => ({
              label: nameOf(row),
              where: row.source ? `탭 ${row.source.tab_index} · ${row.source.cell}` : "—",
            }))}
          />
          ) : null}
          {conflicts > 0 ? (
            <p className="sub">시트 글과 입력 칸이 다른 곳이 {conflicts}군데 있어요. 입력 칸 값을 따랐어요.</p>
          ) : null}
          {approved ? <p className="sub">{SCOPE_NOTE}</p> : null}
          {sheet ? (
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
                rows={sheet.ratios.map((row) => ({
                  label: nameOf(row),
                  pct: row.pct,
                  where: row.source ? `탭 ${row.source.tab_index} · ${row.source.cell}` : "—",
                }))}
              />
              <p className="sub">{SHEET_SOURCE_NOTE[ratio?.sheetSource] || ""}{ratio?.sheetSource === "db_first_version" ? ` ${FALLBACK_REASON[ratio?.sheetSourceReason] || ""}` : ""}</p>
              <p className="sub">조정 초안의 첫 값은 이 시트 기본값이에요.</p>
            </div>
          ) : (
            <p className="sub" id="ratio-sheet-default-none">시트 기본값이 아직 없어요. 작업 서버에도 정책 파일이 없어요.</p>
          )}
        </details>
      ) : null}

      {staff ? (
        <details className="ratio-fold" id="ratio-draft">
          <summary>
            검토 중인 초안 <span className="ratio-fold-meta">{draft ? `버전 ${draft.version} · 승인 대기` : "없음"}</span>
          </summary>
          {draft ? (
            <>
              <p className="sub">{METHOD_LABEL[draft.method] || draft.method}</p>
              <DataTable
                id="ratio-draft-table"
                columns={[
                  { key: "label", label: "비율" },
                  { key: "pct", label: "퍼센트", align: "end", render: (row) => pctText(row.pct) },
                ]}
                rows={draft.ratios.map((row) => ({ label: nameOf(row), pct: row.pct }))}
              />
            </>
          ) : (
            <p className="sub">검토 중인 초안이 없어요.</p>
          )}
        </details>
      ) : null}

      {staff && role === "operator" && approved ? (
        <Section title="비율 조정" id="ratio-new">
          <form data-refusal-form method="post" action={`/g/${guild}/ratio`} className="ratio-form">
            <input type="hidden" name="role" value={role} />
            <input type="hidden" name="action" value="propose" />
            <div className="ratio-form-grid">
              {approved.ratios.map((row) =>
                row.adjustable && !isDerived(row) && row.group !== "cut" ? (
                  <Field key={row.key} label={`${nameOf(row)} (%)`}>
                    <input type="number" name={`pct_${row.key}`} min="0" max="100" step="1" defaultValue={sheetPct(row.key) ?? row.pct ?? 0} />
                  </Field>
                ) : (
                  <p key={row.key} className="sub">
                    {row.group === "cut"
                      ? `뗄 비율: ${pctText(row.pct)} (정책 값이에요. 바꾸는 길은 승인된 정책 적용뿐이에요)`
                      : isDerived(row)
                        ? `${nameOf(row)}: 판매 합계에서 계산됨 (직접 바꾸지 않아요)`
                        : `${nameOf(row)}: ${pctText(row.pct)} (시트 기준 그대로)`}
                  </p>
                ),
              )}
            </div>
            <Field label="메모(선택)">
              <input type="text" name="note" maxLength={200} />
            </Field>
            <div className="ratio-action-row">
              <p className="sub">합계는 100%여야 해요. 다른 승인자가 승인하고 작업 서버에 반영된 뒤 계산에 적용돼요.</p>
              <PrimaryButton type="submit">초안을 만들어요</PrimaryButton>
            </div>
          </form>
        </Section>
      ) : null}

      {staff ? (
        <details className="ratio-fold" id="ratio-preview">
          <summary>
            금액 미리 보기 <span className="ratio-fold-meta">{preview ? `${preview}원 기준` : "금액을 적어 보세요"}</span>
          </summary>
          <form method="get" action={`/g/${guild}`} className="ratio-preview-form">
            <input type="hidden" name="area" value="guild" />
            <input type="hidden" name="tab" value="ratio" />
            <Field label="미리 볼 금액(정수)">
              <input type="text" name="budget" inputMode="numeric" defaultValue={preview} />
            </Field>
            <SecondaryButton type="submit">보기</SecondaryButton>
          </form>
          {preview && now ? (
            <DataTable
              id="ratio-preview-table"
              columns={[
                { key: "label", label: "비율" },
                { key: "now", label: "지금", align: "end" },
                { key: "next", label: "초안", align: "end" },
              ]}
              rows={[
                ...now.rows.map((row) => ({
                  label: nameOf(row),
                  now: row.amount,
                  next: next?.rows.find((r) => r.key === row.key)?.amount ?? row.amount,
                })),
                { label: "길드 잔여", now: now.residue, next: next?.residue ?? now.residue },
              ]}
            />
          ) : (
            <p className="sub">금액을 적으면 지금 비율과 초안 비율의 결과를 나란히 보여요. 금액은 승인 전이라고 적어요.</p>
          )}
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
              { key: "method", label: "방식", render: (row) => METHOD_LABEL[row.method] || row.method },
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
