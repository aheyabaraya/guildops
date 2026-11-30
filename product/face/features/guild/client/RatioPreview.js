"use client";

import { useState } from "react";

import { DataTable } from "../../../components/ui/DataTable";
import { amountsByRatio } from "../../../lib/ratio/shares.js";

// 금액 미리 보기. The amount stays in this form, in the browser: it is never put in the address or sent anywhere.
// Pure arithmetic of lib/ratio/shares.js on the ratio rows the page already has; it approves nothing.
export function RatioPreview({ nowRows, nextRows, nowNote, nextNote }) {
  const [text, setText] = useState("");
  const budget = /^\d{1,12}$/.test(text) ? text : "";
  const hasRows = (nowRows || []).length > 0 || (nextRows || []).length > 0;
  const now = budget && nowRows?.length ? amountsByRatio(budget, nowRows) : null;
  const next = budget && nextRows?.length ? amountsByRatio(budget, nextRows) : null;
  const keys = [...new Map([...(nowRows || []), ...(nextRows || [])].map((row) => [row.key, row.label])).entries()];
  const amountOf = (result, key) => result?.rows.find((row) => row.key === key)?.amount ?? "—";
  return (
    <form className="ratio-preview-form" id="ratio-preview-form" onSubmit={(event) => event.preventDefault()} autoComplete="off">
      <label className="ui-field">
        미리 볼 금액(정수)
        <input type="text" name="preview_amount" inputMode="numeric" value={text} onChange={(event) => setText(event.target.value.trim())} />
      </label>
      {text && !budget ? <p className="sub" role="status">0 이상의 정수로 적어 주세요.</p> : null}
      {budget && hasRows ? (
        <DataTable
          id="ratio-preview-table"
          columns={[
            { key: "label", label: "비율" },
            { key: "now", label: "지금", align: "end" },
            { key: "next", label: "초안", align: "end" },
          ]}
          rows={[
            ...keys.map(([key, label]) => ({ label, now: amountOf(now, key), next: next ? amountOf(next, key) : amountOf(now, key) })),
            { label: "길드 잔여", now: now?.residue ?? "—", next: next?.residue ?? now?.residue ?? "—" },
          ]}
        />
      ) : (
        <p className="sub">
          {hasRows
            ? "금액을 적으면 지금 비율과 초안 비율의 결과를 나란히 보여요. 승인 전 금액이에요."
            : "비율 줄이 없는 방식이에요. 금액은 보상 초안에서 참여 인원(또는 전투력)으로 나눠요."}
        </p>
      )}
      {nowNote ? <p className="sub">{nowNote}</p> : null}
      {nextNote ? <p className="sub">{nextNote}</p> : null}
    </form>
  );
}
