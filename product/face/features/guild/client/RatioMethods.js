"use client";

import { useState } from "react";

import { Field } from "../../../components/ui";
import { previewHead, previewSplit, rowName } from "../ratio-preview.js";
import css from "../ratio.module.css";
import { RatioPreview } from "./RatioPreview";

function usesWeights(method, pair) {
  return method === "sheet_formula" || (method === "sheet" && Boolean(pair));
}

function shortName(row, fallback) {
  if (row?.role === "participation") return "참여";
  if (row?.role === "power") return "전투력";
  return row?.label || fallback;
}

export function RatioMethods({
  cards = [],
  pair = null,
  fields = [],
  people = [],
  peopleBasis = "none",
  sheetRows = [],
  editable = false,
  member = false,
  defaultBudget = "10000",
  initialMethod,
  children,
}) {
  const startMethod = initialMethod || cards.find((card) => card.chosen)?.key || cards[0]?.key || "equal_split";
  const [method, setMethod] = useState(startMethod);
  const [w, setW] = useState(pair ? Number(pair.a.value) || 0 : 50);
  const [budget, setBudget] = useState(defaultBudget);
  const weighted = usesWeights(method, pair);
  const livePair = pair ? { a: { ...pair.a, value: w }, b: { ...pair.b, value: 100 - w } } : null;
  const result = previewSplit({ method, budget, people, pair: livePair, sheetRows });
  const head = previewHead({ budget, people, basis: peopleBasis });
  const pairKeys = pair ? new Set([pair.a.key, pair.b.key]) : new Set();
  const extra = (fields || []).filter((row) => !pairKeys.has(row.key));

  const preview = <RatioPreview budget={budget} onBudgetChange={setBudget} head={head} result={result} />;

  if (!editable) {
    return (
      <div className={css.card} data-member={member ? "yes" : undefined}>
        {preview}
      </div>
    );
  }

  return (
    <>
      <div className={css.card} id="ratio-new">
        {cards.length ? (
          <fieldset className={css.methods} id="ratio-methods">
            <legend className={css.srOnly}>분배 방식</legend>
            {cards.map((card) => {
              const value = card.value;
              const chosen = method === (value || card.key);
              return (
                <label key={card.key} className={css.method} data-method={card.key} data-chosen={chosen ? "yes" : "no"}>
                  {value ? (
                    <input
                      type="radio"
                      name="ratio_method"
                      value={value}
                      checked={chosen}
                      onChange={() => setMethod(value)}
                    />
                  ) : null}
                  <strong>{card.label}</strong>
                  <span className={css.methodNote}>{card.note}</span>
                </label>
              );
            })}
          </fieldset>
        ) : null}
        {weighted && pair ? (
          <div className={css.weight}>
            <input
              type="range"
              id="ratio-weight"
              name={`pct_${pair.a.key}`}
              min="0"
              max="100"
              step="1"
              value={w}
              aria-label={`${pair.a.label} %`}
              onChange={(event) => setW(Number(event.target.value))}
            />
            <input type="hidden" name={`pct_${pair.b.key}`} value={100 - w} />
            <output htmlFor="ratio-weight">
              {shortName(pair.a, pair.a.label)} {w} · {shortName(pair.b, pair.b.label)} {100 - w}
            </output>
          </div>
        ) : null}
        {extra.length ? (
          <ul className={css.fields} id="ratio-fields">
            {extra.map((row) => (
              <li key={row.key} data-editable={row.editable ? "yes" : "no"} title={row.why || undefined}>
                {row.editable ? (
                  <Field label={`${rowName(row)} (%)`}>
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
                    <strong>{rowName(row)}</strong> {row.derived ? "" : row.pct == null ? "" : `${row.pct}%`}
                  </p>
                )}
              </li>
            ))}
          </ul>
        ) : null}
        {children}
      </div>
      <div className={css.card}>{preview}</div>
    </>
  );
}
