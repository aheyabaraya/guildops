"use client";

import { useEffect, useState } from "react";
import { rowFact } from "../lib/fixture";

export function ChatLauncher({ action, role, tab, reply, defaultOpen, event: initialEvent }) {
  const [open, setOpen] = useState(Boolean(defaultOpen || initialEvent));
  const [event, setEvent] = useState(initialEvent || "");
  useEffect(() => {
    function onRow(message) {
      setEvent(message.detail?.event || "");
      setOpen(true);
    }
    window.addEventListener("guildops-row", onRow);
    return () => window.removeEventListener("guildops-row", onRow);
  }, []);
  const fact = rowFact(event);
  return (
    <>
      <button className="launcher" type="button" aria-label="챗봇 열기" onClick={() => setOpen((value) => !value)}>
        <span className="bubble" aria-hidden="true" />
      </button>
      <div id="chat-panel" className={open ? "panel open" : "panel"}>
        <div className="panel-head">
          <strong>메시지</strong>
          <button className="close" type="button" onClick={() => setOpen(false)}>
            닫기
          </button>
        </div>
        <p className="chat-day">이번 주 칸</p>
        <div className="msgs">
          <p className="bubble-in">왜 이 숫자예요? 칸에 있는 말로 답해요.</p>
          {fact ? <p className="bubble-in">{fact}</p> : null}
          <p id="chat-answer" className="bubble-out">
            {reply}
          </p>
        </div>
        <form id="chat-form" className="composer" method="post" action={action}>
          <input type="hidden" name="role" value={role} />
          <input type="hidden" name="tab" value={tab || ""} />
          <input type="hidden" name="event" value={event} />
          <input id="chat-question" name="question" type="text" placeholder="메시지를 적어요" autoComplete="off" />
          <button type="submit" aria-label="보내기">
            보내기
          </button>
        </form>
      </div>
    </>
  );
}
