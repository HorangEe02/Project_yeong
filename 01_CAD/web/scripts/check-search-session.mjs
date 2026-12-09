import assert from "node:assert/strict";
import { INITIAL, reduce, selectedOf } from "../src/lib/search-session.ts";

const r = (id) => ({ record_id: id, score: 1, channel_scores: {}, metadata: {}, thumbnail_path: "" });
const q = { mode: "text", text: "브래킷", category: "" };
assert.deepEqual(INITIAL, { mode: "text", query: "", file: null, category: "", formats: [], picked: null, status: "idle", results: null, error: null, lastReq: null, token: 0 });

let s = reduce(INITIAL, { type: "query", query: "브래킷" });
s = reduce(s, { type: "start", token: 1, req: q });
assert.deepEqual([s.status, s.results, s.picked, s.token, s.lastReq], ["pending", null, null, 1, q]);
s = reduce(s, { type: "done", token: 1, results: [r("a"), r("b")] });
assert.deepEqual([s.status, s.query, s.results.length], ["done", "브래킷", 2]);

s = reduce(s, { type: "pick", id: "b" });
s = reduce(s, { type: "mode", mode: "image" });                       // 방식을 바꿔도 결과와 고른 도면은 남는다
assert.deepEqual([s.mode, s.file, s.picked, s.results.length], ["image", null, "b", 2]);

s = reduce(s, { type: "start", token: 2, req: q });                   // 새 검색은 고른 도면을 비운다
assert.equal(s.picked, null);
assert.equal(reduce(s, { type: "done", token: 1, results: [r("x")] }), s);   // 늦게 온 앞 검색의 응답은 버린다
assert.equal(reduce(s, { type: "fail", token: 1, error: "e" }), s);
s = reduce(s, { type: "fail", token: 2, error: "API 500: x" });
assert.deepEqual([s.status, s.error, s.results, s.lastReq], ["error", "API 500: x", null, q]);

s = reduce(s, { type: "format", format: "DXF" });
s = reduce(s, { type: "format", format: "PNG" });
s = reduce(s, { type: "format", format: "DXF" });
assert.deepEqual(s.formats, ["PNG"]);

// file과 category는 그 칸만 바꾼다(결과·고른 도면·형식 칩은 그대로)
let t = reduce(reduce(reduce(INITIAL, { type: "start", token: 1, req: q }), { type: "done", token: 1, results: [r("a")] }), { type: "pick", id: "a" });
t = reduce(t, { type: "format", format: "PNG" });
const f = { name: "x.png" };
assert.deepEqual(reduce(t, { type: "file", file: f }), { ...t, file: f });
assert.deepEqual(reduce(t, { type: "category", category: "bracket" }), { ...t, category: "bracket" });

assert.equal(selectedOf([r("a"), r("b")], null, false).record_id, "a");     // 데스크톱: 첫 줄
assert.equal(selectedOf([r("a"), r("b")], null, true), undefined);           // 폰: 저절로 고르지 않는다
assert.equal(selectedOf([r("a"), r("b")], "b", true).record_id, "b");
assert.equal(selectedOf([r("a")], "gone", true), undefined);
assert.equal(selectedOf([r("a")], "gone", false).record_id, "a");
assert.equal(selectedOf(undefined, "a", false), undefined);
console.log("search-session: ok");
