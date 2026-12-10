// 사진 도면의 순수 계산. scripts/check-scan.mjs가 Node로 바로 불러 점검한다(지워지는 타입 문법만 쓰고 "@/…" 경로와 enum을 쓰지 않는다).

export type Corner = [number, number];

/** 왼쪽 위부터 시계 방향. 서버가 주는 모서리의 순서와 같다. */
export const CORNER_NAMES = ["왼쪽 위 모서리", "오른쪽 위 모서리", "오른쪽 아래 모서리", "왼쪽 아래 모서리"] as const;

const pad2 = (n: number) => String(n).padStart(2, "0");

/** 카메라로 찍은 사진의 이름. 이 기기의 시각이고, "photo-"로 시작해야 서버가 접두사를 다시 붙이지 않는다. */
export function photoName(d: Date): string {
  const date = `${d.getFullYear()}${pad2(d.getMonth() + 1)}${pad2(d.getDate())}`;
  const time = `${pad2(d.getHours())}${pad2(d.getMinutes())}${pad2(d.getSeconds())}`;
  return `photo-${date}-${time}.jpg`;
}

/** 등록 화면 올리기 상자의 안내 글. 복원 도구가 설정된 서버에서만 복원본을 말한다(디자인_양식 14.10). */
export function photoHint(vectorizerAvailable: boolean | undefined): string {
  return vectorizerAvailable
    ? "바랜 종이 도면은 사진으로 올리면 펴서 정리하고, 확인 창에서 SVG 복원본도 만들 수 있습니다."
    : "종이 도면은 사진으로 올리면 펴서 정리해 등록할 수 있습니다.";
}

export function isPhotoFile(name: string): boolean {
  return /\.(png|jpe?g)$/i.test(name);
}

/** 안전하지 않은 주소(폰이 http://PC주소로 들어온 경우)에서는 브라우저가 mediaDevices를 주지 않으므로 거짓이다. */
export function hasCameraApi(nav: { mediaDevices?: { getUserMedia?: unknown } }): boolean {
  return typeof nav.mediaDevices?.getUserMedia === "function";
}

const clamp = (v: number, max: number) => Math.min(Math.max(v, 0), max);

/** 모서리 하나를 옮긴 새 배열. 그림 안으로 당기고 원래 배열은 건드리지 않는다. */
export function moveCorner(corners: Corner[], index: number, x: number, y: number, width: number, height: number): Corner[] {
  return corners.map((c, i): Corner => (i === index ? [clamp(x, width), clamp(y, height)] : [c[0], c[1]]));
}

/** 서버 valid_quad의 외적 규칙: 네 꼭짓점마다 꺾임이 같은 방향(y가 아래로 느는 좌표에서 시계 방향)이어야 한다. */
export function isClockwiseConvex(corners: Corner[]): boolean {
  if (corners.length !== 4) return false;
  return corners.every(([x0, y0], i) => {
    const [x1, y1] = corners[(i + 1) % 4];
    const [x2, y2] = corners[(i + 2) % 4];
    return (x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1) > 0;
  });
}

/** 화면 좌표를 그림 픽셀로. 그림 밖은 가장자리로 당긴다. */
export function toImagePoint(
  clientX: number,
  clientY: number,
  rect: { left: number; top: number; width: number; height: number },
  width: number,
  height: number,
): Corner {
  return [
    clamp(((clientX - rect.left) / rect.width) * width, width),
    clamp(((clientY - rect.top) / rect.height) * height, height),
  ];
}
