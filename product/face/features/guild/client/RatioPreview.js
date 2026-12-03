"use client";

import { foldRows, moneyText } from "../ratio-preview.js";
import css from "../ratio.module.css";

// 미리보기 표시. The amount stays in this component, in the browser: it is never put in the address or sent anywhere.
// Enter must not submit a parent apply form, so the input calls preventDefault on Enter. No wrapping <form>.
export function RatioPreview({ budget, onBudgetChange, head, result }) {
  function onKeyDown(event) {
    if (event.key === "Enter") event.preventDefault();
  }
  const folded = result?.ok ? foldRows(result.rows) : { shown: [], rest: [] };
  const rowLi = (row) => (
    <li key={row.key} data-key={row.key}>
      <span>{row.label}</span>
      <span className={css.money}>{moneyText(row.amount)}</span>
    </li>
  );
  return (
    <div id="ratio-preview" className={css.preview}>
      <label className={css.amount}>
        미리 볼 보상
        <input
          type="text"
          inputMode="numeric"
          id="ratio-preview-amount"
          autoComplete="off"
          value={budget}
          onChange={(event) => onBudgetChange(event.target.value.trim())}
          onKeyDown={onKeyDown}
        />
      </label>
      {head ? <p className={css.head}>{head}</p> : null}
      {result?.ok === false ? (
        <p className="sub" role="status">
          {result.text}
        </p>
      ) : result?.ok ? (
        <>
          <ul id="ratio-preview-rows">
            {folded.shown.map(rowLi)}
            {folded.rest.length === 0 ? (
              <li data-key="residue">
                <span>길드 잔여</span>
                <span className={css.money}>{moneyText(result.residue)}</span>
              </li>
            ) : null}
          </ul>
          {folded.rest.length ? (
            <details className={css.more}>
              <summary>
                <span className={css.moreOpen}>더 보기 ({folded.rest.length})</span>
                <span className={css.moreClose}>접기</span>
              </summary>
              <ul>{folded.rest.map(rowLi)}</ul>
            </details>
          ) : null}
          {folded.rest.length ? (
            <p className={css.residue} data-key="residue">
              <span>길드 잔여</span>
              <span className={css.money}>{moneyText(result.residue)}</span>
            </p>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
