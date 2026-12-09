"use client";

import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Camera, Upload } from "lucide-react";
import { apiFetch, apiUpload } from "@/lib/api";
import { needsPhotoName, uniquePhotoName } from "@/lib/photo-name";
import { hasCameraApi, isPhotoFile } from "@/lib/scan";
import type { DrawingRecord, ScanInfo, StatsResponse } from "@/lib/types";
import { Row, Seg } from "@/components/ui";
import CameraDialog from "@/components/register/CameraDialog";
import ProcessingQueue, { type JobStatus, type QueueItem } from "@/components/register/ProcessingQueue";
import ScanReviewDialog from "@/components/register/ScanReviewDialog";

const ACCEPT = ".png,.jpg,.jpeg,.dxf,.dwg,.stp,.step,.igs,.iges,.stl";
const EXTS = ACCEPT.split(",");

// 찍은 시각으로 이름을 붙인다. 겹치면 -2, -3이 붙는다(디자인_양식 13.10절).
const timeNamed = (f: File, taken: ReadonlySet<string>) =>
  new File([f], uniquePhotoName(new Date(f.lastModified || Date.now()), f, taken), { type: f.type, lastModified: f.lastModified });
// 폰 사진은 image.jpg로 올 때가 있다. 그런 이름만 바꾼다.
const photoNamed = (f: File, taken: ReadonlySet<string>) => (needsPhotoName(f.name) ? timeNamed(f, taken) : f);

export default function RegisterPage() {
  const [items, setItems] = useState<QueueItem[]>([]);
  const [aiOn, setAiOn] = useState(true);
  const [running, setRunning] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const folderInput = useRef<HTMLInputElement>(null);
  const photoInput = useRef<HTMLInputElement>(null);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [reviewId, setReviewId] = useState<string | null>(null);
  const nextId = useRef(0);
  const queryClient = useQueryClient();

  const { data: stats } = useQuery({
    queryKey: ["stats"],
    queryFn: () => apiFetch<StatsResponse>("/stats"),
  });

  const patch = (id: string, change: Partial<QueueItem>) =>
    setItems((prev) => prev.map((it) => (it.id === id ? { ...it, ...change } : it)));

  // 고른 파일은 대기로만 쌓는다. 등록(DB 쓰기)은 "등록 시작"을 눌러야 한다(디자인_양식 12절 3).
  const addFiles = (e: ChangeEvent<HTMLInputElement>) => {
    const picked = Array.from(e.target.files ?? []).filter((f) =>
      EXTS.some((ext) => f.name.toLowerCase().endsWith(ext)),
    );
    e.target.value = "";
    setItems((prev) => {
      const taken = new Set(prev.map((it) => it.file.name));
      const added = picked.map((f) => {
        const file = photoNamed(f, taken);
        taken.add(file.name);
        return { id: String(nextId.current++), file, status: "pending" as JobStatus };
      });
      return [...added, ...prev];
    });
  };

  // 사진은 서버에서 정리한 뒤 사람이 확인한다. photo를 시작할 때 켜 둬야 정리에 실패한 카드의 "다시 시도"가 날사진 등록으로 가지 않는다.
  const cleanPhoto = async (id: string, file: File) => {
    patch(id, { status: "cleaning", photo: true, error: undefined });
    try {
      // 고르기 창의 형식 거르기는 끌 수 있고 카메라 앱이 다른 형식을 넘길 수도 있다. 서버가 400으로 거절하기 전에 막는다
      if (!isPhotoFile(file.name)) throw new Error("PNG, JPG 사진만 정리할 수 있습니다.");
      const formData = new FormData();
      formData.append("file", file);
      const scan = await apiUpload<ScanInfo>("/scans", formData);
      patch(id, { status: "review", scan, display: "original" });
    } catch (err) {
      patch(id, { status: "failed", error: err instanceof Error ? err.message : String(err) });
    }
  };

  // 한 번에 사진 여러 장이 오면 items가 아직 옛 값이다. 그 사이에 쓴 이름을 적어 두고 다시 그려지면 비운다.
  const fresh = useRef(new Set<string>());
  useEffect(() => fresh.current.clear(), [items]);

  const addPhoto = (f: File) => {
    const id = String(nextId.current++);
    const taken = new Set([...items.map((it) => it.file.name), ...fresh.current]);
    // 카메라 앱이 넘긴 image.jpg와, 같은 초에 찍혀 이름이 겹친 photo-…에 찍은 시각 이름을 붙인다
    const file = /^photo-/i.test(f.name) && taken.has(f.name) ? timeNamed(f, taken) : photoNamed(f, taken);
    fresh.current.add(file.name);
    setItems((prev) => [{ id, file, status: "cleaning", photo: true }, ...prev]);
    void cleanPhoto(id, file);
  };

  // 카메라 API가 없으면(폰이 PC 주소로 들어온 경우 등) 창 대신 카메라 앱을 여는 입력칸을 누른다.
  const takePhoto = () => (hasCameraApi(navigator) ? setCameraOpen(true) : photoInput.current?.click());

  // 서버는 파일마다 요청 하나를 받는다. 색인에 쓰므로 한 건씩 차례로 보낸다.
  const register = async (targets: QueueItem[]) => {
    setRunning(true);
    for (const item of targets) {
      const { scan } = item;
      patch(item.id, { status: "running", error: undefined });
      try {
        let record: DrawingRecord;
        if (scan) {
          const query = new URLSearchParams({
            display: item.display ?? "original",
            category: "",
            use_llm: aiOn ? "true" : "false",
          });
          record = await apiFetch<DrawingRecord>(`/scans/${scan.scan_id}/register?${query}`, { method: "POST" });
        } else {
          const formData = new FormData();
          formData.append("file", item.file);
          record = await apiUpload<DrawingRecord>("/drawings/register", formData, {
            category: "",
            use_llm: aiOn ? "true" : "false",
          });
        }
        patch(item.id, { status: "done", drawingId: record.drawing_id });
      } catch (err) {
        const error = err instanceof Error ? err.message : String(err);
        if (scan && error.startsWith("API 404")) {
          // 스캔이 청소됐다. scan을 지우면 "다시 시도"가 사진을 다시 정리한다(photo는 참이다)
          patch(item.id, {
            status: "failed",
            scan: undefined,
            display: undefined,
            error: "정리본이 서버에서 지워졌습니다. 다시 시도하면 사진을 다시 정리합니다.",
          });
          continue;
        }
        if (scan && error.startsWith("API 409")) {
          // 앞선 요청의 답이 끊겼을 수 있다. 이미 등록됐으면 그 도면으로 끝낸다
          const now = await apiFetch<ScanInfo>(`/scans/${scan.scan_id}`).catch(() => null);
          if (now?.status === "registered" && now.drawing_id) {
            patch(item.id, { status: "done", drawingId: now.drawing_id });
            continue;
          }
        }
        patch(item.id, { status: "failed", error });
      }
    }
    setRunning(false);
    queryClient.invalidateQueries({ queryKey: ["stats"] });
  };

  // 서버의 스캔 지우기. 실패는 무시한다(남은 것은 서버가 24시간 뒤에 치운다)
  const dropScan = (it: QueueItem) => {
    if (it.scan && it.status !== "done") void apiFetch(`/scans/${it.scan.scan_id}`, { method: "DELETE" }).catch(() => {});
  };

  const discard = (id: string) => {
    const item = items.find((it) => it.id === id);
    if (item) dropScan(item);
    setItems((prev) => prev.filter((it) => it.id !== id));
    setReviewId(null);
  };

  const pending = items.filter((it) => it.status === "pending");
  const count = (s: JobStatus) => items.filter((it) => it.status === s).length;

  return (
    <div className="view" data-view="register">
      <h1 className="vh">등록</h1>

      <aside className="col" aria-label="올리기와 설정">
        <section className="panel">
          <h2 className="panel-h">파일 올리기</h2>
          <div className="pad">
            <div className="empty box">
              <Upload className="ic" aria-hidden="true" />
              <p>등록할 도면을 고릅니다</p>
              <small>PNG · JPG · DXF · DWG · STEP · IGES · STL</small>
              <div className="btn-row wrap">
                <button className="btn" type="button" onClick={() => fileInput.current?.click()}>
                  파일 고르기
                </button>
                <button className="btn no-phone" type="button" onClick={() => folderInput.current?.click()}>
                  폴더 고르기
                </button>
                <button className="btn phone-first" type="button" onClick={takePhoto}>
                  <Camera className="ic" aria-hidden="true" />
                  사진 찍기
                </button>
              </div>
              <input
                ref={photoInput}
                type="file"
                hidden
                accept="image/jpeg,image/png"
                capture="environment"
                onChange={(e) => {
                  Array.from(e.target.files ?? []).forEach(addPhoto);
                  e.target.value = "";
                }}
              />
              <input ref={fileInput} type="file" hidden multiple accept={ACCEPT} onChange={addFiles} />
              <input
                ref={folderInput}
                type="file"
                hidden
                multiple
                onChange={addFiles}
                {...({ webkitdirectory: "" } as Record<string, string>)}
              />
            </div>
          </div>
        </section>

        <section className="panel">
          <h2 className="panel-h">파이프라인 설정</h2>
          <dl className="rows">
            <Row label="등록 후 AI 분석">
              <Seg
                variant="pair"
                label="등록 후 AI 분석"
                options={[
                  ["on", "켬"],
                  ["off", "끔"],
                ]}
                value={aiOn ? "on" : "off"}
                onChange={(v) => setAiOn(v === "on")}
              />
            </Row>
          </dl>
        </section>

        <button className="cta" type="button" disabled={running || pending.length === 0} onClick={() => register(pending)}>
          등록 시작
          <ArrowRight className="ic" aria-hidden="true" />
        </button>
      </aside>

      <main className="col" aria-label="대기열">
        <section className="panel grow">
          <div className="panel-h">
            <h2 style={{ font: "inherit" }}>대기열</h2>
            <span className="meta" role="status">
              {items.length}건 · 등록 중 {count("running")}
              <button
                className="btn quiet sm"
                type="button"
                disabled={running || items.length === 0}
                onClick={() => {
                  items.forEach(dropScan);
                  setItems([]);
                  setReviewId(null);
                }}
              >
                비우기
              </button>
            </span>
          </div>
          <ProcessingQueue
            items={items}
            retryDisabled={running}
            busy={running}
            onClean={(id) => {
              const item = items.find((it) => it.id === id);
              if (item) void cleanPhoto(id, item.file);
            }}
            onReview={setReviewId}
            onRetry={(id) => {
              const item = items.find((it) => it.id === id);
              if (!item) return;
              if (item.photo && !item.scan) void cleanPhoto(id, item.file);
              else void register([item]);
            }}
          />
        </section>
      </main>

      <aside className="col right" aria-label="요약">
        <div className="scroll">
          <section className="panel">
            <h2 className="panel-h">요약</h2>
            <div className="score">
              <span className="num">{stats ? stats.total_drawings.toLocaleString() : "—"}</span>
              <span className="cap">등록된 도면</span>
            </div>
            <dl className="rows">
              <Row label="이번에 올린 파일" mono>{items.length}</Row>
              <Row label="완료" mono>{count("done")}</Row>
              <Row label="정리 중" mono>{count("cleaning")}</Row>
              <Row label="확인 필요" mono>{count("review")}</Row>
              <Row label="등록 중" mono>{count("running")}</Row>
              <Row label="대기" mono>{count("pending")}</Row>
              <Row label="실패" mono>{count("failed")}</Row>
            </dl>
          </section>
        </div>
      </aside>

      <CameraDialog open={cameraOpen} onClose={() => setCameraOpen(false)} onCapture={addPhoto} />
      <ScanReviewDialog
        item={items.find((it) => it.id === reviewId) ?? null}
        onClose={() => setReviewId(null)}
        onUpdate={patch}
        onDiscard={discard}
      />
    </div>
  );
}
