"use client";

import { createElement, useMemo, useState } from "react";

import { characterLabel } from "../../lib/member-link.js";

// Above this many characters the select gets a search box (min 2026-12-02: "search when long").
export const PICKER_SEARCH_FROM = 12;

// 059: one roster character with no owner, or "나중에 연결" (none). Only the operator picks; nothing is matched by name.
export function CharacterPicker({ characters, name = "character_id", label = "연결할 캐릭터", emptyLabel = "나중에 연결", required = false }) {
  const rows = Array.isArray(characters) ? characters : [];
  const [query, setQuery] = useState("");
  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return q ? rows.filter((row) => row.name.toLowerCase().includes(q)) : rows;
  }, [rows, query]);
  const search =
    rows.length > PICKER_SEARCH_FROM
      ? createElement(
          "label",
          { className: "picker-search" },
          "이름으로 찾기",
          createElement("input", {
            type: "search",
            value: query,
            onChange: (event) => setQuery(event.target.value),
            placeholder: "이름 일부",
            "data-picker-search": "1",
          }),
        )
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
        { name, defaultValue: "", required, "data-character-select": "1" },
        createElement("option", { value: "" }, emptyLabel),
        shown.map((row) => createElement("option", { key: row.characterId, value: row.characterId }, characterLabel(row))),
      ),
    ),
  );
}
