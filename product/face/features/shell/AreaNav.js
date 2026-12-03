import Link from "next/link";
import { Suspense } from "react";

import { ROLE_LABEL } from "../../lib/fixture";
import { AREAS, TODO_AREAS, faceHref, menuFor, recordEntriesFor } from "../../lib/query";
import { TodoBadge } from "./TodoBadge";
import s from "./shell.module.css";

// D110 (P1-1): the menu is the four areas, one 「할 일」 for staff and one 「＋ 기록하기」 for the operator (menuFor).
// 입찰 has no entry (내 현황 and 기록하기 › 입찰 열기 open it), 길드 규칙 none until it opens.
const to = (guild, state, area) => faceHref(guild, { ...state, area, tab: "", sort: "" });

// 「＋ 기록하기」: one button that opens the four ways to put something in (operator only).
export function RecordMenu({ guild, role, state, id = "record-menu", className = "" }) {
  const entries = recordEntriesFor(role);
  if (!entries.length) return null;
  const current = entries.some(([area, , tab]) => area === state.area && (!tab || tab === state.tab));
  return (
    <details className={`${s.record} ${className}`.trim()} id={id} data-current={current ? "true" : undefined}>
      <summary>＋ 기록하기</summary>
      <div className={s.recordList}>
        {entries.map(([area, label, tab]) => (
          <Link
            key={area}
            href={faceHref(guild, { ...state, area, tab: tab || "", sort: "" })}
            data-nav="record"
            aria-current={state.area === area && (!tab || state.tab === tab) ? "page" : undefined}
          >
            {label}
          </Link>
        ))}
      </div>
    </details>
  );
}

export function AreaNav({ guild, role, state, gameLabel, character, pendingRuns = null, candidates = null, live = false }) {
  const menu = menuFor(role);
  return (
    <nav className="area-nav" id="area-nav">
      <Link className="brand" href="/" data-nav="home">
        GuildOps
      </Link>
      <p className="nav-identity">
        <span className="nav-identity-k">길드</span>
        <b>{gameLabel}</b>
      </p>
      {/* nav-extra: hidden in the phone tab bar; there 기록하기 sits at the top of 할 일. */}
      <RecordMenu guild={guild} role={role} state={state} className="nav-extra" />
      {menu.todo ? (
        <Link
          className={`nav-main ${s.todo}`}
          id="nav-todo"
          href={to(guild, state, menu.todo[0])}
          data-nav="area"
          aria-current={TODO_AREAS.has(state.area) ? "page" : undefined}
        >
          <span>
            할 일
            <Suspense fallback={null}>
              <TodoBadge guild={guild} role={role} pendingRuns={pendingRuns} candidates={candidates} live={live} />
            </Suspense>
          </span>
        </Link>
      ) : null}
      {menu.main.map(([id]) => (
        <Link
          key={id}
          className="nav-main"
          href={to(guild, state, id)}
          data-nav="area"
          aria-current={state.area === id ? "page" : undefined}
        >
          <span className="nav-full">{AREAS[id].label}</span>
          <span className="nav-short">{AREAS[id].short}</span>
        </Link>
      ))}
      <div className="nav-account">
        <p className="nav-identity">
          <span className="nav-identity-k">내 캐릭터</span>
          <b>{character}</b>
        </p>
        <p className="nav-role">{ROLE_LABEL[role]}</p>
      </div>
    </nav>
  );
}
