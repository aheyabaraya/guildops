"use client";

import { useState } from "react";

// 「전체 복사」 for the draw proof (P0-5, D110): the card shows the first 8 hash characters, this button copies the
// whole value so a member can paste it into any SHA-256 tool. Without JS the full value is still in the fold.
export function CopyValue({ value, label = "전체 복사", className }) {
  const [state, setState] = useState("");
  async function copy() {
    try {
      await navigator.clipboard.writeText(String(value || ""));
      setState("done");
    } catch {
      // Clipboard refused (permissions, http). The full value is right beside the button to select by hand.
      setState("failed");
    }
    setTimeout(() => setState(""), 1500);
  }
  return (
    <button type="button" className={className || "btn ghost"} data-copy={value} onClick={copy}>
      {state === "done" ? "복사했어요" : state === "failed" ? "복사하지 못했어요" : label}
    </button>
  );
}
