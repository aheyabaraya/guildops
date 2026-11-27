"use client";

export function AskRow({ event }) {
  return (
    <button
      className="text-button"
      type="button"
      onClick={() => {
        window.dispatchEvent(new CustomEvent("guildops-row", { detail: { event } }));
      }}
    >
      이 줄로 물어요
    </button>
  );
}
