"use client";

import { useEffect, useEffectEvent, useMemo, useRef, useState, type ChangeEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { Box } from "lucide-react";
import { apiStreamSSE, apiUpload, drawingImageUrl, drawingThumbnailUrl } from "@/lib/api";
import { useChat, useChatSubject } from "@/lib/chat";
import { descriptionPrompt } from "@/lib/prefs";
import { cleanSvg } from "@/lib/svg";
import type { ClassifyResponse } from "@/lib/types";
import { Alert, CameraButton, Empty, Progress, Row, Tag } from "@/components/ui";
import DrawingViewer from "@/components/analysis/DrawingViewer";
import Markdown from "@/components/Markdown";

const ACCEPT = ".png,.jpg,.jpeg,.bmp,.tiff,.dxf,.dwg,.stp,.step,.igs,.iges,.stl";
const IMAGE_EXTS = ["png", "jpg", "jpeg", "bmp", "tiff"];
const CAD_3D_EXTS = ["stp", "step", "igs", "iges", "stl"];

type Preview =
  | { kind: "loading" }
  | { kind: "img"; src: string }
  | { kind: "svg"; svg: string }
  | { kind: "none"; reason: string };

type Description =
  | { status: "idle" }
  | { status: "writing" | "done"; text: string }
  | { status: "error"; text: string; reason: string };

interface Loaded {
  file: File;
  key: number;
  preview: Preview;
  /** undefined는 등록하는 중, null은 등록 안 됨 */
  drawingId: string | null | undefined;
  mesh: { triangles: number; vertices: number } | null;
  desc: Description;
}

const extOf = (f: File) => f.name.slice(f.name.lastIndexOf(".") + 1).toLowerCase();
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));
const focusOnMount = (el: HTMLElement | null) => el?.focus();

function sizeParts(bytes: number): [string, string] {
  const kb = bytes / 1024;
  return kb < 1024 ? [String(Math.max(1, Math.round(kb))), "KB"] : [(kb / 1024).toFixed(1), "MB"];
}

export default function AnalysisPage() {
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [openError, setOpenError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const blobUrl = useRef<string | null>(null);
  const { setOpen } = useChat();

  const file = loaded?.file ?? null;
  const subject = useMemo(() => (file ? { kind: "file" as const, file, label: file.name } : null), [file]);
  useChatSubject(subject);

  const classify = useMutation({
    mutationFn: (f: File) => {
      const form = new FormData();
      form.append("file", f);
      return apiUpload<ClassifyResponse>("/drawings/classify", form);
    },
  });

  // 화면을 떠날 때 올린 그림의 object URL을 놓는다
  useEffect(() => () => {
    if (blobUrl.current) URL.revokeObjectURL(blobUrl.current);
  }, []);

  /** 그 파일이 아직 열려 있을 때만 고친다. 늦게 온 응답이 다음 파일을 덮지 않게 한다. */
  const patch = (f: File, fn: (l: Loaded) => Partial<Loaded>) =>
    setLoaded((l) => (l && l.file === f ? { ...l, ...fn(l) } : l));

  const releaseBlob = () => {
    if (blobUrl.current) URL.revokeObjectURL(blobUrl.current);
    blobUrl.current = null;
  };

  const register = async (f: File): Promise<boolean> => {
    patch(f, () => ({ drawingId: undefined }));
    try {
      const form = new FormData();
      form.append("file", f);
      const rec = await apiUpload<{ drawing_id: string }>("/drawings/register", form, { category: "", use_llm: "false" });
      patch(f, () => ({ drawingId: rec.drawing_id, preview: { kind: "img", src: drawingThumbnailUrl(rec.drawing_id) } }));
      return true;
    } catch (e) {
      patch(f, () => ({ drawingId: null, preview: { kind: "none", reason: message(e) } }));
      return false;
    }
  };

  const loadPreview = async (f: File) => {
    const ext = extOf(f);
    if (ext === "dxf") {
      try {
        const form = new FormData();
        form.append("file", f);
        const res = await apiUpload<{ svg: string }>("/viewer/dxf", form);
        const svg = res.svg && cleanSvg(res.svg);
        if (svg) {
          patch(f, () => ({ preview: { kind: "svg", svg } }));
          return;
        }
      } catch {
        // SVG로 바꾸지 못하면 옛 화면처럼 등록해서 썸네일을 받는다
      }
      await register(f);
    } else if (CAD_3D_EXTS.includes(ext)) {
      if (await register(f)) return;
      // 등록하지 못한 3D 파일은 메시 정보만 읽는다
      try {
        const form = new FormData();
        form.append("file", f);
        const res = await apiUpload<{ triangle_count: number; vertex_count: number }>("/viewer/stl", form);
        patch(f, () => ({ mesh: { triangles: res.triangle_count, vertices: res.vertex_count } }));
      } catch {
        // 메시도 읽지 못하면 등록 실패 사유만 남긴다
      }
    } else {
      await register(f);
    }
  };

  /** drawingId는 등록된 도면을 연 경우에만 준다 */
  const open = (f: File, drawingId: string | null = null) => {
    releaseBlob();
    classify.reset();
    setOpenError(null);
    const isImage = IMAGE_EXTS.includes(extOf(f));
    if (isImage) blobUrl.current = URL.createObjectURL(f);
    setLoaded((l) => ({
      file: f,
      key: (l?.key ?? 0) + 1,
      preview: isImage && blobUrl.current ? { kind: "img", src: blobUrl.current } : { kind: "loading" },
      drawingId,
      mesh: null,
      desc: { status: "idle" },
    }));
    if (!isImage) void loadPreview(f);
  };

  const pick = (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (f) open(f);
  };

  // 검색 화면의 "분석 열기"가 ?id=로 등록된 도면을 넘긴다. 그 도면의 그림을 받아 올린 파일처럼 연다
  const openRegistered = useEffectEvent((f: File, id: string) => {
    if (!loaded) open(f, id); // 그림을 받는 사이에 사용자가 고른 파일을 덮지 않는다
  });
  useEffect(() => {
    const query = new URLSearchParams(window.location.search);
    const id = query.get("id");
    if (!id) return;
    let alive = true;
    fetch(drawingImageUrl(id))
      .then((res) => (res.ok ? res.blob() : Promise.reject(new Error(`API ${res.status}`))))
      .then((blob) => {
        if (!alive) return;
        const name = query.get("name") || id;
        // 서버는 형식과 상관없이 그림을 주므로, 그림 확장자가 아니면 붙여 준다
        const file = new File([blob], IMAGE_EXTS.some((x) => name.toLowerCase().endsWith(`.${x}`)) ? name : `${name}.png`, { type: blob.type });
        openRegistered(file, id);
      })
      .catch((e) => {
        if (alive) setOpenError(message(e));
      });
    return () => {
      alive = false;
    };
  }, []);

  const close = () => {
    releaseBlob();
    classify.reset();
    setLoaded(null);
  };

  const describe = async (f: File) => {
    patch(f, () => ({ desc: { status: "writing", text: "" } }));
    const form = new FormData();
    form.append("file", f);
    let text = "";
    let reason: string | null = null;
    try {
      await apiStreamSSE(
        "/drawings/analyze/stream",
        form,
        { question: descriptionPrompt(), num_predict: "2048" },
        (token) => {
          text += token;
          patch(f, () => ({ desc: { status: "writing", text } }));
        },
        () => {},
        (err) => {
          reason = err;
        }
      );
    } catch (e) {
      reason = message(e);
    }
    patch(f, () => ({
      desc: reason ? { status: "error", text, reason } : text ? { status: "done", text } : { status: "error", text, reason: "받은 글이 없습니다." },
    }));
  };

  if (!loaded) {
    return (
      <div className="view" data-view="analysis" data-empty="">
        <h1 className="vh">분석</h1>
        <main className="canvas wide" aria-label="분석할 도면">
          <Empty art="empty-new-drawing" title="분석할 도면을 올려 주세요" small="PNG · JPG · DXF · DWG · STEP · IGES · STL">
            <div className="pick">
              <CameraButton onPhoto={(f) => open(f)} />
              <button className="btn" type="button" onClick={() => input.current?.click()}>
                파일 고르기
              </button>
            </div>
          </Empty>
          <input ref={input} type="file" accept={ACCEPT} hidden onChange={pick} />
          {openError && (
            <div className="absolute inset-x-4 bottom-4">
              <Alert>도면을 열지 못했습니다. {openError}</Alert>
            </div>
          )}
        </main>
      </div>
    );
  }

  const { file: f, preview, drawingId, mesh, desc } = loaded;
  const ext = extOf(f).toUpperCase();
  const [size, unit] = sizeParts(f.size);
  const result = classify.data;
  const candidates = result
    ? result.top_k.length
      ? result.top_k.slice(0, 3)
      : [{ category: result.category, confidence: result.confidence }]
    : [];
  const pretty = (c: string) => c.replace(/_/g, " ");

  return (
    <div className="view" data-view="analysis">
      <h1 className="vh">분석</h1>
      <main className="canvas wide" aria-label="분석할 도면">
        <div className="cv-title with-x">
          <span>
            <strong>{f.name}</strong>
            <span>
              {ext} · {size} {unit}
            </span>
          </span>
          <button className="btn quiet" type="button" onClick={close}>
            닫기
          </button>
        </div>
        {preview.kind === "img" || preview.kind === "svg" ? (
          <DrawingViewer
            key={loaded.key}
            label={f.name}
            src={preview.kind === "img" ? preview.src : undefined}
            svg={preview.kind === "svg" ? preview.svg : undefined}
          />
        ) : preview.kind === "loading" ? (
          <Empty title="도면을 여는 중입니다" />
        ) : (
          <Empty
            icon={<Box className="ic" aria-hidden="true" />}
            title="미리보기를 만들지 못했습니다"
            small={mesh ? "분류와 설명은 그대로 쓸 수 있습니다." : preview.reason}
          />
        )}
      </main>

      <aside className="col right" aria-label="분석 결과">
        <div className="scroll">
          <section className="panel">
            <h2 className="panel-h">파일 정보</h2>
            <dl className="rows">
              <Row label="형식">{ext}</Row>
              <Row label="크기">
                <span className="mono">{size}</span> <span className="unit">{unit}</span>
              </Row>
              <Row label="도면 ID" mono={Boolean(drawingId)}>
                <span role="status">{drawingId === undefined ? "등록하는 중" : (drawingId ?? "등록 안 됨")}</span>
              </Row>
              {mesh && (
                <>
                  <Row label="삼각형" mono>
                    {mesh.triangles.toLocaleString()}
                  </Row>
                  <Row label="정점" mono>
                    {mesh.vertices.toLocaleString()}
                  </Row>
                </>
              )}
            </dl>
          </section>

          <section className="panel">
            <h2 className="panel-h">분류</h2>
            {result ? (
              <div ref={focusOnMount} tabIndex={-1}>
                {result.category ? (
                  <>
                    <div className="score">
                      <span className="num">{pretty(result.category)}</span>
                      <span className="cap">가장 가까운 분류</span>
                      {result.needs_review && <Tag kind="warn">검토 필요</Tag>}
                    </div>
                    <div className="bars">
                      {candidates.map((c) => (
                        <Progress
                          key={c.category}
                          label={pretty(c.category)}
                          value={c.confidence}
                          text={`${(c.confidence * 100).toFixed(1)}%`}
                        />
                      ))}
                    </div>
                  </>
                ) : (
                  <div className="pad">
                    <p className="hint">분류 결과가 없습니다.</p>
                  </div>
                )}
              </div>
            ) : (
              <div className="pad stack">
                {classify.isError ? (
                  <Alert
                    action={
                      <button className="btn sm" type="button" onClick={() => classify.mutate(f)}>
                        다시 시도
                      </button>
                    }
                  >
                    {message(classify.error)}
                  </Alert>
                ) : (
                  <p className="hint">아직 분류하지 않았습니다.</p>
                )}
                {!classify.isError && (
                  <button className="btn" type="button" disabled={classify.isPending} onClick={() => classify.mutate(f)}>
                    {classify.isPending ? "분류하는 중" : "분류 실행"}
                  </button>
                )}
              </div>
            )}
          </section>

          <section className="panel">
            <h2 className="panel-h">도면 설명</h2>
            {desc.status === "idle" ? (
              <div className="pad stack">
                <p className="hint">AI가 도면의 종류, 주요 형상, 치수, 재질을 글로 풀어 씁니다.</p>
                <button className="btn" type="button" onClick={() => void describe(f)}>
                  설명 만들기
                </button>
              </div>
            ) : (
              <div className="pad stack" ref={focusOnMount} tabIndex={-1}>
                {desc.text ? (
                  <Markdown className="prose" heading="h3" text={desc.text} />
                ) : (
                  desc.status === "writing" && <p className="hint" role="status">설명을 쓰는 중</p>
                )}
                {desc.status === "error" && (
                  <Alert
                    action={
                      <button className="btn sm" type="button" onClick={() => void describe(f)}>
                        다시 시도
                      </button>
                    }
                  >
                    {desc.reason}
                  </Alert>
                )}
                <button className="btn quiet sm" type="button" onClick={() => setOpen(true)}>
                  도우미에게 더 묻기
                </button>
              </div>
            )}
          </section>
        </div>
      </aside>
    </div>
  );
}
