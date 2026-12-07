"use client";

import { useRef } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { useTheme } from "next-themes";
import { Moon, SlidersHorizontal, Sun, User } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { isOllamaConnected, type StatsResponse } from "@/lib/types";
import { Art } from "@/components/art";
import { Tag } from "@/components/ui";
import SettingsDialog from "@/components/layout/SettingsDialog";
import UserPopover, { USER_POPOVER_ID } from "@/components/layout/UserPopover";

const TABS = [
  ["/", "대시보드"],
  ["/register", "등록"],
  ["/search", "검색"],
  ["/analysis", "분석"],
  ["/viewer", "뷰어"],
  ["/tools", "도구"],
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
          {TABS.map(([href, name]) => {
            const current = href === "/" ? pathname === "/" : pathname.startsWith(href);
            return (
              <Link key={href} href={href} aria-current={current ? "page" : undefined}>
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
            <Tag kind="ok">Ollama 연결됨</Tag>
          ) : (
            <Tag kind="err">Ollama 연결 안 됨</Tag>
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
