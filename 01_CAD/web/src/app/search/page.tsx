"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowRight, ChevronDown } from "lucide-react";
import { apiFetch, apiUpload, drawingThumbnailUrl } from "@/lib/api";
import { useChatSubject } from "@/lib/chat";
import type {
  DrawingRecord,
  SearchResult,
  StatsResponse,
  UnifiedSearchRequest,
  UnifiedSearchResult,
} from "@/lib/types";
import { Alert, Empty, Progress, Row, SearchField, Seg, Select, Tag, Thumb } from "@/components/ui";
import DrawingCanvas from "@/components/search/DrawingCanvas";

type Mode = "text" | "image" | "dxf";
type Req =
  | { mode: "text"; text: string; category: string }
  | { mode: "image" | "dxf"; file: File; category: string };

const MODES = [
  ["text", "글"],
  ["image", "이미지"],
  ["dxf", "DXF"],
] as const;

const UPLOAD = {
  image: { path: "/drawings/search/image", accept: ".png,.jpg,.jpeg,.bmp,.tiff", pick: "이미지 고르기", kinds: "PNG, JPG, BMP, TIFF" },
  dxf: { path: "/drawings/search/dxf", accept: ".dxf", pick: "DXF 고르기", kinds: "DXF" },
} as const;

const FORMATS = ["DXF", "PNG", "JPG", "STEP"];

// 서버의 채널 이름, 화면 이름, 점 색. 순서는 샘플(이미지, 텍스트, 구조)을 따른다
const CHANNELS = [
  ["image", "이미지", "var(--ch-image)"],
  ["text", "텍스트", "var(--ch-text)"],
  ["gnn", "구조", "var(--ch-struct)"],
  ["part_number", "부품 번호", undefined],
] as const;

const text = (v: unknown) => (typeof v === "string" ? v : "");
const nameOf = (r: UnifiedSearchResult) => text(r.metadata?.file_name) || r.record_id;
const categoryLabel = (c: string) => c.replace(/_/g, " ");

function formatOf(fileName: string): string {
  if (!fileName.includes(".")) return "";
  const ext = fileName.split(".").pop()!.toUpperCase();
  return ext === "JPEG" ? "JPG" : ext === "STP" ? "STEP" : ext;
}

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

async function runSearch(req: Req): Promise<UnifiedSearchResult[]> {
  if (req.mode === "text") {
    const body: UnifiedSearchRequest = { text: req.text || "*", channels: ["text", "image"], top_k: 12, category: req.category };
    return apiFetch<UnifiedSearchResult[]>("/drawings/search/unified", { method: "POST", body: JSON.stringify(body) });
  }
  const fd = new FormData();
  fd.append("file", req.file);
  const raw = await apiUpload<SearchResult[]>(UPLOAD[req.mode].path, fd, { top_k: "12", category: req.category });
  return raw.map(toUnified);
}

export default function SearchPage() {
  const [mode, setMode] = useState<Mode>("text");
  const [query, setQuery] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [category, setCategory] = useState("");
  const [formats, setFormats] = useState<string[]>([]);
  const [picked, setPicked] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const { data: stats } = useQuery({
    queryKey: ["stats"],
    queryFn: () => apiFetch<StatsResponse>("/stats"),
  });
  const search = useMutation({ mutationFn: runSearch });

  const all = search.data;
  // 형식 칩은 받은 결과를 파일 확장자로 거른다. 아무것도 누르지 않으면 모두 보인다
  const results = all?.filter((r) => !formats.length || formats.includes(formatOf(nameOf(r))));
  const selected = results?.find((r) => r.record_id === picked) ?? results?.[0];
  const top = all?.[0];

  const id = selected?.record_id ?? "";
  const record = useQuery({
    queryKey: ["drawing", id],
    queryFn: () => apiFetch<DrawingRecord>(`/drawings/${encodeURIComponent(id)}`),
    enabled: !!id,
  });
  const rec = record.data;

  useChatSubject(selected ? { kind: "id", id: selected.record_id, label: nameOf(selected) } : null);

  // 이번 검색의 결과 가운데 하나에라도 나온 채널만 그리고, 둘보다 적으면 패널을 숨긴다(디자인_양식.md 12절 5)
  const channels = CHANNELS.filter(([key]) => all?.some((r) => r.channel_scores && key in r.channel_scores));

  const run = (req: Req) => {
    setPicked(null);
    search.mutate(req);
  };
  const submitText = () => {
    if (!query.trim() && !category) return;
    run({ mode: "text", text: query, category });
  };
  const pickFile = (f: File) => {
    if (mode === "text") return;
    setFile(f);
    run({ mode, file: f, category });
  };
  const changeMode = (m: Mode) => {
    setMode(m);
    setFile(null);
  };
  const changeCategory = (c: string) => {
    setCategory(c);
    if (mode !== "text" && file) run({ mode, file, category: c });
  };
  const toggleFormat = (f: string) =>
    setFormats((prev) => (prev.includes(f) ? prev.filter((x) => x !== f) : [...prev, f]));

  const categoryOptions: [string, string][] = [
    ["", "전체"],
    ...(stats?.categories ?? []).map((c): [string, string] => [c, categoryLabel(c)]),
  ];

  const meta = search.isPending ? "찾는 중" : results ? `${results.length}건 · 유사도순` : null;
  const selCategory = rec?.category || (selected ? text(selected.metadata?.category) : "");
  const selFormat = selected ? formatOf(nameOf(selected)) : "";
  const sub = rec
    ? [rec.part_numbers[0], `개정 ${rec.revision}`].filter(Boolean).join(" · ")
    : [categoryLabel(selCategory), selFormat].filter(Boolean).join(" · ");

  return (
    <div className="view" data-view="search">
      <h1 className="vh">검색</h1>

      <aside className="col" aria-label="검색">
        <section className="panel">
          <h2 className="panel-h" style={{ margin: 0 }}>
            검색
          </h2>
          <div className="pad stack" data-input={mode}>
            {mode === "text" ? (
              <SearchField
                label="검색어"
                placeholder="부품 이름, 재질, 도면 번호"
                value={query}
                onChange={setQuery}
                onSubmit={submitText}
                disabled={search.isPending}
              />
            ) : (
              <>
                <input
                  ref={fileRef}
                  type="file"
                  hidden
                  accept={UPLOAD[mode].accept}
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) pickFile(f);
                    e.target.value = "";
                  }}
                />
                {file ? (
                  <div className="file">
                    <span className="nm mono">{file.name}</span>
                    <button
                      className="btn quiet sm"
                      type="button"
                      disabled={search.isPending}
                      onClick={() => fileRef.current?.click()}
                    >
                      바꾸기
                    </button>
                  </div>
                ) : (
                  <button className="btn" type="button" onClick={() => fileRef.current?.click()}>
                    {UPLOAD[mode].pick}
                  </button>
                )}
                <p className="hint">받는 형식: {UPLOAD[mode].kinds}</p>
              </>
            )}
            <Seg label="입력 방식" options={MODES} value={mode} onChange={changeMode} />
            <div>
              <label className="field-l" htmlFor="s-cat">
                분류
              </label>
              <Select id="s-cat" block value={category} onChange={changeCategory} options={categoryOptions} />
            </div>
            <div>
              <span className="field-l" id="l-fmt">
                형식
              </span>
              <div className="chips" role="group" aria-labelledby="l-fmt">
                {FORMATS.map((f) => (
                  <button
                    key={f}
                    className="chip"
                    type="button"
                    aria-pressed={formats.includes(f)}
                    onClick={() => toggleFormat(f)}
                  >
                    {f}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </section>

        <section className="panel grow">
          <div className="panel-h">
            <h2 style={{ margin: 0, font: "inherit" }}>결과</h2>
            <span className="meta" role="status">{meta}</span>
          </div>
          {search.isError ? (
            <div className="pad">
              <Alert
                action={
                  <button
                    className="btn sm"
                    type="button"
                    onClick={() => search.variables && search.mutate(search.variables)}
                  >
                    다시 시도
                  </button>
                }
              >
                검색하지 못했습니다. {search.error.message}
              </Alert>
            </div>
          ) : results?.length === 0 ? (
            <Empty art="empty-search" title="조건에 맞는 도면이 없습니다" small="검색어나 분류, 형식을 바꿔 보세요" />
          ) : results ? (
            <ul className="list">
              {results.map((r, i) => {
                const cat = categoryLabel(text(r.metadata?.category));
                return (
                  <li key={`${r.record_id}-${i}`}>
                    <button
                      className="result"
                      type="button"
                      aria-current={r === selected ? "true" : undefined}
                      onClick={() => setPicked(r.record_id)}
                    >
                      <Thumb src={drawingThumbnailUrl(r.record_id)} category={text(r.metadata?.category)} />
                      <span>
                        <span className="r-t">{nameOf(r)}</span>
                        <span className="r-s">{[cat, formatOf(nameOf(r))].filter(Boolean).join(" · ")}</span>
                      </span>
                      <span className="r-n">
                        {r.score.toFixed(3)}
                        {r === top && <Tag kind="best">최고 일치</Tag>}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          ) : null}
        </section>
      </aside>

      {selected ? (
        <DrawingCanvas key={selected.record_id} id={selected.record_id} name={nameOf(selected)} sub={sub} />
      ) : (
        // 고른 도면이 없으면 오른쪽 열을 걷고 캔버스가 그 자리까지 쓴다
        <main className="canvas col-[2/-1]" aria-label="도면 뷰어">
          {!all && !search.isPending && !search.isError && (
            <Empty
              art="empty-search"
              title="찾을 도면을 검색해 보세요"
              small="글, 이미지(PNG, JPG, BMP, TIFF), DXF로 찾을 수 있습니다"
            />
          )}
        </main>
      )}

      {selected && (
        <aside className="col right" aria-label="고른 도면">
          <div className="scroll">
            <details className="panel" open>
              <summary>
                <span>도면 정보</span>
                <ChevronDown className="ic chev" aria-hidden="true" />
              </summary>
              <dl className="rows">
                {rec && (
                  <Row label="도면 번호" mono>
                    {rec.part_numbers[0] ?? "없음"}
                  </Row>
                )}
                <Row label="분류">{categoryLabel(selCategory) || "없음"}</Row>
                {rec && <Row label="재질">{rec.materials.join(", ") || "없음"}</Row>}
                <Row label="형식">{selFormat || "없음"}</Row>
                {rec && <Row label="개정">{rec.revision}</Row>}
                {rec && (
                  <Row label="분류 검토">
                    {rec.yolo_needs_review ? <Tag kind="warn">필요</Tag> : <Tag kind="ok">완료</Tag>}
                  </Row>
                )}
              </dl>
              {record.isError && (
                <div className="pad">
                  <Alert>도면 정보를 불러오지 못했습니다. {record.error.message}</Alert>
                </div>
              )}
            </details>

            {channels.length >= 2 && (
              <details className="panel" open>
                <summary>
                  <span>채널 점수</span>
                  <ChevronDown className="ic chev" aria-hidden="true" />
                </summary>
                <div className="score">
                  <span className="num">{selected.score.toFixed(3)}</span>
                  <span className="cap">종합 유사도</span>
                  {selected === top && <Tag kind="best">최고 일치</Tag>}
                </div>
                <div className="bars">
                  {channels.map(([key, label, dot]) => (
                    <Progress key={key} label={label} dot={dot} value={selected.channel_scores[key] ?? null} of="1.00" />
                  ))}
                  <p className="hint">종합은 채널 점수의 가중 평균입니다. 값이 없는 채널은 0으로 셉니다.</p>
                </div>
              </details>
            )}
          </div>
          {/* 분석 화면은 파일을 받으므로, 도면 ID와 이름을 넘기면 그쪽이 그림을 받아 연다 */}
          <Link
            className="cta"
            href={`/analysis?id=${encodeURIComponent(selected.record_id)}&name=${encodeURIComponent(nameOf(selected))}`}
          >
            분석 열기
            <ArrowRight className="ic" aria-hidden="true" />
          </Link>
        </aside>
      )}
    </div>
  );
}
