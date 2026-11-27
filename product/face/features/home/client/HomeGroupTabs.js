"use client";

import { useState } from "react";

const DEFAULT_GROUP = "bank";

export function HomeGroupTabs({ tabs, children }) {
  const [active, setActive] = useState(DEFAULT_GROUP);

  function onKeyDown(event) {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    event.preventDefault();
    const index = tabs.findIndex((tab) => tab.id === active);
    const delta = event.key === "ArrowRight" ? 1 : -1;
    const next = tabs[(index + delta + tabs.length) % tabs.length];
    setActive(next.id);
    document.getElementById(next.tabId)?.focus();
  }

  return (
    <div className="home-board">
      <div
        className="home-group-tabs"
        role="tablist"
        aria-label="내 현황"
        onKeyDown={onKeyDown}
      >
        {tabs.map((tab) => {
          const selected = tab.id === active;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              id={tab.tabId}
              className="home-group-tab"
              aria-selected={selected}
              aria-controls={tab.panelId}
              tabIndex={selected ? 0 : -1}
              onClick={() => setActive(tab.id)}
            >
              {tab.label}
            </button>
          );
        })}
      </div>
      <div id="my-chips" className="home-activity" data-home-active={active}>
        {children}
      </div>
    </div>
  );
}
