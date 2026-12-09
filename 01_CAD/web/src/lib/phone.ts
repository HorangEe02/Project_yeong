"use client";

import { useSyncExternalStore } from "react";

/** globals.css의 폰 묶음 @media(max-width:979px)와 같은 조건 */
export const PHONE_QUERY = "(max-width: 979px)";

export function isPhone(): boolean {
  return typeof window !== "undefined" && window.matchMedia(PHONE_QUERY).matches;
}

function subscribe(onChange: () => void) {
  const mq = window.matchMedia(PHONE_QUERY);
  mq.addEventListener("change", onChange);
  return () => mq.removeEventListener("change", onChange);
}

/** 폰 배치인지. 서버에서는 false로 그린다 */
export function usePhone(): boolean {
  return useSyncExternalStore(subscribe, isPhone, () => false);
}
