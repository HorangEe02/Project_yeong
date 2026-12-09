"use client";

import { useRef } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { useTheme } from "next-themes";
import { Box, LayoutDashboard, Moon, ScanSearch, Search, SlidersHorizontal, Sun, Upload, User, Wrench } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { ownState } from "@/lib/history-state";
import { isOllamaConnected, type StatsResponse } from "@/lib/types";
import { Art } from "@/components/art";
import { Tag } from "@/components/ui";
import SettingsDialog from "@/components/layout/SettingsDialog";
import UserPopover, { USER_POPOVER_ID } from "@/components/layout/UserPopover";

const TABS = [
  ["/", "대시보드", LayoutDashboard],
  ["/register", "등록", Upload],
  ["/search", "검색", Search],
  ["/analysis", "분석", ScanSearch],
  ["/viewer", "뷰어", Box],
  ["/tools", "도구", Wrench],
] as const;

export default function TopBar() {
  const pathname = usePathname();
  const { resolvedTheme, setTheme } = useTheme();
  const settings = useRef<HTMLDialogElement>(null);

  const { data: stats, isError } = useQuery({
    queryKey: ["stats"],
    queryFn: () => apiFetch<StatsResponse>("/stats"),
    refetchInterval: 10_000,
    retry: false,
  });

  return (
    <>
      <header className="top">
        <div className="brand panel">
          <Art name="mark" className="logo" />
          <span className="brand-t">
            <strong>CAD Vision</strong>
            <span>도면 검색 · v6.0</span>
          </span>
        </div>
        <nav className="tabs" aria-label="화면">
          {TABS.map(([href, name, Icon]) => {
            const current = href === "/" ? pathname === "/" : pathname.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                aria-current={current ? "page" : undefined}
                onNavigate={(e) => {
                  // 상세 단계에서 지금 화면의 탭을 누르면 같은 주소 이동이 표시를 지우므로, 이동을 막고 뒤로가기와 같게 목록으로 돌린다
                  if (current && ownState(history.state).detail) {
                    e.preventDefault();
                    history.back();
                  }
                }}
              >
                <Icon className="ic" aria-hidden="true" />
                {name}
              </Link>
            );
          })}
        </nav>
        <div className="status panel">
          {isError ? (
            <Tag kind="err">서버 연결 안 됨</Tag>
          ) : !stats ? (
            <Tag dot>확인하는 중</Tag>
          ) : isOllamaConnected(stats) ? (
            <Tag kind="ok">
              {/* 바깥 span: .tag는 flex라 글이 둘로 나뉘면 띄어쓰기 대신 간격 4가 들어간다. 샘플과 같은 마크업 */}
              <span>
                <span className="no-phone">Ollama </span>연결됨
              </span>
            </Tag>
          ) : (
            <Tag kind="err">
              <span>
                Ollama <span className="no-phone">연결 </span>안 됨
              </span>
            </Tag>
          )}
          <span className="status-b">
            {/* 아이콘은 CSS가 테마에 맞춰 고른다. 서버가 그린 것과 달라지지 않게 이름은 고정한다 */}
            <button
              className="icon-btn"
              type="button"
              aria-label="테마 바꾸기"
              title="테마 바꾸기"
              onClick={() => setTheme(resolvedTheme === "light" ? "dark" : "light")}
            >
              <Sun className="ic i-sun" aria-hidden="true" />
              <Moon className="ic i-moon" aria-hidden="true" />
            </button>
            <button
              className="icon-btn"
              type="button"
              aria-label="설정"
              aria-haspopup="dialog"
              title="설정"
              onClick={() => settings.current?.showModal()}
            >
              <SlidersHorizontal className="ic" aria-hidden="true" />
            </button>
            <button className="icon-btn" type="button" popoverTarget={USER_POPOVER_ID} aria-label="사용자" title="사용자">
              <User className="ic" aria-hidden="true" />
            </button>
          </span>
        </div>
      </header>
      <SettingsDialog ref={settings} />
      <UserPopover />
    </>
  );
}
