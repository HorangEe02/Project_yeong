"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { apiFetch, apiStreamSSE } from "@/lib/api";
import { answerLanguageSuffix } from "@/lib/prefs";
import type { AskResponse } from "@/lib/types";

/** 도면 도우미가 답할 때 기준으로 삼는 도면. 화면이 정한다.
 *  등록된 도면이면 ID로 묻고(답이 한 번에 온다), 올린 파일이면 파일을 실어 묻는다(답이 글자 단위로 온다). */
export type ChatSubject =
  | { kind: "id"; id: string; label: string }
  | { kind: "file"; file: File; label: string };

export type ChatItem = { key: number } & (
  | { type: "greet" | "me" | "bot" | "note"; text: string }
  | { type: "pending" }
  | { type: "error"; question: string }
);

type NewItem = ChatItem extends infer T ? (T extends { key: number } ? Omit<T, "key"> : never) : never;

const NO_SUBJECT =
  "지금 화면에는 기준 도면이 없습니다. 검색이나 도구에서 도면을 고르면 그 도면을 놓고 답합니다.";

function greeting(subject: ChatSubject | null): string {
  return subject
    ? `지금 보는 도면은 ${subject.label}입니다. 질문마다 따로 답하므로 앞 질문을 이어서 묻지는 못합니다.`
    : NO_SUBJECT;
}

function sameSubject(a: ChatSubject | null, b: ChatSubject | null): boolean {
  if (!a || !b) return a === b;
  if (a.kind === "id" && b.kind === "id") return a.id === b.id && a.label === b.label;
  if (a.kind === "file" && b.kind === "file") return a.file === b.file;
  return false;
}

interface ChatValue {
  subject: ChatSubject | null;
  items: ChatItem[];
  open: boolean;
  busy: boolean;
  setOpen: (open: boolean) => void;
  setSubject: (subject: ChatSubject | null) => void;
  send: (question: string) => void;
  retry: (key: number, question: string) => void;
  reset: () => void;
}

const ChatContext = createContext<ChatValue | null>(null);

export function ChatProvider({ children }: { children: ReactNode }) {
  const [subject, setSubjectState] = useState<ChatSubject | null>(null);
  const [items, setItems] = useState<ChatItem[]>(() => [{ key: 0, type: "greet", text: greeting(null) }]);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const subjectRef = useRef<ChatSubject | null>(null);
  const nextKey = useRef(1);

  const put = useCallback((key: number, item: NewItem) => {
    setItems((prev) => prev.map((it) => (it.key === key ? ({ ...item, key } as ChatItem) : it)));
  }, []);

  const setSubject = useCallback((next: ChatSubject | null) => {
    if (sameSubject(subjectRef.current, next)) return;
    subjectRef.current = next;
    setSubjectState(next);
    // 대화는 지우지 않고 한 줄로 알린다. 탭만 옮겨 다녀 알림이 잇달아 생기면 마지막 한 줄만 남긴다
    const note: ChatItem = {
      key: nextKey.current++,
      type: "note",
      text: next ? `기준 도면: ${next.label}` : "기준 도면 없음",
    };
    setItems((prev) => {
      // 아직 아무것도 묻지 않았으면 첫 인사를 새 기준에 맞춰 다시 쓴다
      if (prev.every((it) => it.type === "greet" || it.type === "note")) {
        return [{ key: note.key, type: "greet", text: greeting(next) }];
      }
      return prev.at(-1)?.type === "note" ? [...prev.slice(0, -1), note] : [...prev, note];
    });
  }, []);

  const ask = useCallback(
    async (key: number, question: string, target: ChatSubject) => {
      setBusy(true);
      const full = question + answerLanguageSuffix();
      try {
        if (target.kind === "id") {
          const res = await apiFetch<AskResponse>(`/drawings/${encodeURIComponent(target.id)}/ask`, {
            method: "POST",
            body: JSON.stringify({ question: full }),
          });
          put(key, { type: "bot", text: res.answer });
        } else {
          const form = new FormData();
          form.append("file", target.file);
          let text = "";
          let failed = false;
          await apiStreamSSE(
            "/drawings/analyze/stream",
            form,
            { question: full, num_predict: "2048" },
            (token) => {
              text += token;
              put(key, { type: "bot", text });
            },
            () => {},
            () => {
              failed = true;
            }
          );
          if (failed || !text) put(key, { type: "error", question });
        }
      } catch {
        put(key, { type: "error", question });
      } finally {
        setBusy(false);
      }
    },
    [put]
  );

  const send = useCallback(
    (question: string) => {
      const target = subjectRef.current;
      const meKey = nextKey.current++;
      const answerKey = nextKey.current++;
      setItems((prev) => [
        ...prev,
        { key: meKey, type: "me", text: question },
        target ? { key: answerKey, type: "pending" } : { key: answerKey, type: "bot", text: NO_SUBJECT },
      ]);
      if (target) void ask(answerKey, question, target);
    },
    [ask]
  );

  const retry = useCallback(
    (key: number, question: string) => {
      const target = subjectRef.current;
      if (!target) {
        put(key, { type: "bot", text: NO_SUBJECT });
        return;
      }
      put(key, { type: "pending" });
      void ask(key, question, target);
    },
    [ask, put]
  );

  const reset = useCallback(() => {
    setItems([{ key: nextKey.current++, type: "greet", text: greeting(subjectRef.current) }]);
  }, []);

  const value = useMemo(
    () => ({ subject, items, open, busy, setOpen, setSubject, send, retry, reset }),
    [subject, items, open, busy, setSubject, send, retry, reset]
  );

  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
}

export function useChat(): ChatValue {
  const value = useContext(ChatContext);
  if (!value) throw new Error("useChat은 ChatProvider 안에서만 쓴다");
  return value;
}

/** 화면이 기준 도면을 도우미에게 알린다. 화면을 떠나면 기준을 비운다. */
export function useChatSubject(subject: ChatSubject | null) {
  const { setSubject } = useChat();
  useEffect(() => {
    setSubject(subject);
  }, [setSubject, subject]);
  useEffect(() => () => setSubject(null), [setSubject]);
}
