// G2 (QA 2026-11-30 run 4): the first press showed nothing while the request was on its way, so the tester
// pressed again and the same auction opened twice. These run the shipped submit handler (the one RefusalGuard
// mounts on the guild page) against small fake forms: a button that stays enabled, a second request sent while
// the first is pending, or a lock that never lifts after a refusal all fail here.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { PENDING_LABEL, createSubmitHandler, isPending, lockForm, unlockAll, unlockForm } from "./submit-lock.js";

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

function harness({ refusal = (status) => status === 403 || status === 400 } = {}) {
  const calls = [];
  const pending = [];
  const messages = [];
  const navigated = [];
  const scheduled = [];
  const onSubmit = createSubmitHandler({
    fetch: (url, init) => {
      calls.push({ url, init });
      const next = deferred();
      pending.push(next);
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
    schedule: (fn) => scheduled.push(fn),
    location: { href: "http://localhost:3481/g/g-zeus?area=bid", pathname: "/g/g-zeus" },
  });
  return { onSubmit, calls, pending, messages, navigated, scheduled };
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

test("the guild page's guard mounts this handler on every submit", () => {
  const source = readFileSync(new URL("../features/shell/RefusalGuard.js", import.meta.url), "utf8");
  assert.match(source, /createSubmitHandler\(/);
  assert.match(source, /document\.addEventListener\("submit", onSubmit\)/);
  assert.match(source, /unlockAll\(document\)/);
  const page = readFileSync(new URL("../app/g/[guild]/page.js", import.meta.url), "utf8");
  assert.match(page, /<RefusalGuard \/>/);
});
