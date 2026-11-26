"use client";

import { useRef } from "react";

import { SecondaryButton } from "./ui/Button";

export function ScreenshotDrop({ guild, role, kindHint, title, period }) {
  const inputRef = useRef(null);
  const zoneRef = useRef(null);

  function assignFiles(fileList) {
    const input = inputRef.current;
    if (!input || !fileList?.length) return;
    const transfer = new DataTransfer();
    const limit = Math.min(fileList.length, 3);
    for (let index = 0; index < limit; index += 1) transfer.items.add(fileList[index]);
    input.files = transfer.files;
    input.form?.requestSubmit();
  }

  return (
    <form
      className="shot-form"
      method="post"
      action={`/g/${guild}/screenshot`}
      encType="multipart/form-data"
      onDragOver={(event) => {
        event.preventDefault();
        zoneRef.current?.classList.add("drop-over");
      }}
      onDragLeave={() => zoneRef.current?.classList.remove("drop-over")}
      onDrop={(event) => {
        event.preventDefault();
        zoneRef.current?.classList.remove("drop-over");
        assignFiles(event.dataTransfer.files);
      }}
      onPaste={(event) => {
        const files = event.clipboardData?.files;
        if (files?.length) {
          event.preventDefault();
          assignFiles(files);
        }
      }}
    >
      <input type="hidden" name="role" value={role} />
      <input type="hidden" name="kind_hint" value={kindHint} />
      <input type="hidden" name="period" value={period || "7d"} />
      <label ref={zoneRef} className="drop drop-zone" tabIndex={0}>
        <span className="drop-desktop">{title}을 끌어다 놓거나 붙여넣어요</span>
        <span className="drop-mobile">사진 올리기</span>
        <input
          ref={inputRef}
          className="drop-input"
          type="file"
          name="image"
          accept="image/*"
          multiple
          onChange={(event) => {
            if (event.target.files?.length) event.target.form?.requestSubmit();
          }}
        />
      </label>
      <SecondaryButton type="submit">이 사진을 읽어요</SecondaryButton>
    </form>
  );
}
