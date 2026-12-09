"use client";

import { useState, type CSSProperties } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ArrowLeft, ChevronLeft, ChevronRight } from "lucide-react";
import { apiFetch, drawingThumbnailUrl } from "@/lib/api";
import { useDetailStep } from "@/lib/history-hooks";
import { usePhone } from "@/lib/phone";
import type { PaginatedResponse, StatsResponse } from "@/lib/types";
import { isOllamaConnected } from "@/lib/types";
import { Empty, Row, SearchField, Select, Tag, Thumb } from "@/components/ui";
import DrawingPreview from "@/components/dashboard/DrawingPreview";

const PAGE_SIZE = 15;
const MATERIALS = ["S45C", "SUS304", "SUJ2", "FC250", "AL6061", "SS400", "SCM415"];

const label = (category: string) => category.replace(/_/g, " ");
const n = (v: number) => v.toLocaleString();
const onOff = (on: boolean) => (on ? <Tag kind="ok">켜짐</Tag> : <Tag dot>꺼짐</Tag>);
const dot = (c: string) => <i className="dot" style={{ "--c": c } as CSSProperties} />;

export default function DashboardPage() {
  const [page, setPage] = useState(1);
  const [category, setCategory] = useState("");
  const [material, setMaterial] = useState("");
  const [search, setSearch] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const statsQuery = useQuery({
    queryKey: ["stats"],
    queryFn: () => apiFetch<StatsResponse>("/stats"),
    refetchInterval: 10_000,
  });

  const params = new URLSearchParams({
    page: String(page),
    page_size: String(PAGE_SIZE),
    ...(category && { category }),
    ...(material && { material }),
    ...(search && { search }),
  });
  const listQuery = useQuery({
    queryKey: ["drawings-explorer", page, category, material, search],
    queryFn: () => apiFetch<PaginatedResponse>(`/drawings?${params}`),
    placeholderData: keepPreviousData,
  });
  const items = listQuery.data?.items ?? [];
  const phone = usePhone();
  const { detail, open, back, backRef } = useDetailStep("dash", items.some((r) => r.drawing_id === selectedId));

  // 받아 둔 값이 있으면 한 번 실패했다고 화면을 통째로 바꾸지 않는다(현황은 10초마다 다시 받는다)
  if ((statsQuery.isError && !statsQuery.data) || (listQuery.isError && !listQuery.data)) {
    const reason = (statsQuery.error ?? listQuery.error)?.message;
    return (
      <div className="view" data-view="dash" data-empty>
        <h1 className="vh">대시보드</h1>
        <main className="col wide" aria-label="도면 탐색기">
          <section className="panel grow">
            <Empty art="empty-offline" title="서버에 연결하지 못했습니다" small="서버가 켜져 있는지 확인하고 다시 시도해 주세요">
              {reason && <small className="mono">{reason}</small>}
              <button
                className="btn"
                type="button"
                onClick={() => {
                  statsQuery.refetch();
                  listQuery.refetch();
                }}
              >
                다시 시도
              </button>
            </Empty>
          </section>
        </main>
      </div>
    );
  }

  const stats = statsQuery.data;
  const list = listQuery.data;
  const total = list?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const selected = items.find((r) => r.drawing_id === selectedId) ?? (phone ? undefined : items[0]);
  const filtered = Boolean(category || material || search);

  const counts = Object.entries(stats?.category_counts ?? {});
  const dist = [...counts].sort(([, a], [, b]) => b - a).slice(0, 8);
  const distMax = dist[0]?.[1] || 1;

  // 거르는 값이 바뀌면 첫 쪽으로 돌아간다
  const changeCategory = (v: string) => {
    setCategory(v);
    setPage(1);
  };
  const changeMaterial = (v: string) => {
    setMaterial(v);
    setPage(1);
  };
  const submitSearch = () => {
    setSearch(searchInput);
    setPage(1);
  };
  const reset = () => {
    setCategory("");
    setMaterial("");
    setSearch("");
    setSearchInput("");
    setPage(1);
  };

  return (
    <div className="view" data-view="dash" data-detail={detail ? "" : undefined}>
      <h1 className="vh">대시보드</h1>
      <aside className="col" aria-label="현황">
        <section className="panel">
          <h2 className="panel-h">현황</h2>
          <div className="score">
            <span className="num">{stats ? n(stats.total_drawings) : "–"}</span>
            <span className="cap">등록된 도면</span>
          </div>
          <div className="score">
            <span className="num">{stats ? n(stats.categories.length) : "–"}</span>
            <span className="cap">분류</span>
          </div>
          {stats && (
            <dl className="rows">
              <Row label={<>{dot("var(--ch-image)")}이미지 벡터</>} mono>{n(stats.image_collection_count)}</Row>
              <Row label={<>{dot("var(--ch-text)")}텍스트 벡터</>} mono>{n(stats.text_collection_count)}</Row>
              <Row label={<>{dot("var(--ch-struct)")}구조 벡터</>} mono>{n(stats.gnn_collection_count)}</Row>
            </dl>
          )}
        </section>
        {stats && (
          <section className="panel">
            <h2 className="panel-h">시스템 상태</h2>
            <dl className="rows">
              <Row label="Ollama">
                {isOllamaConnected(stats) ? <Tag kind="ok">연결됨</Tag> : <Tag kind="err">연결 안 됨</Tag>}
              </Row>
              <Row label="모델" mono>{stats.ollama_model || "없음"}</Row>
              <Row label="분류 모델">{onOff(stats.yolo_cls_enabled)}</Row>
              <Row label="영역 검출">{onOff(stats.yolo_det_enabled)}</Row>
              <Row label="구조 임베딩">{onOff(stats.gnn_enabled)}</Row>
            </dl>
          </section>
        )}
      </aside>

      <div className="back">
        <button ref={backRef} className="btn quiet" type="button" aria-label="탐색기로 돌아가기" onClick={back}>
          <ArrowLeft className="ic" aria-hidden="true" />탐색기
        </button>
        <strong>{selected?.file_name ?? ""}</strong>
      </div>

      <main className="col" aria-label="도면 탐색기">
        <section className="panel grow">
          <div className="panel-h">
            <h2 style={{ font: "inherit" }}>도면 탐색기</h2>
            <span className="meta" role="status">
              {list ? `${n(total)}건` : "불러오는 중"}
            </span>
          </div>
          <div className="filters">
            <SearchField
              label="파일 이름이나 부품 번호"
              value={searchInput}
              onChange={setSearchInput}
              onSubmit={submitSearch}
            />
            <Select
              label="분류"
              value={category}
              onChange={changeCategory}
              options={[["", "전체 분류"], ...(stats?.categories ?? []).map((c) => [c, label(c)] as const)]}
            />
            <Select
              label="재질"
              value={material}
              onChange={changeMaterial}
              options={[["", "전체 재질"], ...MATERIALS.map((m) => [m, m] as const)]}
            />
            {filtered && (
              <button className="btn quiet sm" type="button" onClick={reset}>
                초기화
              </button>
            )}
          </div>
          {list && total === 0 ? (
            <Empty art="empty-search" title="조건에 맞는 도면이 없습니다" small="검색어나 분류, 재질을 바꿔 보세요" />
          ) : (
            <>
              <div className="cols">
                <span></span>
                <span>도면</span>
                <span>형식</span>
                <span>분류</span>
                <span>부품 번호</span>
                <span>재질</span>
              </div>
              <ul className="list">
                {items.map((rec) => (
                  <li key={rec.drawing_id}>
                    <button
                      className="drow"
                      type="button"
                      data-no={rec.part_numbers?.[0] ?? ""}
                      data-mat={rec.materials?.join(", ") ?? ""}
                      data-cat={rec.category || ""}
                      data-row={rec.drawing_id}
                      aria-current={rec === selected ? "true" : undefined}
                      onClick={() => {
                        setSelectedId(rec.drawing_id);
                        open(rec.drawing_id);
                      }}
                    >
                      <Thumb src={drawingThumbnailUrl(rec.drawing_id)} category={rec.category} small />
                      <span>
                        <span className="r-t">{rec.file_name}</span>
                        <span className="r-s mono">#{rec.drawing_id.slice(0, 12)}</span>
                      </span>
                      {/* 기록에 형식 표시가 없어 DXF 경로 유무로만 가른다 */}
                      <span>{rec.dxf_path ? "DXF" : "PNG"}</span>
                      <span>{rec.category ? label(rec.category) : "없음"}</span>
                      {rec.part_numbers?.length ? <span className="mono">{rec.part_numbers[0]}</span> : <span>없음</span>}
                      <span>{rec.materials?.length ? rec.materials.join(", ") : "없음"}</span>
                    </button>
                  </li>
                ))}
              </ul>
              <div className="pager">
                <span>
                  총 {n(total)}건 · 한 쪽에 {PAGE_SIZE}건
                </span>
                <span>
                  <button
                    className="icon-btn"
                    type="button"
                    aria-label="이전 쪽"
                    title="이전 쪽"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    <ChevronLeft className="ic" aria-hidden="true" />
                  </button>
                  <span className="mono">
                    {page} / {totalPages}
                  </span>
                  <button
                    className="icon-btn"
                    type="button"
                    aria-label="다음 쪽"
                    title="다음 쪽"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  >
                    <ChevronRight className="ic" aria-hidden="true" />
                  </button>
                </span>
              </div>
            </>
          )}
        </section>
      </main>

      <aside className="col right" aria-label="분포와 미리보기">
        <div className="scroll">
          {dist.length > 0 && (
            <section className="panel">
              <div className="panel-h">
                <h2 style={{ font: "inherit" }}>분류 분포</h2>
                <span className="meta">
                  {counts.length}개 중 위 {dist.length}개
                </span>
              </div>
              <ul className="dist">
                {dist.map(([name, count]) => (
                  <li key={name}>
                    <span>{label(name)}</span>
                    <i aria-hidden="true" style={{ width: `${(count / distMax) * 100}%` }} />
                    <b>{n(count)}</b>
                  </li>
                ))}
              </ul>
            </section>
          )}
          {selected && <DrawingPreview key={selected.drawing_id} rec={selected} />}
        </div>
      </aside>
    </div>
  );
}
