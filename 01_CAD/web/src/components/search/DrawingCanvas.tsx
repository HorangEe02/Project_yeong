"use client";

import { useState, type CSSProperties } from "react";
import { Maximize, ZoomIn, ZoomOut } from "lucide-react";
import { drawingImageUrl, drawingOriginalUrl, drawingSvgUrl } from "@/lib/api";
import { restoredNote } from "@/lib/scan-vector";
import { useGestures } from "@/lib/use-gestures";
import { Empty } from "@/components/ui";

// 범위와 걸음은 분석 뷰어와 같다(디자인_양식.md 7절 입력칸과 캔버스)
const MIN = 0.2;
const MAX = 5;
const STEP = 1.25;

/** 고른 도면 하나를 보여 주는 가운데 캔버스. 끌어서 옮기고 휠과 도구 막대로 확대·축소한다. 도면이 바뀌면 key로 새로 만든다. */
export default function DrawingCanvas({ id, name, sub, restored = false, textDiff }: { id: string; name: string; sub?: string; restored?: boolean; textDiff?: unknown }) {
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [failed, setFailed] = useState(false);
  const [fell, setFell] = useState(false); // 복원본을 못 받아 한 번 물러났다
  const vec = restored && !fell;

  const zoomBy = (f: number) => setZoom((z) => Math.min(MAX, Math.max(MIN, z * f)));
  const fit = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };
  const g = useGestures((dx, dy) => setPan((p) => ({ x: p.x + dx, y: p.y + dy })), zoomBy);

  return (
    <main className="canvas" aria-label="도면 뷰어" onWheel={(e) => !failed && zoomBy(e.deltaY < 0 ? STEP : 1 / STEP)}>
      <div className="cv-title">
        <strong>{name}</strong>
        {sub && <span>{sub}</span>}
      </div>

      {failed ? (
        <Empty title="도면 그림을 불러오지 못했습니다" />
      ) : (
        <>
          {vec && (
            <div className="cv-mark">
              <span className="btn-row">
                <span className="tag scan-mark">복원본</span>
                <a className="btn sm" href={drawingOriginalUrl(id)} target="_blank" rel="noreferrer">
                  원본 사진 보기
                </a>
              </span>
              <p className="hint">{restoredNote(textDiff)}</p>
            </div>
          )}
          <div className="cv-view">
            <output className="readout" aria-label="배율">
              {Math.round(zoom * 100)}%
            </output>
          </div>

          <div
            className="sheet cursor-grab touch-none active:cursor-grabbing"
            style={{ "--zoom": zoom, translate: `${pan.x}px ${pan.y}px` } as CSSProperties}
            onPointerDown={(e) => !e.button && g.onPointerDown(e)} // 왼쪽 버튼과 터치만
            onPointerMove={g.onPointerMove}
            onPointerUp={g.onPointerUp}
            onPointerCancel={g.onPointerCancel}
          >
            {/* eslint-disable-next-line @next/next/no-img-element -- 백엔드가 내주는 그림이라 next/image의 최적화 대상이 아니다 */}
            <img
              src={vec ? drawingSvgUrl(id) : drawingImageUrl(id)}
              alt={`${name} 도면`}
              draggable={false}
              onError={() => (vec ? setFell(true) : setFailed(true))}
            />
            <i className="hd tl" />
            <i className="hd tr" />
            <i className="hd bl" />
            <i className="hd br" />
          </div>

          <div className="toolbar" role="toolbar" aria-label="뷰어 도구">
            <button className="tool" type="button" aria-label="확대" title="확대" onClick={() => zoomBy(STEP)}>
              <ZoomIn className="ic" aria-hidden="true" />
            </button>
            <button className="tool" type="button" aria-label="축소" title="축소" onClick={() => zoomBy(1 / STEP)}>
              <ZoomOut className="ic" aria-hidden="true" />
            </button>
            <button className="tool" type="button" aria-label="화면에 맞춤" title="화면에 맞춤" onClick={fit}>
              <Maximize className="ic" aria-hidden="true" />
            </button>
          </div>
        </>
      )}
    </main>
  );
}
