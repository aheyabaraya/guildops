"use client";

import { useEffect, useRef, useState } from "react";
import { rowFact } from "../lib/fixture";
import { closeOtherDialogs } from "./ui/dialogs";

export function ChatLauncher({
  action,
  role,
  area,
  tab,
  period,
  reply,
  defaultOpen,
  event: initialEvent,
  screenName,
}) {
  const [open, setOpen] = useState(Boolean(defaultOpen || initialEvent));
  const [event, setEvent] = useState(initialEvent || "");
  const [busy, setBusy] = useState(false);
  const dialogRef = useRef(null);
  const openerRef = useRef(null);

  useEffect(() => {
    function onRow(message) {
      openerRef.current = document.getElementById("chat-launcher");
      setEvent(message.detail?.event || "");
      setOpen(true);
    }
    window.addEventListener("guildops-row", onRow);
    return () => window.removeEventListener("guildops-row", onRow);
  }, []);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return undefined;
    function handleClose() {
      setOpen(false);
      setBusy(false);
      const opener = openerRef.current;
      if (opener && typeof opener.focus === "function") opener.focus();
      openerRef.current = null;
    }
    dialog.addEventListener("close", handleClose);
    return () => dialog.removeEventListener("close", handleClose);
  }, []);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open) {
      closeOtherDialogs(dialog);
      if (!dialog.open) dialog.showModal();
    } else if (dialog.open) {
      dialog.close();
    }
  }, [open]);

  const fact = rowFact(event);
  const screen = screenName || "이 화면";

  function toggle(click) {
    if (open) {
      dialogRef.current?.close();
      return;
    }
    openerRef.current = click.currentTarget;
    setOpen(true);
  }

  return (
    <>
      <button
        id="chat-launcher"
        className="chat-launcher"
        type="button"
        title="이 화면의 숫자가 어디서 왔는지 물어요"
        aria-haspopup="dialog"
        aria-controls="chat-panel"
        aria-expanded={open ? "true" : "false"}
        onClick={toggle}
      >
        왜 이 숫자예요?
      </button>
      <dialog
        id="chat-panel"
        ref={dialogRef}
        className={open ? "chat-panel open" : "chat-panel"}
        aria-labelledby="chat-title"
      >
        <div className="panel-head">
          <strong id="chat-title">질문</strong>
          <button className="close" type="button" onClick={() => dialogRef.current?.close()}>
            닫기
          </button>
        </div>
        <p className="chat-day">{`${screen} · 이번 주 칸`}</p>
        <p className="chat-note">이 질문은 칸에 있는 말만 답해요. 승인하거나 원장을 바꾸거나 신원을 합치지 않아요.</p>
        <p className="chat-note">예: 왜 이 숫자예요?</p>
        <div className="msgs">
          <p className="bubble-in">왜 이 숫자예요? 칸에 있는 말로 답해요.</p>
          {fact ? <p className="bubble-in">{fact}</p> : null}
          {reply ? null : <p className="chat-unverified">근거가 없는 값은 미확인이에요.</p>}
          <p id="chat-answer" className="bubble-out" aria-live="polite">
            {reply}
          </p>
        </div>
        <form
          id="chat-form"
          className="composer"
          method="post"
          action={action}
          aria-busy={busy ? "true" : "false"}
          onSubmit={() => setBusy(true)}
        >
          <input type="hidden" name="role" value={role} />
          <input type="hidden" name="area" value={area || ""} />
          <input type="hidden" name="tab" value={tab || ""} />
          <input type="hidden" name="period" value={period || ""} />
          <input type="hidden" name="event" value={event} />
          <input id="chat-question" name="question" type="text" placeholder="메시지를 적어요" autoComplete="off" />
          <button type="submit" aria-label="보내기">
            {busy ? "보내는 중" : "보내기"}
          </button>
        </form>
      </dialog>
    </>
  );
}
