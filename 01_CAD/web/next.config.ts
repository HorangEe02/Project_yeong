import type { NextConfig } from "next";

const apiOrigin = process.env.CAD_API_ORIGIN || "http://localhost:8000";
const devOrigins = (process.env.CAD_DEV_ORIGINS || "").split(",").map((s) => s.trim()).filter(Boolean);

const nextConfig: NextConfig = {
  compress: false, // 켜 두면 gzip이 글자 단위 응답(SSE)을 모아서 보낸다. 백엔드의 헤더는 바꿀 수 없다
  allowedDevOrigins: devOrigins,
  experimental: {
    proxyTimeout: 600_000, // 기본 30초. 백엔드의 Ollama 한도가 300초다
    proxyClientMaxBodySize: "64mb", // 기본 10MB에서 잘린다. 백엔드 한도는 50MB다
  },
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${apiOrigin}/api/v1/:path*` }];
  },
};

export default nextConfig;
