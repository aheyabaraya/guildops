"use client";

import { useEffect, useRef, useState } from "react";

import { isRefusalStatus, refusalMessage } from "../../lib/refusal.js";

// data-refusal-form 이 붙은 입찰·정정·출금 폼만 가로챈다.
// 403·400이면 같은 화면에 사유 모달을 띄우고 페이지를 옮기지 않는다(입력값이 남는다).
// 성공(303 뒤 같은 출처 화면)이면 그 화면으로 간다. JS가 꺼져 있으면 서버의 거절 화면과 돌아가기 링크가 나간다.
export function RefusalGuard() {
  const [message, setMessage] = useState("");
  const dialog = useRef(null);

  useEffect(() => {
    async function onSubmit(event) {
      const form = event.target;
      if (!(form instanceof HTMLFormElement) || !form.hasAttribute("data-refusal-form")) return;
      event.preventDefault();
      let response;
      let text;
      try {
        // form.action은 name="action" 입력칸에 가려지므로 속성 값을 읽는다(같은 출처 경로).
        const target = new URL(form.getAttribute("action") || window.location.pathname, window.location.href);
        response = await fetch(target.href, {
          method: "POST",
          body: new FormData(form, event.submitter || undefined),
          credentials: "same-origin",
        });
        text = await response.text();
      } catch {
        setMessage("연결이 끊겼어요. 입력은 그대로 두었어요. 다시 눌러 주세요.");
        return;
      }
      if (isRefusalStatus(response.status)) {
        setMessage(refusalMessage(text) || "이 요청은 처리하지 않았어요.");
        return;
      }
      if (response.redirected) {
        window.location.assign(response.url);
        return;
      }
      document.open();
      document.write(text);
      document.close();
    }
    document.addEventListener("submit", onSubmit);
    return () => document.removeEventListener("submit", onSubmit);
  }, []);

  useEffect(() => {
    const node = dialog.current;
    if (message && node && !node.open) node.showModal();
  }, [message]);

  return (
    <dialog
      ref={dialog}
      className="refusal-dialog"
      aria-labelledby="refusal-title"
      onClose={() => setMessage("")}
    >
      {message ? (
        <>
          <h2 id="refusal-title">이 요청은 처리하지 않았어요</h2>
          <p>{message}</p>
          <button type="button" className="btn" onClick={() => dialog.current?.close()}>
            닫아요
          </button>
        </>
      ) : null}
    </dialog>
  );
}
