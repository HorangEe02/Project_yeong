"use client";

import { useId, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import type { StatsResponse, PaginatedResponse } from "@/lib/types";
import { Select } from "@/components/ui";

/** 도면 하나를 고르는 칸. 목록에서는 분류를 먼저 고르고 그 분류의 도면 100건까지를 불러온다.
 *  목록과 ID 입력을 바꾸는 버튼은 패널이 둔다(치수 비교는 버튼 하나가 두 칸을 함께 바꾼다). */
export default function DrawingSelector({
  label,
  manual,
  value,
  onChange,
}: {
  /** 칸 위 이름("도면 A"). 없으면 선택 상자만 둔다. */
  label?: string;
  manual: boolean;
  value: string;
  /** name은 고른 도면의 파일 이름. ID로 넣었으면 ID다. */
  onChange: (drawingId: string, name: string) => void;
}) {
  const id = useId();
  const [category, setCategory] = useState("");

  const { data: stats } = useQuery({
    queryKey: ["stats"],
    queryFn: () => apiFetch<StatsResponse>("/stats"),
  });

  const { data: drawings, isLoading } = useQuery({
    queryKey: ["drawings-by-category", category],
    queryFn: () => apiFetch<PaginatedResponse>(`/drawings?category=${encodeURIComponent(category)}&page_size=100`),
    enabled: !!category && !manual,
  });

  const fieldLabel = label && (
    <label className="field-l" htmlFor={id}>
      {label}
    </label>
  );

  if (manual) {
    const input = (
      <input
        className="input mono"
        id={id}
        type="text"
        aria-label={label ? undefined : "도면 ID"}
        placeholder="도면 ID"
        autoComplete="off"
        value={value}
        onChange={(e) => onChange(e.target.value.trim(), e.target.value.trim())}
      />
    );
    return label ? (
      <div>
        {fieldLabel}
        {input}
      </div>
    ) : (
      input
    );
  }

  const categories = stats?.categories ?? [];
  const items = drawings?.items ?? [];
  const selects = (
    <>
      <Select
        label={label ? `${label} 분류` : "분류"}
        block
        value={category}
        onChange={(next) => {
          setCategory(next);
          onChange("", "");
        }}
        options={[
          ["", "분류 고르기"],
          ...categories.map((c): [string, string] => {
            const n = stats?.category_counts?.[c];
            return [c, `${c.replace(/_/g, " ")}${n ? ` (${n})` : ""}`];
          }),
        ]}
      />
      <Select
        id={id}
        label={label ? undefined : "도면"}
        block
        value={value}
        disabled={!category || isLoading}
        onChange={(next) => onChange(next, items.find((d) => d.drawing_id === next)?.file_name ?? next)}
        options={[
          ["", isLoading ? "불러오는 중" : category ? "도면 고르기" : "분류를 먼저 고르세요"],
          ...items.map((d): [string, string] => [d.drawing_id, `${d.file_name} (${d.drawing_id.slice(0, 8)})`]),
        ]}
      />
    </>
  );

  return label ? (
    <div>
      {fieldLabel}
      <div className="stack">{selects}</div>
    </div>
  ) : (
    selects
  );
}
