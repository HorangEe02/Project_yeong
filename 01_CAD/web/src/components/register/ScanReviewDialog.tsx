"use client";

import { useEffect, useId, useLayoutEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent } from "react";
import { X } from "lucide-react";
import { apiFetch, scanFileUrl } from "@/lib/api";
import { CORNER_NAMES, isClockwiseConvex, moveCorner, toImagePoint, type Corner } from "@/lib/scan";
import type { ScanInfo } from "@/lib/types";
import { Alert, Row, Seg } from "@/components/ui";
import type { QueueItem } from "@/components/register/ProcessingQueue";

type Kind = "original" | "clean";

const KINDS = [
  ["original", "원본"],
  ["clean", "정리본"],
] as const;

const STEPS: Record<string, Corner> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };

const sameCorners = (a: Corner[], b: Corner[]) => a.every((c, i) => c[0] === b[i]?.[0] && c[1] === b[i]?.[1]);

/** 확인 창. item이 있으면 showModal()로 열고 null이면 닫는다. 닫기 버튼, Esc, 바깥 누르기는 카드를 그대로 둔 채 onClose를 부른다. */
export default function ScanReviewDialog({
  item,
  onClose,
  onUpdate,
  onDiscard,
}: {
  item: QueueItem | null;
  onClose: () => void;
  onUpdate: (id: string, change: Partial<QueueItem>) => void;
  onDiscard: (id: string) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const open = !!item?.scan;

  useEffect(() => {
    const d = dialog.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    else if (!open && d.open) d.close();
  }, [open, item?.id]); // 카드가 바뀌면 이미 닫힌 창도 다시 연다(open이 참에서 참으로 가도 effect가 돈다)

  const close = () => dialog.current?.close();

  return (
    <dialog
      ref={dialog}
      className="modal wide"
      aria-labelledby="rv-h"
      onClick={(e) => {
        if (e.target === e.currentTarget) e.currentTarget.close();
      }}
      // 부모가 item을 null로 바꿔 닫은 경우, 그리고 늦게 온 close가 닿았을 때 창이 이미 다른 카드로 다시 열려 있는 경우에는 되부르지 않는다
      onClose={(e) => {
        if (open && !e.currentTarget.open) onClose();
      }}
    >
      <div className="win-h">
        <h2 id="rv-h">{item?.name}</h2>
        <form method="dialog">
          <button className="icon-btn" type="submit" aria-label="닫기" title="닫기">
            <X className="ic" aria-hidden="true" />
          </button>
        </form>
      </div>
      {/* 카드마다 새로 그린다. 앞 카드의 모서리, 탭, 오류 글, 대표 그림이 남지 않고, 닫힌 뒤 늦게 온 답은 사라진 부품만 건드린다 */}
      {item?.scan && (
        <Review
          key={item.id}
          item={item}
          scan={item.scan}
          onUpdate={onUpdate}
          onQueue={(display) => {
            onUpdate(item.id, { status: "pending", display });
            close();
          }}
          onDiscard={() => {
            close();
            onDiscard(item.id);
          }}
        />
      )}
    </dialog>
  );
}

function Review({
  item,
  scan,
  onUpdate,
  onQueue,
  onDiscard,
}: {
  item: QueueItem;
  scan: ScanInfo;
  onUpdate: (id: string, change: Partial<QueueItem>) => void;
  onQueue: (display: Kind) => void;
  onDiscard: () => void;
}) {
  const root = useRef<HTMLDivElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const most = useRef(0);
  const keysId = useId();
  const [tab, setTab] = useState<Kind>("original");
  const [draft, setDraft] = useState<Corner[]>(scan.corners);
  const [display, setDisplay] = useState<Kind>(item.display === "clean" ? "clean" : "original");
  const [applying, setApplying] = useState(false);
  const [error, setError] = useState("");

  const { width, height } = scan;
  const version = item.version ?? 0;
  const dirty = !sameCorners(draft, scan.corners);
  const twisted = !isClockwiseConvex(draft);

  // 그림 상자를 뺀 창의 높이를 재 둔다. CSS가 화면 높이에서 그만큼 빼고 남는 데까지만 그림 상자를 키워, 낮은 화면에서도 아래 버튼이 스크롤 없이 보인다
  const fit = () => {
    const box = stage.current;
    const win = box?.closest("dialog");
    if (!box || !win) return;
    // 화면에 가로 스크롤 막대가 있으면 CSS의 dvh가 창의 한도(%)보다 그 굵기만큼 크다. 그 차이도 나머지에 넣는다(폰에서 확대하면 음수가 되므로 0에서 막는다)
    const rest = win.scrollHeight - box.offsetHeight + Math.max(0, window.innerHeight - document.documentElement.clientHeight);
    // 큰 값만 남긴다. 정리본 탭은 줄이 적어, 다시 재면 탭을 오갈 때 그림 크기가 달라진다. 그래서 줄이 줄어도 창을 닫을 때까지 그림은 다시 커지지 않는다
    if (rest > most.current) box.style.setProperty("--rest", `${(most.current = rest)}px`);
  };
  useLayoutEffect(fit); // 탭, 안내 줄, 오류 글로 줄 수가 바뀔 때
  useEffect(() => {
    // 창은 이 부품이 그려진 뒤에 열려 그 전에는 높이가 0이다. 열린 다음 프레임에 한 번 더 잰다.
    // ResizeObserver는 쓰지 않는다: 그림이 줄며 스크롤 막대가 사라지면 제 변경에 다시 불려 오류 이벤트를 낸다
    const frame = requestAnimationFrame(fit);
    window.addEventListener("resize", fit); // 폭이 줄어 글이 접힐 때
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", fit);
    };
  }, []);

  const move = (i: number, x: number, y: number) => setDraft((d) => moveCorner(d, i, x, y, width, height));

  const drag = (i: number) => (e: PointerEvent<HTMLButtonElement>) => {
    if (!e.currentTarget.hasPointerCapture(e.pointerId)) return;
    const rect = stage.current?.getBoundingClientRect();
    if (!rect || rect.width === 0 || rect.height === 0) return; // 그림 상자가 그려지기 전에는 좌표를 셀 수 없다
    const [x, y] = toImagePoint(e.clientX, e.clientY, rect, width, height);
    move(i, x, y);
  };

  const nudge = (i: number) => (e: KeyboardEvent<HTMLButtonElement>) => {
    const step = STEPS[e.key];
    if (!step) return;
    e.preventDefault(); // 창이나 페이지가 스크롤되지 않게
    const n = e.shiftKey ? 10 : 1;
    move(i, draft[i][0] + step[0] * n, draft[i][1] + step[1] * n);
  };

  const release = (e: PointerEvent<HTMLButtonElement>) => {
    if (e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId);
  };

  // 모서리는 이 버튼으로만 서버에 간다(끄는 동안 보내면 쓰기 제한 분당 60에 걸린다)
  const apply = async () => {
    setApplying(true);
    setError("");
    const sent = draft;
    try {
      const next = await apiFetch<ScanInfo>(`/scans/${scan.scan_id}/corners`, {
        method: "PUT",
        body: JSON.stringify({ corners: sent }),
      });
      onUpdate(item.id, { scan: next, version: version + 1 });
      // 답을 기다리는 동안 더 옮긴 모서리는 지우지 않는다
      setDraft((d) => (sameCorners(d, sent) ? next.corners : d));
      setTab("clean");
      // 원본 탭 전용인 이 버튼이 사라지므로 포커스를 정리본 탭 단추로 옮긴다
      root.current?.querySelector<HTMLButtonElement>(".seg button:last-child")?.focus();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setApplying(false);
    }
  };

  const original = tab === "original";

  return (
    <div ref={root}>
      <div className="pad stack">
        <Seg label="보기" options={KINDS} value={tab} onChange={setTab} />
        <div ref={stage} className="scan-stage" style={{ "--ar": `${width} / ${height}` } as CSSProperties}>
          {/* eslint-disable-next-line @next/next/no-img-element -- 백엔드가 내주는 그림이라 next/image의 최적화 대상이 아니다 */}
          <img src={scanFileUrl(scan.scan_id, tab, version)} alt={original ? "원본 사진" : "정리본"} />
          {original && (
            <>
              <svg className="scan-line" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" aria-hidden="true">
                <polygon points={draft.map((c) => c.join(",")).join(" ")} />
              </svg>
              {draft.map(([x, y], i) => (
                <button
                  key={CORNER_NAMES[i]}
                  className="scan-handle"
                  type="button"
                  aria-label={CORNER_NAMES[i]}
                  aria-describedby={keysId}
                  style={{ left: `${(x / width) * 100}%`, top: `${(y / height) * 100}%` }}
                  onPointerDown={(e) => {
                    if (e.button === 0) e.currentTarget.setPointerCapture(e.pointerId);
                  }}
                  onPointerMove={drag(i)}
                  onPointerUp={release}
                  onPointerCancel={release}
                  onKeyDown={nudge(i)}
                />
              ))}
            </>
          )}
        </div>
        {!scan.paper_found && (
          <p className="scan-note">
            <i className="dot" style={{ "--c": "var(--warn)" } as CSSProperties} />
            종이 테두리를 찾지 못해 사진 전체를 썼습니다. 원본 탭에서 모서리를 맞춰 주세요.
          </p>
        )}
        {scan.low_res && (
          <p className="scan-note">
            <i className="dot" style={{ "--c": "var(--warn)" } as CSSProperties} />
            해상도가 낮습니다(긴 변 {scan.long_side}픽셀). 작은 글자가 읽히지 않을 수 있습니다.
          </p>
        )}
        {error && <Alert>{error}</Alert>}
        {original && (
          <>
            <div className="btn-row">
              <button className="btn" type="button" disabled={applying || twisted} onClick={apply}>
                모서리 적용
              </button>
              <button
                className="btn quiet"
                type="button"
                onClick={() => {
                  setDraft(scan.corners);
                  setError("");
                }}
              >
                되돌리기
              </button>
              {twisted && <span className="hint">모서리 순서가 꼬였습니다</span>}
            </div>
            <p className="hint" id={keysId}>
              모서리 점은 끌거나 방향키로 옮깁니다.
            </p>
          </>
        )}
      </div>
      <dl className="rows">
        <Row label="대표 그림">
          <Seg variant="pair" label="대표 그림" options={KINDS} value={display} onChange={setDisplay} />
        </Row>
      </dl>
      <div className="pad stack">
        <p className="hint">심하게 바랜 사진에서만 정리본이 글자 인식에 도움이 됐습니다.</p>
        <div className="btn-row split">
          <button className="btn quiet" type="button" onClick={onDiscard}>
            버리기
          </button>
          <span className="btn-row">
            {dirty && <span className="hint">모서리를 적용하거나 되돌리세요</span>}
            <button className="btn" type="button" disabled={dirty} onClick={() => onQueue(display)}>
              등록 대기에 넣기
            </button>
          </span>
        </div>
      </div>
    </div>
  );
}
