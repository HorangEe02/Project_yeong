// 방문 기록 state에서 우리 키만 읽고 쓴다. Next.js의 키(__NA 등)는 Next가 덧씌운 pushState·replaceState가 옮겨 붙인다.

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
export function pushOwn(patch: OwnState): void {
  history.pushState(mergeOwn(history.state, patch), "");
  window.dispatchEvent(new Event(OWN_EVENT));
}

export function replaceOwn(patch: OwnState): void {
  history.replaceState(mergeOwn(history.state, patch), "");
  window.dispatchEvent(new Event(OWN_EVENT));
}
