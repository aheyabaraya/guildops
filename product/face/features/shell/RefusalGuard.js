"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { isRefusalStatus, refusalMessage } from "../../lib/refusal.js";
import { mountSubmitLock } from "../../lib/submit-lock.js";

// 이 화면의 모든 POST 폼을 한 곳에서 다룬다(G2·H3, lib/submit-lock.js).
// 누르는 즉시 버튼이 "처리 중…"으로 바뀌고 잠기며, 요청이 끝나기 전 두 번째 제출은 보내지 않는다.
// data-refusal-form 이 붙은 폼은 fetch로 보낸다. 403·400이면 같은 화면에 사유 모달을 띄우고 잠금을 푼다(입력값이 남는다).
// 성공이면 서버가 준 결과 문장을 바로 보여 주고 결과 화면으로 한 번 간다. 그 화면이 늦게 오거나 이동이 막히면
// 잠금을 풀고 결과 화면 링크를 남긴다. 화면이 다시 보이거나(pageshow) 화면 안에서 경로가 바뀌면 잠금을 푼다.
// JS가 꺼져 있으면 서버의 303과 거절 화면이 그대로 간다.
export function RefusalGuard() {
  const [message, setMessage] = useState("");
  const [done, setDone] = useState(null);
  const dialog = useRef(null);
  const lock = useRef(null);
  const pathname = usePathname();
  const search = useSearchParams()?.toString() || "";

  useEffect(() => {
    const mounted = mountSubmitLock(window, document, {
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
      showDone: (text, href) => setDone({ text, href: href || "" }),
      location: window.location,
    });
    lock.current = mounted;
    return () => {
      lock.current = null;
      mounted.unmount();
    };
  }, []);

  // A client-side route change keeps this page's DOM: no form may stay locked across it.
  useEffect(() => {
    lock.current?.reset();
    setDone(null);
  }, [pathname, search]);

  useEffect(() => {
    const node = dialog.current;
    if (message && node && !node.open) node.showModal();
  }, [message]);

  return (
    <>
      <p className="submit-status" id="submit-status" role="status" aria-live="polite" hidden={!done}>
        {done ? done.text : null}
        {done?.href ? (
          <>
            {" "}
            <a href={done.href}>결과 화면 열기</a>
          </>
        ) : null}
      </p>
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
    </>
  );
}
