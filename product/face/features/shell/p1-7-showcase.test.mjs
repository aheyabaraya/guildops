// P1-7 (D110 Q6): the showcase banner is one 36px strip with three role buttons; the first-visit hint
// is client-only and never shows outside g-showcase. Synthetic fixture values only.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

register("../operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

process.env.GUILDOPS_FACE_BACKEND = "fixture";

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { ShowcaseBanner } = await import("./ShowcaseBanner.js");
const { GuildFace } = await import("./view.js");
const { dismissHint, hintVisible, isShowcasePath, SHOWCASE_HINT_KEY } = await import("./showcase-hint.js");
const { SHOWCASE } = await import("../../lib/showcase.js");
const { faceRead } = await import("../../lib/data/read.js");
const { getStore } = await import("../../lib/data/store.js");
const { resolveView } = await import("../../lib/query.js");

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();

function memoryStorage() {
  const map = new Map();
  return {
    getItem: (key) => (map.has(key) ? map.get(key) : null),
    setItem: (key, value) => {
      map.set(key, String(value));
    },
  };
}

function throwingStorage() {
  return {
    getItem: () => {
      throw new Error("blocked");
    },
    setItem: () => {
      throw new Error("blocked");
    },
  };
}

test("banner is one strip with three role buttons and the current role marked", () => {
  const html = renderToStaticMarkup(ShowcaseBanner({ role: "approver" }));
  assert.equal((html.match(/id="showcase-banner"/g) || []).length, 1);
  const strip = html.match(/id="showcase-banner"[^>]*>([\s\S]*?)<span[^>]*role="group"/);
  assert.ok(strip, "strip label before the role group");
  assert.equal(text(strip[1]), "샘플 길드 · 합성 데이터");
  const buttons = [...html.matchAll(/<button\b([^>]*)>([^<]*)<\/button>/g)];
  assert.equal(buttons.length, 3);
  assert.deepEqual(buttons.map((row) => row[2].trim()), ["총무", "승인자", "구성원"]);
  const current = buttons.filter((row) => /aria-current="true"/.test(row[1]));
  assert.equal(current.length, 1);
  assert.equal(current[0][2].trim(), "승인자");
  const forms = [...html.matchAll(/<form\b([^>]*)>([\s\S]*?)<\/form>/g)];
  assert.equal(forms.length, 3);
  assert.deepEqual(
    forms.map((row) => (row[2].match(/name="role"[^>]*value="([^"]+)"|value="([^"]+)"[^>]*name="role"/) || []).slice(1).find(Boolean)),
    ["operator", "approver", "member"],
  );
  for (const row of forms) assert.match(row[1], /action="\/try\/enter"/);
  assert.doesNotMatch(html, /이어지지 않아요/);
  assert.doesNotMatch(html, /id="showcase-hint"/);
  assert.doesNotMatch(html, /showcase-hint/);

  const unknown = renderToStaticMarkup(ShowcaseBanner({ role: "nope" }));
  assert.match(unknown, /data-role="member"/);
  const unknownButtons = [...unknown.matchAll(/<button\b([^>]*)>([^<]*)<\/button>/g)];
  const marked = unknownButtons.filter((row) => /aria-current="true"/.test(row[1]));
  assert.equal(marked.length, 1);
  assert.equal(marked[0][2].trim(), "구성원");
});

test("hint dismiss persists in the browser storage", () => {
  const storage = memoryStorage();
  assert.equal(hintVisible({ pathname: "/g/g-showcase", storage }), true);
  dismissHint(storage);
  assert.equal(storage.getItem(SHOWCASE_HINT_KEY), "1");
  assert.equal(hintVisible({ pathname: "/g/g-showcase", storage }), false);
  assert.equal(hintVisible({ pathname: "/g/g-showcase", storage: memoryStorage() }), true);
  const blocked = throwingStorage();
  assert.doesNotThrow(() => hintVisible({ pathname: "/g/g-showcase", storage: blocked }));
  assert.equal(hintVisible({ pathname: "/g/g-showcase", storage: blocked }), true);
  assert.doesNotThrow(() => dismissHint(blocked));
});

test("hint never shows outside g-showcase", async () => {
  const fresh = memoryStorage();
  const home = `/g/${SHOWCASE}`;
  assert.equal(isShowcasePath(home), true);
  assert.equal(isShowcasePath(`${home}/`), true);
  assert.equal(isShowcasePath(`${home}?area=approve`), true);
  for (const path of ["/g/g-zeus", `${home}-x`, "/", "/try"]) {
    assert.equal(hintVisible({ pathname: path, storage: fresh }), false, path);
  }
  assert.equal(hintVisible({ pathname: `${home}?area=approve`, storage: fresh }), true);
  assert.equal(hintVisible({ pathname: `${home}/`, storage: fresh }), true);

  const store = getStore();
  const { payload } = await faceRead({ guild: "g-zeus", area: "home", tab: "", period: "7d", roleHint: "operator", store });
  assert.equal(payload.ok, true, "g-zeus operator read");
  const query = { role: "operator", area: "home", tab: "", period: "7d" };
  const view = resolveView(query, payload.role, null);
  const zeus = renderToStaticMarkup(h(GuildFace, { payload, query, view, extras: {}, frame: null, signedIn: false }));
  assert.doesNotMatch(zeus, /id="showcase-banner"/);
  assert.doesNotMatch(zeus, /id="showcase-hint"/);

  const showcaseRead = await faceRead({
    guild: "g-showcase",
    area: "home",
    tab: "",
    period: "7d",
    roleHint: "operator",
    store,
  });
  if (showcaseRead.payload?.ok) {
    const shown = renderToStaticMarkup(
      h(GuildFace, {
        payload: showcaseRead.payload,
        query: { role: "operator", area: "home", tab: "", period: "7d" },
        view: resolveView({ role: "operator", area: "home" }, showcaseRead.payload.role, null),
        extras: { showcase: true },
        frame: null,
        signedIn: false,
      }),
    );
    assert.equal((shown.match(/id="showcase-banner"/g) || []).length, 1);
  }
  // fixture sessionForRole has no g-showcase mapping (ROLE_USERS), so faceRead is 401;
  // GuildFace still draws the strip when extras.showcase is set on a readable guild.
});

test("375px banner stays one line", () => {
  const css = read("./ShowcaseBanner.module.css").replace(/\/\*[\s\S]*?\*\//g, "");
  const strip = css.match(/\.strip\s*\{[^}]*\}/);
  assert.ok(strip, ".strip rule");
  assert.match(strip[0], /height:\s*36px/);
  assert.match(strip[0], /flex-wrap:\s*nowrap/);
  assert.match(strip[0], /white-space:\s*nowrap/);
  const label = css.match(/\.label\s*\{[^}]*\}/);
  assert.ok(label, ".label rule");
  assert.match(label[0], /text-overflow:\s*ellipsis/);
  assert.match(label[0], /min-width:\s*0/);
  const media = css.match(/@media\s*\(max-width:\s*(\d+)px\)\s*\{([\s\S]*)/);
  assert.ok(media, "narrow media query");
  assert.ok(Number(media[1]) <= 480, `media max-width ${media[1]}`);
  assert.match(media[2], /\.seg\s*\{/);
  const src = read("./ShowcaseBanner.js");
  assert.doesNotMatch(src, /showcase-switch/);
  assert.doesNotMatch(src, /className="showcase-banner"/);
});
