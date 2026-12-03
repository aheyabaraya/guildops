"use client";

import { useEffect, useRef, useState } from "react";

import { PrimaryButton } from "../../../components/ui/Button";
import {
  DONE_TEXT,
  LOST_TEXT,
  POLL_LIMIT_MS,
  POLL_MS,
  SERVER_APPLIED_TEXT,
  STILL_OPEN_TEXT,
  elapsedText,
  forgetSent,
  rememberSent,
  sendApprove,
  sentRecently,
  stateOutcome,
} from "../../../lib/ratio/approve-flow.js";

// 「적용해요」 (D95: the operator applies ratios alone; QA 2026-12-01 #4 progress). The press shows "적용 중이에요 · 큰
// 시트는 1–2분 걸려요 · N초" and blocks a second press; the answer (applied, or refused with the reason) shows here
// without a reload. A lost answer, or a page loaded while this tab's press is on its way or after the work server
// already applied the waiting draft, reads the state again (GET ?view=state) instead of offering the button as if
// nothing happened. `children` are the reviewed ratio fields (none when a draft is left from a failed press). Without
// JavaScript the form posts as before. No data-refusal-form: this handler takes the submit, the page-wide lock leaves it.
function storage() {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

export function RatioApply({ guild, role, draftId = null, approvedVersion = null, appliedOnServer = false, formId, className, note, submitLabel, children }) {
  const [phase, setPhase] = useState(appliedOnServer ? "checking" : "idle"); // idle | applying | checking | open | done | failed
  const [message, setMessage] = useState(appliedOnServer ? SERVER_APPLIED_TEXT : "");
  const [startedAt, setStartedAt] = useState(0);
  const [now, setNow] = useState(0);
  const busy = useRef(false);
  const serverApplied = useRef(Boolean(appliedOnServer));
  const sentKey = draftId ?? "new";
  const watch = { draftId, approvedVersion };
  const action = `/g/${guild}/ratio`;
  const resultHref = `/g/${guild}?role=${encodeURIComponent(role)}&area=guild&tab=ratio&notice=ratio-applied`;

  function arrive(text, href) {
    forgetSent(storage());
    setPhase("done");
    setMessage(text);
    window.location.assign(href || resultHref);
  }

  async function poll(from) {
    while (Date.now() - from < POLL_LIMIT_MS) {
      let state = null;
      try {
        const res = await fetch(`${action}?view=state&role=${encodeURIComponent(role)}`, { credentials: "same-origin", cache: "no-store" });
        state = res.ok ? await res.json() : null;
      } catch {
        state = null;
      }
      const outcome = stateOutcome(state, watch);
      if (outcome === "applied") return arrive(DONE_TEXT, resultHref);
      if (outcome === "server_applied") {
        serverApplied.current = true;
        setMessage(SERVER_APPLIED_TEXT);
      }
      await new Promise((resolve) => setTimeout(resolve, POLL_MS));
    }
    busy.current = false;
    setPhase("open");
    setMessage(serverApplied.current ? STILL_OPEN_TEXT : "아직 적용되지 않았어요. 다시 눌러 주세요.");
  }

  useEffect(() => {
    // A page loaded mid-way: this tab pressed a moment ago, or the work server already applied the waiting draft.
    if (appliedOnServer || sentRecently(storage(), sentKey)) {
      busy.current = true;
      setStartedAt(Date.now());
      setPhase("checking");
      if (!appliedOnServer) setMessage(LOST_TEXT);
      poll(Date.now());
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sentKey]);

  useEffect(() => {
    if (phase !== "applying" && phase !== "checking") return undefined;
    setNow(Date.now());
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [phase]);

  async function onSubmit(event) {
    event.preventDefault();
    if (busy.current) return; // a second press while the first is on its way is not sent
    busy.current = true;
    const body = new FormData(event.currentTarget);
    rememberSent(storage(), sentKey);
    setStartedAt(Date.now());
    setPhase("applying");
    setMessage("");
    let out;
    try {
      out = await sendApprove({ fetch: (...args) => window.fetch(...args), url: action, body });
    } catch {
      out = { kind: "lost", timeout: false }; // whatever broke here, the server state decides
    }
    if (out.kind === "done") return arrive(out.notice, out.location);
    if (out.kind === "refused") {
      forgetSent(storage());
      busy.current = false;
      setPhase("failed");
      setMessage(out.message);
      return;
    }
    setPhase("checking");
    setMessage(LOST_TEXT);
    poll(Date.now());
  }

  const waiting = phase === "applying" || phase === "checking";
  const seconds = startedAt && now ? Math.max(0, Math.floor((now - startedAt) / 1000)) : 0;
  const status = phase === "applying" ? elapsedText(now - startedAt) : waiting && startedAt ? `${message.replace(/\.$/, "")} · ${seconds}초` : message;
  const label = phase === "open" && serverApplied.current ? "적용 기록 마치기" : submitLabel || "적용해요";
  return (
    <form method="post" action={action} onSubmit={onSubmit} id={formId || "ratio-apply-form"} className={className} aria-busy={waiting ? "true" : undefined}>
      <input type="hidden" name="role" value={role} />
      <input type="hidden" name="action" value="apply" />
      {children}
      <div className="ratio-action-row">
        {note ? <p className="sub">{note}</p> : null}
        {phase === "done" ? null : (
          <PrimaryButton type="submit" disabled={waiting} aria-disabled={waiting ? "true" : undefined}>
            {phase === "applying" ? "적용 중…" : phase === "checking" ? "확인 중…" : label}
          </PrimaryButton>
        )}
      </div>
      <p
        className={phase === "failed" ? "sub ratio-approve-status ratio-approve-failed" : "sub ratio-approve-status"}
        id="ratio-approve-status"
        role={phase === "failed" ? "alert" : "status"}
        aria-live="polite"
        hidden={!status}
      >
        {status}
      </p>
    </form>
  );
}
