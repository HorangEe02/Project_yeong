"use client";

import type { ReactNode } from "react";
import { useChat } from "@/lib/chat";
import { usePhone } from "@/lib/phone";

/** .app 칸. 폰에서 챗봇이 화면을 덮는 동안 뒤 화면을 눌러도 읽어도 안 되게 inert로 둔다 */
export default function AppShell({ children }: { children: ReactNode }) {
  const { open } = useChat();
  const phone = usePhone();
  return (
    <div className="app" inert={open && phone}>
      {children}
    </div>
  );
}
