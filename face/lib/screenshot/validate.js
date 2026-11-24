const KINDS = new Set(["participation", "loot", "combat_power", "unknown"]);
const CONFIDENCE = new Set(["sure", "unsure"]);

function asInt(value, min) {
  if (value == null || value === "") return null;
  const n = Number(value);
  if (!Number.isInteger(n) || n < min) return null;
  return n;
}

function asText(value) {
  if (value == null) return "";
  return String(value);
}

export function validateRow(row, { grades, categories, rosterNames }) {
  const gradeSet = new Set(grades || []);
  const categorySet = new Set(categories || []);
  const roster = new Set(rosterNames || []);
  let itemGrade = row?.item_grade == null || row.item_grade === "" ? null : String(row.item_grade);
  let itemCategory = row?.item_category == null || row.item_category === "" ? null : String(row.item_category);
  let nameGuess = row?.name_guess == null || row.name_guess === "" ? null : String(row.name_guess);
  let confidence = CONFIDENCE.has(row?.confidence) ? row.confidence : "unsure";
  if (itemGrade && !gradeSet.has(itemGrade)) {
    itemGrade = null;
    confidence = "unsure";
  }
  if (itemCategory && !categorySet.has(itemCategory)) {
    itemCategory = null;
    confidence = "unsure";
  }
  if (nameGuess && !roster.has(nameGuess)) {
    nameGuess = null;
  }
  return {
    text: asText(row?.text),
    name_guess: nameGuess,
    item_grade: itemGrade,
    item_category: itemCategory,
    quantity: asInt(row?.quantity, 1),
    combat_power: asInt(row?.combat_power, 0),
    confidence,
  };
}

export function validateOutput(raw, { profile, rosterNames }) {
  const grades = (profile?.item_grades || []).map((row) => row.name);
  const categories = (profile?.item_categories || []).map((row) => row.name);
  const kind = KINDS.has(raw?.kind) ? raw.kind : "unknown";
  const rows = Array.isArray(raw?.rows)
    ? raw.rows.map((row) => validateRow(row, { grades, categories, rosterNames }))
    : [];
  return {
    kind,
    game: profile?.game || "",
    boss_guess: raw?.boss_guess == null || raw.boss_guess === "" ? null : String(raw.boss_guess),
    rows,
  };
}

export function fakeReadResult({ kindHint, rosterNames, game }) {
  const name = Array.isArray(rosterNames) && rosterNames[0] ? String(rosterNames[0]) : "synthetic-alpha";
  const slug = game || "zeus";
  if (kindHint === "loot") {
    return {
      kind: "loot",
      game: slug,
      boss_guess: "synthetic-boss",
      rows: [
        {
          text: "synthetic-ring",
          name_guess: name,
          item_grade: "영웅",
          item_category: "장신구",
          quantity: 1,
          combat_power: null,
          confidence: "sure",
        },
      ],
    };
  }
  if (kindHint === "combat_power") {
    return {
      kind: "combat_power",
      game: slug,
      boss_guess: null,
      rows: [
        {
          text: `${name} 150`,
          name_guess: name,
          item_grade: null,
          item_category: null,
          quantity: null,
          combat_power: 150,
          confidence: "sure",
        },
      ],
    };
  }
  return {
    kind: "participation",
    game: slug,
    boss_guess: null,
    rows: [
      {
        text: name,
        name_guess: name,
        item_grade: null,
        item_category: null,
        quantity: null,
        combat_power: null,
        confidence: "sure",
      },
    ],
  };
}
