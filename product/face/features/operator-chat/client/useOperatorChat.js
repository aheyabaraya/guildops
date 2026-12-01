"use client";

// 총무 AI 대화의 상태와 서버 호출. 전체 화면(/operator-chat)과 떠 있는 창이 같이 쓴다.
// 확정·금액·권한은 서버가 판정한다. 여기는 요청을 보내고 받은 상태를 그릴 뿐이다.
import { useCallback, useRef, useState } from "react";

import { CREATE_FAILED, failureMessage, runSubmit } from "./send";
import { MAX_CLIENT_BYTES, parseSseChunk } from "./sse";
import { isAnswerEvent } from "./widget-state";

const LEAVE = "leave";
const SETTLE_TRIES = 8;
const SETTLE_DELAY_MS = 250;

async function reloadUntilSettled(openConversation, id) {
  for (let i = 0; i < SETTLE_TRIES; i += 1) {
    await new Promise((resolve) => setTimeout(resolve, SETTLE_DELAY_MS));
    const loaded = await openConversation(id);
    const last = loaded?.messages?.at?.(-1);
    if (!loaded || (last?.role === "assistant" && last.status !== "streaming")) return;
  }
}

export function useOperatorChat({ guild, roleHint, initialConversations, onAnswer }) {
  const [conversations, setConversations] = useState(initialConversations || []);
  const [conv, setConv] = useState(null);
  const [text, setText] = useState("");
  const [file, setFile] = useState(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const abortRef = useRef(null);
  const fileRef = useRef(null);
  const onAnswerRef = useRef(onAnswer);
  onAnswerRef.current = onAnswer;

  const api = useCallback(
    (p, extra = "") => {
      const q = new URLSearchParams(extra);
      if (roleHint) q.set("role", roleHint);
      const qs = q.toString();
      return `/g/${encodeURIComponent(guild)}/operator-chat/api${p}${qs ? `?${qs}` : ""}`;
    },
    [guild, roleHint],
  );
  const csvHref = useCallback((kind) => api(`/${conv?.id}/csv`, `kind=${kind}`), [api, conv?.id]);

  const refreshList = useCallback(async () => {
    try {
      const res = await fetch(api(""), { cache: "no-store" });
      if (res.ok) setConversations((await res.json()).conversations);
    } catch {
      /* the list is a convenience; the next action retries */
    }
  }, [api]);

  const openConversation = useCallback(
    async (id) => {
      setNotice("");
      const res = await fetch(api(`/${id}`), { cache: "no-store" });
      if (!res.ok) {
        setNotice("대화를 열지 못했어요.");
        return false;
      }
      const loaded = (await res.json()).conversation;
      setConv(loaded);
      return loaded;
    },
    [api],
  );

  const createConversation = useCallback(
    async (kind = "sheet") => {
      let res;
      try {
        res = await fetch(api(""), { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ kind }) });
      } catch {
        setNotice(CREATE_FAILED);
        return null;
      }
      if (!res.ok) {
        setNotice(await failureMessage(res, CREATE_FAILED));
        return null;
      }
      const created = (await res.json()).conversation;
      setConv(created);
      await refreshList();
      return created;
    },
    [api, refreshList],
  );

  const applyEvent = useCallback((type, data) => {
    if (isAnswerEvent(type, data)) onAnswerRef.current?.();
    if (type === "state") {
      setConv(data);
    } else if (type === "message") {
      setConv((c) => (c ? { ...c, messages: [...c.messages.filter((m) => m.id !== data.id), data] } : c));
    } else if (type === "message_update") {
      setConv((c) => (c ? { ...c, messages: c.messages.map((m) => (m.id === data.id ? data : m)) } : c));
    } else if (type === "message_remove") {
      setConv((c) => (c ? { ...c, messages: c.messages.filter((m) => m.id !== data.id) } : c));
    } else if (type === "delta") {
      setConv((c) => (c ? { ...c, messages: c.messages.map((m) => (m.id === data.id ? { ...m, text: (m.text || "") + data.text } : m)) } : c));
    } else if (type === "error") {
      setNotice(data.message || "처리하지 못했어요.");
    }
  }, []);

  // report (optional): report.echoed becomes true once the server sent back the user's own message (it is stored).
  const sendTurn = useCallback(
    async (fields, convId, report = null) => {
      const id = convId || conv?.id;
      if (!id) return false;
      const form = new FormData();
      for (const [k, v] of Object.entries(fields)) if (v != null) form.set(k, v);
      const controller = new AbortController();
      abortRef.current = controller;
      setBusy(true);
      setNotice("");
      try {
        const res = await fetch(api(`/${id}/turn`), { method: "POST", body: form, signal: controller.signal });
        if (!res.ok || !res.body) {
          setNotice(await failureMessage(res));
          return false;
        }
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const { events, rest } = parseSseChunk(buffer);
          buffer = rest;
          for (const ev of events) {
            if (report && ev.type === "message" && ev.data?.role === "user") report.echoed = true;
            applyEvent(ev.type, ev.data);
          }
        }
        return true;
      } catch (err) {
        if (controller.signal.reason === LEAVE) {
          // Closed the widget: the server keeps the partial reply; do not pull it back in.
        } else if (err?.name === "AbortError" || controller.signal.aborted) {
          // The server keeps the partial reply as stopped, but saves it a moment after
          // the stream closes. Reload until the last message is a settled assistant reply.
          reloadUntilSettled(openConversation, id);
        } else {
          setNotice("연결이 끊겼어요. 다시 시도해 주세요.");
        }
        return false;
      } finally {
        abortRef.current = null;
        setBusy(false);
        refreshList();
      }
    },
    [api, applyEvent, conv?.id, openConversation, refreshList],
  );

  const clearFile = useCallback(() => {
    setFile(null);
    if (fileRef.current) fileRef.current.value = "";
  }, []);

  // A send that the server did not take keeps the typed text and file in the box (send.js).
  const submit = useCallback(async () => {
    if (busy) return;
    await runSubmit({ text, file, conv, createConversation, sendTurn, setText, clearFile, restoreFile: setFile, setNotice });
  }, [busy, clearFile, conv, createConversation, file, sendTurn, text]);

  const pickFile = useCallback((event) => {
    const picked = event.target.files?.[0];
    if (!picked) return;
    if (!picked.name.toLowerCase().endsWith(".xlsx")) {
      setNotice(".xlsx 파일만 받을 수 있어요.");
      event.target.value = "";
      return;
    }
    if (picked.size > MAX_CLIENT_BYTES) {
      setNotice("파일이 너무 커요. 20MB 이하 .xlsx만 받을 수 있어요.");
      event.target.value = "";
      return;
    }
    setNotice("");
    setFile(picked);
  }, []);

  const startNew = useCallback(
    async (kind) => {
      const created = await createConversation(kind);
      if (created && kind === "new_game") await sendTurn({ action: "start_new_game" }, created.id);
      return created;
    },
    [createConversation, sendTurn],
  );

  const stop = useCallback(() => abortRef.current?.abort(), []);

  // Leave the current conversation (it stays on the server and in the list).
  const leave = useCallback(() => {
    abortRef.current?.abort(LEAVE);
    setConv(null);
    setText("");
    clearFile();
    setNotice("");
  }, [clearFile]);

  return {
    conversations,
    conv,
    text,
    setText,
    file,
    notice,
    busy,
    fileRef,
    csvHref,
    refreshList,
    openConversation,
    startNew,
    sendTurn,
    submit,
    pickFile,
    clearFile,
    stop,
    leave,
  };
}
