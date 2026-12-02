// AI 대화창(D109, 모든 역할 공통) 상태. 화면 없이 시험할 수 있게 순수 함수로 둔다.
// view: "closed"(런처만) | "open"(오른쪽 아래 둥근 창) | "expanded"(가운데 큰 창)
//       | "minimized"(런처로 접힘, 대화 유지).
// 권한은 서버가 판정한다. 여기 역할 검사는 런처를 그릴지 말지와 어떤 대화를 그릴지뿐이다.
import { ASSISTANT_SCOPES, launcherLabel as scopeLauncherLabel } from "../scope.js";

export { isAnswerEvent } from "../../operator-chat/client/answer-event.js";

export const WIDGET_ROLES = ASSISTANT_SCOPES;

export const INITIAL_WIDGET = Object.freeze({ view: "closed", unread: false, list: false });

export function widgetVisibleFor(role) {
  return WIDGET_ROLES.includes(role);
}

// D100: only the operator gets the attach control (the route refuses a file from anyone else).
export function attachAllowedFor(role) {
  return role === "operator";
}

export function isPanelShown(view) {
  return view === "open" || view === "expanded";
}

export function widgetReducer(state, action) {
  switch (action?.type) {
    case "open":
      // Opening from the launcher restores the last size (expanded stays expanded).
      return { ...state, view: state.view === "expanded" || state.lastView === "expanded" ? "expanded" : "open", unread: false };
    case "toggle_expand":
      if (!isPanelShown(state.view)) return state;
      return { ...state, view: state.view === "expanded" ? "open" : "expanded" };
    case "minimize":
      if (!isPanelShown(state.view)) return state;
      return { ...state, view: "minimized", lastView: state.view, list: false };
    case "close":
      return { ...state, view: "closed", lastView: "open", unread: false, list: false };
    case "answer":
      // An assistant answer arrived. Only a hidden panel marks it unread.
      return isPanelShown(state.view) ? state : { ...state, unread: true };
    case "toggle_list":
      if (!isPanelShown(state.view)) return state;
      return { ...state, list: !state.list };
    case "hide_list":
      return state.list ? { ...state, list: false } : state;
    default:
      return state;
  }
}

// Where focus goes after a view change: into the composer when the panel opens,
// back to the launcher when it is minimized or closed.
export function focusTargetAfter(prevView, nextView) {
  if (prevView === nextView) return null;
  if (isPanelShown(nextView) && !isPanelShown(prevView)) return "composer";
  if (!isPanelShown(nextView) && isPanelShown(prevView)) return "launcher";
  return null;
}

// Keyboard inside the open panel. Esc minimizes (a still-composing IME Esc is ignored).
export function keyAction(event, view) {
  if (!isPanelShown(view)) return null;
  if (event.key === "Escape" && !event.isComposing) return { type: "minimize" };
  return null;
}

// Focus trap: given how many focusable elements the panel has and which one is
// active (-1 when focus is outside), return the index Tab should move to, or -1
// to let the browser handle it.
export function trapFocusIndex(count, activeIndex, shiftKey) {
  if (count <= 0) return -1;
  if (activeIndex < 0) return shiftKey ? count - 1 : 0;
  if (shiftKey && activeIndex === 0) return count - 1;
  if (!shiftKey && activeIndex === count - 1) return 0;
  return -1;
}

export const FOCUSABLE_SELECTOR = [
  "a[href]",
  "button:not([disabled])",
  "textarea:not([disabled])",
  "input:not([disabled]):not([type=hidden])",
  "select:not([disabled])",
  "summary",
  "[tabindex]:not([tabindex='-1'])",
].join(",");

export function launcherLabel(scope, unread = false) {
  return scopeLauncherLabel(scope, unread);
}
