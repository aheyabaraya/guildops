"use client";

import { useMemo, useState } from "react";

import { attendRate, combatText } from "../../../lib/display";

function powerScore(power) {
  return power == null ? -1 : Number(power);
}

function attendScore(row) {
  if (!row.attend_of) return -1;
  return row.attend_n / row.attend_of;
}

export function RosterTable({ rows, sort: initialSort }) {
  const [sort, setSort] = useState(initialSort || "");
  const ordered = useMemo(() => {
    const copy = rows.slice();
    if (sort === "attend") copy.sort((a, b) => attendScore(b) - attendScore(a));
    else if (sort === "power") copy.sort((a, b) => powerScore(b.power) - powerScore(a.power));
    return copy;
  }, [rows, sort]);
  return (
    <>
      <nav className="tabs" id="sort-nav">
        <button type="button" onClick={() => setSort("power")} aria-current={sort === "power" ? "true" : undefined}>
          투력순
        </button>
        <button type="button" onClick={() => setSort("attend")} aria-current={sort === "attend" ? "true" : undefined}>
          참여율순
        </button>
      </nav>
      <div className="tablewrap">
        <table id="roster-table">
          <thead>
            <tr>
              <th>캐릭터</th>
              <th>클래스·역할</th>
              <th>전투력</th>
              <th>기간 출석</th>
            </tr>
          </thead>
          <tbody>
            {ordered.map((row) => (
              <tr key={row.character_id}>
                <td>{row.name}</td>
                <td>{row.class || "—"}</td>
                <td>{combatText({ value: row.power })}</td>
                <td>{attendRate(row.attend_n, row.attend_of)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
