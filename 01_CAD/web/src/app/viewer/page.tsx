"use client";

import { useCallback, useEffect, useRef, useState, type ChangeEvent, type CSSProperties } from "react";
import dynamic from "next/dynamic";
import { useMutation } from "@tanstack/react-query";
import { Box, ChevronRight, Eye, EyeOff, Scan, ZoomIn, ZoomOut } from "lucide-react";
import { apiUpload } from "@/lib/api";
import { cleanSvg } from "@/lib/svg";
import { Alert, Empty, Row, Seg } from "@/components/ui";
import type { MeshData, ViewerControls } from "@/components/viewer/STLViewer3D";

// three.js는 브라우저에서만 돈다. 3D 모드에서 파일을 열 때만 싣는다
const STLViewer3D = dynamic(() => import("@/components/viewer/STLViewer3D"), { ssr: false });

interface DXFLayer {
  name: string;
  color: string;
  entity_count: number;
  visible: boolean;
}
interface DXFResult {
  svg: string;
  layers: DXFLayer[];
  entities: Record<string, number>;
  total_entities: number;
}
interface STLResult {
  vertices: number[];
  normals: number[];
  triangle_count: number;
  vertex_count: number;
  bbox: { min: number[]; max: number[] } | null;
  format: string;
  file_size_bytes: number;
}
interface Model {
  name: string;
  /** STL이면 브라우저가 원본을 바로 읽는 주소 */
  url: string | null;
  /** STEP·IGES면 서버가 바꾼 정점 */
  mesh: MeshData | null;
  data: STLResult;
}

type Mode = "2d" | "3d";
const MODES = [
  ["2d", "2D"],
  ["3d", "3D"],
] as const;
const ACCEPT = ".dxf,.stl,.stp,.step,.igs,.iges";
// 범위와 걸음은 분석 뷰어와 같다(디자인_양식.md 7절 입력칸과 캔버스)
const ZOOM_MIN = 0.2;
const ZOOM_MAX = 5;
const ZOOM_STEP = 1.25;
const FIT = { zoom: 1, x: 0, y: 0 };

/** 서버가 준 사유. apiUpload의 "Upload 400: {"detail": …}"에서 detail 글만 꺼낸다 */
function reason(err: Error): string {
  const body = err.message.replace(/^Upload \d+: /, "");
  try {
    const detail: unknown = JSON.parse(body).detail;
    return typeof detail === "string" ? detail : body;
  } catch {
    return body;
  }
}

function upload<T>(path: string) {
  return (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return apiUpload<T>(path, fd);
  };
}

export default function ViewerPage() {
  const [mode, setMode] = useState<Mode>("2d");
  const [dxf, setDxf] = useState<{ name: string; data: DXFResult } | null>(null);
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set());
  const [view, setView] = useState(FIT);
  const [model, setModel] = useState<Model | null>(null);
  const [wire, setWire] = useState(false);
  const [zoom3, setZoom3] = useState(100);
  const input = useRef<HTMLInputElement>(null);
  const drag = useRef<{ x: number; y: number } | null>(null);
  const controls = useRef<ViewerControls | null>(null);
  const focusNext = useRef(false);

  const dxfMut = useMutation({
    mutationFn: async (file: File) => {
      const data = await upload<DXFResult>("/viewer/dxf")(file);
      const svg = cleanSvg(data.svg);
      if (!svg) throw new Error("서버가 준 도면을 읽지 못했습니다");
      return { ...data, svg };
    },
    onSuccess: (data, file) => {
      setDxf({ name: file.name, data });
      setHidden(new Set());
      setView(FIT);
    },
  });
  const stlMut = useMutation({
    mutationFn: upload<STLResult>("/viewer/stl"),
    onSuccess: (data, file) => {
      const isStl = file.name.toLowerCase().endsWith(".stl");
      setModel({
        name: file.name,
        url: isStl ? URL.createObjectURL(file) : null,
        mesh: !isStl && data.vertices.length > 0 ? { vertices: data.vertices, normals: data.normals } : null,
        data,
      });
      setWire(false);
      setZoom3(100);
    },
  });
  // 올린 STL의 object URL은 모델이 바뀌거나 화면을 떠날 때 놓는다
  const modelUrl = model?.url;
  useEffect(
    () => () => {
      if (modelUrl) URL.revokeObjectURL(modelUrl);
    },
    [modelUrl],
  );

  const mut = mode === "2d" ? dxfMut : stlMut;
  const loaded = mode === "2d" ? dxf !== null : model !== null;

  // 누른 버튼이 사라지므로 새로 나타난 버튼(닫기, 파일 고르기)으로 포커스를 옮긴다
  const takeFocus = useCallback((el: HTMLButtonElement | null) => {
    if (el && focusNext.current) {
      focusNext.current = false;
      el.focus();
    }
  }, []);
  const onReady = useCallback((c: ViewerControls) => {
    controls.current = c;
  }, []);

  // 올린 파일의 확장자가 모드를 정한다. 2D에 STL을 올리면 3D로 넘어간다
  const open = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const is2d = file.name.toLowerCase().endsWith(".dxf");
    setMode(is2d ? "2d" : "3d");
    // 그 모드에 열려 있던 파일을 먼저 비운다. 남겨 두면 여는 중 표시와 오류가 그 뒤에 가려진다
    if (is2d) setDxf(null);
    else setModel(null);
    focusNext.current = true;
    (is2d ? dxfMut : stlMut).mutate(file);
  };
  const close = () => {
    if (mode === "2d") {
      setDxf(null);
      dxfMut.reset();
    } else {
      setModel(null);
      stlMut.reset();
    }
    focusNext.current = true;
  };
  const zoomBy = (f: number) =>
    setView((v) => {
      const zoom = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, v.zoom * f));
      const k = zoom / v.zoom;
      return { zoom, x: v.x * k, y: v.y * k };
    });
  const toggleLayer = (name: string) =>
    setHidden((prev) => {
      const next = new Set(prev);
      if (!next.delete(name)) next.add(name);
      return next;
    });

  const pick = (text: string) => (
    <button ref={takeFocus} className="btn" type="button" onClick={() => input.current?.click()}>
      {text}
    </button>
  );

  let empty;
  if (mut.isPending) {
    empty = (
      <div className="contents" role="status">
        <Empty title="파일을 여는 중입니다" small={mut.variables?.name} />
      </div>
    );
  } else if (mut.error) {
    const msg = reason(mut.error);
    const flat = mode === "3d" && (msg.includes("2D") || msg.includes("와이어프레임"));
    // CadQuery가 없다는 오류는 사용자가 고칠 수 없으므로 설치 명령을 적지 않는다(디자인_양식.md 8절 뷰어)
    const noCad = mode === "3d" && (msg.includes("CadQuery") || msg.includes("설치"));
    empty = (
      <Alert
        action={
          flat ? (
            <button className="btn" type="button" onClick={() => setMode("2d")}>
              2D 보기로 바꾸기
            </button>
          ) : (
            pick("다른 파일 고르기")
          )
        }
      >
        {noCad ? "서버에서 3D 변환을 쓸 수 없습니다" : msg}
      </Alert>
    );
  } else if (mode === "2d") {
    empty = (
      <Empty art="empty-new-drawing" title="볼 DXF 파일을 올려 주세요" small="DXF">
        {pick("파일 고르기")}
      </Empty>
    );
  } else {
    empty = (
      <div className="empty">
        {/* 어느 기록의 모델도 아닌 꾸밈 그림이다. CSS가 테마에 맞는 쪽만 보인다 */}
        {/* eslint-disable-next-line @next/next/no-img-element -- 160 고정 크기의 정적 꾸밈 그림이라 최적화할 것이 없다 */}
        <img className="t-light" src="/art/iso-bracket-light.png" alt="" loading="lazy" />
        {/* eslint-disable-next-line @next/next/no-img-element -- 위와 같다 */}
        <img className="t-dark" src="/art/iso-bracket-dark.png" alt="" loading="lazy" />
        <p>볼 3D 파일을 올려 주세요</p>
        <small>STL · STEP · IGES</small>
        {pick("파일 고르기")}
      </div>
    );
  }

  const hasMesh = model !== null && (model.url !== null || model.mesh !== null);
  const sortedEntities = dxf ? Object.entries(dxf.data.entities).sort(([, a], [, b]) => b - a) : [];

  return (
    <div className="view" data-view="viewer" data-empty={loaded ? undefined : ""}>
      <h1 className="vh">뷰어</h1>
      <input ref={input} type="file" accept={ACCEPT} hidden onChange={open} />

      <main
        className="canvas wide"
        aria-label={mode === "2d" ? "2D 도면" : "3D 모델"}
        onWheel={mode === "2d" && dxf ? (e) => zoomBy(e.deltaY < 0 ? ZOOM_STEP : 1 / ZOOM_STEP) : undefined}
      >
        {!loaded && empty}

        {loaded && (
          <div className="cv-title with-x">
            <span>
              {mode === "2d" && dxf ? (
                <>
                  <strong>{dxf.name}</strong>
                  <span>DXF · 엔티티 {dxf.data.total_entities}</span>
                </>
              ) : model ? (
                <>
                  <strong>{model.name}</strong>
                  <span>
                    {model.data.format.toUpperCase()} · {(model.data.file_size_bytes / 1024).toFixed(1)} KB
                  </span>
                </>
              ) : null}
            </span>
            <button ref={takeFocus} className="btn quiet" type="button" onClick={close}>
              닫기
            </button>
          </div>
        )}

        <div className="cv-view">
          <Seg label="보기 방식" options={MODES} value={mode} onChange={setMode} className="float" />
          {mode === "2d" && dxf && (
            <output className="readout" aria-label="배율">
              {Math.round(view.zoom * 100)}%
            </output>
          )}
          {mode === "3d" && hasMesh && (
            <output className="readout" aria-label="배율">
              {zoom3}%
            </output>
          )}
        </div>

        {mode === "2d" && dxf && (
          <>
            {hidden.size > 0 && (
              <style>{`${[...hidden].map((n) => `.dxf-svg g[data-layer="${CSS.escape(n)}"]`).join(",")}{display:none}`}</style>
            )}
            <div
              className="sheet plain cursor-grab touch-none active:cursor-grabbing"
              style={{ "--zoom": view.zoom, translate: `${view.x}px ${view.y}px` } as CSSProperties}
              onPointerDown={(e) => {
                if (e.button) return;
                e.currentTarget.setPointerCapture(e.pointerId);
                drag.current = { x: e.clientX, y: e.clientY };
              }}
              onPointerMove={(e) => {
                const d = drag.current;
                if (!d) return;
                drag.current = { x: e.clientX, y: e.clientY };
                setView((v) => ({ ...v, x: v.x + e.clientX - d.x, y: v.y + e.clientY - d.y }));
              }}
              onPointerUp={() => (drag.current = null)}
              onPointerCancel={() => (drag.current = null)}
            >
              {/* 서버(core/dxf_to_svg.py)가 만든 SVG를 cleanSvg로 거른 것이다. 레이어마다 <g data-layer>로 묶여 와서 눈 버튼이 그 묶음을 가린다 */}
              <div className="dxf-svg h-full" role="img" aria-label={`${dxf.name} 도면`} dangerouslySetInnerHTML={{ __html: dxf.data.svg }} />
            </div>
            <div className="toolbar" role="toolbar" aria-label="보기 도구">
              <button className="tool" type="button" aria-label="확대" title="확대" onClick={() => zoomBy(ZOOM_STEP)}>
                <ZoomIn className="ic" aria-hidden="true" />
              </button>
              <button className="tool" type="button" aria-label="축소" title="축소" onClick={() => zoomBy(1 / ZOOM_STEP)}>
                <ZoomOut className="ic" aria-hidden="true" />
              </button>
              <button className="tool" type="button" aria-label="화면에 맞춤" title="화면에 맞춤" onClick={() => setView(FIT)}>
                <Scan className="ic" aria-hidden="true" />
              </button>
            </div>
          </>
        )}

        {mode === "3d" && model && !hasMesh && <Empty title="3D로 보여 줄 메시가 없습니다" />}
        {mode === "3d" && model && hasMesh && (
          <>
            <div className="sheet plain">
              <STLViewer3D
                fileUrl={model.url ?? undefined}
                meshData={model.mesh ?? undefined}
                label={model.name}
                wireframe={wire}
                onReady={onReady}
                onZoom={setZoom3}
              />
            </div>
            <div className="toolbar" role="toolbar" aria-label="보기 도구">
              <button className="tool" type="button" aria-label="확대" title="확대" onClick={() => controls.current?.zoomIn()}>
                <ZoomIn className="ic" aria-hidden="true" />
              </button>
              <button className="tool" type="button" aria-label="축소" title="축소" onClick={() => controls.current?.zoomOut()}>
                <ZoomOut className="ic" aria-hidden="true" />
              </button>
              <button className="tool" type="button" aria-label="시점 초기화" title="시점 초기화" onClick={() => controls.current?.reset()}>
                <Scan className="ic" aria-hidden="true" />
              </button>
              <span className="sep" aria-hidden="true" />
              <button
                className="tool"
                type="button"
                aria-pressed={wire}
                aria-label="와이어프레임"
                title="와이어프레임"
                onClick={() => setWire((w) => !w)}
              >
                <Box className="ic" aria-hidden="true" />
              </button>
            </div>
          </>
        )}
      </main>

      {loaded && (
        <aside className="col right" aria-label="파일 정보">
          <div className="scroll">
            {mode === "2d" && dxf && (
              <>
                <details className="panel" open>
                  <summary>
                    <span>레이어</span>
                    <span className="meta">
                      {dxf.data.layers.length}
                      <ChevronRight className="ic chev" aria-hidden="true" />
                    </span>
                  </summary>
                  <ul className="tree">
                    {dxf.data.layers.map((l) => {
                      const on = !hidden.has(l.name);
                      return (
                        <li key={l.name} className={`node${on ? "" : " off"}`}>
                          {/* 도면 선은 모두 --stroke로 그리므로 점도 같은 색이다. 서버의 ACI 색은 쓰지 않는다 */}
                          <i className="dot" style={{ "--c": "var(--stroke)" } as CSSProperties} />
                          <span className="nm">{l.name}</span>
                          <span className="count">{l.entity_count}</span>
                          <button
                            className="eye"
                            type="button"
                            aria-pressed={on}
                            aria-label={`${l.name} 보이기`}
                            onClick={() => toggleLayer(l.name)}
                          >
                            <Eye className="ic i-on" aria-hidden="true" />
                            <EyeOff className="ic i-off" aria-hidden="true" />
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </details>
                <details className="panel" open>
                  <summary>
                    <span>엔티티</span>
                    <span className="meta">
                      {dxf.data.total_entities}
                      <ChevronRight className="ic chev" aria-hidden="true" />
                    </span>
                  </summary>
                  <dl className="rows">
                    {sortedEntities.map(([type, count]) => (
                      <div key={type} className="row">
                        <dt className="mono">{type}</dt>
                        <dd className="mono">{count}</dd>
                      </div>
                    ))}
                  </dl>
                </details>
              </>
            )}
            {mode === "3d" && model && (
              <>
                <section className="panel">
                  <h2 className="panel-h">모델 정보</h2>
                  <dl className="rows">
                    <Row label="형식">{model.data.format.toUpperCase()}</Row>
                    <Row label="삼각형 수" mono>
                      {model.data.triangle_count.toLocaleString()}
                    </Row>
                    <Row label="정점 수" mono>
                      {model.data.vertex_count.toLocaleString()}
                    </Row>
                    <Row label="파일 크기">
                      <span className="mono">{(model.data.file_size_bytes / 1024).toFixed(1)}</span> <span className="unit">KB</span>
                    </Row>
                  </dl>
                </section>
                {model.data.bbox && (
                  <section className="panel">
                    <h2 className="panel-h">경계 상자</h2>
                    <dl className="rows">
                      <Row label="최소" mono>
                        {model.data.bbox.min.map((v) => v.toFixed(2)).join(", ")}
                      </Row>
                      <Row label="최대" mono>
                        {model.data.bbox.max.map((v) => v.toFixed(2)).join(", ")}
                      </Row>
                    </dl>
                  </section>
                )}
              </>
            )}
          </div>
        </aside>
      )}
    </div>
  );
}
