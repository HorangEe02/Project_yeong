"use client";

import { useState, type PointerEvent } from "react";
import { createGesture } from "./gesture";

/** 도면 캔버스의 포인터 핸들러 넷. 하나는 onPan, 둘은 onZoom(지금 배율에 곱하는 수)으로 넘긴다. */
export function useGestures(onPan: (dx: number, dy: number) => void, onZoom: (factor: number) => void) {
  const [g] = useState(createGesture);
  const pt = (e: PointerEvent) => ({ id: e.pointerId, x: e.clientX, y: e.clientY });
  return {
    onPointerDown: (e: PointerEvent) => {
      try {
        e.currentTarget.setPointerCapture(e.pointerId);
      } catch {
        // 합성 이벤트에는 잡을 포인터가 없다
      }
      g.down(pt(e));
    },
    onPointerMove: (e: PointerEvent) => {
      const out = g.move(pt(e));
      if (out.pan) onPan(out.pan.dx, out.pan.dy);
      if (out.zoom) onZoom(out.zoom);
    },
    onPointerUp: (e: PointerEvent) => g.up(e.pointerId),
    onPointerCancel: (e: PointerEvent) => g.up(e.pointerId),
  };
}
