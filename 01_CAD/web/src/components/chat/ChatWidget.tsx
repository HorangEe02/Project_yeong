"use client";

import { useEffect, useRef, useState, type CSSProperties, type FormEvent, type KeyboardEvent } from "react";
import { ArrowUp, MessageCircle, Plus, X } from "lucide-react";
import { useChat } from "@/lib/chat";
import Markdown from "@/components/Markdown";
import { ownState, pushOwn } from "@/lib/history-state";
import { isPhone } from "@/lib/phone";

const SUGGESTIONS = ["재질 알려줘", "분류가 뭐야?", "몇 번째 개정이야?"];

/** 도면 도우미. layout에 한 번만 두므로 화면을 옮겨도 열림 상태와 대화가 남는다. */
export default function ChatWidget() {
  const { subject, items, open, busy, setOpen, send, retry, reset } = useChat();
  const [draft, setDraft] = useState("");
  const fab = useRef<HTMLButtonElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const log = useRef<HTMLDivElement>(null);

  // 이 창이 방문 기록 칸을 가졌는지. 980px 이상에서는 칸을 넣지 않으므로 거기서는 늘 false다:
  // 그래야 "뒤로"로 화면을 옮겨도 창이 남는다(popstate는 칸을 가진 창만 닫는다)
  const owned = useRef(false);
  const refocus = useRef(false);

  // 열면 입력칸으로 간다
  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);

  // 폰에서는 어디서 열든(여는 버튼, 분석 화면의 버튼) 칸을 한 번 넣어 "뒤로"가 창을 닫게 한다.
  // 닫혀 있는데 표시가 남았으면(새로 고친 뒤) 지운다
  useEffect(() => {
    if (open) {
      if (!isPhone()) return;
      if (!ownState(history.state).chat) pushOwn({ chat: true });
      owned.current = true;
    } else {
      owned.current = false;
      if (ownState(history.state).chat) {
        // replaceOwn을 쓰지 않는다: 마운트 때는 Next가 아직 replaceState를 덧씌우기 전이라 Next의 키가 떨어진다
        const rest = { ...history.state };
        delete rest.chat;
        history.replaceState(rest, "");
      }
      // 폰에서는 열려 있는 동안 여는 버튼이 display:none이라 닫힌 뒤에 포커스를 줘야 한다
      if (refocus.current) fab.current?.focus();
      refocus.current = false;
    }
  }, [open]);

  useEffect(() => {
    const onPop = () => {
      if (ownState(history.state).chat) return;
      if (open && owned.current) {
        owned.current = false;
        refocus.current = true;
        setOpen(false);
      }
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, [open, setOpen]);

  // 칸이 있으면 "뒤로"가 닫고(popstate가 이어받는다), 없으면 바로 닫는다
  const close = () => {
    if (ownState(history.state).chat) {
      history.back();
      return;
    }
    owned.current = false;
    refocus.current = true;
    setOpen(false);
  };

  // 새 말이 오면 맨 아래로 내린다
  useEffect(() => {
    log.current?.scrollTo({ top: log.current.scrollHeight });
  }, [items]);

  // 포커스가 창 안이나 여는 버튼에 있을 때만 Esc가 닫는다
  const closeOnEscape = (e: KeyboardEvent) => {
    if (e.key !== "Escape" || !open) return;
    close();
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const question = draft.trim();
    if (!question || busy) return;
    setDraft("");
    send(question);
  };

  return (
    <>
      <section
        className="chat"
        id="chat"
        role="dialog"
        aria-label="도면 도우미"
        tabIndex={-1}
        hidden={!open}
        onKeyDown={closeOnEscape}
      >
        {/* header로 쓰면 창 안인데도 banner 랜드마크로 읽힌다 */}
        <div className="chat-h">
          {/* eslint-disable-next-line @next/next/no-img-element -- 32px 고정 그림. 옆의 이름이 뜻을 전하므로 대체 글은 비운다 */}
          <img src="/art/mascot-64.png" alt="" width={32} height={32} />
          <strong>도면 도우미</strong>
          <span className="tag">{subject ? `${subject.label} 기준` : "도면 없음"}</span>
          <button
            className="icon-btn"
            type="button"
            aria-label="새 대화"
            title="새 대화"
            onClick={() => {
              reset();
              input.current?.focus();
            }}
          >
            <Plus className="ic" aria-hidden="true" />
          </button>
          <button
            className="icon-btn"
            type="button"
            aria-label="닫기"
            title="닫기"
            onClick={close}
          >
            <X className="ic" aria-hidden="true" />
          </button>
        </div>

        <div className="chat-log" ref={log} role="log" aria-label="대화" tabIndex={0}>
          {items.map((item) => {
            switch (item.type) {
              case "greet":
                return (
                  <div key={item.key} className="contents">
                    {/* eslint-disable-next-line @next/next/no-img-element -- 인사 자리의 마스코트. 뜻은 아래 글이 전한다 */}
                    <img className="chat-face" src="/art/mascot-144.png" alt="" width={72} height={72} />
                    <p className="msg bot">{item.text}</p>
                  </div>
                );
              case "note":
                return (
                  <p key={item.key} className="note">
                    {item.text}
                  </p>
                );
              case "pending":
                return (
                  <p key={item.key} className="msg bot text-text-tertiary">
                    답을 쓰는 중
                  </p>
                );
              case "error":
                return (
                  <div key={item.key} className="alert">
                    <i className="dot" style={{ "--c": "var(--err)" } as CSSProperties} />
                    <span>답을 받지 못했습니다</span>
                    <button className="btn sm" type="button" disabled={busy} onClick={() => retry(item.key, item.question)}>
                      다시 보내기
                    </button>
                  </div>
                );
              case "bot":
                return <Markdown key={item.key} className="msg bot" text={item.text} />;
              default:
                return (
                  <p key={item.key} className={`msg ${item.type} whitespace-pre-wrap`}>
                    {item.text}
                  </p>
                );
            }
          })}
        </div>

        {/* 추천 질문은 모두 기준 도면을 묻는 것이라 기준이 없으면 숨긴다 */}
        {subject && (
          <div className="chips chat-sug" role="group" aria-label="추천 질문">
            {SUGGESTIONS.map((q) => (
              <button key={q} className="chip" type="button" disabled={busy} onClick={() => send(q)}>
                {q}
              </button>
            ))}
          </div>
        )}

        <form className="search chat-in" onSubmit={submit}>
          <input
            ref={input}
            type="text"
            aria-label="질문"
            placeholder={subject ? "이 도면에 대해 물어보세요" : "도면을 먼저 골라 주세요"}
            autoComplete="off"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
          />
          <button className="icon-btn fill send" type="submit" aria-label="보내기" title="보내기" disabled={busy}>
            <ArrowUp className="ic" aria-hidden="true" />
          </button>
        </form>
      </section>

      {/* 이름은 그대로 두고 열림과 닫힘은 aria-expanded로만 알린다 */}
      <button
        ref={fab}
        className="chat-fab"
        type="button"
        aria-label="도면 도우미"
        aria-expanded={open}
        aria-controls="chat"
        title="도면 도우미"
        onClick={() => (open ? close() : setOpen(true))}
        onKeyDown={closeOnEscape}
      >
        <MessageCircle className="ic i-open" aria-hidden="true" />
        <X className="ic i-close" aria-hidden="true" />
      </button>
    </>
  );
}
