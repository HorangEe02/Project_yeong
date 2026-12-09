// 포인터 하나는 옮기고 둘은 배율을 낸다. 순수 계산이라 Node로 시험한다(scripts/check-gesture.mjs).
export interface Pt {
  id: number;
  x: number;
  y: number;
}
export interface GestureOut {
  pan?: { dx: number; dy: number };
  zoom?: number; // 지금 배율에 곱하는 수
}

export function createGesture() {
  const pts = new Map<number, Pt>();
  const gap = () => {
    const [a, b] = [...pts.values()];
    return Math.hypot(a.x - b.x, a.y - b.y);
  };
  return {
    down(p: Pt): void {
      if (pts.size < 2 || pts.has(p.id)) pts.set(p.id, p); // 같은 번호가 다시 오면 낡은 자리를 덮는다
    },
    move(p: Pt): GestureOut {
      const prev = pts.get(p.id);
      if (!prev) return {};
      if (pts.size === 1) {
        pts.set(p.id, p);
        return { pan: { dx: p.x - prev.x, dy: p.y - prev.y } };
      }
      const before = gap();
      pts.set(p.id, p);
      const after = gap();
      return before > 0 && after > 0 ? { zoom: after / before } : {};
    },
    up(id: number): void {
      pts.delete(id);
    },
    count(): number {
      return pts.size;
    },
  };
}
