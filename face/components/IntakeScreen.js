"use client";

import { useMemo, useState } from "react";

import styles from "./IntakeScreen.module.css";

const AREA_LABEL = {
  guild: "길드관리",
  bank: "은행관리",
  memo: "기타메모",
  source: "원본 보기",
  unplaced: "자리 없음",
};

const ROLE_LABEL = {
  input: "입력",
  result: "검산",
  ledger: "원장",
  none: "무관",
};

const GROUPS = [
  {
    id: "calc-used",
    title: "계산에 쓰는 시트",
    pick: (tab) => tab.calcRole === "input" || tab.calcRole === "ledger",
  },
  {
    id: "calc-result",
    title: "계산 결과 시트 (검산)",
    pick: (tab) => tab.calcRole === "result",
  },
  {
    id: "calc-unused",
    title: "계산과 무관한 시트",
    pick: (tab) => tab.calcRole !== "input" && tab.calcRole !== "ledger" && tab.calcRole !== "result",
  },
];

function evidenceLine(tab) {
  const parts = [];
  const feeds = tab.feeds || [];
  if (feeds.length) parts.push(`${feeds[0]}이 이 탭을 읽어요`);
  const formulaCells = tab.formulaCells ?? tab.formula_cells ?? 0;
  if (formulaCells) parts.push(`수식 ${formulaCells}칸`);
  const nameEv = (tab.evidence || []).find((item) => String(item).startsWith("name:"));
  if (nameEv) parts.push(`이름: ${String(nameEv).slice(5)}`);
  return parts.join(" · ");
}

function hasConflict(tab) {
  return (tab.flags || []).includes("name_conflict");
}

function roleQuery() {
  if (typeof window === "undefined") return "";
  return new URLSearchParams(window.location.search).get("role") || "";
}

async function readJson(res) {
  const text = await res.text();
  try {
    return { status: res.status, body: JSON.parse(text) };
  } catch {
    return { status: res.status, body: { ok: false, error: text } };
  }
}

export function IntakeScreen({ guild, role }) {
  const [preview, setPreview] = useState(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const unplaced = preview?.unplacedCount || 0;

  const actionUrl = useMemo(() => `/g/${guild}/intake`, [guild]);

  async function send(form) {
    form.set("role", role || roleQuery());
    setBusy(true);
    try {
      const res = await fetch(actionUrl, { method: "POST", body: form, credentials: "same-origin" });
      return readJson(res);
    } finally {
      setBusy(false);
    }
  }

  async function onUpload(event) {
    event.preventDefault();
    const file = event.target.file?.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.set("file", file);
    const { status, body } = await send(form);
    if (!body?.ok) {
      setNotice(body?.code || "올리지 못했어요.");
      return;
    }
    setNotice("");
    setPreview(body.preview);
  }

  async function onPlace(tabIndex, area) {
    if (!preview) return;
    const form = new FormData();
    form.set("action", "place");
    form.set("intake_id", preview.id);
    form.set("tab_index", String(tabIndex));
    form.set("area", area);
    const { body } = await send(form);
    if (!body?.ok) {
      setNotice(body?.code || "자리를 바꾸지 못했어요.");
      return;
    }
    setPreview(body.preview);
  }

  async function onCommit() {
    if (!preview || unplaced > 0) return;
    const form = new FormData();
    form.set("action", "commit");
    form.set("intake_id", preview.id);
    const { body } = await send(form);
    if (!body?.ok) {
      setNotice(body?.code || "넣지 못했어요.");
      return;
    }
    setPreview(body.preview);
    setNotice("넣었어요.");
  }

  async function onRoster(id, accept) {
    const form = new FormData();
    form.set("action", "decide");
    form.set("proposal_id", String(id));
    form.set("accept", accept ? "1" : "0");
    const { body } = await send(form);
    if (!body?.ok) {
      setNotice(body?.code || "명단을 바꾸지 못했어요.");
      return;
    }
    if (preview) {
      setPreview({
        ...preview,
        roster: (preview.roster || []).map((row) =>
          row.id === id
            ? { ...row, status: accept ? "accepted" : "rejected", characterId: body.characterId || null }
            : row,
        ),
      });
    }
  }

  async function onTemplate() {
    const form = new FormData();
    form.set("action", "template");
    const { body } = await send(form);
    if (!body?.ok) {
      setNotice(body?.code || "틀을 만들지 못했어요.");
      return;
    }
    const next = new URL(`/g/${guild}`, window.location.origin);
    if (role) next.searchParams.set("role", role);
    window.location.assign(next.toString());
  }

  return (
    <section id="connect" className={`card ${styles.wrap}`}>
      <h1>시트 넣기</h1>
      <p className={styles.help}>올리면 탭을 모두 읽어요. 원본 칸은 바꾸지 않아요.</p>
      <form className={styles.fileRow} onSubmit={onUpload}>
        <label>
          xlsx 파일
          <input id="intake-file" type="file" name="file" accept=".xlsx" />
        </label>
        <button className="btn" type="submit" disabled={busy}>
          올려요
        </button>
      </form>
      <p
        id="unplaced-count"
        className={`${styles.counter} ${unplaced > 0 ? styles.counterWarn : ""}`}
      >{`자리 없는 탭 ${unplaced}개`}</p>
      {notice ? (
        <p id="intake-notice" className={styles.notice}>
          {notice}
        </p>
      ) : null}
      <div id="intake-tabs">
        {GROUPS.map((group) => {
          const tabs = (preview?.tabs || []).filter(group.pick);
          return (
            <section key={group.id} className={styles.group}>
              <h2 id={group.id} className={styles.groupTitle}>
                {group.title}
              </h2>
              {preview && tabs.length ? (
                <ul className={styles.tabList}>
                  {tabs.map((tab) => (
                    <li
                      key={tab.tabIndex}
                      className={`${styles.tabRow} ${tab.area === "unplaced" ? styles.tabRowUnplaced : ""}`}
                      data-calc-role={tab.calcRole || "none"}
                    >
                      <span className={styles.tabName}>{tab.tabName}</span>
                      <span className={styles.chip}>{AREA_LABEL[tab.area] || AREA_LABEL[tab.proposedArea]}</span>
                      <span className={styles.roleChip}>{ROLE_LABEL[tab.calcRole] || tab.calcRole}</span>
                      <select
                        className={styles.select}
                        value={tab.area === "unplaced" ? "" : tab.area}
                        onChange={(event) => onPlace(tab.tabIndex, event.target.value)}
                        aria-label={`${tab.tabName} 자리`}
                      >
                        <option value="" disabled>
                          자리를 골라 주세요
                        </option>
                        <option value="guild">길드관리</option>
                        <option value="bank">은행관리</option>
                        <option value="memo">기타메모</option>
                        <option value="source">원본 보기</option>
                      </select>
                      {evidenceLine(tab) ? <p className={styles.evidence}>{evidenceLine(tab)}</p> : null}
                      {hasConflict(tab) ? (
                        <p className={styles.conflict}>이름은 메모인데 계산에 쓰여요</p>
                      ) : null}
                      {tab.truncated ? <p className={styles.hint}>이 탭은 앞에서 잘랐어요</p> : null}
                      {tab.area === "unplaced" ? <p className={styles.hint}>자리를 골라 주세요</p> : null}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="sub">이 묶음에 시트가 없어요.</p>
              )}
            </section>
          );
        })}
      </div>
      <div className={styles.actions}>
        <button
          id="intake-commit"
          className="btn"
          type="button"
          disabled={busy || !preview || unplaced > 0}
          onClick={onCommit}
        >
          넣어요
        </button>
        <button id="intake-template" className="btn" type="button" disabled={busy} onClick={onTemplate}>
          기본 틀로 시작해요
        </button>
      </div>
      {preview?.roster?.length ? (
        <section id="intake-roster" className={styles.roster}>
          <h2>명단에 넣을 이름</h2>
          <ul className={styles.rosterList}>
            {preview.roster.map((row) => (
              <li key={row.id} className={styles.rosterRow}>
                <span>{row.name}</span>
                <span>{row.status}</span>
                {row.status === "proposed" ? (
                  <span>
                    <button type="button" className="btn" onClick={() => onRoster(row.id, true)}>
                      추가해요
                    </button>{" "}
                    <button type="button" className="btn" onClick={() => onRoster(row.id, false)}>
                      빼요
                    </button>
                  </span>
                ) : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </section>
  );
}
