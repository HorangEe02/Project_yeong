"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ThemeProvider } from "next-themes";
import { useState, type ReactNode } from "react";
import { ChatProvider } from "@/lib/chat";
import { SearchProvider } from "@/lib/search";

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 30_000, // 30초
            retry: 1,
            refetchOnWindowFocus: false,
          },
        },
      })
  );

  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider attribute="data-theme" defaultTheme="dark" enableSystem={false}>
        <ChatProvider>
          <SearchProvider>{children}</SearchProvider>
        </ChatProvider>
      </ThemeProvider>
    </QueryClientProvider>
  );
}
