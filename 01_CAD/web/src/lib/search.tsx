"use client";

import { createContext, useCallback, useContext, useMemo, useReducer, useRef, type ReactNode } from "react";
import { apiFetch, apiUpload } from "@/lib/api";
import { INITIAL, reduce, type SearchAction, type SearchReq, type SearchSession } from "@/lib/search-session";
import type { SearchResult, UnifiedSearchRequest, UnifiedSearchResult } from "@/lib/types";

export const UPLOAD = {
  image: { path: "/drawings/search/image", accept: ".png,.jpg,.jpeg,.bmp,.tiff", pick: "이미지 고르기", kinds: "PNG, JPG, BMP, TIFF" },
  dxf: { path: "/drawings/search/dxf", accept: ".dxf", pick: "DXF 고르기", kinds: "DXF" },
} as const;

/** 이미지·DXF 검색의 응답(SearchResult)을 통합 검색의 모양으로 맞춘다. 채널 점수는 서버가 주지 않는다. */
function toUnified(r: SearchResult): UnifiedSearchResult {
  return {
    record_id: r.drawing_id,
    score: r.score,
    channel_scores: {},
    metadata: { file_name: r.file_name, file_path: r.file_path, category: r.category, ...r.metadata },
    thumbnail_path: "",
  };
}

async function runSearch(req: SearchReq): Promise<UnifiedSearchResult[]> {
  if (req.mode === "text") {
    const body: UnifiedSearchRequest = { text: req.text || "*", channels: ["text", "image"], top_k: 12, category: req.category };
    return apiFetch<UnifiedSearchResult[]>("/drawings/search/unified", { method: "POST", body: JSON.stringify(body) });
  }
  const fd = new FormData();
  fd.append("file", req.file);
  const raw = await apiUpload<SearchResult[]>(UPLOAD[req.mode].path, fd, { top_k: "12", category: req.category });
  return raw.map(toUnified);
}

interface SearchValue {
  session: SearchSession;
  dispatch: (a: SearchAction) => void;
  run: (req: SearchReq) => void;
}

const SearchContext = createContext<SearchValue | null>(null);

/** 검색 화면의 상태를 화면 밖에 둬서, 다른 탭에 갔다 와도 마지막 검색이 남는다. 새로 고치면 비어 있다. */
export function SearchProvider({ children }: { children: ReactNode }) {
  const [session, dispatch] = useReducer(reduce, INITIAL);
  const token = useRef(0);

  const run = useCallback((req: SearchReq) => {
    const t = ++token.current;
    dispatch({ type: "start", token: t, req });
    runSearch(req).then(
      (results) => dispatch({ type: "done", token: t, results }),
      (e: unknown) => dispatch({ type: "fail", token: t, error: e instanceof Error ? e.message : String(e) }),
    );
  }, []);

  const value = useMemo(() => ({ session, dispatch, run }), [session, run]);
  return <SearchContext.Provider value={value}>{children}</SearchContext.Provider>;
}

export function useSearchSession(): SearchValue {
  const v = useContext(SearchContext);
  if (!v) throw new Error("SearchProvider 안에서만 쓸 수 있습니다");
  return v;
}
