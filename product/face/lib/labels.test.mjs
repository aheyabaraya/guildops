// QA 2026-11-30: member screens showed credit, withdrawal and lost. The one label map decides;
// these tests render the screens with raw database values and fail when an enum id reaches the text.
import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

register("../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const labels = await import("./labels.js");
const { HomeArea } = await import("../features/home/view.js");
const { entryKindLabel } = await import("./personal-bank.js");

const RAW_IDS = [
  ...Object.keys(labels.LEDGER_KIND_LABEL),
  ...Object.keys(labels.ITEM_STATUS_LABEL),
  ...Object.keys(labels.ROSTER_PROPOSAL_LABEL),
  "brand_new_kind",
];

function visibleText(html) {
  return html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");
}

function assertNoRawId(text) {
  for (const id of RAW_IDS) {
    assert.equal(new RegExp(`(^|[^A-Za-z_])${id}([^A-Za-z_]|$)`).test(text), false, `raw id "${id}" reached the screen: ${text}`);
  }
}

test("every known id has a Korean label and an unknown id reads 기타, never itself", () => {
  for (const [map, fn] of [
    [labels.LEDGER_KIND_LABEL, labels.ledgerKindLabel],
    [labels.ITEM_STATUS_LABEL, labels.itemStatusLabel],
    [labels.ROSTER_PROPOSAL_LABEL, labels.rosterProposalLabel],
  ]) {
    for (const id of Object.keys(map)) {
      assert.match(fn(id), /[가-힣]/, id);
      assert.notEqual(fn(id), id);
    }
  }
  assert.equal(labels.ledgerKindLabel("brand_new_kind"), "기타");
  assert.equal(labels.itemStatusLabel(undefined), "기타");
  assert.equal(labels.ledgerKindLabel("일 침공 몫"), "일 침공 몫");
  assert.equal(entryKindLabel("withdrawal"), "출금");
});

test("내 현황 with live-shaped rows prints Korean for ledger kinds and item states", () => {
  const data = {
    chips: { bank_minor: 56, share_minor: 66, attend_count: 5, open_bids: 1 },
    combat: { value: null },
    raids: [],
    items: ["open", "won", "lost", "drawn_lost", "brand_new_kind"].map((status, index) => ({
      auction_id: `a${index}`,
      item: `합성 아이템 ${index}`,
      status,
    })),
    bank_lines: ["credit", "withdrawal", "remainder", "adjustment", "opening", "brand_new_kind"].map((label, index) => ({
      date: "2026-11-30",
      label,
      amount_minor: index === 1 ? -10 : 33,
    })),
  };
  const html = renderToStaticMarkup(h(HomeArea, { guild: "g-zeus", state: {}, data, emptyFrame: false }));
  const text = visibleText(html);
  assertNoRawId(text);
  // P0-4: one ledger list; each line is date · name · state · amount.
  assert.match(text, /분배 반영됨 \+33/);
  assert.match(text, /출금 반영됨 \u221210/);
  assert.match(text, /낙찰 못 했어요/);
});

// Item 6: roster checkboxes carry the character name, never the id.
const { StaffRoster } = await import("../features/guild/participation.js");
const UUID = "dddddddd-0001-4000-8000-000000000001";

test("roster checkboxes are named by the character, and an id never becomes the name", () => {
  const people = [
    { id: UUID, name: "합성알파" },
    { id: "dddddddd-0002-4000-8000-000000000002", name: "dddddddd-0002-4000-8000-000000000002" },
    { id: "dddddddd-0003-4000-8000-000000000003", name: "" },
  ];
  const data = {
    summary: { events: 1 },
    candidates: [],
    rows: [
      {
        event_id: "e1",
        date: "2026-11-30",
        boss: "합성보스",
        content_kind: "boss",
        roster_status: "draft",
        attendees: 1,
        roster: [{ character_id: UUID, name: "합성알파" }],
      },
    ],
  };
  const html = renderToStaticMarkup(
    h(StaffRoster, { guild: "g-test", role: "operator", state: { period: "7d" }, data, people, periodLabel: "7일" }),
  );
  const boxes = [...html.matchAll(/<input[^>]*type="checkbox"[^>]*>/g)].map((match) => match[0]);
  assert.ok(boxes.length >= 2 * people.length, "the record form and the draft roster each list everyone");
  for (const box of boxes) {
    const name = /aria-label="([^"]*)"/.exec(box)?.[1];
    assert.ok(name, `checkbox without a name: ${box}`);
    assert.equal(/^[0-9a-f]{8}-[0-9a-f]{4}-/i.test(name), false, `checkbox named by an id: ${name}`);
  }
  assert.match(html, /aria-label="합성알파"/);
  assert.match(html, /aria-label="이름 없는 캐릭터"/);
});

test("every checkbox in the screens has an aria-label (source guard)", async () => {
  const { readdirSync, readFileSync, statSync } = await import("node:fs");
  const { join } = await import("node:path");
  const root = new URL("../", import.meta.url).pathname;
  const files = [];
  const walk = (dir) => {
    for (const entry of readdirSync(dir)) {
      if (entry === "node_modules" || entry === ".next") continue;
      const path = join(dir, entry);
      if (statSync(path).isDirectory()) walk(path);
      else if (/\.js$/.test(entry) && !/\.test\./.test(entry)) files.push(path);
    }
  };
  for (const dir of ["app", "components", "features"]) walk(join(root, dir));
  const bare = [];
  for (const file of files) {
    for (const match of readFileSync(file, "utf8").matchAll(/<input\b[^>]*?type="checkbox"[^>]*?\/?>/gs)) {
      if (!/aria-label=/.test(match[0])) bare.push(`${file.replace(root, "")}: ${match[0].replace(/\s+/g, " ").slice(0, 90)}`);
    }
  }
  assert.deepEqual(bare, []);
});
