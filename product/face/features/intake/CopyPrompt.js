"use client";

import { useState } from "react";

// One paste-ready sentence from the operator guide (D88) for the operator chat. Copy only: nothing is sent.
export function CopyPrompt({ text }) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }
  return (
    <div className="jobs-prompt">
      <p className="sub">대화창에 붙여 넣을 문장</p>
      <p className="jobs-prompt-text">{text}</p>
      <button type="button" className="text-button" onClick={copy}>
        {copied ? "복사했어요" : "문장 복사"}
      </button>
    </div>
  );
}
