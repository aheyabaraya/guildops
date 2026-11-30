// G2 (2026-11-30 run 4): one write = one request, and the button says so at once.
// Every POST form in the face goes through here (mounted once by features/shell/RefusalGuard.js):
//   - the first submit locks the form: aria-busy, every submit button disabled, the pressed one reads "처리 중…";
//   - a second submit while the first is in flight is dropped (no second request);
//   - data-refusal-form forms are sent with fetch: a refusal or a lost connection unlocks the form and shows the
//     reason; a success shows the notice at once and loads the result page once (see H3 below);
//   - plain forms submit natively; the lock stays until the browser leaves the page, the page is shown again
//     (pageshow, bfcache), a client-side route change, or NATIVE_FALLBACK_MS passes with the page still here.
// The server still refuses repeats on its own (SQL 045); this only stops the second click from being sent.
// Pure DOM calls, no React, so the shipped handler runs in node tests with small fake forms.

export const PENDING_LABEL = "처리 중…";

const SUBMIT_SELECTOR = 'button[type="submit"], button:not([type]), input[type="submit"]';

function submitButtons(form) {
  return Array.from(form.querySelectorAll(SUBMIT_SELECTOR));
}

export function isPending(form) {
  return Boolean(form?.dataset?.pending === "1");
}

function setLabel(button, text) {
  if (button.tagName === "INPUT") button.value = text;
  else button.textContent = text;
}

function labelOf(button) {
  return button.tagName === "INPUT" ? button.value : button.textContent;
}

// Visual lock. Kept apart from the pending flag because a native submit builds its entry list after the submit
// event, and a disabled submitter would drop its name/value (approve vs reject). Native forms call this a tick later.
export function showPending(form, submitter) {
  if (!isPending(form)) return;
  const pressed = submitter && form.contains?.(submitter) !== false ? submitter : submitButtons(form)[0] || null;
  for (const button of submitButtons(form)) {
    if (button.dataset.label == null) button.dataset.label = labelOf(button);
    if (button === pressed) {
      // Keep the width so the row does not jump when the label gets shorter or longer.
      const width = button.offsetWidth;
      if (width && button.style) button.style.minWidth = `${width}px`;
      setLabel(button, PENDING_LABEL);
    }
    button.disabled = true;
    button.setAttribute("aria-disabled", "true");
  }
}

// Returns false when this form already has a request in flight: the caller must drop the submit.
export function lockForm(form, submitter, { defer = false, schedule = (fn) => setTimeout(fn, 0) } = {}) {
  if (isPending(form)) return false;
  form.dataset.pending = "1";
  form.setAttribute("aria-busy", "true");
  if (defer) schedule(() => showPending(form, submitter));
  else showPending(form, submitter);
  return true;
}

export function unlockForm(form) {
  delete form.dataset.pending;
  form.removeAttribute("aria-busy");
  for (const button of submitButtons(form)) {
    if (button.dataset.label != null) {
      setLabel(button, button.dataset.label);
      delete button.dataset.label;
    }
    if (button.style) button.style.minWidth = "";
    button.disabled = false;
    button.removeAttribute("aria-disabled");
  }
}

function isPostForm(form) {
  return String(form.getAttribute("method") || "").toLowerCase() === "post";
}

// H3 (run 5, shot 113): the button stayed "처리 중…" and the result showed only after a manual refresh. The fetch
// followed the 303 and rendered the whole result page, then location.assign rendered it a second time; on the remote
// path (Vercel -> Supabase) that is two full renders before anything on screen changes, and if that navigation was slow,
// cancelled or blocked nothing ever unlocked. Now the fetch says who it is (SUBMIT_HEADER): the server answers with the
// result path and its notice instead of a redirect (lib/http.js redirectFace), the notice shows at once, the page goes
// there with one render, and if this page is still here after NAVIGATE_FALLBACK_MS the form unlocks and the notice
// keeps a link to the result. A request that never answers is cut off after REQUEST_TIMEOUT_MS and unlocks too.
export const SUBMIT_HEADER = "x-guildops-submit";
export const LOCATION_HEADER = "x-guildops-location";
export const NAVIGATE_FALLBACK_MS = 12000;
export const REQUEST_TIMEOUT_MS = 45000;
export const NATIVE_FALLBACK_MS = 30000;
export const DONE_FALLBACK_TEXT = "처리했어요.";
export const SLOW_TEXT = "응답이 너무 늦어 기다리지 않았어요. 처리됐는지 새로 고쳐 확인한 뒤 다시 눌러 주세요.";
export const FAILED_TEXT = "처리하지 못했어요. 새로 고쳐서 결과를 확인해 주세요.";

const defaultTimer = {
  set: (fn, ms) => setTimeout(fn, ms),
  clear: (id) => clearTimeout(id),
};

// Same-origin path only: the answer's location must stay on this site.
function samePath(value) {
  const text = String(value || "");
  return text.startsWith("/") && !text.startsWith("//") ? text : "";
}

// The document-level submit handler. deps: fetch, isRefusalStatus, refusalMessage, navigate(url), write(html),
// showMessage(text) (refusal modal), showDone(text, href) (result status line; href when the page did not move),
// makeBody(form, submitter), location (href, pathname), timer {set, clear}, schedule(fn).
// The returned handler has reset(): unlock every pending form and drop the fallback timers (page shown again,
// client-side route change).
export function createSubmitHandler(deps) {
  const timer = deps.timer || defaultTimer;
  const showDone = deps.showDone || (() => {});
  const waits = new Map(); // form -> fallback timer id

  function wait(form, ms, fn) {
    if (waits.has(form)) timer.clear(waits.get(form));
    waits.set(
      form,
      timer.set(() => {
        waits.delete(form);
        fn();
      }, ms),
    );
  }

  function arrive(form, url, notice) {
    deps.navigate(url);
    // Still here after the fallback: the navigation was slow, cancelled or blocked. Unlock and keep a link.
    wait(form, NAVIGATE_FALLBACK_MS, () => {
      unlockForm(form);
      showDone(notice || DONE_FALLBACK_TEXT, url);
    });
  }

  async function onSubmit(event) {
    const form = event.target;
    if (!form || typeof form.getAttribute !== "function" || !isPostForm(form)) return;
    const guarded = form.hasAttribute("data-refusal-form");
    if (isPending(form)) {
      // A second press while the first is still on its way: do not send it.
      event.preventDefault();
      return;
    }
    if (!guarded) {
      // Another client handler (photo drop, wizard step) already took this submit: leave it alone.
      if (event.defaultPrevented) return;
      lockForm(form, event.submitter || null, { defer: true, schedule: deps.schedule });
      // The browser leaves the page; if it is still here much later (stopped, failed), let the person press again.
      wait(form, NATIVE_FALLBACK_MS, () => unlockForm(form));
      return;
    }
    event.preventDefault();
    // Read the fields before the buttons are disabled so the pressed button's name/value is still sent.
    const body = deps.makeBody(form, event.submitter || undefined);
    lockForm(form, event.submitter || null);
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    const cutoff = controller ? timer.set(() => controller.abort(), REQUEST_TIMEOUT_MS) : null;
    let response;
    try {
      // form.action은 name="action" 입력칸에 가려지므로 속성 값을 읽는다(같은 출처 경로).
      const target = new URL(form.getAttribute("action") || deps.location.pathname, deps.location.href);
      response = await deps.fetch(target.href, {
        method: "POST",
        body,
        credentials: "same-origin",
        headers: { [SUBMIT_HEADER]: "1" },
        ...(controller ? { signal: controller.signal } : {}),
      });
    } catch (err) {
      unlockForm(form);
      deps.showMessage(err?.name === "AbortError" ? SLOW_TEXT : "연결이 끊겼어요. 입력은 그대로 두었어요. 다시 눌러 주세요.");
      return;
    } finally {
      if (cutoff != null) timer.clear(cutoff);
    }
    if (deps.isRefusalStatus(response.status)) {
      let text = "";
      try {
        text = await response.text();
      } catch {
        text = "";
      }
      unlockForm(form);
      deps.showMessage(deps.refusalMessage(text) || "이 요청은 처리하지 않았어요.");
      return;
    }
    const answered = samePath(response.headers?.get?.(LOCATION_HEADER));
    if (answered) {
      // Done on the server: say so now, then load the result page once.
      let notice = "";
      try {
        const data = await response.json();
        notice = typeof data?.notice === "string" ? data.notice : "";
      } catch {
        notice = "";
      }
      showDone(notice || DONE_FALLBACK_TEXT);
      arrive(form, new URL(answered, deps.location.href).href, notice);
      return;
    }
    if (response.redirected) {
      // A route that still redirects: the fetch already followed it; go there.
      arrive(form, response.url, "");
      return;
    }
    if (!response.ok) {
      unlockForm(form);
      deps.showMessage(FAILED_TEXT);
      return;
    }
    let text = "";
    try {
      text = await response.text();
    } catch {
      unlockForm(form);
      deps.showMessage("연결이 끊겼어요. 새로 고쳐서 결과를 확인해 주세요.");
      return;
    }
    deps.write(text);
  }

  onSubmit.reset = function reset(root) {
    for (const id of waits.values()) timer.clear(id);
    waits.clear();
    if (root) unlockAll(root);
  };
  return onSubmit;
}

// Mounts the handler on a page (RefusalGuard): submit on the document, and every time the page is shown again
// (back/forward cache, or a normal show) every pending form unlocks. Returns { reset, unmount }; reset() is also what a
// client-side route change calls.
export function mountSubmitLock(win, doc, deps) {
  const onSubmit = createSubmitHandler(deps);
  const reset = () => onSubmit.reset(doc);
  const onPageShow = () => reset();
  doc.addEventListener("submit", onSubmit);
  win.addEventListener("pageshow", onPageShow);
  return {
    onSubmit,
    reset,
    unmount() {
      doc.removeEventListener("submit", onSubmit);
      win.removeEventListener("pageshow", onPageShow);
      onSubmit.reset();
    },
  };
}

// Unlock every pending form under root (page shown again, route change, request failed).
export function unlockAll(root) {
  for (const form of Array.from(root.querySelectorAll('form[data-pending="1"]'))) unlockForm(form);
}
