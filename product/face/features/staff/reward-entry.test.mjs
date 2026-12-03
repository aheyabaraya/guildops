import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

register("../operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { renderToStaticMarkup } = await import("react-dom/server");
const { RaidArea } = await import("./view.js");
const { participantRowProps } = await import("./client/RaidWizard.js");
const { entryModeFrom } = await import("./client/RewardEntry.js");

async function raidHtml(extras = {}, env) {
  const saved = process.env.GUILDOPS_SCREENSHOT_BACKEND;
  if (env && Object.prototype.hasOwnProperty.call(env, "GUILDOPS_SCREENSHOT_BACKEND")) {
    if (env.GUILDOPS_SCREENSHOT_BACKEND == null) delete process.env.GUILDOPS_SCREENSHOT_BACKEND;
    else process.env.GUILDOPS_SCREENSHOT_BACKEND = env.GUILDOPS_SCREENSHOT_BACKEND;
  }
  try {
    const people = [{ id: "c1", name: "합성알파" }];
    const element = await RaidArea({ guild: "g-test", role: "operator", people, extras: { period: "7d", ...extras } });
    return renderToStaticMarkup(element);
  } finally {
    if (env && Object.prototype.hasOwnProperty.call(env, "GUILDOPS_SCREENSHOT_BACKEND")) {
      if (saved === undefined) delete process.env.GUILDOPS_SCREENSHOT_BACKEND;
      else process.env.GUILDOPS_SCREENSHOT_BACKEND = saved;
    }
  }
}

function hiddenOf(html, idOrClass) {
  const attr = idOrClass.startsWith("#")
    ? `id="${idOrClass.slice(1)}"`
    : `class="${idOrClass}"`;
  const at = html.indexOf(attr);
  if (at < 0) return null;
  const start = html.lastIndexOf("<", at);
  const tag = html.slice(start, html.indexOf(">", start) + 1);
  return /\shidden(=|\s|>)/.test(tag);
}

test("reward entry opens one way at a time", async () => {
  const html = await raidHtml();
  const photoHidden = hiddenOf(html, "#reward-entry-photo");
  const wrapAt = html.indexOf('class="reward-entry-manual-wrap"');
  assert.ok(wrapAt >= 0);
  const wrapTag = html.slice(html.lastIndexOf("<", wrapAt), html.indexOf(">", wrapAt) + 1);
  const manualHidden = /\shidden(=|\s|>)/.test(wrapTag);
  assert.equal(photoHidden, false);
  assert.equal(manualHidden, true);
});

test("read disabled opens the manual form", async () => {
  const html = await raidHtml({}, { GUILDOPS_SCREENSHOT_BACKEND: "off" });
  const photoHidden = hiddenOf(html, "#reward-entry-photo");
  const wrapAt = html.indexOf('class="reward-entry-manual-wrap"');
  const wrapTag = html.slice(html.lastIndexOf("<", wrapAt), html.indexOf(">", wrapAt) + 1);
  const manualHidden = /\shidden(=|\s|>)/.test(wrapTag);
  assert.equal(photoHidden, true);
  assert.equal(manualHidden, false);
});

test("result step draws only the result", async () => {
  const html = await raidHtml({
    notice: "draft-preview",
    splitPreview: {
      lines: [{ characterId: "c1", amount: 50, kind: "credit" }],
      remainder: 0,
    },
  });
  assert.equal(html.includes('id="reward-entry"'), false);
  assert.equal(html.includes('id="tonight"'), false);
  assert.equal(html.includes('id="raid-wizard"'), false);
  assert.match(html, /새 보상 등록/);
  assert.equal((html.match(/id="draft-note"/g) || []).length, 1);
  assert.ok((html.match(/계산됨 · 승인 전/g) || []).length <= 1);
  assert.equal((html.match(/은행 반영은 승인자가 해요/g) || []).length, 1);
});

test("wizard marks only rows that need a check", () => {
  assert.deepEqual(participantRowProps({ unknown: true }), { "data-unsure": "true", chip: "누구인지 몰라요" });
  assert.deepEqual(participantRowProps({ unknown: false, name: "synthetic-alpha" }), {});
});

test("entryModeFrom follows a pre-hydration radio and keeps the current mode when none is checked", () => {
  assert.equal(entryModeFrom("manual", "photo"), "manual");
  assert.equal(entryModeFrom("photo", "manual"), "photo");
  assert.equal(entryModeFrom(undefined, "photo"), "photo");
  assert.equal(entryModeFrom("", "manual"), "manual");
  assert.equal(entryModeFrom(null, "photo"), "photo");
});
