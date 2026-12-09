import type { Metadata, Viewport } from "next";
import "./globals.css";
import { Providers } from "@/lib/providers";
import AppShell from "@/components/layout/AppShell";
import TopBar from "@/components/layout/TopBar";
import ChatWidget from "@/components/chat/ChatWidget";

export const metadata: Metadata = {
  title: "CAD Vision",
  description: "산업 도면 검색과 분류",
  icons: {
    icon: [
      { url: "/icons/app-icon-16.png", sizes: "16x16", type: "image/png" },
      { url: "/icons/app-icon-32.png", sizes: "32x32", type: "image/png" },
      { url: "/icons/app-icon-192.png", sizes: "192x192", type: "image/png" },
    ],
  },
};

// viewportFit cover: 폰 아래의 안전 영역(env(safe-area-inset-*))을 CSS가 받는다
export const viewport: Viewport = { width: "device-width", initialScale: 1, viewportFit: "cover" };

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="ko" suppressHydrationWarning>
      <head>
        {/* Pretendard는 아직 저장소에 없다. 설치돼 있지 않으면 Segoe UI와 맑은 고딕으로 보인다 */}
        <link
          href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&display=swap"
          rel="stylesheet"
        />
      </head>
      <body>
        <Providers>
          {/* 화면(page)이 내놓는 열들이 이 3열 격자에 바로 놓인다 */}
          <AppShell>
            <TopBar />
            {children}
          </AppShell>
          <ChatWidget />
        </Providers>
      </body>
    </html>
  );
}
