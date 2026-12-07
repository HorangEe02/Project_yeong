"use client";

import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import type { FeedbackStatsResponse } from "@/lib/types";
import { Alert, Empty, Row } from "@/components/ui";
import { LoadPanel, NoSummary, TableHead, ToolColumns, reason } from "./common";

export default function FeedbackTool({ tabs }: { tabs: ReactNode }) {
  const stats = useQuery({
    queryKey: ["feedback-stats"],
    queryFn: () => apiFetch<FeedbackStatsResponse>("/feedback/stats"),
    retry: false,
  });

  const data = stats.data;
  // 서버가 많은 순으로 준다(feedback_store.py ORDER BY cnt DESC).
  const rows = data ? Object.entries(data.by_category ?? {}) : [];
  const empty = data != null && data.total === 0;

  return (
    <ToolColumns
      tabs={tabs}
      input={<LoadPanel onReload={() => stats.refetch()} busy={stats.isFetching} />}
      result={
        <section className="panel grow">
          <TableHead title="분류별 피드백" meta={rows.length > 0 ? `${rows.length}개 분류 · 많은 순` : undefined} />
          {stats.isError ? (
            <div className="pad">
              <Alert>{reason(stats.error)}</Alert>
            </div>
          ) : !data ? (
            <Empty title="불러오는 중입니다." />
          ) : empty || rows.length === 0 ? (
            <Empty title="피드백 데이터가 없습니다." />
          ) : (
            <div className="tbl-wrap">
              <table className="tbl">
                <thead>
                  <tr>
                    <th>분류</th>
                    <th className="n">전체</th>
                    <th className="n">관련 있음</th>
                    <th className="n">관련 없음</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map(([category, c]) => (
                    <tr key={category}>
                      <td>{category.replace(/_/g, " ")}</td>
                      <td className="n">{c.total}</td>
                      <td className="n">{c.relevant}</td>
                      <td className="n">{c.irrelevant}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      }
      summary={
        data && !empty ? (
          <section className="panel">
            <h2 className="panel-h">요약</h2>
            <div className="score">
              <span className="num">{data.total}</span>
              <span className="cap">피드백</span>
            </div>
            <dl className="rows">
              <Row label="관련 있음" mono>
                {data.relevant}
              </Row>
              <Row label="관련 없음" mono>
                {data.irrelevant}
              </Row>
              <Row label="평가 안 함" mono>
                {data.not_rated}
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
