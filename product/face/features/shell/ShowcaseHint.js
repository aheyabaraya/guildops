"use client";

import { useEffect, useState } from "react";

import s from "./ShowcaseBanner.module.css";
import { SHOWCASE_HINT_STEPS, dismissHint, hintVisible } from "./showcase-hint.js";

function readStorage() {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

export function ShowcaseHint({ role }) {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    setOpen(hintVisible({ pathname: window.location.pathname, storage: readStorage() }));
  }, []);
  if (!open) return null;
  return (
    <div className={s.hint} id="showcase-hint" role="status">
      <ol className={s.steps}>
        {SHOWCASE_HINT_STEPS.map((step) => (
          <li key={step.role} className={s.step} aria-current={step.role === role ? "step" : undefined}>
            {step.mark} {step.text}
          </li>
        ))}
      </ol>
      <button
        className={`btn ghost ${s.hintClose}`}
        type="button"
        aria-label="안내 닫기"
        onClick={() => {
          dismissHint(readStorage());
          setOpen(false);
        }}
      >
        닫기
      </button>
    </div>
  );
}
