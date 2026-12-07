"use client";

import { Alert, Empty, Tag, Thumb } from "@/components/ui";
import { drawingThumbnailUrl } from "@/lib/api";

export type JobStatus = "pending" | "running" | "done" | "failed";

export interface QueueItem {
  id: string;
  file: File;
  status: JobStatus;
  /** 서버가 준 실패 글 그대로 */
  error?: string;
  drawingId?: string;
}

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function StatusChip({ status }: { status: JobStatus }) {
  if (status === "done") return <Tag kind="ok">완료</Tag>;
  if (status === "failed") return <Tag kind="err">실패</Tag>;
  return <Tag>{status === "running" ? "등록 중" : "대기"}</Tag>;
}

export default function ProcessingQueue({
  items,
  onRetry,
  retryDisabled,
}: {
  items: QueueItem[];
  onRetry: (id: string) => void;
  retryDisabled: boolean;
}) {
  if (!items.length) {
    return <Empty art="empty-new-drawing" title="등록할 파일이 없습니다" small="왼쪽에서 도면을 고르면 여기에 쌓입니다" />;
  }

  return (
    <ul className="list">
      {items.map((item) => (
        <li key={item.id} className="job">
          <Thumb src={item.drawingId ? drawingThumbnailUrl(item.drawingId) : undefined} />
          <span>
            <span className="r-t">{item.file.name}</span>
            <span className="r-s">
              {formatSize(item.file.size)}
              {item.drawingId && ` · 도면 ID ${item.drawingId}`}
            </span>
          </span>
          <StatusChip status={item.status} />
          {item.status === "failed" && (
            <Alert
              action={
                <button className="btn sm" type="button" disabled={retryDisabled} onClick={() => onRetry(item.id)}>
                  다시 시도
                </button>
              }
            >
              등록하지 못했습니다. {item.error}
            </Alert>
          )}
        </li>
      ))}
    </ul>
  );
}
