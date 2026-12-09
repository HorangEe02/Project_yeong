import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

export function proxy(request: NextRequest) {
  // 백엔드는 127.0.0.1에서 온 X-Forwarded-For를 믿고 요청 한도를 그 주소로 센다
  const headers = new Headers(request.headers);
  headers.delete("x-forwarded-for");
  return NextResponse.next({ request: { headers } });
}

// matcher를 두지 않는다: rewrites는 경로의 대소문자를 가리지 않고 matcher는 가리므로, 둘이 어긋나면 /API/v1로 헤더가 샌다.
