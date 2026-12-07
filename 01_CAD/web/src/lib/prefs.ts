"use client";

import { useCallback, useSyncExternalStore } from "react";

export const LANGUAGE_KEY = "cad_language_pref";
export const USER_NAME_KEY = "cad_user_name";

const listeners = new Set<() => void>();

function subscribe(onChange: () => void) {
  listeners.add(onChange);
  window.addEventListener("storage", onChange);
  return () => {
    listeners.delete(onChange);
    window.removeEventListener("storage", onChange);
  };
}

/** localStorage 값 하나. 서버에서는 기본값으로 그리고, 브라우저에서 저장된 값으로 바뀐다. */
export function useLocalStorage(key: string, fallback: string): [string, (value: string) => void] {
  const value = useSyncExternalStore(
    subscribe,
    () => localStorage.getItem(key) ?? fallback,
    () => fallback
  );
  const set = useCallback(
    (next: string) => {
      localStorage.setItem(key, next);
      listeners.forEach((notify) => notify());
    },
    [key]
  );
  return [value, set];
}

/** 설정 창의 "AI 답변 언어"를 질문 끝에 붙인다. 서버는 받은 질문대로 답한다. */
export function answerLanguageSuffix(): string {
  const pref = localStorage.getItem(LANGUAGE_KEY) || "both";
  if (pref === "en") return " Answer in English only.";
  if (pref === "ko") return " 한국어로만 답변하세요.";
  return "";
}

/** 분석 화면의 "설명 만들기"가 보내는 질문. */
export function descriptionPrompt(): string {
  const pref = localStorage.getItem(LANGUAGE_KEY) || "both";
  const language =
    pref === "en"
      ? "Answer in English only."
      : pref === "ko"
        ? "한국어로만 답변하세요. 모든 내용을 한국어로 작성해주세요."
        : "Answer in both English and Korean.";
  return `You are an expert mechanical engineer. Describe this technical drawing in detail including Part Type, Key Features, Dimensions, Material, and Application. ${language}`;
}
