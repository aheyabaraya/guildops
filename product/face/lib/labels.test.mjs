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
  assert.match(text, /분배 \+33/);
  assert.match(text, /출금 -10/);
  assert.match(text, /낙찰 못 했어요/);
});
