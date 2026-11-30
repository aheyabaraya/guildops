// G2 (QA 2026-11-30 run 4): the first press showed nothing while the request was on its way, so the tester
// pressed again and the same auction opened twice. These run the shipped submit handler (the one RefusalGuard
// mounts on the guild page) against small fake forms: a button that stays enabled, a second request sent while
// the first is pending, or a lock that never lifts after a refusal all fail here.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { redirectFace } from "./http.js";
import {
  DONE_FALLBACK_TEXT,
  LOCATION_HEADER,
  NATIVE_FALLBACK_MS,
  NAVIGATE_FALLBACK_MS,
  PENDING_LABEL,
  REQUEST_TIMEOUT_MS,
  SLOW_TEXT,
  SUBMIT_HEADER,
  createSubmitHandler,
  isPending,
  lockForm,
  mountSubmitLock,
  unlockAll,
  unlockForm,
} from "./submit-lock.js";

class FakeNode {
  constructor(attrs = {}) {
    this.attrs = { ...attrs };
    this.dataset = {};
    this.style = {};
  }
  getAttribute(name) {
    return Object.prototype.hasOwnProperty.call(this.attrs, name) ? this.attrs[name] : null;
  }
  hasAttribute(name) {
    return Object.prototype.hasOwnProperty.call(this.attrs, name);
  }
  setAttribute(name, value) {
    this.attrs[name] = String(value);
  }
  removeAttribute(name) {
    delete this.attrs[name];
  }
}

class FakeButton extends FakeNode {
  constructor(label, attrs = { type: "submit" }) {
    super(attrs);
    this.tagName = "BUTTON";
    this.textContent = label;
    this.disabled = false;
    this.offsetWidth = 96;
  }
}

class FakeForm extends FakeNode {
  constructor({ guarded = true, buttons = [new FakeButton("입찰을 열어요")], action = "/g/g-zeus/auctions" } = {}) {
    super({ method: "post", action, ...(guarded ? { "data-refusal-form": "" } : {}) });
    this.buttons = buttons;
  }
  querySelectorAll() {
    return this.buttons;
  }
  contains(node) {
    return this.buttons.includes(node);
  }
}

function submitEvent(form, submitter = form.buttons[0]) {
  return {
    target: form,
    submitter,
    defaultPrevented: false,
    preventDefault() {
      this.defaultPrevented = true;
    },
  };
}

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((ok, fail) => {
    resolve = ok;
    reject = fail;
  });
  return { promise, resolve, reject };
}

class FakeTimers {
  constructor() {
    this.next = 1;
    this.live = new Map();
  }
  set(fn, ms) {
    const id = this.next++;
    this.live.set(id, { fn, ms });
    return id;
  }
  clear(id) {
    this.live.delete(id);
  }
  // Run every live timer of exactly this delay (the clock reached it).
  fire(ms) {
    for (const [id, item] of [...this.live]) {
      if (item.ms === ms) {
        this.live.delete(id);
        item.fn();
      }
    }
  }
  has(ms) {
    return [...this.live.values()].some((item) => item.ms === ms);
  }
}

function harness({ refusal = (status) => status === 403 || status === 400 } = {}) {
  const calls = [];
  const pending = [];
  const messages = [];
  const navigated = [];
  const scheduled = [];
  const done = [];
  const timers = new FakeTimers();
  const deps = {
    fetch: (url, init) => {
      calls.push({ url, init });
      const next = deferred();
      pending.push(next);
      // a real fetch rejects with AbortError when its signal aborts
      init?.signal?.addEventListener?.("abort", () => next.reject(Object.assign(new Error("aborted"), { name: "AbortError" })));
      return next.promise;
    },
    isRefusalStatus: refusal,
    refusalMessage: (html) => (/<p>(.*)<\/p>/.exec(html) || [])[1] || null,
    makeBody: (form, submitter) => ({ form, submitter: submitter?.textContent }),
    navigate: (url) => navigated.push(url),
    write: () => {
      throw new Error("write should not run in these cases");
    },
    showMessage: (text) => messages.push(text),
    showDone: (text, href) => done.push({ text, href: href || "" }),
    schedule: (fn) => scheduled.push(fn),
    timer: timers,
    location: { href: "http://localhost:3481/g/g-zeus?area=bid", pathname: "/g/g-zeus" },
  };
  const onSubmit = createSubmitHandler(deps);
  return { onSubmit, deps, calls, pending, messages, navigated, scheduled, done, timers };
}

// What the server sends the lock now (lib/http.js redirectFace with SUBMIT_HEADER): the path and the notice.
function answer(location, notice) {
  return {
    status: 200,
    ok: true,
    redirected: false,
    headers: { get: (name) => (name.toLowerCase() === LOCATION_HEADER ? location : null) },
    json: async () => ({ location, notice }),
  };
}

const flush = () => new Promise((resolve) => setImmediate(resolve));

test("a guarded press locks the button at once and a second press sends nothing", async () => {
  const h = harness();
  const form = new FakeForm();
  const [button] = form.buttons;
  const first = h.onSubmit(submitEvent(form));
  // While the request is on its way: disabled, says so, form busy.
  assert.equal(button.disabled, true, "the button must be disabled while the request is pending");
  assert.equal(button.textContent, PENDING_LABEL);
  assert.equal(form.getAttribute("aria-busy"), "true");
  assert.equal(isPending(form), true);
  assert.equal(button.style.minWidth, "96px", "the button keeps its width");
  const second = submitEvent(form);
  await h.onSubmit(second);
  assert.equal(second.defaultPrevented, true, "the second submit must be dropped");
  assert.equal(h.calls.length, 1, "only one request may leave while the first is pending");
  // The server answers with the redirect: go there, keep the lock until the page is replaced.
  h.pending[0].resolve({ status: 200, redirected: true, url: "http://localhost:3481/g/g-zeus?area=bid&notice=auction-opened" });
  await first;
  assert.deepEqual(h.navigated, ["http://localhost:3481/g/g-zeus?area=bid&notice=auction-opened"]);
  assert.equal(button.disabled, true);
  assert.equal(h.calls[0].url, "http://localhost:3481/g/g-zeus/auctions");
  assert.equal(h.calls[0].init.method, "POST");
});

test("a refusal unlocks the form, restores the label and shows the reason", async () => {
  const h = harness();
  const form = new FakeForm({ buttons: [new FakeButton("출금 요청")], action: "/g/g-zeus/withdrawals" });
  const [button] = form.buttons;
  const run = h.onSubmit(submitEvent(form));
  assert.equal(button.disabled, true);
  h.pending[0].resolve({ status: 403, redirected: false, text: async () => "<main id=\"denied\"><p>잔액보다 많이 요청할 수 없어요.</p></main>" });
  await run;
  assert.deepEqual(h.messages, ["잔액보다 많이 요청할 수 없어요."]);
  assert.equal(button.disabled, false);
  assert.equal(button.textContent, "출금 요청");
  assert.equal(form.getAttribute("aria-busy"), null);
  assert.equal(isPending(form), false);
  // After the refusal the same form can be sent again (one more request, not zero).
  const again = h.onSubmit(submitEvent(form));
  assert.equal(h.calls.length, 2);
  h.pending[1].resolve({ status: 200, redirected: true, url: "http://localhost:3481/g/g-zeus" });
  await again;
});

test("a lost connection unlocks the form and says the input was kept", async () => {
  const h = harness();
  const form = new FakeForm();
  const run = h.onSubmit(submitEvent(form));
  h.pending[0].reject(new TypeError("network"));
  await run;
  assert.equal(form.buttons[0].disabled, false);
  assert.match(h.messages[0], /연결이 끊겼어요/);
});

test("the pressed button's name and value are read before the buttons are disabled", async () => {
  const h = harness();
  const approve = new FakeButton("승인해요");
  const reject = new FakeButton("반려해요");
  const form = new FakeForm({ buttons: [approve, reject] });
  const run = h.onSubmit(submitEvent(form, reject));
  assert.equal(h.calls[0].init.body.submitter, "반려해요", "the body is built while the submitter still has its label");
  assert.equal(reject.textContent, PENDING_LABEL, "the pressed button shows the pending label");
  assert.equal(approve.textContent, "승인해요", "other buttons keep their label");
  assert.equal(approve.disabled, true, "other buttons are disabled too");
  h.pending[0].resolve({ status: 200, redirected: true, url: "http://localhost:3481/" });
  await run;
});

test("a plain form submits natively: locked at once, disabled a tick later, second press dropped", async () => {
  const h = harness();
  const form = new FakeForm({ guarded: false, buttons: [new FakeButton("이 시스템에 참석을 적어요")], action: "/g/g-zeus/tonight" });
  const [button] = form.buttons;
  const first = submitEvent(form);
  await h.onSubmit(first);
  assert.equal(first.defaultPrevented, false, "the browser sends the plain form itself");
  assert.equal(h.calls.length, 0);
  assert.equal(isPending(form), true);
  // The browser builds the form data after the submit event; the submitter must still be enabled then.
  assert.equal(button.disabled, false);
  assert.equal(h.scheduled.length, 1);
  h.scheduled[0]();
  assert.equal(button.disabled, true, "the button must be disabled while the page is leaving");
  assert.equal(button.textContent, PENDING_LABEL);
  const second = submitEvent(form);
  await h.onSubmit(second);
  assert.equal(second.defaultPrevented, true, "a second press on a plain form must not submit again");
});

test("a submit another client handler already took is left alone", async () => {
  const h = harness();
  const form = new FakeForm({ guarded: false });
  const event = submitEvent(form);
  event.preventDefault();
  await h.onSubmit(event);
  assert.equal(isPending(form), false);
  assert.equal(form.buttons[0].disabled, false);
});

test("non-POST forms are not touched", async () => {
  const h = harness();
  const form = new FakeForm({ guarded: false });
  form.attrs.method = "get";
  await h.onSubmit(submitEvent(form));
  assert.equal(isPending(form), false);
});

test("unlockAll lifts every pending form (page restored from the back/forward cache)", () => {
  const form = new FakeForm({ guarded: false });
  assert.equal(lockForm(form, form.buttons[0]), true);
  assert.equal(lockForm(form, form.buttons[0]), false, "a pending form cannot be locked twice");
  unlockAll({ querySelectorAll: () => [form] });
  assert.equal(isPending(form), false);
  assert.equal(form.buttons[0].disabled, false);
  unlockForm(form);
  assert.equal(form.buttons[0].textContent, "입찰을 열어요");
});

test("the guild page's guard mounts the shipped lock, resets it on route change and shows the result line", () => {
  const source = readFileSync(new URL("../features/shell/RefusalGuard.js", import.meta.url), "utf8");
  assert.match(source, /mountSubmitLock\(window, document,/);
  assert.match(source, /showDone:/);
  assert.match(source, /lock\.current\?\.reset\(\);\s*setDone\(null\);\s*\}, \[pathname, search\]\)/, "a client-side route change must reset the lock");
  assert.match(source, /mounted\.unmount\(\)/);
  assert.match(source, /role="status"/);
  const page = readFileSync(new URL("../app/g/[guild]/page.js", import.meta.url), "utf8");
  assert.match(page, /<RefusalGuard \/>/);
});

// --- H3 (run 5, shot 113): "처리 중…" stayed until a manual refresh. ---------------------------------------------

test("the fetch asks for the result path, shows the notice at once and loads the result page once", async () => {
  const h = harness();
  const form = new FakeForm({ buttons: [new FakeButton("처리함")], action: "/g/g-zeus/withdrawals" });
  const run = h.onSubmit(submitEvent(form));
  assert.equal(h.calls[0].init.headers[SUBMIT_HEADER], "1", "the server must know this is the lock's fetch");
  assert.ok(h.calls[0].init.signal, "the request can be cut off");
  h.pending[0].resolve(answer("/g/g-zeus?area=tasks&notice=withdraw-processed", "출금을 처리했어요."));
  await run;
  assert.deepEqual(h.done, [{ text: "출금을 처리했어요.", href: "" }], "the result must show before the next page arrives");
  assert.deepEqual(h.navigated, ["http://localhost:3481/g/g-zeus?area=tasks&notice=withdraw-processed"]);
  assert.equal(form.buttons[0].disabled, true, "still locked while the result page loads");
  assert.equal(h.timers.has(REQUEST_TIMEOUT_MS), false, "the request cut-off is cleared once it answered");
});

test("a navigation that never replaces the page unlocks the form and leaves a link to the result", async () => {
  const h = harness();
  const form = new FakeForm({ buttons: [new FakeButton("확인")], action: "/g/g-zeus/withdrawals" });
  const run = h.onSubmit(submitEvent(form));
  h.pending[0].resolve(answer("/g/g-zeus?area=approve&notice=withdraw-confirmed", "출금 처리를 확인했어요."));
  await run;
  assert.equal(isPending(form), true);
  h.timers.fire(NAVIGATE_FALLBACK_MS); // the page is still here (slow, cancelled or blocked navigation)
  assert.equal(isPending(form), false, "the lock must not outlive a navigation that did not happen");
  assert.equal(form.buttons[0].disabled, false);
  assert.equal(form.buttons[0].textContent, "확인");
  assert.deepEqual(h.done.at(-1), { text: "출금 처리를 확인했어요.", href: "http://localhost:3481/g/g-zeus?area=approve&notice=withdraw-confirmed" });
});

test("an old-style redirect still navigates and still falls back", async () => {
  const h = harness();
  const form = new FakeForm();
  const run = h.onSubmit(submitEvent(form));
  h.pending[0].resolve({ status: 200, ok: true, redirected: true, url: "http://localhost:3481/g/g-zeus?notice=auction-opened", headers: { get: () => null } });
  await run;
  assert.deepEqual(h.navigated, ["http://localhost:3481/g/g-zeus?notice=auction-opened"]);
  h.timers.fire(NAVIGATE_FALLBACK_MS);
  assert.equal(isPending(form), false);
  assert.equal(h.done.at(-1).text, DONE_FALLBACK_TEXT);
});

test("an answer path that leaves the site is not followed", async () => {
  const h = harness();
  const written = [];
  h.deps.write = (text) => written.push(text);
  const form = new FakeForm();
  const run = h.onSubmit(submitEvent(form));
  h.pending[0].resolve({ ...answer("//evil.example/x", "x"), text: async () => "<p>page</p>" });
  await run;
  assert.deepEqual(h.navigated, []);
  assert.deepEqual(written, ["<p>page</p>"]);
});

test("a server error unlocks the form and says so (no endless 처리 중…)", async () => {
  const h = harness();
  const form = new FakeForm();
  const run = h.onSubmit(submitEvent(form));
  h.pending[0].resolve({ status: 500, ok: false, redirected: false, headers: { get: () => null }, text: async () => "boom" });
  await run;
  assert.equal(isPending(form), false);
  assert.equal(form.buttons[0].disabled, false);
  assert.match(h.messages[0], /처리하지 못했어요/);
});

test("a request that never answers is cut off and unlocks", async () => {
  const h = harness();
  const form = new FakeForm();
  const run = h.onSubmit(submitEvent(form));
  assert.equal(h.timers.has(REQUEST_TIMEOUT_MS), true);
  h.timers.fire(REQUEST_TIMEOUT_MS);
  await run;
  assert.equal(isPending(form), false, "a hung request must not keep the lock");
  assert.deepEqual(h.messages, [SLOW_TEXT]);
});

test("a native submit whose page never leaves unlocks after the fallback", async () => {
  const h = harness();
  const form = new FakeForm({ guarded: false });
  await h.onSubmit(submitEvent(form));
  h.scheduled[0]();
  assert.equal(form.buttons[0].disabled, true);
  h.timers.fire(NATIVE_FALLBACK_MS);
  assert.equal(isPending(form), false);
  assert.equal(form.buttons[0].disabled, false);
});

class FakeTarget {
  constructor() {
    this.listeners = {};
  }
  addEventListener(type, fn) {
    (this.listeners[type] ||= []).push(fn);
  }
  removeEventListener(type, fn) {
    this.listeners[type] = (this.listeners[type] || []).filter((item) => item !== fn);
  }
  dispatch(type, event) {
    return Promise.all((this.listeners[type] || []).map((fn) => fn(event)));
  }
}

function mounted() {
  const h = harness();
  const win = new FakeTarget();
  const forms = [];
  const doc = new FakeTarget();
  doc.querySelectorAll = (selector) => (selector === 'form[data-pending="1"]' ? forms.filter((form) => isPending(form)) : []);
  const lock = mountSubmitLock(win, doc, { ...h.deps });
  return { h, win, doc, forms, lock };
}

test("pageshow unlocks every pending form, from the back/forward cache or not", async () => {
  for (const persisted of [true, false]) {
    const m = mounted();
    const form = new FakeForm();
    m.forms.push(form);
    const run = m.doc.dispatch("submit", submitEvent(form));
    m.h.pending[0].resolve(answer("/g/g-zeus?notice=auction-opened", "입찰을 열었어요."));
    await run;
    assert.equal(isPending(form), true);
    await m.win.dispatch("pageshow", { persisted });
    assert.equal(isPending(form), false, `pageshow (persisted=${persisted}) must unlock`);
    assert.equal(form.buttons[0].textContent, "입찰을 열어요");
    assert.equal(m.h.timers.has(NAVIGATE_FALLBACK_MS), false, "the old fallback must not fire on the shown page");
  }
});

test("a client-side route change resets the lock; unmount removes the listeners", async () => {
  const m = mounted();
  const form = new FakeForm({ guarded: false });
  m.forms.push(form);
  await m.doc.dispatch("submit", submitEvent(form));
  assert.equal(isPending(form), true);
  m.lock.reset();
  assert.equal(isPending(form), false);
  m.lock.unmount();
  assert.equal((m.doc.listeners.submit || []).length, 0);
  assert.equal((m.win.listeners.pageshow || []).length, 0);
});

test("redirectFace answers the lock's fetch with the path and the notice, and a plain form with the 303", async () => {
  const asked = new Request("http://127.0.0.1:3456/g/g-zeus/withdrawals", { method: "POST", headers: { [SUBMIT_HEADER]: "1" } });
  const res = redirectFace(asked, "g-zeus", { role: "operator", area: "tasks", notice: "withdraw-processed" });
  assert.equal(res.status, 200);
  const location = res.headers.get(LOCATION_HEADER);
  assert.equal(location, "/g/g-zeus?role=operator&area=tasks&notice=withdraw-processed");
  const data = await res.json();
  assert.equal(data.location, location);
  assert.match(data.notice, /출금을 처리했어요/);
  const plain = redirectFace(new Request("http://127.0.0.1:3456/g/g-zeus/withdrawals", { method: "POST" }), "g-zeus", { area: "tasks" });
  assert.equal(plain.status, 303);
  assert.equal(plain.headers.get("location"), "/g/g-zeus?area=tasks");
});
