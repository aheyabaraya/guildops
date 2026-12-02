"use client";

import { createElement, useMemo, useState } from "react";

import { characterLabel } from "../../lib/member-link.js";

// Above this many characters the select gets a search box (min 2026-12-02: "search when long").
export const PICKER_SEARCH_FROM = 12;

// 059: one roster character with no owner, or "나중에 연결" (none). Only the operator picks; nothing is matched by name.
// `selected`: a character the sheet opens with (명단's 「연결 안 됨」 → 초대, D98); empty is 나중에 연결.
export function CharacterPicker({ characters, name = "character_id", label = "연결할 캐릭터", emptyLabel = "나중에 연결", required = false, selected = "" }) {
  const rows = Array.isArray(characters) ? characters : [];
  const [query, setQuery] = useState("");
  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return q ? rows.filter((row) => row.name.toLowerCase().includes(q)) : rows;
  }, [rows, query]);
  const preset = rows.some((row) => String(row.characterId) === String(selected)) ? String(selected) : "";
  // P1-1 tidy: the search box sits right above the list it filters, with no second label ("이름 찾기" says it).
  const search =
    rows.length > PICKER_SEARCH_FROM
      ? createElement("input", {
          type: "search",
          className: "picker-search",
          value: query,
          onChange: (event) => setQuery(event.target.value),
          placeholder: "이름 찾기",
          "aria-label": "캐릭터 이름 찾기",
          "data-picker-search": "1",
        })
      : null;
  return createElement(
    "div",
    { className: "character-picker" },
    search,
    createElement(
      "label",
      null,
      label,
      createElement(
        "select",
        { name, defaultValue: preset, required, "data-character-select": "1" },
        createElement("option", { value: "" }, emptyLabel),
        shown.map((row) => createElement("option", { key: row.characterId, value: row.characterId }, characterLabel(row))),
      ),
    ),
  );
}
