"use client";

import { useMemo, useState, type ReactNode } from "react";
import { useMutation } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { apiFetch, drawingImageUrl } from "@/lib/api";
import { useChatSubject } from "@/lib/chat";
import type { DimensionCompareResponse, ParsedDimension } from "@/lib/types";
import { Alert, Empty, Row, Tag } from "@/components/ui";
import DrawingSelector from "./DrawingSelector";
import { NoSummary, TableHead, ToolColumns, drawingText, reason } from "./common";

const KIND: Record<string, string> = { length: "길이", angle: "각도", thread: "나사", tolerance: "공차", diameter: "지름" };
const NONE = { id: "", name: "" };

/** 라벨(Ø18, M8)이 있으면 라벨을, 없으면 값과 단위를 적는다. */
const dimText = (d: ParsedDimension) => d.label || `${d.value} ${d.unit}`;
/** 숫자의 빼기표는 U+2212로 적는다. */
const signed = (n: number) => String(Number(n.toFixed(3))).replace("-", "−");

type Line = { state: string; kind: string; a?: ParsedDimension; b?: ParsedDimension; diff?: number; same?: boolean };

export default function DimensionTool({ tabs }: { tabs: ReactNode }) {
  const [manual, setManual] = useState(false);
  const [a, setA] = useState(NONE);
  const [b, setB] = useState(NONE);
  // 결과 그림에 둘 도면. 실행한 뒤 고른 것을 바꿔도 결과와 그림은 그대로 둔다.
  const [ran, setRan] = useState({ a: NONE, b: NONE });
  const compare = useMutation({
    mutationFn: (ids: { a: string; b: string }) =>
      apiFetch<DimensionCompareResponse>("/drawings/compare/dimensions", {
        method: "POST",
        body: JSON.stringify({ drawing_id_1: ids.a, drawing_id_2: ids.b }),
      }),
  });

  // 두 도면을 견줄 때 도우미의 기준은 도면 A다(디자인_양식.md 7절 챗봇 위젯).
  const subject = useMemo(() => (a.id ? { kind: "id" as const, id: a.id, label: a.name } : null), [a]);
  useChatSubject(subject);

  const run = () => {
    setRan({ a, b });
    compare.mutate({ a: a.id, b: b.id });
  };

  const data = compare.data;
  // 바뀐 것과 한쪽에만 있는 것을 위에, 일치한 것을 아래에 둔다.
  const lines: Line[] = data
    ? [
        ...data.changed.map((p) => ({ state: "바뀜", kind: p.a.dim_type, a: p.a, b: p.b, diff: p.diff })),
        ...data.only_in_a.map((d) => ({ state: "A에만", kind: d.dim_type, a: d })),
        ...data.only_in_b.map((d) => ({ state: "B에만", kind: d.dim_type, b: d })),
        ...data.matched.map((p) => ({ state: "일치", kind: p.a.dim_type, a: p.a, b: p.b, diff: 0, same: true })),
      ]
    : [];

  return (
    <ToolColumns
      tabs={tabs}
      input={
        <>
          <section className="panel">
            <h2 className="panel-h">비교할 도면</h2>
            <div className="pad stack">
              <DrawingSelector label="도면 A" manual={manual} value={a.id} onChange={(id, name) => setA({ id, name })} />
              <DrawingSelector label="도면 B" manual={manual} value={b.id} onChange={(id, name) => setB({ id, name })} />
              <button
                className="btn quiet sm"
                type="button"
                onClick={() => {
                  setManual(!manual);
                  setA(NONE);
                  setB(NONE);
                }}
              >
                {manual ? "목록에서 고르기" : "ID로 입력"}
              </button>
            </div>
          </section>
          <button className="cta" type="button" onClick={run} disabled={!a.id || !b.id || compare.isPending}>
            {compare.isPending ? "비교하는 중" : "치수 비교"}
            <ArrowRight className="ic" aria-hidden="true" />
          </button>
        </>
      }
      result={
        data ? (
          <>
            <div className="canvas grow">
              <div className="cmp">
                {(["A", "B"] as const).map((side) => {
                  const d = side === "A" ? ran.a : ran.b;
                  return (
                    <figure key={side}>
                      {/* eslint-disable-next-line @next/next/no-img-element -- 백엔드가 내주는 그림이라 next/image의 최적화 대상이 아니다 */}
                      <img src={drawingImageUrl(d.id)} alt={`도면 ${side}: ${d.name}`} />
                      <figcaption>
                        <b>{side}</b>
                        {drawingText(d)}
                      </figcaption>
                    </figure>
                  );
                })}
              </div>
            </div>
            <section className="panel">
              <TableHead title="치수 차이" meta={`${lines.length}건`} />
              {lines.length === 0 ? (
                <Empty title="두 도면에서 읽은 치수가 없습니다." />
              ) : (
                <div className="tbl-wrap">
                  <table className="tbl">
                    <thead>
                      <tr>
                        <th>상태</th>
                        <th>종류</th>
                        <th className="n">A</th>
                        <th className="n">B</th>
                        <th className="n">차이</th>
                      </tr>
                    </thead>
                    <tbody>
                      {lines.map((l, i) => (
                        <tr key={i} className={l.same ? "dim" : undefined}>
                          <td>
                            <Tag>{l.state}</Tag>
                          </td>
                          <td>{KIND[l.kind] ?? l.kind}</td>
                          <td className={l.a ? "n" : "n dim"}>{l.a ? dimText(l.a) : "없음"}</td>
                          <td className={l.b ? "n" : "n dim"}>{l.b ? dimText(l.b) : "없음"}</td>
                          <td className={l.diff != null ? "n" : "n dim"}>{l.diff != null ? signed(l.diff) : "없음"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        ) : (
          <section className="panel grow">
            <TableHead title="치수 차이" />
            {compare.isError ? (
              <div className="pad">
                <Alert>{reason(compare.error)}</Alert>
              </div>
            ) : compare.isPending ? (
              <Empty title="치수를 비교하는 중입니다." />
            ) : (
              <Empty title="도면 A와 B를 고르고 치수 비교를 누르세요." />
            )}
          </section>
        )
      }
      summary={
        data ? (
          <section className="panel">
            <h2 className="panel-h">요약</h2>
            <div className="score">
              <span className="num">{(data.similarity * 100).toFixed(1)}%</span>
              <span className="cap">치수 유사도</span>
            </div>
            <dl className="rows">
              <Row label="일치" mono>
                {data.matched.length}
              </Row>
              <Row label="바뀜" mono>
                {data.changed.length}
              </Row>
              <Row label="A에만" mono>
                {data.only_in_a.length}
              </Row>
              <Row label="B에만" mono>
                {data.only_in_b.length}
              </Row>
            </dl>
          </section>
        ) : (
          <NoSummary />
        )
      }
    />
  );
}
