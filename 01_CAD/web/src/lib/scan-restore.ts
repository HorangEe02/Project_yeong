// 등록하지 않은 사진 카드를 브라우저에 적어 두고 되살리는 순수 함수.
export const STORE_KEY = "cadvision.scans.v1";
const MAX = 50;

export interface StoredScan {
  scan_id: string;
  name: string;
}

/** 깨진 값은 빈 목록. 같은 ID는 한 번, 많아야 50개(뒤의 것을 남긴다). */
export function parseStored(raw: string | null): StoredScan[] {
  let data: unknown;
  try {
    data = JSON.parse(raw ?? "");
  } catch {
    return [];
  }
  if (!Array.isArray(data)) return [];
  const seen = new Set<string>();
  const out: StoredScan[] = [];
  for (const e of data) {
    if (!e || typeof e.scan_id !== "string" || typeof e.name !== "string") continue;
    if (!/^[0-9a-f]{32}$/.test(e.scan_id) || seen.has(e.scan_id)) continue;
    seen.add(e.scan_id);
    out.push({ scan_id: e.scan_id, name: e.name });
  }
  return out.slice(-MAX);
}

/** 서버가 준 것 가운데 등록되지 않은 것만, 적어 둔 순서로. */
export function restore(stored: StoredScan[], scans: { scan_id: string; status: string }[]): StoredScan[] {
  const open = new Set(scans.filter((s) => s.status !== "registered").map((s) => s.scan_id));
  return stored.filter((s) => open.has(s.scan_id));
}

export const converting = (v?: { state: string }): boolean => v?.state === "queued" || v?.state === "running";
