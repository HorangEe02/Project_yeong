"use client";

import { useState, type CSSProperties } from "react";
import { Row } from "@/components/ui";
import { drawingImageUrl, drawingOriginalUrl, drawingSvgUrl } from "@/lib/api";
import { restoredNote } from "@/lib/scan-vector";
import type { DrawingRecord } from "@/lib/types";

/** 고른 기록의 미리보기 패널. 다른 줄을 고르면 key가 바뀌어 각도가 0으로 돌아간다. */
export default function DrawingPreview({ rec }: { rec: DrawingRecord }) {
  const [rot, setRot] = useState(0);
  const [failed, setFailed] = useState(false);
  const [fell, setFell] = useState(false); // 복원본을 못 받아 한 번 물러났다
  const restored = !!rec.has_svg && !fell;
  const src = restored ? drawingSvgUrl(rec.drawing_id) : drawingImageUrl(rec.drawing_id);
  const none = (v: string) => v || "없음";

  return (
    <section className="panel pv">
      <h2 className="panel-h">미리보기</h2>
      <div className="preview">
        {!failed && (
          // eslint-disable-next-line @next/next/no-img-element -- 백엔드가 내주는 그림이라 next/image의 최적화 대상이 아니다
          <img
            src={src}
            alt={`${rec.file_name} 도면`}
            onError={() => (restored ? setFell(true) : setFailed(true))}
            // 세로로 서면 3:2 상자에 맞게 줄인다
            style={{ "--rot": `${rot}deg`, "--fit": rot % 180 ? 2 / 3 : 1 } as CSSProperties}
          />
        )}
        {restored && <span className="tag scan-mark">복원본</span>}
      </div>
      <div className="btn-row pv-tools">
        <button className="btn sm" type="button" disabled={failed} onClick={() => setRot((r) => r + 90)}>
          90도 돌리기
        </button>
        {rec.has_original && (
          <a className="btn sm" href={drawingOriginalUrl(rec.drawing_id)} target="_blank" rel="noreferrer">
            원본 사진 보기
          </a>
        )}
      </div>
      {restored && <p className="hint pv-tools">{restoredNote(rec.text_diff)}</p>}
      <dl className="rows">
        <Row label="파일">{none(rec.file_name)}</Row>
        <Row label="도면 ID" mono>{rec.drawing_id}</Row>
        <Row label="분류">{none(rec.category?.replace(/_/g, " ") ?? "")}</Row>
        <Row label="부품 번호" mono>{none(rec.part_numbers?.join(", ") ?? "")}</Row>
        <Row label="재질">{none(rec.materials?.join(", ") ?? "")}</Row>
      </dl>
    </section>
  );
}
