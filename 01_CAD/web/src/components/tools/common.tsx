"use client";

import type { ReactNode } from "react";
import { RefreshCw } from "lucide-react";

/** 도구 하나가 세 열(입력, 결과, 요약)을 함께 그린다. 가운데 위의 작은 탭은 화면이 넘겨준다. */
export function ToolColumns({
  tabs,
  input,
  result,
  summary,
}: {
  tabs: ReactNode;
  input: ReactNode;
  result: ReactNode;
  summary: ReactNode;
}) {
  return (
    <>
      <aside className="col" aria-label="도구 입력">
        {input}
      </aside>
      <main className="col" aria-label="도구 결과">
        {tabs}
        {result}
      </main>
      <aside className="col right" aria-label="요약">
        <div className="scroll">{summary}</div>
      </aside>
    </>
  );
}

/** apiFetch가 던진 "API 404: {"detail":"…"}"에서 서버가 준 글만 꺼낸다. 모양이 다르면 받은 글 그대로 둔다. */
export function reason(error: Error): string {
  const body = error.message.replace(/^\w+ \d+: /, "");
  try {
    const parsed: unknown = JSON.parse(body);
    if (parsed && typeof parsed === "object" && "detail" in parsed && typeof parsed.detail === "string") {
      return parsed.detail;
    }
  } catch {
    // JSON이 아니면 받은 글을 그대로 쓴다
  }
  return body;
}

/** 결과 머리와 그림 설명에 적는 도면 이름. ID로 넣은 도면은 이름을 모르므로 ID만 적는다. */
export function drawingText({ id, name }: { id: string; name: string }): string {
  return name && name !== id ? `${name} · ${id.slice(0, 8)}` : id;
}

/** 결과 전 요약 패널. */
export function NoSummary() {
  return (
    <section className="panel">
      <h2 className="panel-h">요약</h2>
      <div className="pad">
        <p className="hint">결과가 나오면 여기에 요약이 나옵니다.</p>
      </div>
    </section>
  );
}

/** 고를 것이 없는 도구(버전 이력, 피드백 통계)의 왼쪽 패널. */
export function LoadPanel({ onReload, busy }: { onReload: () => void; busy: boolean }) {
  return (
    <section className="panel">
      <h2 className="panel-h">불러오기</h2>
      <div className="pad stack">
        <p className="hint">고를 것이 없는 도구입니다. 탭을 열면 바로 불러옵니다.</p>
        <button className="btn" type="button" onClick={onReload} disabled={busy}>
          <RefreshCw className="ic" aria-hidden="true" />
          {busy ? "불러오는 중" : "다시 불러오기"}
        </button>
      </div>
    </section>
  );
}

/** 결과 표 패널의 머리. 샘플처럼 패널 머리 줄에 h2를 둔다. */
export function TableHead({ title, meta }: { title: string; meta?: ReactNode }) {
  return (
    <div className="panel-h">
      <h2 style={{ font: "inherit" }}>{title}</h2>
      {meta != null && <span className="meta">{meta}</span>}
    </div>
  );
}
