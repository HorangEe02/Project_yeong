"use client";

import { useMemo, useState, type ReactNode } from "react";
import { useMutation } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useChatSubject } from "@/lib/chat";
import type { BOMResponse } from "@/lib/types";
import { Alert, Empty, Row } from "@/components/ui";
import DrawingSelector from "./DrawingSelector";
import { NoSummary, TableHead, ToolColumns, drawingText, reason } from "./common";

const SOURCE: Record<string, string> = { regex: "정규식", llm: "AI", none: "없음" };

export default function BomTool({ tabs }: { tabs: ReactNode }) {
  const [manual, setManual] = useState(false);
  const [drawing, setDrawing] = useState({ id: "", name: "" });
  // 결과 머리에 적을 도면. 실행한 뒤 고른 것을 바꿔도 결과의 도면 이름은 그대로 둔다.
  const [ran, setRan] = useState({ id: "", name: "" });
  const bom = useMutation({
    mutationFn: (id: string) => apiFetch<BOMResponse>(`/drawings/${encodeURIComponent(id)}/bom`),
  });

  const subject = useMemo(
    () => (drawing.id ? { kind: "id" as const, id: drawing.id, label: drawing.name } : null),
    [drawing],
  );
  useChatSubject(subject);

  const run = () => {
    setRan(drawing);
    bom.mutate(drawing.id);
  };

  const data = bom.data;
  const entries = data?.entries ?? [];

  return (
    <ToolColumns
      tabs={tabs}
      input={
        <>
          <section className="panel">
            <h2 className="panel-h">대상 도면</h2>
            <div className="pad stack">
              <DrawingSelector manual={manual} value={drawing.id} onChange={(id, name) => setDrawing({ id, name })} />
              <button
                className="btn quiet sm"
                type="button"
                onClick={() => {
                  setManual(!manual);
                  setDrawing({ id: "", name: "" });
                }}
              >
                {manual ? "목록에서 고르기" : "ID로 입력"}
              </button>
            </div>
          </section>
          <button className="cta" type="button" onClick={run} disabled={!drawing.id || bom.isPending}>
            {bom.isPending ? "추출하는 중" : "BOM 추출"}
            <ArrowRight className="ic" aria-hidden="true" />
          </button>
        </>
      }
      result={
        <section className="panel grow">
          <TableHead title="부품 목록" meta={data ? drawingText(ran) : undefined} />
          {bom.isError ? (
            <div className="pad">
              <Alert>{reason(bom.error)}</Alert>
            </div>
          ) : bom.isPending ? (
            <Empty title="BOM을 추출하는 중입니다." />
          ) : !data ? (
            <Empty title="도면을 고르고 BOM 추출을 누르세요." />
          ) : entries.length === 0 ? (
            <Empty title="부품 목록을 찾지 못했습니다." />
          ) : (
            <div className="tbl-wrap">
              <table className="tbl">
                <thead>
                  <tr>
                    <th>번호</th>
                    <th>부품 이름</th>
                    <th className="n">수량</th>
                    <th>재질</th>
                    <th>규격</th>
                  </tr>
                </thead>
                <tbody>
                  {entries.map((e, i) => (
                    <tr key={i}>
                      <td className="mono">{e.item_no}</td>
                      <td>{e.part_name}</td>
                      <td className="n">{e.quantity}</td>
                      <td>{e.material}</td>
                      <td className="dim">{e.specification}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      }
      summary={
        data ? (
          <section className="panel">
            <h2 className="panel-h">요약</h2>
            <div className="score">
              <span className="num">{entries.length}</span>
              <span className="cap">항목</span>
            </div>
            <dl className="rows">
              <Row label="총 수량" mono>
                {entries.reduce((sum, e) => sum + e.quantity, 0)}
              </Row>
              <Row label="신뢰도" mono>
                {data.confidence.toFixed(2)}
              </Row>
              <Row label="추출 방식">{SOURCE[data.source] ?? data.source}</Row>
            </dl>
          </section>
        ) : (
          <NoSummary />
        )
      }
    />
  );
}
