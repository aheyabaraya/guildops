"use client";

import { Children, useState } from "react";

import css from "../Bank.module.css";

export function Fold({ children, limit = 5 }) {
  const items = Children.toArray(children);
  const [open, setOpen] = useState(false);
  const extra = items.length - limit;
  const folded = extra > 0 && !open;
  return (
    <div className={css.body}>
      <div className={css.items} data-folded={folded ? "true" : undefined}>
        {items}
      </div>
      {extra > 0 ? (
        <button type="button" className={css.more} aria-expanded={open} onClick={() => setOpen((value) => !value)}>
          {open ? "접기" : `더 보기 (${extra})`}
        </button>
      ) : null}
    </div>
  );
}
