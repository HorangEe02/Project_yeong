"use client";

import { useEffect, useId, useLayoutEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent } from "react";
import { Maximize, X, ZoomIn, ZoomOut } from "lucide-react";
import { apiFetch, scanFileUrl } from "@/lib/api";
import { CORNER_NAMES, isClockwiseConvex, moveCorner, toImagePoint, type Corner } from "@/lib/scan";
import { LOST, announce, controls, detailOf, failLine, fallBack, more, rate, type View } from "@/lib/scan-vector";
import type { ScanInfo } from "@/lib/types";
import { useGestures } from "@/lib/use-gestures";
import { Alert, Row, Seg } from "@/components/ui";
import type { Display, QueueItem } from "@/components/register/ProcessingQueue";

const KINDS = [
  ["original", "원본"],
  ["clean", "정리본"],
] as const;
const KINDS_V = [...KINDS, ["vector", "복원본"]] as const;
const NO_VECTOR = ["vector"] as const;

// 확대 범위와 걸음은 검색 뷰어(DrawingCanvas)와 같다
const MIN = 0.2;
const MAX = 5;
const STEP = 1.25;
const FIT = { z: 1, x: 0, y: 0 };

const STEPS: Record<string, Corner> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };

const sameCorners = (a: Corner[], b: Corner[]) => a.every((c, i) => c[0] === b[i]?.[0] && c[1] === b[i]?.[1]);

const HELP = "심하게 바랜 사진에서만 정리본이 글자 인식에 도움이 됐습니다.";
const HELP_VECTOR = "복원본을 고르면 검색과 글자 인식은 정리본으로 합니다.";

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
      {/* 카드마다 새로 그린다. 앞 카드의 모서리, 탭, 오류 글, 대표 그림, 배율, 알림이 남지 않고, 닫힌 뒤 늦게 온 답은 사라진 부품만 건드린다 */}
      {item?.scan && (
        <Review
          key={item.id}
          item={item}
          scan={item.scan}
          onUpdate={onUpdate}
          onQueue={(display) => {
            onUpdate(item.id, { status: "pending", display, error: undefined });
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
  onQueue: (display: Display) => void;
  onDiscard: () => void;
}) {
  const root = useRef<HTMLDivElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const layer = useRef<HTMLDivElement>(null);
  const most = useRef(0);
  const refocus = useRef(false);
  const keysId = useId();

  const avail = scan.vectorizer_available;
  const vector = scan.vector;
  const state = avail ? vector.state : "none";
  const c = controls(state);
  const version = item.version ?? 0;

  const [tab, setTab] = useState<View>("original");
  const [display, setDisplay] = useState<View>(() => fallBack(state, "original", item.display ?? "original").display);
  const [draft, setDraft] = useState<Corner[]>(scan.corners);
  const [sending, setSending] = useState(false);
  // 등록 화면이 되돌린 카드(display=vector 등록이 409)는 서버의 글을 들고 온다
  const [error, setError] = useState(item.error ?? "");
  const [diff, setDiff] = useState(false);
  const [view, setView] = useState(FIT);
  const [lost, setLost] = useState(false); // 고른 복원본이 모서리 적용으로 없어졌다
  const [live, setLive] = useState("");

  // 창이 열린 동안 바뀐 상태와 정리본을 따라간다(렌더 중 상태 맞추기). 열 때의 상태는 알리지 않는다
  const [seen, setSeen] = useState({ state, version });
  if (seen.state !== state || seen.version !== version) {
    setSeen({ state, version });
    if (seen.version !== version) setView(FIT);
    if (seen.state !== state) {
      const f = fallBack(state, tab, display);
      setTab(f.tab);
      setDisplay(f.display);
      if (f.tab !== "vector") setDiff(false);
      const say = announce(seen.state, state);
      if (say) setLive(say);
    }
  }

  const { width, height } = scan;
  const dirty = !sameCorners(draft, scan.corners);
  const twisted = !isClockwiseConvex(draft);
  const original = tab === "original";
  const showDiff = diff && tab === "vector" && c.ready;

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

  // 만들기와 취소 버튼은 누르면 사라진다. 다음에 그려진 쪽(취소 또는 만들기)으로 포커스를 옮긴다
  useEffect(() => {
    if (!refocus.current) return;
    refocus.current = false;
    // 다시 나온 버튼이 꺼져 있거나(적용 안 한 모서리) 없으면(만드는 중) 눌린 보기 탭으로
    const el = root.current;
    (el?.querySelector<HTMLButtonElement>("[data-act] button:not(:disabled)") ?? el?.querySelector<HTMLButtonElement>(".seg button[aria-pressed=true]"))?.focus();
  });

  const zoomBy = (f: number) => setView((v) => ({ ...v, z: Math.min(MAX, Math.max(MIN, v.z * f)) }));
  const g = useGestures((dx, dy) => setView((v) => ({ ...v, x: v.x + dx, y: v.y + dy })), zoomBy);

  // React의 onWheel은 수동(passive)이라 창이 함께 스크롤된다. 직접 달아 막는다
  useEffect(() => {
    const el = layer.current;
    if (!el) return;
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      zoomBy(e.deltaY < 0 ? STEP : 1 / STEP);
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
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
    setSending(true);
    setError("");
    if (item.error) onUpdate(item.id, { error: undefined }); // 카드에 남은 등록 거절 글은 이제 맞지 않는다
    const sent = draft;
    try {
      const next = await apiFetch<ScanInfo>(`/scans/${scan.scan_id}/corners`, {
        method: "PUT",
        body: JSON.stringify({ corners: sent }),
      });
      // 답의 스캔에는 복원본이 없다. 고른 복원본이 사라졌으면 한 줄로 알리고 낭독기에도 한 번 알린다
      if (display === "vector") {
        setLost(true);
        setLive(LOST);
      }
      onUpdate(item.id, { scan: next, version: version + 1, error: undefined });
      // 답을 기다리는 동안 더 옮긴 모서리는 지우지 않는다
      setDraft((d) => (sameCorners(d, sent) ? next.corners : d));
      setTab("clean");
      // 원본 탭 전용인 이 버튼이 사라지므로 포커스를 정리본 탭 단추로 옮긴다
      root.current?.querySelector<HTMLButtonElement>(".seg button:nth-child(2)")?.focus();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSending(false);
    }
  };

  // 복원본 만들기(POST)와 취소(DELETE). 409면 지금 상태를 다시 받아 보이고 서버의 글을 둔다
  const vectorRequest = async (path: string, method: "POST" | "DELETE") => {
    setSending(true);
    setError("");
    if (item.error) onUpdate(item.id, { error: undefined }); // 카드에 남은 등록 거절 글은 이제 맞지 않는다
    try {
      const next = await apiFetch<ScanInfo>(`/scans/${scan.scan_id}/${path}`, { method });
      refocus.current = true;
      onUpdate(
        item.id,
        // 다시 만들면 version을 올려 브라우저가 앞 복원본을 다시 쓰지 않게 한다. 기다리는 카드는 확인 필요로 돌아간다
        method === "POST"
          ? { scan: next, status: "review", version: version + 1, display: item.display === "vector" ? "original" : item.display, error: undefined }
          : { scan: next, error: undefined },
      );
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setError(detailOf(message));
      refocus.current = true;
      if (message.startsWith("API 409")) {
        const now = await apiFetch<ScanInfo>(`/scans/${scan.scan_id}`).catch(() => null);
        // 다른 곳에서 다시 만들었을 수 있다. version을 올려 앞서 본 복원본 주소를 다시 쓰지 않는다
        if (now) onUpdate(item.id, { scan: now, version: version + 1 });
      }
    } finally {
      setSending(false);
    }
  };

  const make = () => {
    setLost(false);
    setLive("");
    void vectorRequest("vectorize", "POST");
  };

  const pickTab = (next: View) => {
    setTab(next);
    if (next !== "vector") setDiff(false); // 다른 곳 표시는 복원본 탭에서만
  };

  const zoomStyle = { "--z": view.z, "--x": `${view.x}px`, "--y": `${view.y}px` } as CSSProperties;
  const layerSrc = showDiff
    ? scanFileUrl(scan.scan_id, "diff.png", version)
    : tab === "vector"
      ? scanFileUrl(scan.scan_id, "vector.svg", version)
      : scanFileUrl(scan.scan_id, "clean", version);
  const layerAlt = showDiff ? "정리본과 복원본의 다른 곳" : tab === "vector" ? "복원본" : "정리본";

  const tabs = <Seg label="보기" options={avail ? KINDS_V : KINDS} value={tab} onChange={pickTab} disabled={c.ready ? undefined : NO_VECTOR} />;

  return (
    <div ref={root}>
      <div className="pad stack">
        {avail ? (
          <div className="scan-tools">
            {tabs}
            {/* 원본 탭에서는 자리를 비워 둔 채 숨긴다(포커스도 받지 않는다). 탭을 오갈 때 그림이 뛰지 않게 */}
            <div className="btn-row" style={original ? { visibility: "hidden" } : undefined}>
              {c.ready && (
                <label className="scan-check">
                  <input type="checkbox" checked={showDiff} disabled={tab !== "vector"} onChange={(e) => setDiff(e.target.checked)} />
                  다른 곳 표시
                </label>
              )}
              <button className="icon-btn" type="button" aria-label="축소" title="축소" onClick={() => zoomBy(1 / STEP)}>
                <ZoomOut className="ic" aria-hidden="true" />
              </button>
              <button className="icon-btn" type="button" aria-label="확대" title="확대" onClick={() => zoomBy(STEP)}>
                <ZoomIn className="ic" aria-hidden="true" />
              </button>
              <button className="icon-btn" type="button" aria-label="화면에 맞춤" title="화면에 맞춤" onClick={() => setView(FIT)}>
                <Maximize className="ic" aria-hidden="true" />
              </button>
            </div>
          </div>
        ) : (
          tabs
        )}
        <div ref={stage} className="scan-stage" style={{ "--ar": `${width} / ${height}` } as CSSProperties}>
          {(original || !avail) && (
            // eslint-disable-next-line @next/next/no-img-element -- 백엔드가 내주는 그림이라 next/image의 최적화 대상이 아니다
            <img src={scanFileUrl(scan.scan_id, original ? "original" : "clean", version)} alt={original ? "원본 사진" : "정리본"} />
          )}
          {/* 정리본, 복원본, 다른 곳 그림은 한 층이라 배율과 자리를 나눠 쓴다. SVG도 <img>로만 보인다 */}
          {avail && (
            <div
              ref={layer}
              className="scan-zoom"
              hidden={original}
              style={zoomStyle}
              onPointerDown={(e) => !e.button && g.onPointerDown(e)} // 왼쪽 버튼과 터치만
              onPointerMove={g.onPointerMove}
              onPointerUp={g.onPointerUp}
              onPointerCancel={g.onPointerCancel}
            >
              {/* 주소마다 새 요소: src만 바꾸면 새 그림이 올 때까지 앞 그림이 새 이름(alt)을 달고 남는다. 배율과 자리는 층에 있어 그대로다 */}
              {/* eslint-disable-next-line @next/next/no-img-element -- 백엔드가 내주는 그림이라 next/image의 최적화 대상이 아니다 */}
              <img key={layerSrc} src={layerSrc} alt={layerAlt} draggable={false} />
            </div>
          )}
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
        {c.locked && (
          <p className="scan-note">
            <i className="dot" style={{ "--c": "var(--accent)" } as CSSProperties} />
            복원본을 만드는 중입니다. 보통 2~3분, 길면 10분 걸립니다. 그동안 AI 분석이 느려질 수 있습니다.
          </p>
        )}
        {state === "failed" && (
          <p className="scan-note">
            <i className="dot" style={{ "--c": "var(--err)" } as CSSProperties} />
            {failLine(vector.error)}
          </p>
        )}
        {tab === "vector" && (
          <p className="scan-note">
            <i className="dot" style={{ "--c": "var(--warn)" } as CSSProperties} />
            모델이 다시 그린 그림입니다. 숫자와 선이 원본과 다를 수 있습니다.
          </p>
        )}
        {showDiff && <p className="scan-legend">회색 = 둘 다, 파랑 = 정리본에만, 빨강 = 복원본에만</p>}
        {error && <Alert>{error}</Alert>}
        {c.ready && !original && (
          <dl className="scan-compare">
            <dt>숫자 대조</dt>
            <dd>
              <Tokens label="복원본에만" list={vector.only_vector} total={vector.only_vector_total} />
              <Tokens label="정리본에만" list={vector.only_clean} total={vector.only_clean_total} />
              <p className="hint">글자 인식도 틀릴 수 있습니다. 이 목록은 확인할 곳을 가리킬 뿐입니다.</p>
            </dd>
            <dt>선 겹침</dt>
            <dd>
              재현율 {rate(vector.line_recall)} · 정밀도 {rate(vector.line_precision)}
            </dd>
          </dl>
        )}
        {original && (
          <>
            <div className="btn-row">
              <button className="btn" type="button" disabled={sending || twisted || c.locked} onClick={apply}>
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
          <Seg
            variant="pair"
            label="대표 그림"
            options={avail ? KINDS_V : KINDS}
            value={display}
            disabled={c.ready ? undefined : NO_VECTOR}
            onChange={(v) => {
              setDisplay(v);
              setLost(false);
            }}
          />
        </Row>
      </dl>
      <div className="pad stack">
        <p className="hint">{lost ? LOST : display === "vector" ? HELP_VECTOR : HELP}</p>
        <div className="btn-row split">
          {avail ? (
            <span className="btn-row" data-act="">
              {c.make && (
                <button className="btn" type="button" disabled={sending || dirty} onClick={make}>
                  {c.make}
                </button>
              )}
              {c.cancel && (
                <button className="btn quiet" type="button" disabled={sending} onClick={() => void vectorRequest("vector", "DELETE")}>
                  취소
                </button>
              )}
            </span>
          ) : (
            <button className="btn quiet" type="button" onClick={onDiscard}>
              버리기
            </button>
          )}
          <span className="btn-row">
            {avail && (
              <button className="btn quiet" type="button" disabled={c.discardOff} onClick={onDiscard}>
                버리기
              </button>
            )}
            {dirty && <span className="hint">모서리를 적용하거나 되돌리세요</span>}
            <button className="btn" type="button" disabled={dirty || c.locked} onClick={() => onQueue(display)}>
              등록 대기에 넣기
            </button>
          </span>
        </div>
      </div>
      {/* 열린 동안 상태가 준비됨이나 실패로 바뀔 때와, 고른 복원본이 모서리 적용으로 없어졌을 때만 채운다 */}
      {avail && (
        <p className="vh" role="status" aria-live="polite">
          {live}
        </p>
      )}
    </div>
  );
}

function Tokens({ label, list, total }: { label: string; list: string[]; total: number }) {
  return (
    <p>
      {label} {total}
      {list.length > 0 && (
        <span className="scan-tokens">
          {list.map((t) => (
            <span key={t}>{t}</span>
          ))}
        </span>
      )}
      {more(list.length, total)}
    </p>
  );
}
