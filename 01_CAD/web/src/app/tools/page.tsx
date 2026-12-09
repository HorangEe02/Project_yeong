"use client";

import { useEffect, useState } from "react";
import { Seg } from "@/components/ui";
import BomTool from "@/components/tools/BomTool";
import DimensionTool from "@/components/tools/DimensionTool";
import DxfTool from "@/components/tools/DxfTool";
import VersionTool from "@/components/tools/VersionTool";
import FeedbackTool from "@/components/tools/FeedbackTool";

type Tool = "bom" | "dim" | "dxf" | "ver" | "fb";

const TOOLS = [
  ["bom", "BOM 추출"],
  ["dim", "치수 비교"],
  ["dxf", "DXF 비교"],
  ["ver", "버전 이력"],
  ["fb", "피드백 통계"],
] as const satisfies readonly (readonly [Tool, string])[];

/** 작은 탭 하나가 왼쪽(입력), 가운데(결과), 오른쪽(요약)을 함께 바꾼다. 도구마다 세 열을 그린다. */
export default function ToolsPage() {
  const [tool, setTool] = useState<Tool>("bom");
  // 같은 작은 탭을 두 자리에 그린다: 폰에서는 화면 맨 위, 넓은 화면에서는 왼쪽 열 안
  const seg = (className: string) => <Seg label="도구" options={TOOLS} value={tool} onChange={setTool} className={className} />;
  const tabs = seg("float no-phone");

  // 폰의 탭 줄은 옆으로 스크롤하므로 고른 탭을 가운데로 데려온다(넓은 화면에서는 숨어 있어 아무 일도 없다)
  useEffect(() => {
    document
      .querySelector('[data-view="tools"] > .seg [aria-pressed="true"]')
      ?.scrollIntoView({ inline: "center", block: "nearest" });
  }, [tool]);

  return (
    <div className="view" data-view="tools">
      {seg("float only-phone")}
      <h1 className="vh">도구</h1>
      {tool === "bom" && <BomTool tabs={tabs} />}
      {tool === "dim" && <DimensionTool tabs={tabs} />}
      {tool === "dxf" && <DxfTool tabs={tabs} />}
      {tool === "ver" && <VersionTool tabs={tabs} />}
      {tool === "fb" && <FeedbackTool tabs={tabs} />}
    </div>
  );
}
