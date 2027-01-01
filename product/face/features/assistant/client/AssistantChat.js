"use client";

// D109 (min 2026-12-03): one AI chat modal on every guild screen. A round launcher fixed at the bottom-right (above the
// 375px bottom tab bar) opens a bottom-right window; at 760px and below it is a full-height bottom sheet. What the
// assistant does depends on the session's role, which the page got from the server (face_read):
//   총무 → operator chat (D92), with sheet attach (D100) · 승인자·구성원 → /g/<guild>/chat (plan 24).
// The scope only picks what to draw. Each backend checks the session again: the operator-chat routes refuse a member
// (403) and /g/<guild>/chat answers a member's question from the member's own rows only, whatever role the client sends.
import { useCallback, useEffect, useReducer, useRef, useState } from "react";

import { Icon } from "../../../components/ui/icons";
import { ChatThread, ConversationList, CsvLinks } from "../../operator-chat/client/OperatorChat";
import { useOperatorChat } from "../../operator-chat/client/useOperatorChat";
import { MEMBER_SUGGESTIONS } from "../member-answer.js";
import { roleMaxUserChars } from "../pack.js";
import { ASSISTANT_NAME, assistantScope } from "../scope.js";
import {
  FOCUSABLE_SELECTOR,
  INITIAL_WIDGET,
  attachAllowedFor,
  focusTargetAfter,
  isPanelShown,
  keyAction,
  launcherLabel,
  trapFocusIndex,
  widgetReducer,
} from "./widget-state";
import styles from "./AssistantChat.module.css";

function ChatIcon() {
  return (
    <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 3.5c4.97 0 9 3.58 9 8s-4.03 8-9 8c-1.1 0-2.15-.17-3.12-.5L4 20.5l1.3-3.9A7.6 7.6 0 0 1 3 11.5c0-4.42 4.03-8 9-8Z" />
      <path d="M8.5 11.5h.01M12 11.5h.01M15.5 11.5h.01" strokeWidth="2.4" />
    </svg>
  );
}

function MinimizeIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
      <path d="M3.5 8h9" />
    </svg>
  );
}

function ExpandIcon({ expanded }) {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {expanded ? <path d="M6.5 2.5v4h-4M9.5 13.5v-4h4" /> : <path d="M9.5 2.5h4v4M6.5 13.5h-4v-4" />}
    </svg>
  );
}

function ListIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
      <path d="M2.5 4.5h11M2.5 8h11M2.5 11.5h11" />
    </svg>
  );
}

function BackIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M10 3.5 5.5 8l4.5 4.5" />
    </svg>
  );
}

function SendIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 19V5M5.5 11.5 12 5l6.5 6.5" />
    </svg>
  );
}

// Keep the bottom sheet above the on-screen keyboard (visualViewport shrinks, the layout viewport does not).
function useKeyboardInset(panelRef, active) {
  useEffect(() => {
    const vv = typeof window !== "undefined" ? window.visualViewport : null;
    const panel = panelRef.current;
    if (!vv || !panel || !active) return undefined;
    const update = () => {
      const inset = Math.max(0, window.innerHeight - (vv.height + vv.offsetTop));
      panel.style.setProperty("--go-kb", `${Math.round(inset)}px`);
      panel.style.setProperty("--go-vvh", `${Math.round(vv.height)}px`);
    };
    update();
    vv.addEventListener("resize", update);
    vv.addEventListener("scroll", update);
    return () => {
      vv.removeEventListener("resize", update);
      vv.removeEventListener("scroll", update);
      panel.style.removeProperty("--go-kb");
      panel.style.removeProperty("--go-vvh");
    };
  }, [panelRef, active]);
}

export function AssistantChat(props) {
  const scope = assistantScope(props.role);
  if (!scope) return null;
  return scope === "operator" ? <StaffBody {...props} scope={scope} /> : <RoleBody {...props} scope={scope} />;
}

// The launcher and the window around a thread. Both scopes share it: same place, keys, focus and sizes.
function Frame({ scope, state, dispatch, title, sub, headStart, onClose, children }) {
  const launcherRef = useRef(null);
  const panelRef = useRef(null);
  const prevView = useRef(state.view);
  const shown = isPanelShown(state.view);
  const expanded = state.view === "expanded";

  useKeyboardInset(panelRef, shown);

  // Focus: into the composer when the panel opens, back to the launcher when it hides.
  useEffect(() => {
    const target = focusTargetAfter(prevView.current, state.view);
    prevView.current = state.view;
    if (target === "launcher") launcherRef.current?.focus();
    if (target === "composer") {
      const id = requestAnimationFrame(() => panelRef.current?.querySelector("[data-chat-input]")?.focus());
      return () => cancelAnimationFrame(id);
    }
    return undefined;
  }, [state.view]);

  const onPanelKeyDown = useCallback(
    (event) => {
      const action = keyAction({ key: event.key, isComposing: event.nativeEvent?.isComposing }, state.view);
      if (action) {
        event.preventDefault();
        event.stopPropagation();
        dispatch(action);
        return;
      }
      if (event.key !== "Tab") return;
      const nodes = Array.from(panelRef.current?.querySelectorAll(FOCUSABLE_SELECTOR) || []).filter((n) => n.offsetParent !== null || n === document.activeElement);
      const next = trapFocusIndex(nodes.length, nodes.indexOf(document.activeElement), event.shiftKey);
      if (next >= 0) {
        event.preventDefault();
        nodes[next].focus();
      }
    },
    [state.view, dispatch],
  );

  return (
    <div className={styles.root} data-view={state.view} data-scope={scope} data-assistant>
      {expanded ? <div className={styles.scrim} aria-hidden="true" onClick={() => dispatch({ type: "toggle_expand" })} /> : null}
      <button
        ref={launcherRef}
        id="assistant-launcher"
        type="button"
        className={styles.launcher}
        aria-label={launcherLabel(scope, state.unread)}
        title={ASSISTANT_NAME[scope]}
        aria-haspopup="dialog"
        aria-controls="assistant-panel"
        aria-expanded={shown ? "true" : "false"}
        data-hidden={shown || undefined}
        tabIndex={shown ? -1 : 0}
        onClick={() => dispatch({ type: "open" })}
      >
        <ChatIcon />
        {state.unread ? <span className={styles.dot} data-unread-dot aria-hidden="true" /> : null}
      </button>

      <section
        ref={panelRef}
        id="assistant-panel"
        className={styles.panel}
        role="dialog"
        aria-modal={shown ? "true" : undefined}
        aria-labelledby="assistant-title"
        aria-hidden={shown ? undefined : "true"}
        inert={shown ? undefined : true}
        data-view={state.view}
        onKeyDown={onPanelKeyDown}
      >
        <header className={styles.head}>
          {headStart}
          <div className={styles.titles}>
            <strong id="assistant-title" className={styles.title}>
              {title}
            </strong>
            <span className={styles.sub}>{sub}</span>
          </div>
          <button
            type="button"
            className={styles.headBtn}
            data-desktop-only
            aria-label={expanded ? "작게 보기" : "크게 보기"}
            aria-pressed={expanded ? "true" : "false"}
            onClick={() => dispatch({ type: "toggle_expand" })}
          >
            <ExpandIcon expanded={expanded} />
          </button>
          <button type="button" className={styles.headBtn} aria-label="접기 (대화 유지)" onClick={() => dispatch({ type: "minimize" })}>
            <MinimizeIcon />
          </button>
          <button
            type="button"
            className={styles.headBtn}
            aria-label="닫기"
            onClick={() => {
              onClose?.();
              dispatch({ type: "close" });
            }}
          >
            <Icon name="close" />
          </button>
        </header>
        {children}
      </section>
    </div>
  );
}

function StaffBody({ scope, guild, guildLabel, role, roleHint = "", initialView = "closed", initialUnread = false, hasSheet = false }) {
  const [state, dispatch] = useReducer(widgetReducer, { ...INITIAL_WIDGET, view: initialView, unread: initialUnread });
  const onAnswer = useCallback(() => dispatch({ type: "answer" }), []);
  const chat = useOperatorChat({ guild, roleHint, initialConversations: [], onAnswer });
  const loaded = useRef(false);
  const shown = isPanelShown(state.view);

  // Load the conversation list the first time the panel opens (not on every page render).
  useEffect(() => {
    if (shown && !loaded.current) {
      loaded.current = true;
      chat.refreshList();
    }
  }, [shown, chat]);

  const pageHref = `/g/${encodeURIComponent(guild)}/operator-chat${roleHint ? `?role=${encodeURIComponent(roleHint)}` : ""}`;
  const listButton = (
    <button
      type="button"
      className={styles.headBtn}
      aria-label={state.list ? "대화로 돌아가기" : "대화 목록"}
      aria-pressed={state.list ? "true" : "false"}
      onClick={() => dispatch({ type: "toggle_list" })}
    >
      {state.list ? <BackIcon /> : <ListIcon />}
    </button>
  );

  return (
    <Frame
      scope={scope}
      state={state}
      dispatch={dispatch}
      title={state.list ? "대화 목록" : chat.conv?.title || ASSISTANT_NAME[scope]}
      sub={`${guildLabel || guild}${chat.busy ? " · 답하는 중" : ""}`}
      headStart={listButton}
      onClose={() => chat.leave()}
    >
      {state.list ? (
        <div className={styles.listView}>
          <ConversationList chat={chat} onPicked={() => dispatch({ type: "hide_list" })} />
          <a className={styles.pageLink} href={pageHref}>
            전체 화면으로 열기
          </a>
        </div>
      ) : (
        <>
          {chat.conv?.confirmed ? (
            <div className={styles.csvBar}>
              <CsvLinks csvHref={chat.csvHref} />
            </div>
          ) : null}
          <ChatThread chat={chat} compact hasSheet={hasSheet} canAttach={attachAllowedFor(role)} />
        </>
      )}
    </Frame>
  );
}

const ROLE_SUGGESTIONS = Object.freeze({
  member: MEMBER_SUGGESTIONS,
  approver: Object.freeze(["승인할 초안이 있나요?", "지난주 분배 내역은?", "최근 입출금 줄은?"]),
});

async function readAssistantSse(response, onEvent) {
  if (!response.body) return "";
  const decoder = new TextDecoder();
  let buffer = "";
  let answer = "";
  let error = "";
  for await (const chunk of response.body) {
    buffer += decoder.decode(chunk, { stream: true });
    let cut;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      const type = /^event: (.+)$/m.exec(block)?.[1];
      const raw = /^data: (.*)$/m.exec(block)?.[1];
      let data = {};
      try {
        data = JSON.parse(raw || "{}");
      } catch {
        data = {};
      }
      if (type === "status") onEvent?.("status", data);
      if (type === "answer") {
        answer = data.text || "";
        onEvent?.("answer", data);
      }
      if (type === "error") {
        error = data.message || data.code || "";
        onEvent?.("error", data);
      }
    }
  }
  return error || answer;
}

// A member or approver question goes to /g/<guild>/chat (SSE when a job server answers, JSON when the code fallback does).
export async function askRoleQuestion({ guild, question, history = [], period = "", roleHint = "", fetchImpl = globalThis.fetch, onEvent } = {}) {
  const query = roleHint ? `?role=${encodeURIComponent(roleHint)}` : "";
  try {
    const response = await fetchImpl(`/g/${encodeURIComponent(guild)}/chat${query}`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({ question, period, history }),
    });
    const type = response.headers.get("content-type") || "";
    if (type.includes("text/event-stream")) return readAssistantSse(response, onEvent);
    const body = await response.json().catch(() => ({}));
    if (body?.answer) return body.answer;
    return response.status === 401 ? "다시 로그인해요." : "지금은 답하지 못했어요. 잠시 뒤에 다시 물어요.";
  } catch {
    return "지금은 답하지 못했어요. 잠시 뒤에 다시 물어요.";
  }
}

export async function askMemberQuestion(opts) {
  return askRoleQuestion(opts);
}

function RoleBody({ scope, guild, guildLabel, roleHint = "", period = "", initialView = "closed", initialMessages = [] }) {
  const [state, dispatch] = useReducer(widgetReducer, { ...INITIAL_WIDGET, view: initialView });
  const [messages, setMessages] = useState(initialMessages);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const listRef = useRef(null);
  const maxLength = roleMaxUserChars(scope);
  const suggestions = ROLE_SUGGESTIONS[scope] || MEMBER_SUGGESTIONS;

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages.length]);

  async function ask(question) {
    const q = String(question || "").trim();
    if (!q || busy) return;
    setBusy(true);
    setText("");
    const history = messages.map((m) => ({ role: m.role, text: m.text }));
    setMessages((list) => [...list, { role: "user", text: q }]);
    let pending = false;
    const answer = await askRoleQuestion({
      guild,
      question: q,
      history,
      period,
      roleHint,
      onEvent: (type, data) => {
        if (type === "status") {
          pending = true;
          const lookups = Array.isArray(data.lookups) ? data.lookups : [];
          setMessages((list) => {
            const next = [...list];
            const last = next[next.length - 1];
            if (last?.role === "assistant" && last.pending) {
              next[next.length - 1] = { role: "assistant", text: data.text || "확인해볼게요.", lookups, pending: true };
              return next;
            }
            return [...next, { role: "assistant", text: data.text || "확인해볼게요.", lookups, pending: true }];
          });
        }
      },
    });
    setMessages((list) => {
      const next = [...list];
      const last = next[next.length - 1];
      if (pending && last?.role === "assistant" && last.pending) {
        next[next.length - 1] = { role: "assistant", text: answer };
        return next;
      }
      return [...next, { role: "assistant", text: answer }];
    });
    setBusy(false);
    if (!isPanelShown(state.view)) dispatch({ type: "answer" });
  }

  return (
    <Frame scope={scope} state={state} dispatch={dispatch} title={ASSISTANT_NAME[scope]} sub={`${guildLabel || guild}${busy ? " · 답하는 중" : ""}`}>
      <div className={styles.memberThread}>
        <div className={styles.memberMessages} ref={listRef} aria-live="polite" id="assistant-messages">
          {messages.length === 0 ? (
            <div className={styles.memberSuggest} id="assistant-suggestions">
              {suggestions.map((question) => (
                <button key={question} type="button" className={styles.suggestBtn} disabled={busy} onClick={() => ask(question)}>
                  {question}
                </button>
              ))}
            </div>
          ) : null}
          {messages.map((m, index) => (
            <p key={index} className={m.role === "user" ? styles.bubbleUser : styles.bubbleAssistant} data-role={m.role}>
              {m.text}
              {m.lookups?.length ? <span className={styles.lookupStatus}>{m.lookups.join(" · ")}</span> : null}
            </p>
          ))}
        </div>
        <form
          className={styles.memberComposer}
          onSubmit={(event) => {
            event.preventDefault();
            ask(text);
          }}
        >
          <input
            className={styles.memberInput}
            type="text"
            value={text}
            maxLength={maxLength}
            placeholder="물어보세요"
            aria-label="메시지"
            autoComplete="off"
            data-chat-input
            onChange={(event) => setText(event.target.value)}
          />
          <button type="submit" className={styles.memberSend} disabled={busy || !text.trim()} aria-label="보내기">
            <SendIcon />
          </button>
        </form>
      </div>
    </Frame>
  );
}
