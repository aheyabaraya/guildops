"use client";

import { useEffect, useRef, useState } from "react";

export function entryModeFrom(checkedValue, current) {
  if (checkedValue === "photo" || checkedValue === "manual") return checkedValue;
  return current;
}

export function RewardEntry({ initial = "photo", photo, manual }) {
  const [mode, setMode] = useState(initial === "manual" ? "manual" : "photo");
  const rootRef = useRef(null);

  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const checked = root.querySelector('input[name="reward_entry"]:checked');
    setMode((current) => entryModeFrom(checked && checked.value, current));
  }, []);

  return (
    <div id="reward-entry" className="reward-entry" ref={rootRef}>
      <fieldset className="reward-entry-choice">
        <legend>무엇으로 기록해요?</legend>
        <label className="reward-entry-option">
          <input type="radio" name="reward_entry" value="photo" checked={mode === "photo"} onChange={() => setMode("photo")} />
          <span className="reward-entry-title">사진으로</span>
          <span className="reward-entry-hint">화면 사진을 읽어 줄을 채워요</span>
        </label>
        <label className="reward-entry-option">
          <input type="radio" name="reward_entry" value="manual" checked={mode === "manual"} onChange={() => setMode("manual")} />
          <span className="reward-entry-title">직접 적기</span>
          <span className="reward-entry-hint">사진 없이 보스·내판가·참석자를 적어요</span>
        </label>
      </fieldset>
      <div className="reward-entry-photo" id="reward-entry-photo" hidden={mode !== "photo"}>
        {photo}
      </div>
      <div className="reward-entry-manual-wrap" hidden={mode !== "manual"}>
        {manual}
      </div>
    </div>
  );
}
