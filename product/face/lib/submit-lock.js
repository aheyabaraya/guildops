// G2 (2026-11-30 run 4): one write = one request, and the button says so at once.
// Every POST form in the face goes through here (mounted once by features/shell/RefusalGuard.js):
//   - the first submit locks the form: aria-busy, every submit button disabled, the pressed one reads "처리 중…";
//   - a second submit while the first is in flight is dropped (no second request);
//   - data-refusal-form forms are sent with fetch: a refusal or a lost connection unlocks the form and shows the
//     reason; a redirect keeps the lock until the next page replaces this one;
//   - plain forms submit natively; the lock stays until the browser leaves the page (or comes back from bfcache).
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

// The document-level submit handler. deps: fetch, isRefusalStatus, refusalMessage, navigate(url), write(html),
// showMessage(text), makeBody(form, submitter), location (href, pathname).
export function createSubmitHandler(deps) {
  return async function onSubmit(event) {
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
      return;
    }
    event.preventDefault();
    // Read the fields before the buttons are disabled so the pressed button's name/value is still sent.
    const body = deps.makeBody(form, event.submitter || undefined);
    lockForm(form, event.submitter || null);
    let response;
    try {
      // form.action은 name="action" 입력칸에 가려지므로 속성 값을 읽는다(같은 출처 경로).
      const target = new URL(form.getAttribute("action") || deps.location.pathname, deps.location.href);
      response = await deps.fetch(target.href, { method: "POST", body, credentials: "same-origin" });
    } catch {
      unlockForm(form);
      deps.showMessage("연결이 끊겼어요. 입력은 그대로 두었어요. 다시 눌러 주세요.");
      return;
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
    if (response.redirected) {
      // Done on the server. Go to the result page at once; the button keeps saying "처리 중…" until it replaces us.
      deps.navigate(response.url);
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
  };
}

// Back/forward cache: a page restored after a native submit must not stay locked.
export function unlockAll(root) {
  for (const form of Array.from(root.querySelectorAll('form[data-pending="1"]'))) unlockForm(form);
}
