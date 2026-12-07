"use client";

import { useRef, useState, type CSSProperties, type Ref } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { LANGUAGE_KEY, useLocalStorage } from "@/lib/prefs";
import type { StatsResponse } from "@/lib/types";
import { Row, Seg, Select } from "@/components/ui";

interface ModelInfo {
  name: string;
  size: string;
  modified: string;
}

/** 도면을 읽을 수 있는 모델(VLM)만 고르게 한다. */
const CAD_MODEL_PREFIXES = ["gemma4", "qwen3.5", "qwen3", "llava", "bakllava"];
const isCadModel = (name: string) => CAD_MODEL_PREFIXES.some((p) => name.toLowerCase().startsWith(p));

const LANGUAGES = [
  ["ko", "한국어"],
  ["en", "영어"],
  ["both", "둘 다"],
] as const;

/** 설정 창(3층). <dialog>를 showModal()로 열어 가림막, 포커스 가두기, Esc, 닫은 뒤 포커스 되돌리기를 브라우저에 맡긴다. */
export default function SettingsDialog({ ref }: { ref: Ref<HTMLDialogElement> }) {
  const queryClient = useQueryClient();
  const [language, setLanguage] = useLocalStorage(LANGUAGE_KEY, "both");
  const [picked, setPicked] = useState<string | null>(null);
  const [applied, setApplied] = useState<string | null>(null);
  const select = useRef<HTMLSpanElement>(null);

  const { data: stats } = useQuery({
    queryKey: ["stats"],
    queryFn: () => apiFetch<StatsResponse>("/stats"),
  });
  const models = useQuery({
    queryKey: ["models"],
    queryFn: () => apiFetch<{ models: ModelInfo[] }>("/models"),
    retry: false,
  });

  const all = models.data?.models ?? [];
  const readable = all.filter((m) => isCadModel(m.name));
  const shown = readable.length > 0 ? readable : all;
  const active = applied ?? stats?.ollama_model ?? "";
  const selected = picked ?? (shown.some((m) => m.name === active) ? active : (shown[0]?.name ?? ""));

  const change = useMutation({
    mutationFn: (model: string) =>
      apiFetch<{ status: string; model: string }>("/settings/model", {
        method: "PUT",
        body: JSON.stringify({ model }),
      }),
    onSuccess: (data, model) => {
      setApplied(data.model || model);
      queryClient.invalidateQueries({ queryKey: ["stats"] });
      // 방금 누른 버튼이 비활성이 되므로 포커스를 선택 상자로 옮긴다
      select.current?.querySelector("select")?.focus();
    },
  });

  return (
    <dialog
      ref={ref}
      className="modal"
      aria-labelledby="set-h"
      // 가림막(dialog 자신)을 누르면 닫는다
      onClick={(e) => {
        if (e.target === e.currentTarget) e.currentTarget.close();
      }}
      // 바꾸지 않고 닫으면 고른 것을 버린다
      onClose={() => {
        setPicked(null);
        change.reset();
      }}
    >
      <div className="win-h">
        <h2 id="set-h">설정</h2>
        <form method="dialog">
          <button className="icon-btn" type="submit" aria-label="닫기" title="닫기">
            <X className="ic" aria-hidden="true" />
          </button>
        </form>
      </div>

      <h3 className="panel-h">LLM 모델</h3>
      <dl className="rows">
        <Row label="지금 쓰는 모델" mono={!!active}>
          {active || "자동 선택"}
        </Row>
        {shown.length > 0 && (
          <Row label={<label htmlFor="set-model">바꿀 모델</label>}>
            <span ref={select}>
              <Select
                id="set-model"
                value={selected}
                onChange={(model) => {
                  setPicked(model);
                  change.reset();
                }}
                options={shown.map((m) => [m.name, m.size ? `${m.name} (${m.size})` : m.name] as const)}
              />
            </span>
          </Row>
        )}
      </dl>
      <div className="pad stack">
        {shown.length === 0 ? (
          <p className="hint">{models.isPending ? "모델 목록을 받는 중입니다" : "모델 목록을 받지 못했습니다"}</p>
        ) : (
          <>
            {readable.length > 0 && readable.length < all.length && (
              <p className="hint">
                설치된 모델 {all.length}개 가운데 도면을 읽을 수 있는 {readable.length}개만 보입니다.
              </p>
            )}
            <div className="btn-row">
              <button
                className="btn"
                type="button"
                disabled={change.isPending || !selected || selected === active}
                onClick={() => change.mutate(selected)}
              >
                {change.isPending ? "바꾸는 중" : "모델 바꾸기"}
              </button>
              <span className="hint btn-row" role="status">
                {change.isSuccess && "모델을 바꿨습니다"}
                {change.isError && (
                  <>
                    <i className="dot" style={{ "--c": "var(--err)", margin: 0 } as CSSProperties} />
                    모델을 바꾸지 못했습니다
                  </>
                )}
              </span>
            </div>
          </>
        )}
      </div>

      <h3 className="panel-h">
        AI 답변 언어
      </h3>
      <div className="pad stack">
        <Seg label="AI 답변 언어" options={LANGUAGES} value={language as "ko" | "en" | "both"} onChange={setLanguage} />
        <p className="hint">도면 도우미가 이 언어로 답합니다. 고르면 바로 저장됩니다.</p>
      </div>
    </dialog>
  );
}
