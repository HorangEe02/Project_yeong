"use client";

import { useRef, useState, type ReactNode } from "react";
import { useMutation } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { apiUpload } from "@/lib/api";
import type { DXFDiffResponse } from "@/lib/types";
import { Alert, Empty, Row } from "@/components/ui";
import { NoSummary, TableHead, ToolColumns, reason } from "./common";

/** 파일 한 줄. 이름과 "바꾸기"(고르기 전에는 "고르기"). */
function FileField({ side, file, onPick }: { side: "A" | "B"; file: File | null; onPick: (file: File) => void }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <div>
      <span className="field-l">파일 {side}</span>
      <div className="file">
        <span className={`nm mono${file ? "" : " text-text-tertiary"}`}>{file ? file.name : "고른 파일 없음"}</span>
        <button
          className="btn quiet sm"
          type="button"
          aria-label={`파일 ${side} ${file ? "바꾸기" : "고르기"}`}
          onClick={() => input.current?.click()}
        >
          {file ? "바꾸기" : "고르기"}
        </button>
        <input
          ref={input}
          type="file"
          accept=".dxf"
          hidden
          onChange={(e) => {
            const picked = e.target.files?.[0];
            if (picked) onPick(picked);
            e.target.value = "";
          }}
        />
      </div>
    </div>
  );
}

export default function DxfTool({ tabs }: { tabs: ReactNode }) {
  const [fileA, setFileA] = useState<File | null>(null);
  const [fileB, setFileB] = useState<File | null>(null);
  const diff = useMutation({
    mutationFn: (files: { a: File; b: File }) => {
      const fd = new FormData();
      fd.append("file_a", files.a);
      fd.append("file_b", files.b);
      return apiUpload<DXFDiffResponse>("/drawings/diff/dxf", fd);
    },
  });

  const d = diff.data;
  const total = d ? d.matched_count + d.only_in_a_count + d.only_in_b_count : 0;
  const matchPct = total > 0 && d ? (d.matched_count / total) * 100 : 0;
  // 서버는 레이어 이름 목록 셋(B에만, A에만, 공통)을 준다. 바뀐 레이어를 위에, 공통을 아래에 둔다.
  const layers = d
    ? [
        ...(d.layer_diff.added ?? []).map((name) => ({ name, text: "B에만 있음", same: false })),
        ...(d.layer_diff.removed ?? []).map((name) => ({ name, text: "A에만 있음", same: false })),
        ...(d.layer_diff.common ?? []).map((name) => ({ name, text: "두 파일에 모두 있음", same: true })),
      ]
    : [];

  return (
    <ToolColumns
      tabs={tabs}
      input={
        <>
          <section className="panel">
            <h2 className="panel-h">비교할 파일</h2>
            <div className="pad stack">
              <FileField side="A" file={fileA} onPick={(f) => { setFileA(f); diff.reset(); }} />
              <FileField side="B" file={fileB} onPick={(f) => { setFileB(f); diff.reset(); }} />
            </div>
          </section>
          <button
            className="cta"
            type="button"
            onClick={() => fileA && fileB && diff.mutate({ a: fileA, b: fileB })}
            disabled={!fileA || !fileB || diff.isPending}
          >
            {diff.isPending ? "비교하는 중" : "DXF 비교"}
            <ArrowRight className="ic" aria-hidden="true" />
          </button>
        </>
      }
      result={
        <section className="panel grow">
          <TableHead title="레이어 차이" meta={d ? `${layers.length}개 레이어` : undefined} />
          {diff.isError ? (
            <div className="pad">
              <Alert>{reason(diff.error)}</Alert>
            </div>
          ) : diff.isPending ? (
            <Empty title="DXF 파일을 비교하는 중입니다." />
          ) : !d ? (
            <Empty title="파일 A와 B를 고르고 DXF 비교를 누르세요." />
          ) : layers.length === 0 ? (
            <Empty title="두 파일에서 읽은 레이어가 없습니다." />
          ) : (
            <div className="tbl-wrap">
              <table className="tbl">
                <thead>
                  <tr>
                    <th>레이어</th>
                    <th>바뀐 내용</th>
                  </tr>
                </thead>
                <tbody>
                  {layers.map((l) => (
                    <tr key={`${l.text}-${l.name}`} className={l.same ? "dim" : undefined}>
                      <td className="mono">{l.name}</td>
                      <td>{l.text}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      }
      summary={
        d ? (
          <>
            <section className="panel">
              <h2 className="panel-h">요약</h2>
              <div className="score">
                <span className="num">{matchPct.toFixed(1)}%</span>
                <span className="cap">전체 일치율</span>
              </div>
              <div className="bars">
                <div
                  className="bar"
                  role="progressbar"
                  aria-label="전체 일치율"
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={Number(matchPct.toFixed(1))}
                >
                  <i style={{ width: `${matchPct}%` }} />
                </div>
              </div>
              <dl className="rows">
                <Row label="공통" mono>
                  {d.matched_count}
                </Row>
                <Row label="A에만" mono>
                  {d.only_in_a_count}
                </Row>
                <Row label="B에만" mono>
                  {d.only_in_b_count}
                </Row>
              </dl>
              <div className="pad">
                <p className="hint">A에만 있는 것은 지워진 요소, B에만 있는 것은 더해진 요소일 수 있습니다.</p>
              </div>
            </section>
            {(d.summary.entity_count_a != null || d.summary.entity_count_b != null) && (
              <section className="panel">
                <h2 className="panel-h">상세 요약</h2>
                <dl className="rows">
                  <Row label="A 엔티티" mono>
                    {d.summary.entity_count_a ?? "없음"}
                  </Row>
                  <Row label="B 엔티티" mono>
                    {d.summary.entity_count_b ?? "없음"}
                  </Row>
                </dl>
              </section>
            )}
          </>
        ) : (
          <NoSummary />
        )
      }
    />
  );
}
