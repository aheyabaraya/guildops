"use client";

import { useState } from "react";
import { GAMES, ROSTER, faceHref } from "../lib/fixture";

const BASE = [
  ["", "대시보드"],
  ["week", "이번 주"],
  ["bank", "은행"],
  ["roster", "명단"],
  ["contribution", "기여"],
];

const LIVE = [
  ["guild", "길드"],
  ["bank", "은행"],
  ["week", "자기 현황"],
  ["memo", "메모"],
];

export function Sidebar({ guild, role, active, tab, people, live }) {
  const [query, setQuery] = useState("");
  const needle = query.trim();
  const base = live ? LIVE : BASE;
  const links = !live && role === "operator" ? [["tonight", "오늘 보탐"], ...base] : [...base];
  const games = GAMES.filter((game) => !needle || game.label.includes(needle));
  const source = people || ROSTER;
  const listed = source.filter((row) => !needle || row.name.includes(needle));

  function current(id) {
    if (active === "tonight" || active === "connect") return id === "tonight";
    if (tab) return id === tab;
    return id === "";
  }

  return (
    <aside className={live ? "sidebar live-side" : "sidebar"} id="app-sidebar">
      <nav>
        {links.map(([id, label]) => (
          <a key={label} href={faceHref(guild, role, id)} aria-current={current(id) ? "page" : undefined}>
            {label}
          </a>
        ))}
      </nav>
      {live ? null : (
        <input
          className="side-search"
          type="search"
          placeholder="이름으로 찾아요"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      )}
      {live ? <p className="side-label">길드 이동</p> : <p className="side-label">길드</p>}
      <div className={live ? "side-switch" : undefined}>
        {games.map((game) => (
          <a key={game.id} href={faceHref(game.id, role)} aria-current={game.id === guild ? "page" : undefined}>
            {game.label}
          </a>
        ))}
      </div>
      {live ? null : (
        <>
          <p className="side-label">구성원</p>
          {listed.length ? (
            listed.map((row) => (
              <p className="person" key={row.id}>
                {row.name}
              </p>
            ))
          ) : (
            <p className="person">아직 없어요</p>
          )}
        </>
      )}
    </aside>
  );
}
