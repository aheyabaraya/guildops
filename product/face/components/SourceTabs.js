"use client";

import { useEffect, useState } from "react";

import { memberSourceNote, sourceListMode } from "../lib/binding/blocks.js";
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

function publicSourceGrid(tab) {
  if (!tab) return null;
  return {
    id: tab.id,
    tabName: tab.tabName ?? tab.name,
    area: tab.area,
    calcRole: tab.calcRole ?? tab.calc_role,
    cells: Array.isArray(tab.cells) ? tab.cells : [],
  };
}

// bindingTabs: the confirmed binding's tabs (lib/binding/blocks.js bindingSourceTabs) with where each is drawn,
// [{tab, kind, places: [{label, href, here}]}]. Shown only when the guild has no intake tabs (011).
// memberScope (D96): null for staff; for a member, bindingTabs are only the tabs holding their own rows.
export function SourceTabs({ guild, tabs: initialTabs = [], bindingTabs = [], memberScope = null }) {
  const [tabs, setTabs] = useState(() => publicSourceTabs(initialTabs));
  const [current, setCurrent] = useState(null);

  useEffect(() => {
    const role = roleQuery();
    const url = `/g/${guild}/intake?view=source${role ? `&role=${encodeURIComponent(role)}` : ""}`;
    fetch(url, { credentials: "same-origin" })
      .then((res) => res.json())
      .then((body) => {
        const next = publicSourceTabs(body?.ok ? body.tabs : []);
        if (next.length) setTabs(next);
      })
      .catch(() => {});
  }, [guild]);

  async function openTab(tab) {
    const role = roleQuery();
    const url = `/g/${guild}/intake?view=tab&tab_id=${tab.id}${role ? `&role=${encodeURIComponent(role)}` : ""}`;
    const res = await fetch(url, { credentials: "same-origin" });
    const body = await res.json();
    if (body?.ok) setCurrent(publicSourceGrid(body.tab));
  }

  const mode = sourceListMode(tabs, bindingTabs, memberScope);
  return (
    <div id="source-sheets" className={styles.wrap}>
      {mode === "member_note" ? (
        <p className="sub bound-member-note" id="source-member-note">{memberSourceNote(memberScope, 0)}</p>
      ) : mode === "binding" || mode === "member" ? (
        <>
          <p className={mode === "member" ? "sub bound-member-note" : "sub"} id={mode === "member" ? "source-member-note" : "source-binding-note"}>
            {mode === "member"
              ? memberSourceNote(memberScope, bindingTabs.length)
              : "확정한 시트의 탭이에요. 표는 이 탭을 쓰는 화면에 그려져요."}
          </p>
          <ul className={styles.tabList} id="source-binding-tabs">
            {bindingTabs.map((row) => (
              <li key={row.tab} className={styles.tabRow} data-kind={row.kind}>
                <strong>{row.tab}</strong>
                {row.kind === "source_only" ? <span className={styles.chip}>원본 보기만</span> : null}
                {(row.places || []).map((place) =>
                  place.here ? (
                    <span key={place.label} className={styles.chip}>아래 표</span>
                  ) : (
                    <a key={place.label} className={styles.chip} href={place.href}>
                      {place.label}
                    </a>
                  ),
                )}
              </li>
            ))}
          </ul>
        </>
      ) : mode === "intake" ? (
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
        <div id="source-grid" className={styles.gridBox} tabIndex={0} aria-label="원본 칸">
          {current.tabName ? <p className="sub">{current.tabName}</p> : null}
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
