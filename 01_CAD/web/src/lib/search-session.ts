import type { UnifiedSearchResult } from "@/lib/types";

export type Mode = "text" | "image" | "dxf";
export type SearchReq =
  | { mode: "text"; text: string; category: string }
  | { mode: "image" | "dxf"; file: File; category: string };

export interface SearchSession {
  mode: Mode;
  query: string;
  file: File | null;
  category: string;
  formats: string[];
  picked: string | null;
  status: "idle" | "pending" | "done" | "error";
  results: UnifiedSearchResult[] | null; // 형식 칩으로 거르기 전
  error: string | null;
  lastReq: SearchReq | null; // "다시 시도"가 쓴다
  token: number; // 가장 최근에 시작한 검색의 번호
}

export type SearchAction =
  | { type: "mode"; mode: Mode }
  | { type: "query"; query: string }
  | { type: "category"; category: string }
  | { type: "format"; format: string }
  | { type: "file"; file: File | null }
  | { type: "pick"; id: string | null }
  | { type: "start"; token: number; req: SearchReq }
  | { type: "done"; token: number; results: UnifiedSearchResult[] }
  | { type: "fail"; token: number; error: string };

export const INITIAL: SearchSession = {
  mode: "text",
  query: "",
  file: null,
  category: "",
  formats: [],
  picked: null,
  status: "idle",
  results: null,
  error: null,
  lastReq: null,
  token: 0,
};

export function reduce(s: SearchSession, a: SearchAction): SearchSession {
  switch (a.type) {
    case "mode":
      return { ...s, mode: a.mode, file: null };
    case "query":
      return { ...s, query: a.query };
    case "category":
      return { ...s, category: a.category };
    case "format":
      return { ...s, formats: s.formats.includes(a.format) ? s.formats.filter((x) => x !== a.format) : [...s.formats, a.format] };
    case "file":
      return { ...s, file: a.file };
    case "pick":
      return { ...s, picked: a.id };
    case "start":
      return { ...s, picked: null, results: null, error: null, status: "pending", lastReq: a.req, token: a.token };
    case "done":
      return a.token === s.token ? { ...s, status: "done", results: a.results } : s;
    case "fail":
      return a.token === s.token ? { ...s, status: "error", error: a.error } : s;
  }
}

/** 데스크톱은 고른 줄이 없거나 사라지면 첫 줄을 보인다. 폰은 저절로 고르지 않는다. */
export function selectedOf(
  results: UnifiedSearchResult[] | undefined,
  picked: string | null,
  phone: boolean,
): UnifiedSearchResult | undefined {
  return results?.find((r) => r.record_id === picked) ?? (phone ? undefined : results?.[0]);
}
