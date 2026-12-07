"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";
import { Maximize, RotateCw, ZoomIn, ZoomOut } from "lucide-react";

// 범위와 걸음은 옛 분석 뷰어의 값이다(디자인_양식.md 7절 캔버스)
const STEP = 1.25;
const clampZoom = (z: number) => Math.min(5, Math.max(0.2, z));

/** 분석 캔버스의 도면. 끌어서 옮기고 휠과 도구 막대로 확대·축소, 90도씩 돌린다. */
export default function DrawingViewer({ src, svg, label }: { src?: string; svg?: string; label: string }) {
  const [zoom, setZoom] = useState(1);
  const [rot, setRot] = useState(0);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const drag = useRef<{ x: number; y: number } | null>(null);
  const sheet = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = sheet.current;
    if (!el) return;
    // React의 onWheel은 passive라 페이지 스크롤을 막지 못해서 직접 단다
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      setZoom((z) => clampZoom(e.deltaY < 0 ? z * STEP : z / STEP));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, []);

  const fit = () => {
    setZoom(1);
    setRot(0);
    setPan({ x: 0, y: 0 });
  };

  const style = {
    "--zoom": zoom,
    "--rot": `${rot}deg`,
    translate: `${pan.x}px ${pan.y}px`,
    cursor: "grab",
    touchAction: "none",
  } as CSSProperties;

  return (
    <>
      <div className="cv-view">
        <output className="readout" aria-label="배율과 회전">
          {Math.round(zoom * 100)}% · {rot % 360}°
        </output>
      </div>
      <div
        ref={sheet}
        className={`sheet plain${svg ? " dxf-svg" : ""}`}
        style={style}
        role={svg ? "img" : undefined}
        aria-label={svg ? `${label} 도면` : undefined}
        onPointerDown={(e) => {
          drag.current = { x: e.clientX - pan.x, y: e.clientY - pan.y };
          e.currentTarget.setPointerCapture(e.pointerId);
        }}
        onPointerMove={(e) => {
          const start = drag.current;
          if (start) setPan({ x: e.clientX - start.x, y: e.clientY - start.y });
        }}
        onPointerUp={() => (drag.current = null)}
        onPointerCancel={() => (drag.current = null)}
        // 선 색을 테마에 맞추려고(.dxf-svg) 그림이 아니라 SVG 그대로 넣는다. 넣기 전에 lib/svg의 cleanSvg로 거른다
        dangerouslySetInnerHTML={svg ? { __html: svg } : undefined}
      >
        {svg ? undefined : (
          // eslint-disable-next-line @next/next/no-img-element -- 올린 파일의 object URL이나 백엔드 썸네일이라 next/image의 최적화 대상이 아니다
          <img src={src} alt={`${label} 도면`} draggable={false} />
        )}
      </div>
      <div className="toolbar" role="toolbar" aria-label="보기 도구">
        <button className="tool" type="button" aria-label="확대" title="확대" onClick={() => setZoom((z) => clampZoom(z * STEP))}>
          <ZoomIn className="ic" aria-hidden="true" />
        </button>
        <button className="tool" type="button" aria-label="축소" title="축소" onClick={() => setZoom((z) => clampZoom(z / STEP))}>
          <ZoomOut className="ic" aria-hidden="true" />
        </button>
        <button className="tool" type="button" aria-label="화면에 맞춤" title="화면에 맞춤" onClick={fit}>
          <Maximize className="ic" aria-hidden="true" />
        </button>
        <span className="sep" aria-hidden="true" />
        <button className="tool" type="button" aria-label="90도 돌리기" title="90도 돌리기" onClick={() => setRot((r) => r + 90)}>
          <RotateCw className="ic" aria-hidden="true" />
        </button>
      </div>
    </>
  );
}
