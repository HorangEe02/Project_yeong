// 화면 서버의 /api/v1 넘기기(rewrites)를 가짜 백엔드로 잰다. 화면 서버가 떠 있어야 한다.
// 쓰는 법: CAD_API_ORIGIN=http://127.0.0.1:18999 로 빌드한 서버를 띄우고 `node scripts/measure-proxy.mjs [화면 서버 주소]`
import http from "node:http";

const WEB = process.argv[2] || "http://127.0.0.1:3100";
const PORT = 18999;
const UPLOAD_BYTES = 49 * 1024 * 1024;

const backend = http.createServer((req, res) => {
  if (req.method === "GET" && req.url === "/api/v1/slow") {
    setTimeout(() => {
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end('{"ok":true}');
    }, 35_000);
  } else if (req.method === "GET" && req.url === "/api/v1/sse") {
    res.writeHead(200, {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
      "X-Accel-Buffering": "no",
    });
    let n = 0;
    const timer = setInterval(() => {
      res.write(`data: {"token":"t${n}"}\n\n`);
      if (++n === 6) {
        clearInterval(timer);
        res.end();
      }
    }, 300);
  } else if (req.method === "POST" && req.url === "/api/v1/echo-size") {
    let bytes = 0;
    req.on("data", (c) => (bytes += c.length));
    req.on("end", () => {
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ bytes }));
    });
  } else if (req.method === "GET" && req.url === "/api/v1/echo-xff") {
    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ xff: req.headers["x-forwarded-for"] ?? null }));
  } else {
    res.writeHead(404).end();
  }
});

async function slow() {
  const r = await fetch(`${WEB}/api/v1/slow`);
  if (r.status !== 200) return `${r.status}`;
  const body = await r.json().catch(() => null);
  return body?.ok === true ? null : `본문이 다르다: ${JSON.stringify(body)}`;
}

async function sse() {
  const r = await fetch(`${WEB}/api/v1/sse`);
  if (r.status !== 200) return `${r.status}`;
  if (r.headers.get("content-encoding")) return `content-encoding: ${r.headers.get("content-encoding")}`;
  const times = [];
  for await (const _ of r.body) times.push(Date.now());
  if (times.length < 5) return `조각 ${times.length}개(5개 이상이어야 한다)`;
  const span = times[times.length - 1] - times[0];
  if (span < 1200) return `첫 조각과 끝 조각 사이 ${span} ms(1200 이상이어야 한다)`;
  sse.chunks = times.length;
  return null;
}

async function upload() {
  const r = await fetch(`${WEB}/api/v1/echo-size`, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: Buffer.alloc(UPLOAD_BYTES),
  });
  if (r.status !== 200) return `${r.status}`;
  const body = await r.json().catch(() => null);
  return body?.bytes === UPLOAD_BYTES ? null : `받은 바이트 ${body?.bytes}, 보낸 바이트 ${UPLOAD_BYTES}`;
}

async function xff() {
  const r = await fetch(`${WEB}/api/v1/echo-xff`, { headers: { "X-Forwarded-For": "203.0.113.7" } });
  if (r.status !== 200) return `${r.status}`;
  const body = await r.json().catch(() => null);
  if (body?.xff !== null) return `backend saw ${body?.xff}`;
  // 어떤 철자의 경로로도 클라이언트가 보낸 X-Forwarded-For가 백엔드에 닿으면 안 된다
  const up = await fetch(`${WEB}/API/v1/echo-xff`, { headers: { "X-Forwarded-For": "203.0.113.7" } });
  if (up.status !== 200) {
    xff.upper = `upper-case path not routed (${up.status})`;
    return null;
  }
  const upBody = await up.json().catch(() => null);
  if (upBody?.xff !== null) return `upper-case path: backend saw ${upBody?.xff}`;
  xff.upper = "upper-case path routed, header stripped";
  return null;
}

await new Promise((ok) => backend.listen(PORT, "127.0.0.1", ok));
let failed = false;
try {
  for (const [name, run] of [["slow", slow], ["sse", sse], ["upload", upload], ["xff", xff]]) {
    let why;
    try {
      why = await run();
    } catch (e) {
      why = String(e?.cause?.message || e?.message || e);
    }
    if (why) {
      console.log(`proxy: FAIL ${name}: ${why}`);
      failed = true;
      break;
    }
  }
  if (!failed) console.log(`proxy: ok (slow 35s, sse ${sse.chunks} chunks, upload ${UPLOAD_BYTES} bytes, xff stripped, ${xff.upper})`);
} finally {
  backend.closeAllConnections();
  backend.close();
}
process.exit(failed ? 1 : 0);
