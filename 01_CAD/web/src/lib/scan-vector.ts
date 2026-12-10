// 확인 창의 복원본 규칙(디자인_양식 14.4)과 등록된 복원본의 안내 줄(14.5). 순수 함수라 Node로 시험한다(scripts/check-scan-vector.mjs).
export type VectorState = "none" | "queued" | "running" | "ready" | "failed";
export type View = "original" | "clean" | "vector";

export const FAIL = "복원본을 만들지 못했습니다.";
export const READY = "복원본이 준비됐습니다.";
export const RESTORED = "모델이 다시 그린 그림입니다.";
export const LOST = "모서리를 바꿔 복원본이 없어졌습니다. 대표 그림은 원본입니다.";

/** 복원본으로 등록한 도면의 안내 줄(디자인_양식 14.5). n은 등록할 때 숫자 대조에서 한쪽에만 있던 토큰 수다. */
export const restoredNote = (n: unknown): string =>
  typeof n === "number" && Number.isInteger(n) && n > 0 ? `${RESTORED} 정리본과 복원본 가운데 한쪽에서만 읽힌 숫자가 ${n}개 있습니다.` : RESTORED;

/** 상태표. make는 버튼 글(없으면 null), locked는 모서리 적용과 등록 대기에 넣기를 끈다. */
export function controls(state: VectorState) {
  const busy = state === "queued" || state === "running";
  return {
    make: busy ? null : state === "none" ? "복원본 만들기" : "복원본 다시 만들기",
    cancel: state === "queued",
    locked: busy,
    discardOff: state === "running", // 도는 변환은 멈추지 않는다
    ready: state === "ready", // 복원본 탭, 대표 그림 복원본, 대조 행, 다른 곳 표시
  };
}

/** 준비됨을 벗어나면 보던 복원본 탭은 정리본으로, 고른 복원본은 원본으로 돌린다. */
export function fallBack(state: VectorState, tab: View, display: View): { tab: View; display: View } {
  if (state === "ready") return { tab, display };
  return { tab: tab === "vector" ? "clean" : tab, display: display === "vector" ? "original" : display };
}

/** 실패 줄. 까닭이 앞 문장과 같거나 비면 한 번만 쓴다. */
export function failLine(error: string): string {
  const why = error.trim();
  return !why || why.replace(/\.$/, "") === FAIL.replace(/\.$/, "") ? FAIL : `${FAIL} ${why}`;
}

/** 창이 열린 동안 상태가 바뀌었을 때의 알림. 알릴 것이 없으면 빈 글. */
export const announce = (prev: VectorState, next: VectorState): string =>
  prev === next ? "" : next === "ready" ? READY : next === "failed" ? FAIL : "";

/** 선 겹침 수치. 소수 둘째 자리, 없으면 "—". */
export const rate = (x: number | null): string => (x == null ? "—" : x.toFixed(2));

/** 다 보이지 않은 토큰 수. 없으면 빈 글. */
export const more = (shown: number, total: number): string => (total > shown ? `외 ${total - shown}개` : "");

/** 복원본으로 등록하려다 409로 확인 필요에 돌아온 카드가 보일 서버 글. 실패 카드는 따로 그리므로 빈 글. */
export const bounceNote = (status: string, error?: string): string => (status === "review" && error ? error : "");

/** apiFetch의 "API 409: {"detail": …}"에서 서버의 글만 꺼낸다. */
export function detailOf(message: string): string {
  const body = message.replace(/^API \d+: /, "");
  try {
    const detail: unknown = JSON.parse(body).detail;
    return typeof detail === "string" ? detail : body;
  } catch {
    return body;
  }
}
