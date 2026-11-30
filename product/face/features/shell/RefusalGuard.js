"use client";

import { useEffect, useRef, useState } from "react";

import { isRefusalStatus, refusalMessage } from "../../lib/refusal.js";
import { createSubmitHandler, unlockAll } from "../../lib/submit-lock.js";

// 이 화면의 모든 POST 폼을 한 곳에서 다룬다(G2, lib/submit-lock.js).
// 누르는 즉시 버튼이 "처리 중…"으로 바뀌고 잠기며, 요청이 끝나기 전 두 번째 제출은 보내지 않는다.
// data-refusal-form 이 붙은 폼은 fetch로 보낸다. 403·400이면 같은 화면에 사유 모달을 띄우고 잠금을 푼다(입력값이 남는다).
// 성공(303 뒤 같은 출처 화면)이면 그 화면으로 간다. JS가 꺼져 있으면 서버의 거절 화면과 돌아가기 링크가 나간다.
export function RefusalGuard() {
  const [message, setMessage] = useState("");
  const dialog = useRef(null);

  useEffect(() => {
    const onSubmit = createSubmitHandler({
      fetch: (...args) => window.fetch(...args),
      isRefusalStatus,
      refusalMessage,
      makeBody: (form, submitter) => new FormData(form, submitter),
      navigate: (url) => window.location.assign(url),
      write: (text) => {
        document.open();
        document.write(text);
        document.close();
      },
      showMessage: setMessage,
      location: window.location,
    });
    function onPageShow(event) {
      if (event.persisted) unlockAll(document);
    }
    document.addEventListener("submit", onSubmit);
    window.addEventListener("pageshow", onPageShow);
    return () => {
      document.removeEventListener("submit", onSubmit);
      window.removeEventListener("pageshow", onPageShow);
    };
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
