"use client";

// 총무 AI 대화창 (갈래 C). Claude 앱 같은 구조: 왼쪽 대화 목록, 가운데 대화,
// 아래 입력창(여러 줄·첨부·보내기/멈춤). 카드는 서버 상태(state 이벤트)에서 그린다.
// 확정·금액·권한은 서버가 판정한다. 이 화면은 버튼을 보여 줄 뿐이다.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { Icon } from "../../../components/ui/icons";
import { MAX_CLIENT_BYTES, parseSseChunk } from "./sse";
import styles from "./OperatorChat.module.css";

const CHOICES = [
  { id: "joint_content", label: "① 공동 콘텐츠 (보탐·공성)" },
  { id: "participation", label: "② 참여 기록" },
  { id: "bank", label: "③ 길드 은행 자산" },
  { id: "other", label: "기타" },
  { id: "discard", label: "버림 (원본 보기만)" },
];
const LABELS = Object.fromEntries(CHOICES.map((c) => [c.id, c.label]));
const STATUS_TEXT = { waiting: "대기", running: "진행 중", done: "끝", failed: "실패", stopped: "멈춤" };
const ITEM_TEXT = { proposed: "제안", answered: "총무 답", unresolved: "미정", discarded: "버림" };

function formatBytes(n) {
  if (n >= 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)}MB`;
  return `${Math.max(1, Math.round(n / 1024))}KB`;
}

function summaryText(summary) {
  if (!summary) return "";
  const names = {
    tabs: "탭",
    formulas: "수식",
    with_formulas: "수식 탭",
    checked: "검사 탭",
    refused: "계산 거절",
    formula_tabs: "정의 탭",
    proposed: "제안",
    unresolved: "미정",
    waiting_for_operator: "답 필요",
  };
  return Object.entries(summary)
    .map(([k, v]) => `${names[k] || k} ${v}`)
    .join(" · ");
}

function PaperclipIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
      <path d="M13 7.5 8.2 12.3a3 3 0 0 1-4.3-4.2l5-5a2 2 0 0 1 2.9 2.8L6.9 10.8a1 1 0 0 1-1.4-1.4L9.8 5" />
    </svg>
  );
}

function SendIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M8 13V3M3.5 7.5 8 3l4.5 4.5" />
    </svg>
  );
}

function StopIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
      <rect x="3" y="3" width="10" height="10" rx="2" fill="currentColor" />
    </svg>
  );
}

// Model text names tabs by id (T03); show the operator their own tab name.
function RichText({ text, tabs }) {
  const names = useMemo(() => Object.fromEntries((tabs || []).map((t) => [t.id, t.name])), [tabs]);
  const parts = String(text || "").split(/(\bT\d{2}\b)/g);
  return (
    <>
      {parts.map((part, i) =>
        names[part] ? (
          <span key={i} className={styles.tabRef} title={part}>
            {names[part]}
          </span>
        ) : (
          <span key={i}>{part}</span>
        ),
      )}
    </>
  );
}

function StagesCard({ conv }) {
  const running = conv.run_status === "running";
  const done = conv.stages.filter((s) => s.status === "done").length;
  return (
    <details className={styles.card} open={running || undefined}>
      <summary className={styles.cardSummary}>
        <span className={styles.cardTitle}>단계 진행</span>
        <span className={styles.muted}>
          {done}/{conv.stages.length} {running ? "· 진행 중" : conv.run_status === "done" ? "· 끝" : conv.run_status ? `· ${STATUS_TEXT[conv.run_status] || conv.run_status}` : ""}
        </span>
        <span className={styles.chev}>
          <Icon name="chevron" />
        </span>
      </summary>
      <ol className={styles.stageList}>
        {conv.stages.map((stage) => (
          <li key={stage.id} className={styles.stage} data-status={stage.status}>
            <span className={styles.stageDot} aria-hidden="true">
              {stage.status === "done" ? <Icon name="check" size={12} /> : stage.status === "failed" ? <Icon name="alert" size={12} /> : null}
            </span>
            <span className={styles.stageLabel}>{stage.label}</span>
            <span className={styles.muted}>{STATUS_TEXT[stage.status] || stage.status}</span>
            {stage.summary ? <span className={styles.stageSummary}>{summaryText(stage.summary)}</span> : null}
          </li>
        ))}
      </ol>
    </details>
  );
}

function ResultCard({ conv }) {
  if (!conv.items.length) return null;
  const tabs = Object.fromEntries(conv.tabs.map((t) => [t.id, t]));
  const issuesByTab = {};
  for (const issue of conv.issues) {
    if (issue.kind === "unresolved") continue;
    (issuesByTab[issue.tab_id] ||= []).push(issue);
  }
  return (
    <section className={styles.card} aria-label="분류 결과">
      <div className={styles.cardHead}>
        <span className={styles.cardTitle}>분류 제안</span>
        <span className={styles.muted}>탭 {conv.items.length}개</span>
      </div>
      <ul className={styles.resultList}>
        {conv.items.map((item) => {
          const tab = tabs[item.tab_id] || {};
          return (
            <li key={item.tab_id} className={styles.resultRow}>
              <span className={styles.resultName}>
                {tab.name || item.tab_id}
                {tab.money ? <span className={styles.money}>돈</span> : null}
              </span>
              <span className={styles.resultBundle}>{item.status === "discarded" ? LABELS.discard : item.bundle ? LABELS[item.bundle] : "—"}</span>
              <span className={styles.badge} data-kind={item.status}>
                {ITEM_TEXT[item.status] || item.status}
              </span>
              {(issuesByTab[item.tab_id] || []).map((issue, i) => (
                <span key={i} className={styles.issue}>
                  <Icon name="info" size={12} /> {issue.message}
                  {issue.kind === "function_refused" && tab.refused_functions?.length ? ` (${tab.refused_functions.join(", ")})` : ""}
                </span>
              ))}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function QuestionsCard({ conv, busy, onAnswer }) {
  // Stable order: the tabs that were asked keep their place after an answer.
  const asked = conv.items.filter((i) => i.status === "unresolved" || i.status === "answered" || i.status === "discarded");
  const open = asked.filter((i) => i.status === "unresolved");
  if (!asked.length) return null;
  const tabs = Object.fromEntries(conv.tabs.map((t) => [t.id, t]));
  const locked = Boolean(conv.confirmed);
  return (
    <section className={styles.card} aria-label="미정 질문">
      <div className={styles.cardHead}>
        <span className={styles.cardTitle}>정할 탭</span>
        <span className={styles.muted}>{open.length ? `남은 ${open.length}개` : "모두 답함"}</span>
      </div>
      {asked.map((item) => {
        const tab = tabs[item.tab_id] || {};
        const current = item.status === "discarded" ? "discard" : item.status === "answered" ? item.bundle : null;
        return (
          <div key={item.tab_id} className={styles.question}>
            <p className={styles.questionText}>
              <strong>{tab.name || item.tab_id}</strong> 탭은 어느 묶음인가요?
              {(tab.raw_headers || tab.headers)?.length ? (
                <span className={styles.headers}>머리글: {(tab.raw_headers || tab.headers).join(" · ")}</span>
              ) : null}
            </p>
            <div className={styles.choiceRow} role="group" aria-label={`${tab.name || item.tab_id} 묶음 고르기`}>
              {CHOICES.map((choice) => {
                const moneyBlocked = choice.id === "discard" && tab.money;
                return (
                  <button
                    key={choice.id}
                    type="button"
                    className={styles.choice}
                    aria-pressed={current === choice.id}
                    disabled={busy || locked || moneyBlocked}
                    title={moneyBlocked ? "돈이 오가는 탭은 버릴 수 없어요" : undefined}
                    onClick={() => onAnswer(item.tab_id, choice.id)}
                  >
                    {choice.label}
                  </button>
                );
              })}
            </div>
          </div>
        );
      })}
    </section>
  );
}

function ConfirmCard({ conv, busy, onConfirm }) {
  if (!conv.items.length) return null;
  if (conv.confirmed) return null;
  return (
    <section className={styles.card} aria-label="확정">
      <div className={styles.cardHead}>
        <span className={styles.cardTitle}>확정</span>
      </div>
      {conv.confirm.enabled ? (
        <p className={styles.muted}>서버가 미정·돈 탭·분석 상태를 다시 검사한 뒤 확정해요. 금액은 적용하지 않아요.</p>
      ) : (
        <ul className={styles.blockers}>
          {conv.confirm.blockers.map((b) => (
            <li key={b}>
              <Icon name="alert" size={12} /> {b}
            </li>
          ))}
        </ul>
      )}
      <button type="button" className={styles.primary} disabled={busy || !conv.confirm.enabled} onClick={onConfirm}>
        분류 확정
      </button>
    </section>
  );
}

function CsvLinks({ csvHref }) {
  return (
    <div className={styles.csvRow}>
      <a className={styles.secondary} href={csvHref("classification")} download>
        분류표 CSV
      </a>
      <a className={styles.secondary} href={csvHref("checks")} download>
        검사 요약 CSV
      </a>
    </div>
  );
}

function TemplateCard({ card }) {
  return (
    <section className={styles.card} aria-label="표준 템플릿 자리">
      <div className={styles.cardHead}>
        <span className={styles.cardTitle}>표준 템플릿</span>
        <span className={styles.badge} data-kind="proposed">
          준비 중
        </span>
      </div>
      <ul className={styles.templateList}>
        {card.bundles.map((b) => (
          <li key={b.id}>
            <strong>{b.label}</strong>
            <span className={styles.muted}>예: {b.example.join(" · ")}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Message({ message, conv, busy, onAnswer, onConfirm, onRetry, csvHref, isLast }) {
  if (message.role === "user") {
    return (
      <div className={styles.userRow}>
        <div className={styles.userBubble}>
          {message.attachment ? (
            <span className={styles.chip}>
              <PaperclipIcon /> {message.attachment.name} · {formatBytes(message.attachment.size)}
            </span>
          ) : null}
          {message.text ? (
            <p className={styles.userText}>{message.kind === "answer" ? <RichText text={message.text} tabs={conv.tabs} /> : message.text}</p>
          ) : null}
        </div>
      </div>
    );
  }
  const cards = message.cards || [];
  return (
    <div className={styles.assistantRow}>
      <div className={styles.avatar} aria-hidden="true">
        G
      </div>
      <div className={styles.assistantBody}>
        {message.text ? (
          <p className={styles.assistantText}>
            <RichText text={message.text} tabs={conv.tabs} />
            {message.status === "streaming" && message.kind === "model" ? <span className={styles.caret} aria-hidden="true" /> : null}
          </p>
        ) : message.status === "streaming" ? (
          <p className={styles.thinking}>생각 중…</p>
        ) : null}
        {cards.map((card, i) => {
          if (card.type === "stages") return <StagesCard key={i} conv={conv} />;
          if (card.type === "result") return <ResultCard key={i} conv={conv} />;
          if (card.type === "questions") return <QuestionsCard key={i} conv={conv} busy={busy} onAnswer={onAnswer} />;
          if (card.type === "confirm") return <ConfirmCard key={i} conv={conv} busy={busy} onConfirm={onConfirm} />;
          if (card.type === "summary") return <CsvLinks key={i} csvHref={csvHref} />;
          if (card.type === "template") return <TemplateCard key={i} card={card} />;
          return null;
        })}
        {message.status === "stopped" || message.status === "error" ? (
          <div className={styles.retryRow}>
            <span className={styles.badge} data-kind={message.status === "error" ? "unresolved" : "proposed"}>
              {message.status === "error" ? "실패" : "멈춤"}
            </span>
            {isLast ? (
              <button type="button" className={styles.secondary} disabled={busy} onClick={onRetry}>
                다시 시도
              </button>
            ) : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}

function EmptyStart({ onNew, busy }) {
  return (
    <div className={styles.empty}>
      <h1 className={styles.emptyTitle}>길드 시트를 넣어 시작해요</h1>
      <p className={styles.muted}>
        엑셀(.xlsx)을 첨부하면 전수 조사 → 검사 → 계산 정의 → 분류 → 검토를 거쳐 공통 기준 세 묶음으로 나눠 드려요. 정하지 못한 탭은 대화로 물어볼게요.
      </p>
      <div className={styles.csvRow}>
        <button type="button" className={styles.secondary} disabled={busy} onClick={() => onNew("new_game")}>
          시트 없이 시작
        </button>
      </div>
    </div>
  );
}

export function OperatorChat({ guild, guildLabel, roleHint, initialConversations }) {
  const [conversations, setConversations] = useState(initialConversations || []);
  const [conv, setConv] = useState(null);
  const [text, setText] = useState("");
  const [file, setFile] = useState(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const abortRef = useRef(null);
  const fileRef = useRef(null);
  const listRef = useRef(null);
  const textRef = useRef(null);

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
    const res = await fetch(api(""), { cache: "no-store" });
    if (res.ok) setConversations((await res.json()).conversations);
  }, [api]);

  const openConversation = useCallback(
    async (id) => {
      setNotice("");
      setDrawer(false);
      const res = await fetch(api(`/${id}`), { cache: "no-store" });
      if (!res.ok) {
        setNotice("대화를 열지 못했어요.");
        return;
      }
      setConv((await res.json()).conversation);
    },
    [api],
  );

  const createConversation = useCallback(
    async (kind = "sheet") => {
      const res = await fetch(api(""), { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ kind }) });
      if (!res.ok) {
        setNotice("대화를 만들지 못했어요.");
        return null;
      }
      const created = (await res.json()).conversation;
      setConv(created);
      setDrawer(false);
      await refreshList();
      return created;
    },
    [api, refreshList],
  );

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [conv?.messages?.length, conv?.messages?.at?.(-1)?.text]);

  useEffect(() => {
    const el = textRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  }, [text]);

  const applyEvent = useCallback((type, data) => {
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

  const sendTurn = useCallback(
    async (fields, convId) => {
      const id = convId || conv?.id;
      if (!id) return;
      const form = new FormData();
      for (const [k, v] of Object.entries(fields)) if (v != null) form.set(k, v);
      const controller = new AbortController();
      abortRef.current = controller;
      setBusy(true);
      setNotice("");
      try {
        const res = await fetch(api(`/${id}/turn`), { method: "POST", body: form, signal: controller.signal });
        if (!res.ok || !res.body) {
          let message = "보내지 못했어요.";
          try {
            message = (await res.json()).message || message;
          } catch {
            /* keep default */
          }
          setNotice(message);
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
          for (const ev of events) applyEvent(ev.type, ev.data);
        }
        return true;
      } catch (err) {
        if (err?.name === "AbortError") {
          // The server keeps the partial reply as stopped; reload to show it.
          setTimeout(() => openConversation(id), 150);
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

  const onSubmit = useCallback(
    async (event) => {
      event?.preventDefault();
      if (busy) return;
      const trimmed = text.trim();
      if (!trimmed && !file) return;
      let target = conv;
      if (!target) target = await createConversation("sheet");
      if (!target) return;
      const fields = { action: "message", text: trimmed };
      if (file) fields.file = file;
      setText("");
      setFile(null);
      if (fileRef.current) fileRef.current.value = "";
      await sendTurn(fields, target.id);
    },
    [busy, conv, createConversation, file, sendTurn, text],
  );

  const onPickFile = useCallback((event) => {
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

  const onKeyDown = useCallback(
    (event) => {
      if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
        event.preventDefault();
        onSubmit();
      }
    },
    [onSubmit],
  );

  const onNew = useCallback(
    async (kind) => {
      const created = await createConversation(kind);
      if (created && kind === "new_game") await sendTurn({ action: "start_new_game" }, created.id);
    },
    [createConversation, sendTurn],
  );

  const lastAssistantId = conv?.messages?.filter((m) => m.role === "assistant").at(-1)?.id;
  const canSend = !busy && (text.trim() || file);

  return (
    <div className={styles.shell}>
      <aside className={styles.sidebar} data-open={drawer || undefined} aria-label="대화 목록">
        <div className={styles.sideHead}>
          <a className={styles.back} href={`/g/${encodeURIComponent(guild)}${roleHint ? `?role=${roleHint}` : ""}`}>
            ← {guildLabel}
          </a>
          <button type="button" className={styles.iconBtn} onClick={() => setDrawer(false)} aria-label="목록 닫기" data-mobile-only>
            <Icon name="close" />
          </button>
        </div>
        <button type="button" className={styles.newBtn} disabled={busy} onClick={() => onNew("sheet")}>
          <Icon name="plus" /> 새 시트 작업
        </button>
        <button type="button" className={styles.newBtnGhost} disabled={busy} onClick={() => onNew("new_game")}>
          시트 없이 시작
        </button>
        <nav className={styles.convList}>
          {conversations.length === 0 ? <p className={styles.muted}>아직 대화가 없어요.</p> : null}
          {conversations.map((c) => (
            <button
              key={c.id}
              type="button"
              className={styles.convItem}
              aria-current={conv?.id === c.id ? "true" : undefined}
              disabled={busy}
              onClick={() => openConversation(c.id)}
            >
              <span className={styles.convTitle}>{c.title}</span>
              <span className={styles.convMeta}>
                {c.confirmed ? <span className={styles.badge} data-kind="answered">확정</span> : null}
                {c.unresolved ? <span className={styles.badge} data-kind="unresolved">미정 {c.unresolved}</span> : null}
              </span>
            </button>
          ))}
        </nav>
      </aside>
      {drawer ? <button type="button" className={styles.scrim} aria-label="목록 닫기" onClick={() => setDrawer(false)} /> : null}

      <main className={styles.main}>
        <header className={styles.topbar}>
          <button type="button" className={styles.iconBtn} onClick={() => setDrawer(true)} aria-label="대화 목록 열기" data-mobile-only>
            <svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
              <path d="M2.5 4.5h11M2.5 8h11M2.5 11.5h11" />
            </svg>
          </button>
          <span className={styles.topTitle}>{conv?.title || "총무 AI 대화"}</span>
          {conv?.confirmed ? <CsvLinks csvHref={csvHref} /> : null}
        </header>

        <div className={styles.messages} ref={listRef} aria-live="polite">
          <div className={styles.column}>
            {!conv || conv.messages.length === 0 ? <EmptyStart onNew={onNew} busy={busy} /> : null}
            {conv?.messages.map((m) => (
              <Message
                key={m.id}
                message={m}
                conv={conv}
                busy={busy}
                isLast={m.id === lastAssistantId}
                csvHref={csvHref}
                onAnswer={(tabId, choice) => sendTurn({ action: "answer", tab_id: tabId, choice })}
                onConfirm={() => sendTurn({ action: "confirm" })}
                onRetry={() => sendTurn({ action: "retry" })}
              />
            ))}
          </div>
        </div>

        <form className={styles.composerWrap} onSubmit={onSubmit}>
          <div className={styles.column}>
            {notice ? (
              <p className={styles.notice} role="alert">
                <Icon name="alert" size={14} /> {notice}
              </p>
            ) : null}
            <div className={styles.composer}>
              {file ? (
                <span className={styles.chip}>
                  <PaperclipIcon /> {file.name} · {formatBytes(file.size)}
                  <button
                    type="button"
                    className={styles.chipX}
                    aria-label="첨부 빼기"
                    onClick={() => {
                      setFile(null);
                      if (fileRef.current) fileRef.current.value = "";
                    }}
                  >
                    <Icon name="close" size={12} />
                  </button>
                </span>
              ) : null}
              <textarea
                ref={textRef}
                className={styles.textarea}
                rows={1}
                value={text}
                maxLength={4000}
                placeholder="시트를 첨부하거나 물어보세요 (Enter 보내기, Shift+Enter 줄바꿈)"
                aria-label="메시지"
                onChange={(e) => setText(e.target.value)}
                onKeyDown={onKeyDown}
              />
              <div className={styles.composerBar}>
                <label className={styles.iconBtn} aria-label="엑셀 첨부" title="엑셀 첨부 (.xlsx, 20MB)">
                  <PaperclipIcon />
                  <input ref={fileRef} type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" className={styles.fileInput} onChange={onPickFile} disabled={busy} />
                </label>
                <span className={styles.muted}>금액 계산·승인은 하지 않아요</span>
                {busy ? (
                  <button type="button" className={styles.sendBtn} data-stop onClick={() => abortRef.current?.abort()} aria-label="멈춤">
                    <StopIcon />
                  </button>
                ) : (
                  <button type="submit" className={styles.sendBtn} disabled={!canSend} aria-label="보내기">
                    <SendIcon />
                  </button>
                )}
              </div>
            </div>
          </div>
        </form>
      </main>
    </div>
  );
}
