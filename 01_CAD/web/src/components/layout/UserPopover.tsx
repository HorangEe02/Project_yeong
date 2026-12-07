"use client";

import { useRef } from "react";
import { USER_NAME_KEY, useLocalStorage } from "@/lib/prefs";

export const USER_POPOVER_ID = "user-pop";

/** 사용자 창(2층 펼침 창). popover라서 바깥을 누르거나 Esc를 누르면 닫히고, 펼침 상태도 브라우저가 알린다. */
export default function UserPopover() {
  const [name, setName] = useLocalStorage(USER_NAME_KEY, "");
  const input = useRef<HTMLInputElement>(null);

  return (
    <div
      className="pop"
      id={USER_POPOVER_ID}
      popover="auto"
      role="dialog"
      aria-labelledby="user-h"
      onToggle={(e) => {
        if (e.newState === "open") input.current?.focus();
      }}
    >
      {/* header로 쓰면 창 안인데도 banner 랜드마크로 읽힌다 */}
      <div className="win-h">
        <h2 id="user-h">사용자</h2>
      </div>
      <div className="pad stack">
        <div>
          <label className="field-l" htmlFor="user-name">
            표시 이름
          </label>
          <input
            ref={input}
            className="input"
            id="user-name"
            type="text"
            placeholder="이름"
            autoComplete="nickname"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </div>
        <p className="hint">이 브라우저에만 저장됩니다.</p>
      </div>
    </div>
  );
}
