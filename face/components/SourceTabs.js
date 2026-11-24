"use client";

import { useEffect, useState } from "react";

import styles from "./IntakeScreen.module.css";

const AREA_LABEL = {
  guild: "길드관리",
  bank: "은행관리",
  memo: "기타메모",
  source: "원본 보기",
};

const ROLE_LABEL = {
  input: "입력",
  result: "검산",
  ledger: "원장",
  none: "무관",
};

function roleQuery() {
  if (typeof window === "undefined") return "";
  return new URLSearchParams(window.location.search).get("role") || "";
}

function CellView({ cell }) {
  if (cell?.f) {
    return (
      <span>
        {cell.f} <span className={styles.chip}>수식</span>
      </span>
    );
  }
  return <span>{cell?.v ?? ""}</span>;
}

export function SourceTabs({ guild, tabs: initialTabs = [] }) {
  const [tabs, setTabs] = useState(initialTabs);
  const [current, setCurrent] = useState(null);

  useEffect(() => {
    const role = roleQuery();
    const url = `/g/${guild}/intake?view=source${role ? `&role=${encodeURIComponent(role)}` : ""}`;
    fetch(url, { credentials: "same-origin" })
      .then((res) => res.json())
      .then((body) => {
        if (body?.ok && (body.tabs || []).length) setTabs(body.tabs);
      })
      .catch(() => {});
  }, [guild]);

  async function openTab(tab) {
    const role = roleQuery();
    const url = `/g/${guild}/intake?view=tab&tab_id=${tab.id}${role ? `&role=${encodeURIComponent(role)}` : ""}`;
    const res = await fetch(url, { credentials: "same-origin" });
    const body = await res.json();
    if (body?.ok) setCurrent(body.tab);
  }

  return (
    <div id="source-sheets" className={styles.wrap}>
      {tabs.length ? (
        <ul className={styles.tabList}>
          {tabs.map((tab) => (
            <li key={tab.id} className={styles.tabRow}>
              <button type="button" className="text-button" onClick={() => openTab(tab)}>
                {tab.tabName}
              </button>
              <span className={styles.chip}>{AREA_LABEL[tab.area] || tab.area}</span>
              {tab.calcRole ? (
                <span className={styles.roleChip}>{ROLE_LABEL[tab.calcRole] || tab.calcRole}</span>
              ) : null}
            </li>
          ))}
        </ul>
      ) : (
        <p className="sub">열린 시트가 아직 없어요.</p>
      )}
      {current ? (
        <div id="source-grid" className={styles.gridBox}>
          <table>
            <tbody>
              {(current.cells || []).map((row, rowIndex) => (
                <tr key={rowIndex}>
                  {(row || []).map((cell, colIndex) => (
                    <td key={colIndex}>
                      <CellView cell={cell} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}
