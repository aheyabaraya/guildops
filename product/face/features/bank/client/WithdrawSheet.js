"use client";

import { useEffect, useRef } from "react";

import { closeOtherDialogs } from "../../../components/ui/dialogs";
import css from "../Bank.module.css";

export function WithdrawSheet({ children }) {
  const dialogRef = useRef(null);
  const buttonRef = useRef(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return undefined;
    function handleClose() {
      const opener = buttonRef.current;
      if (opener && typeof opener.focus === "function") opener.focus();
    }
    dialog.addEventListener("close", handleClose);
    return () => dialog.removeEventListener("close", handleClose);
  }, []);

  function openSheet() {
    const dialog = dialogRef.current;
    closeOtherDialogs(dialog);
    if (dialog && !dialog.open) dialog.showModal();
  }

  function closeSheet() {
    dialogRef.current?.close();
  }

  return (
    <>
      <button type="button" className={`btn ${css.withdraw}`} ref={buttonRef} onClick={openSheet}>
        출금 요청
      </button>
      <dialog id="withdraw-sheet" ref={dialogRef} className={css.sheet} aria-label="출금 요청">
        <div className={css.sheetHead}>
          <strong>출금 요청</strong>
          <button type="button" className={css.sheetClose} onClick={closeSheet}>
            닫기
          </button>
        </div>
        {children}
      </dialog>
    </>
  );
}
