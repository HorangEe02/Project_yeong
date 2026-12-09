"use client";

import { useRef, useState, type ChangeEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Upload } from "lucide-react";
import { apiFetch, apiUpload } from "@/lib/api";
import { needsPhotoName, uniquePhotoName } from "@/lib/photo-name";
import type { DrawingRecord, StatsResponse } from "@/lib/types";
import { Row, Seg } from "@/components/ui";
import ProcessingQueue, { type JobStatus, type QueueItem } from "@/components/register/ProcessingQueue";

const ACCEPT = ".png,.jpg,.jpeg,.dxf,.dwg,.stp,.step,.igs,.iges,.stl";
const EXTS = ACCEPT.split(",");

export default function RegisterPage() {
  const [items, setItems] = useState<QueueItem[]>([]);
  const [aiOn, setAiOn] = useState(true);
  const [running, setRunning] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const folderInput = useRef<HTMLInputElement>(null);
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
    // 폰 사진은 image.jpg로 올 때가 있다. 서버는 확장자를 뗀 이름을 부품 번호로 쓰므로 찍은 시각으로 바꾼다.
    setItems((prev) => {
      const taken = new Set(prev.map((it) => it.file.name));
      const added = picked.map((f) => {
        let file = f;
        if (needsPhotoName(f.name)) {
          file = new File([f], uniquePhotoName(new Date(f.lastModified || Date.now()), f, taken), { type: f.type, lastModified: f.lastModified });
        }
        taken.add(file.name);
        return { id: String(nextId.current++), file, status: "pending" as JobStatus };
      });
      return [...added, ...prev];
    });
  };

  // 서버는 파일마다 요청 하나를 받는다. 색인에 쓰므로 한 건씩 차례로 보낸다.
  const register = async (targets: QueueItem[]) => {
    setRunning(true);
    for (const item of targets) {
      patch(item.id, { status: "running", error: undefined });
      try {
        const formData = new FormData();
        formData.append("file", item.file);
        const record = await apiUpload<DrawingRecord>("/drawings/register", formData, {
          category: "",
          use_llm: aiOn ? "true" : "false",
        });
        patch(item.id, { status: "done", drawingId: record.drawing_id });
      } catch (err) {
        patch(item.id, { status: "failed", error: err instanceof Error ? err.message : String(err) });
      }
    }
    setRunning(false);
    queryClient.invalidateQueries({ queryKey: ["stats"] });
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
              <div className="btn-row">
                <button className="btn" type="button" onClick={() => fileInput.current?.click()}>
                  파일 고르기
                </button>
                <button className="btn no-phone" type="button" onClick={() => folderInput.current?.click()}>
                  폴더 고르기
                </button>
              </div>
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
              <button className="btn quiet sm" type="button" disabled={running || items.length === 0} onClick={() => setItems([])}>
                비우기
              </button>
            </span>
          </div>
          <ProcessingQueue
            items={items}
            retryDisabled={running}
            onRetry={(id) => register(items.filter((it) => it.id === id))}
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
              <Row label="등록 중" mono>{count("running")}</Row>
              <Row label="대기" mono>{count("pending")}</Row>
              <Row label="실패" mono>{count("failed")}</Row>
            </dl>
          </section>
        </div>
      </aside>
    </div>
  );
}
