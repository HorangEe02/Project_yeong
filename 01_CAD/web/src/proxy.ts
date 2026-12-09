import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

export function proxy(request: NextRequest) {
  // 백엔드는 127.0.0.1에서 온 X-Forwarded-For를 믿고 요청 한도를 그 주소로 센다
  const headers = new Headers(request.headers);
  headers.delete("x-forwarded-for");
  return NextResponse.next({ request: { headers } });
}

export const config = { matcher: "/api/v1/:path*" };
