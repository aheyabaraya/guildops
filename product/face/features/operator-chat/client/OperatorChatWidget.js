"use client";

// 총무 AI 떠 있는 대화창. 오른쪽 아래 둥근 런처 → 둥근 창(모서리·그림자·화면 가장자리 여백).
// 접기(대화 유지)·크게(가운데)·닫기. 375px에서는 위 모서리가 둥근 아래 시트.
// 총무·승인자에게만 그린다. 서버 라우트는 그대로 구성원을 거절한다.
import { useCallback, useEffect, useReducer, useRef } from "react";

import { Icon } from "../../../components/ui/icons";
import { ChatThread, ConversationList, CsvLinks } from "./OperatorChat";
import { useOperatorChat } from "./useOperatorChat";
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
  widgetVisibleFor,
} from "./widget-state";
import styles from "./OperatorChatWidget.module.css";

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

export function OperatorChatWidget(props) {
  // Members never get the launcher (and the routes refuse them anyway).
  if (!widgetVisibleFor(props.role)) return null;
  return <WidgetBody {...props} />;
}

function WidgetBody({ guild, guildLabel, role, roleHint = "", initialView = "closed", initialUnread = false, hasSheet = false }) {
  const [state, dispatch] = useReducer(widgetReducer, { ...INITIAL_WIDGET, view: initialView, unread: initialUnread });
  const onAnswer = useCallback(() => dispatch({ type: "answer" }), []);
  const chat = useOperatorChat({ guild, roleHint, initialConversations: [], onAnswer });
  const launcherRef = useRef(null);
  const panelRef = useRef(null);
  const prevView = useRef(state.view);
  const loaded = useRef(false);
  const shown = isPanelShown(state.view);

  useKeyboardInset(panelRef, shown);

  // Load the conversation list the first time the panel opens (not on every page render).
  useEffect(() => {
    if (shown && !loaded.current) {
      loaded.current = true;
      chat.refreshList();
    }
  }, [shown, chat]);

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
    [state.view],
  );

  const expanded = state.view === "expanded";
  const title = chat.conv?.title || "총무 AI";
  const pageHref = `/g/${encodeURIComponent(guild)}/operator-chat${roleHint ? `?role=${encodeURIComponent(roleHint)}` : ""}`;

  return (
    <div className={styles.root} data-view={state.view} data-operator-chat-widget>
      {expanded ? <div className={styles.scrim} aria-hidden="true" onClick={() => dispatch({ type: "toggle_expand" })} /> : null}
      <button
        ref={launcherRef}
        id="operator-chat-launcher"
        type="button"
        className={styles.launcher}
        aria-label={launcherLabel(state.unread)}
        title="시트 넣기와 분배 작업을 대화로 도와요"
        aria-haspopup="dialog"
        aria-controls="operator-chat-panel"
        aria-expanded={shown ? "true" : "false"}
        data-hidden={shown || undefined}
        tabIndex={shown ? -1 : 0}
        onClick={() => dispatch({ type: "open" })}
      >
        <ChatIcon />
        <span className={styles.launcherText}>총무 AI</span>
        {state.unread ? <span className={styles.dot} data-unread-dot aria-hidden="true" /> : null}
      </button>

      <section
        ref={panelRef}
        id="operator-chat-panel"
        className={styles.panel}
        role="dialog"
        aria-modal={shown ? "true" : undefined}
        aria-labelledby="operator-chat-title"
        aria-hidden={shown ? undefined : "true"}
        inert={shown ? undefined : true}
        data-view={state.view}
        onKeyDown={onPanelKeyDown}
      >
        <header className={styles.head}>
          <button
            type="button"
            className={styles.headBtn}
            aria-label={state.list ? "대화로 돌아가기" : "대화 목록"}
            aria-pressed={state.list ? "true" : "false"}
            onClick={() => dispatch({ type: "toggle_list" })}
          >
            {state.list ? <BackIcon /> : <ListIcon />}
          </button>
          <div className={styles.titles}>
            <strong id="operator-chat-title" className={styles.title}>
              {state.list ? "대화 목록" : title}
            </strong>
            <span className={styles.sub}>
              {guildLabel || guild} · 총무 AI {chat.busy ? "· 답하는 중" : ""}
            </span>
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
              chat.leave();
              dispatch({ type: "close" });
            }}
          >
            <Icon name="close" />
          </button>
        </header>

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
      </section>
    </div>
  );
}
