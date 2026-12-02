"use client";

import { useEffect, useState } from "react";

import { memberSourceNote, screenLabel, sourceListMode } from "../lib/binding/blocks.js";
import { gridFromIntakeCells, parseSourceHash, sourceHash } from "../features/guild/sheet-grid.js";
import { SheetGrid } from "./SheetGrid";
import styles from "./SourceTabs.module.css";

const AREA_LABEL = {
  guild: "길드관리",
  bank: "은행관리",
  memo: "기타메모",
  source: "원본 보기",
};

function roleQuery() {
  if (typeof window === "undefined") return "";
  return new URLSearchParams(window.location.search).get("role") || "";
}

function publicSourceTabs(tabs) {
  return (tabs || [])
    .map((tab) => ({
      id: tab.id ?? tab.tab_id,
      tabName: tab.tabName ?? tab.name,
      area: tab.area,
      calcRole: tab.calcRole ?? tab.calc_role,
    }))
    .filter((tab) => tab.id != null && tab.tabName);
}

function usedBy(grid) {
  if (grid.sourceOnly) return "원본 보기만";
  const labels = (grid.screens || []).map((screen) => screenLabel(screen).split(" › ").pop()).filter(Boolean);
  return labels.length ? `→ ${labels.join(", ")}에 쓰임` : "";
}

function TabPick({ items, current, onPick }) {
  return (
    <div className={styles.tabs} role="tablist" aria-label="시트 탭" id="source-tab-list">
      {items.map((item) => (
        <button
          key={item.key}
          type="button"
          role="tab"
          className={styles.tab}
          aria-selected={item.key === current ? "true" : "false"}
          data-sheet={item.key}
          onClick={() => onPick(item)}
        >
          <b>{item.name}</b>
          {item.sub ? <small>{item.sub}</small> : null}
        </button>
      ))}
    </div>
  );
}

// 원본 보기 (UI redesign 2026-12-03 P0-2): pick a tab, see it as one sheet grid. The grids come from the page's own
// confirmed-binding read (features/guild/sheet-grid.js); a member's grids hold only their own rows (D96).
// The old intake tabs (011) still open through `?view=tab` and draw on the same grid.
// 「원본에서 보기」 links from the other screens open this one at a cell: `#sheet=<tab>&range=C2`.
export function SourceTabs({ guild, tabs: initialTabs = [], grids = [], memberScope = null, intakeHref = "" }) {
  const [tabs, setTabs] = useState(() => publicSourceTabs(initialTabs));
  const [intakeGrid, setIntakeGrid] = useState(null);
  const [current, setCurrent] = useState(() => grids[0]?.tab || "");
  const [target, setTarget] = useState("");

  useEffect(() => {
    if (grids.length) return undefined;
    const role = roleQuery();
    const url = `/g/${guild}/intake?view=source${role ? `&role=${encodeURIComponent(role)}` : ""}`;
    let alive = true;
    fetch(url, { credentials: "same-origin" })
      .then((res) => res.json())
      .then((body) => {
        const next = publicSourceTabs(body?.ok ? body.tabs : []);
        if (alive && next.length) setTabs(next);
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [guild, grids.length]);

  useEffect(() => {
    function fromHash() {
      const { sheet, range } = parseSourceHash(window.location.hash);
      if (sheet && grids.some((grid) => grid.tab === sheet)) {
        setCurrent(sheet);
        setTarget(range);
      }
    }
    fromHash();
    window.addEventListener("hashchange", fromHash);
    return () => window.removeEventListener("hashchange", fromHash);
  }, [grids]);

  useEffect(() => {
    if (!target) return;
    const cell = document.querySelector('#source-grid [data-target="true"]');
    if (cell && typeof cell.scrollIntoView === "function") cell.scrollIntoView({ block: "center", inline: "center" });
  }, [current, target]);

  async function openIntakeTab(tab) {
    const role = roleQuery();
    const url = `/g/${guild}/intake?view=tab&tab_id=${tab.id}${role ? `&role=${encodeURIComponent(role)}` : ""}`;
    const res = await fetch(url, { credentials: "same-origin" });
    const body = await res.json();
    if (body?.ok && body.tab) setIntakeGrid(gridFromIntakeCells(body.tab.tabName ?? body.tab.name, body.tab.cells));
  }

  function pick(item) {
    setCurrent(item.key);
    setTarget("");
    if (typeof window !== "undefined" && window.history?.replaceState) {
      window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}${sourceHash(item.key)}`);
    }
  }

  const mode = grids.length ? "grid" : sourceListMode(tabs, [], memberScope);
  const kept = memberScope?.hiddenScreens?.length ? "다른 길드원 줄만 있거나 잠정 계산인 표는 운영진만 봐요." : "";

  if (mode === "grid") {
    const shown = grids.find((grid) => grid.tab === current) || grids[0];
    return (
      <div id="source-sheets" className={styles.wrap}>
        {memberScope && kept ? <p className={styles.note} id="source-member-note">{kept}</p> : null}
        <div className={styles.split}>
          <TabPick
            items={grids.map((grid) => ({ key: grid.tab, name: grid.tab, sub: usedBy(grid) }))}
            current={shown.tab}
            onPick={pick}
          />
          <div className={styles.pane} role="tabpanel" aria-label={shown.tab}>
            {shown.sourceOnly ? (
              <p className={styles.note}>이 탭은 화면 계산에 쓰지 않아 칸을 가져오지 않았어요. 칸은 원본 시트에서 봐요.</p>
            ) : shown.empty ? (
              <p className={styles.note}>{memberScope ? "이 탭에는 내 줄이 없어요." : "이 탭에서 보여 줄 칸이 없어요."}</p>
            ) : (
              <SheetGrid grid={shown} target={shown.tab === current ? target : ""} />
            )}
          </div>
        </div>
      </div>
    );
  }

  if (mode === "intake") {
    return (
      <div id="source-sheets" className={styles.wrap}>
        <div className={styles.split}>
          <TabPick
            items={tabs.map((tab) => ({ key: String(tab.id), name: tab.tabName, sub: AREA_LABEL[tab.area] || tab.area || "", tab }))}
            current={intakeGrid ? String(tabs.find((tab) => tab.tabName === intakeGrid.tab)?.id ?? "") : ""}
            onPick={(item) => openIntakeTab(item.tab)}
          />
          <div className={styles.pane}>
            {intakeGrid ? <SheetGrid grid={intakeGrid} /> : <p className={styles.note}>탭을 고르면 칸을 보여 줘요.</p>}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div id="source-sheets" className={styles.wrap}>
      {memberScope ? (
        <p className={styles.note} id="source-member-note">{memberSourceNote(memberScope, 0)}</p>
      ) : (
        <div className={styles.empty} id="source-empty">
          <p>아직 넣은 시트가 없어요.</p>
          {intakeHref ? (
            <a className="btn" href={intakeHref}>
              시트 넣기
            </a>
          ) : null}
        </div>
      )}
    </div>
  );
}
