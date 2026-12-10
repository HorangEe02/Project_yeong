"use client";

import { Alert, Empty, Tag, Thumb } from "@/components/ui";
import { drawingThumbnailUrl, scanFileUrl } from "@/lib/api";
import { isPhotoFile } from "@/lib/scan";
import { converting } from "@/lib/scan-restore";
import { bounceNote } from "@/lib/scan-vector";
import type { ScanInfo } from "@/lib/types";

export type JobStatus = "pending" | "cleaning" | "review" | "running" | "done" | "failed";

export type Display = "original" | "clean" | "vector";

export interface QueueItem {
  id: string;
  name: string;
  /** 되살린 카드에는 file과 size가 없다 */
  size?: number;
  file?: File;
  status: JobStatus;
  /** 서버가 준 실패 글 그대로 */
  error?: string;
  drawingId?: string;
  /** 사진으로 정리하는 카드. 정리에 실패해 scan이 없어도 참이다 */
  photo?: boolean;
  scan?: ScanInfo;
  /** 대표 그림. 처음은 원본 */
  display?: Display;
  /** 모서리를 다시 맞출 때마다 오른다. 스캔 그림 주소에 붙여 브라우저가 앞 그림을 다시 쓰지 않게 한다 */
  version?: number;
}

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

const DISPLAY_NAME: Record<Display, string> = { original: "원본", clean: "정리본", vector: "복원본" };

function StatusChip({ status, scan }: { status: JobStatus; scan?: ScanInfo }) {
  if (converting(scan?.vector)) return <Tag>{scan?.vector.state === "running" ? "변환 중" : "변환 대기"}</Tag>;
  if (status === "done") return <Tag kind="ok">완료</Tag>;
  if (status === "failed") return <Tag kind="err">실패</Tag>;
  if (status === "review") return <Tag kind="warn">확인 필요</Tag>;
  if (status === "cleaning") return <Tag>정리 중</Tag>;
  return <Tag>{status === "running" ? "등록 중" : "대기"}</Tag>;
}

export default function ProcessingQueue({
  items,
  onRetry,
  retryDisabled,
  onClean,
  onReview,
  busy,
}: {
  items: QueueItem[];
  onRetry: (id: string) => void;
  retryDisabled: boolean;
  onClean: (id: string) => void;
  onReview: (id: string) => void;
  busy: boolean;
}) {
  if (!items.length) {
    return <Empty art="empty-new-drawing" title="등록할 파일이 없습니다" small="왼쪽에서 도면을 고르면 여기에 쌓입니다" />;
  }

  return (
    <ul className="list">
      {items.map((item) => (
        <li key={item.id} className="job">
          {/* 등록한 뒤에는 스캔의 그림이 지워졌을 수 있어 도면 썸네일을 먼저 쓴다 */}
          <Thumb
            src={
              item.drawingId
                ? drawingThumbnailUrl(item.drawingId)
                : item.scan
                  ? scanFileUrl(item.scan.scan_id, item.display === "vector" ? "vector.png" : (item.display ?? "original"), item.version)
                  : undefined
            }
          />
          <span>
            <span className="r-t">{item.name}</span>
            <span className="r-s">
              {/* 되살린 카드에는 크기가 없다. 구분점은 앞에 보인 것이 있을 때만 */}
              {[
                item.size !== undefined && formatSize(item.size),
                item.drawingId && `도면 ID ${item.drawingId}`,
                item.scan && item.status === "pending" && `사진 · 대표 그림 ${DISPLAY_NAME[item.display ?? "original"]}`,
              ]
                .filter(Boolean)
                .join(" · ")}
            </span>
          </span>
          <span className="btn-row">
            {item.status === "pending" && !item.scan && item.file && isPhotoFile(item.name) && (
              <button className="btn sm" type="button" disabled={busy} onClick={() => onClean(item.id)}>
                사진으로 정리
              </button>
            )}
            {item.scan && (item.status === "review" || item.status === "pending") && (
              <button className="btn sm" type="button" disabled={busy} onClick={() => onReview(item.id)}>
                확인
              </button>
            )}
            <StatusChip status={item.status} scan={item.scan} />
          </span>
          {/* 복원본 등록이 거절돼 확인 필요로 돌아온 카드는 서버의 까닭을 둔다 */}
          {bounceNote(item.status, item.error) && <Alert>{item.error}</Alert>}
          {item.status === "failed" && (
            <Alert
              action={
                item.file || item.scan ? (
                  <button className="btn sm" type="button" disabled={retryDisabled} onClick={() => onRetry(item.id)}>
                    다시 시도
                  </button>
                ) : undefined
              }
            >
              {item.photo && !item.scan ? "사진을 정리하지 못했습니다." : "등록하지 못했습니다."} {item.error}
            </Alert>
          )}
        </li>
      ))}
    </ul>
  );
}
