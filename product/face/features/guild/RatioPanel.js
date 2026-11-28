import { DataTable, Field, PrimaryButton, SecondaryButton, Section, StatusLabel } from "../../components/ui";
import { METHOD_LABEL, ORIGIN_LABEL, REMAINDER_NOTE, SCOPE_NOTE, amountsByRatio, memberView } from "../../lib/ratio/shares.js";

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

export function RatioPanel({ guild, role, ratio, ratioResults, budget }) {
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
  return (
    <div className="ratio-panel" id="ratio-panel">
      <Section title="지금 적용 중인 비율" id="ratio-current" meta={seen ? `버전 ${seen.version}${isAdjusted ? " · 조정됨" : ""}` : ""}>
        {seen ? (
          <>
            <p className="sub">
              {METHOD_LABEL[seen.method] || seen.method} · {ORIGIN_LABEL[seen.origin] || seen.origin}
              {seen.approved_at ? ` · ${String(seen.approved_at).slice(0, 10)} 승인` : ""}
            </p>
            <DataTable
              id="ratio-current-table"
              columns={[
                { key: "label", label: "비율" },
                { key: "pct", label: "퍼센트", align: "end", render: (row) => pctText(row.pct) },
                ...(staff
                  ? [{ key: "adjustable", label: "조정", render: (row) => (row.adjustable ? "조정 가능" : "시트 기준 그대로") }]
                  : []),
              ]}
              rows={seen.ratios.map((row) => ({ label: nameOf(row), pct: row.pct, adjustable: row.adjustable }))}
              empty="아직 비율이 없어요."
            />
            {(approved?.unresolved || []).some((u) => u.reason === "weight_roles") ? (
              <p className="sub">비율의 역할 이름을 아직 정하지 못했어요. 가중치는 시트 기준 그대로 두고, 계산은 정해진 방식만 써요.</p>
            ) : null}
            <p className="sub">{REMAINDER_NOTE}</p>
            <p className="sub">{SCOPE_NOTE}</p>
          </>
        ) : (
          <p className="sub">아직 승인된 분배 비율이 없어요. 기본 방식으로 계산해요.</p>
        )}
      </Section>

      {staff && approved ? (
        <Section title="시트 근거" id="ratio-evidence" meta="총무·승인자에게만 보여요">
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
          {conflicts > 0 ? (
            <p className="sub">시트 글과 입력 칸이 다른 곳이 {conflicts}군데 있어요. 입력 칸 값을 따랐어요.</p>
          ) : null}
        </Section>
      ) : null}

      {!staff ? (
        <Section title="내 분배 결과" id="ratio-results" meta="반영된 것만">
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
        </Section>
      ) : null}

      {staff && sheet ? (
        <Section title="시트 기본값" id="ratio-sheet-default" meta={sheet.version != null ? `버전 ${sheet.version}` : "작업 서버 정책"}>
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
        </Section>
      ) : staff ? (
        <p className="sub" id="ratio-sheet-default-none">시트 기본값이 아직 없어요. 작업 서버에도 정책 파일이 없어요.</p>
      ) : null}

      {staff ? (
        <Section title="검토 중인 초안" id="ratio-draft" meta={draft ? `버전 ${draft.version}` : ""}>
          {draft ? (
            <>
              <p className="sub">
                {METHOD_LABEL[draft.method] || draft.method} <StatusLabel status="승인 대기" />
              </p>
              <DataTable
                id="ratio-draft-table"
                columns={[
                  { key: "label", label: "비율" },
                  { key: "pct", label: "퍼센트", align: "end", render: (row) => pctText(row.pct) },
                ]}
                rows={draft.ratios.map((row) => ({ label: nameOf(row), pct: row.pct }))}
              />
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
            </>
          ) : (
            <p className="sub">검토 중인 초안이 없어요.</p>
          )}
        </Section>
      ) : null}

      {staff && role === "operator" && approved ? (
        <Section title="비율 조정 초안" id="ratio-new">
          <form data-refusal-form method="post" action={`/g/${guild}/ratio`} className="ratio-form">
            <input type="hidden" name="role" value={role} />
            <input type="hidden" name="action" value="propose" />
            {approved.ratios.map((row) =>
              row.adjustable ? (
                <Field key={row.key} label={`${nameOf(row)} (%)`}>
                  <input type="number" name={`pct_${row.key}`} min="0" max="100" step="1" defaultValue={sheetPct(row.key) ?? row.pct ?? 0} />
                </Field>
              ) : (
                <p key={row.key} className="sub">
                  {nameOf(row)}: {pctText(row.pct)} (시트 기준 그대로)
                </p>
              ),
            )}
            <Field label="메모(선택)">
              <input type="text" name="note" maxLength={200} />
            </Field>
            <p className="sub">합계는 100%여야 해요. 다른 승인자가 승인하고 작업 서버에 반영된 뒤 계산에 적용돼요.</p>
            <PrimaryButton type="submit">초안을 만들어요</PrimaryButton>
          </form>
        </Section>
      ) : null}

      {staff ? (
        <Section title="금액 미리 보기" id="ratio-preview">
          <form method="get" action={`/g/${guild}`}>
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
        </Section>
      ) : null}

      {staff ? (
        <Section title="이력" id="ratio-history">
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
        </Section>
      ) : null}
    </div>
  );
}
