"use client";

import { useCallback, useEffect, useRef, useSyncExternalStore } from "react";
import { OWN_EVENT, ownState, pushOwn, replaceOwn, type OwnState } from "@/lib/history-state";
import { isPhone } from "@/lib/phone";

function subscribe(onChange: () => void) {
  window.addEventListener("popstate", onChange);
  window.addEventListener(OWN_EVENT, onChange);
  return () => {
    window.removeEventListener("popstate", onChange);
    window.removeEventListener(OWN_EVENT, onChange);
  };
}

/** 방문 기록 state의 우리 키 하나. 서버에서는 undefined */
export function useOwn<K extends keyof OwnState>(key: K): OwnState[K] {
  return useSyncExternalStore(
    subscribe,
    () => ownState(history.state)[key],
    () => undefined
  );
}

// 목록으로 돌아올 때 되돌릴 스크롤과 줄. 다른 화면에 갔다 와도(화면이 새로 만들어져도) 남도록 모듈에 둔다
let saved: { name: string; y: number; rowKey: string } | null = null;

/** 폰에서 목록 → 상세 단계. 단계는 주소가 아니라 history.state의 detail에 적는다 */
export function useDetailStep(name: "search" | "dash", valid: boolean) {
  const marked = useOwn("detail") === name;
  const detail = marked && valid;
  const backRef = useRef<HTMLButtonElement>(null);
  const was = useRef(detail);

  const open = useCallback(
    (rowKey: string) => {
      if (!isPhone()) return;
      saved = { name, y: window.scrollY, rowKey };
      pushOwn({ detail: name });
      window.scrollTo(0, 0);
    },
    [name]
  );

  const back = useCallback(() => {
    if (ownState(history.state).detail === name) history.back();
    else replaceOwn({ detail: undefined });
  }, [name]);

  useEffect(() => {
    if (detail && !was.current) backRef.current?.focus();
    if (!detail && was.current && saved?.name === name) {
      window.scrollTo(0, saved.y);
      document.querySelector<HTMLElement>(`[data-row="${CSS.escape(saved.rowKey)}"]`)?.focus({ preventScroll: true });
    }
    was.current = detail;
  }, [detail, name]);

  // 새로 고친 뒤나 결과에서 빠진 도면이면 남은 표시를 지운다
  useEffect(() => {
    if (marked && !valid) replaceOwn({ detail: undefined });
  }, [marked, valid]);

  return { detail, open, back, backRef };
}
