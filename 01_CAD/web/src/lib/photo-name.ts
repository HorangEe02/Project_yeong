// 폰에서 찍은 사진은 이름이 image.jpg로 올 때가 있다. 서버는 확장자를 뗀 이름을 부품 번호로 쓰므로 찍은 시각으로 바꾼다.
export function needsPhotoName(name: string): boolean {
  return /^image\.(jpe?g|png)$/i.test(name);
}

const pad = (n: number) => String(n).padStart(2, "0");

// photo-YYYYMMDD-HHMMSS(-2, -3 …).확장자. 시각은 그 기기의 현지 시각이다.
export function uniquePhotoName(at: Date, file: { name: string; type: string }, taken: ReadonlySet<string>): string {
  const png = file.type === "image/png" || (file.type === "" && /\.png$/i.test(file.name));
  const stem = `photo-${at.getFullYear()}${pad(at.getMonth() + 1)}${pad(at.getDate())}-${pad(at.getHours())}${pad(at.getMinutes())}${pad(at.getSeconds())}`;
  const used = new Set([...taken].map((n) => n.replace(/\.[^.]*$/, "").toLowerCase()));
  let name = stem;
  for (let i = 2; used.has(name); i++) name = `${stem}-${i}`;
  return name + (png ? ".png" : ".jpg");
}
