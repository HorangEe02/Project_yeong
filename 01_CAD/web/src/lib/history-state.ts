// 방문 기록 state에서 우리 키를 읽고 쓴다. 쓸 때 Next.js의 키(__NA 등)는 그대로 옮겨 쓴다:
// Next가 pushState·replaceState를 덧씌우기 전에 불려도(마운트 effect) 키가 떨어지지 않게 한다. __NA가 없는 칸은 Next가 지나갈 때 페이지를 새로 읽는다.

export interface OwnState {
  detail?: string;
  chat?: boolean;
}

export const OWN_EVENT = "cadv:ownstate";

/** 우리 키 둘만, 타입이 맞을 때만 */
export function ownState(state: unknown): OwnState {
  const s = (state && typeof state === "object" ? state : {}) as Record<string, unknown>;
  const own: OwnState = {};
  if (typeof s.detail === "string") own.detail = s.detail;
  if (typeof s.chat === "boolean") own.chat = s.chat;
  return own;
}

/** 값이 undefined인 키는 빠진다(ownState가 타입이 맞지 않는 값을 버리므로) */
export function mergeOwn(state: unknown, patch: OwnState): OwnState {
  return ownState({ ...ownState(state), ...patch });
}

// 주소 인자를 주지 않는다: 주소가 그대로라 Next가 화면을 다시 만들지 않는다
function nextState(patch: OwnState): Record<string, unknown> {
  const s = history.state && typeof history.state === "object" ? { ...history.state } : {};
  delete s.detail;
  delete s.chat;
  return { ...s, ...mergeOwn(history.state, patch) };
}

export function pushOwn(patch: OwnState): void {
  history.pushState(nextState(patch), "");
  window.dispatchEvent(new Event(OWN_EVENT));
}

export function replaceOwn(patch: OwnState): void {
  history.replaceState(nextState(patch), "");
  window.dispatchEvent(new Event(OWN_EVENT));
}
