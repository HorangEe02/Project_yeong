import assert from "node:assert/strict";
import { test } from "node:test";
import { converting, parseStored, restore } from "../src/lib/scan-restore.ts";

const id = (n) => String(n).padStart(32, "0");

test("깨진 값은 빈 목록이다", () => {
  for (const raw of [null, "", "x", "{}", "[1]", '[{"scan_id":5,"name":"a"}]', '[{"scan_id":"zz","name":"a"}]'])
    assert.deepEqual(parseStored(raw), []);
});

test("같은 ID는 한 번, 많아야 50개이고 뒤의 것을 남긴다", () => {
  const many = Array.from({ length: 60 }, (_, i) => ({ scan_id: id(i), name: `p${i}.jpg` }));
  const out = parseStored(JSON.stringify([...many, { scan_id: id(59), name: "again.jpg" }]));
  assert.equal(out.length, 50);
  assert.equal(out[0].scan_id, id(10));
  assert.equal(out.filter((s) => s.scan_id === id(59)).length, 1);
});

test("서버가 주지 않은 것과 등록된 것은 뺀다", () => {
  const stored = [{ scan_id: id(1), name: "a" }, { scan_id: id(2), name: "b" }, { scan_id: id(3), name: "c" }];
  const scans = [{ scan_id: id(3), status: "cleaned" }, { scan_id: id(1), status: "registered" }];
  assert.deepEqual(restore(stored, scans), [{ scan_id: id(3), name: "c" }]);
});

test("converting", () => {
  assert.deepEqual(["none", "queued", "running", "ready", "failed"].map((state) => converting({ state })), [false, true, true, false, false]);
  assert.equal(converting(undefined), false);
});
