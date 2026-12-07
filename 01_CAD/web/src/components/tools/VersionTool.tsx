"use client";

import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import type { VersionHistoryResponse } from "@/lib/types";
import { Alert, Empty } from "@/components/ui";
import { LoadPanel, NoSummary, TableHead, ToolColumns, reason } from "./common";

const SHOWN = 50;

export default function VersionTool({ tabs }: { tabs: ReactNode }) {
  const versions = useQuery({
    queryKey: ["versions"],
    queryFn: () => apiFetch<VersionHistoryResponse>("/tools/versions"),
  });

  const data = versions.data;
  const rows = data
    ? Object.entries(data.versions)
        .sort((x, y) => y[1] - x[1])
        .slice(0, SHOWN)
    : [];

  return (
    <ToolColumns
      tabs={tabs}
      input={<LoadPanel onReload={() => versions.refetch()} busy={versions.isFetching} />}
      result={
        <section className="panel grow">
          <TableHead title="부품별 개정 수" meta={data && rows.length > 0 ? `${rows.length}개 · 개정 많은 순` : undefined} />
          {versions.isError ? (
            <div className="pad">
              <Alert>{reason(versions.error)}</Alert>
            </div>
          ) : !data ? (
            <Empty title="불러오는 중입니다." />
          ) : rows.length === 0 ? (
            <Empty title="개정 이력이 있는 부품이 없습니다." />
          ) : (
            <div className="tbl-wrap">
              <table className="tbl">
                <thead>
                  <tr>
                    <th>부품 번호</th>
                    <th className="n">개정 수</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map(([pn, count]) => (
                    <tr key={pn}>
                      <td className="mono">{pn}</td>
                      <td className="n">{count}</td>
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
              <span className="num">{data.total_parts}</span>
              <span className="cap">개정 이력이 있는 부품</span>
            </div>
            <div className="pad">
              <p className="hint">{SHOWN}개까지 보여 줍니다.</p>
            </div>
          </section>
        ) : (
          <NoSummary />
        )
      }
    />
  );
}
