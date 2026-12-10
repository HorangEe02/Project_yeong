import assert from "node:assert/strict";
import { test } from "node:test";
import { LOST, READY, announce, bounceNote, controls, detailOf, failLine, fallBack, more, rate, restoredNote } from "../src/lib/scan-vector.ts";

test("상태표(양식 14.4)", () => {
  const row = (s) => {
    const c = controls(s);
    return [c.make, c.cancel, c.locked, c.discardOff, c.ready];
  };
  assert.deepEqual(row("none"), ["복원본 만들기", false, false, false, false]);
  assert.deepEqual(row("queued"), [null, true, true, false, false]);
  assert.deepEqual(row("running"), [null, false, true, true, false]);
  assert.deepEqual(row("ready"), ["복원본 다시 만들기", false, false, false, true]);
  assert.deepEqual(row("failed"), ["복원본 다시 만들기", false, false, false, false]);
});

test("준비됨을 벗어나면 탭은 정리본, 대표 그림은 원본으로", () => {
  assert.deepEqual(fallBack("ready", "vector", "vector"), { tab: "vector", display: "vector" });
  for (const s of ["none", "queued", "running", "failed"]) {
    assert.deepEqual(fallBack(s, "vector", "vector"), { tab: "clean", display: "original" });
    assert.deepEqual(fallBack(s, "original", "clean"), { tab: "original", display: "clean" });
  }
});

test("실패 줄은 같은 문장을 두 번 쓰지 않는다", () => {
  assert.equal(failLine("시간 안에 끝나지 않았습니다."), "복원본을 만들지 못했습니다. 시간 안에 끝나지 않았습니다.");
  for (const e of ["", "  ", "복원본을 만들지 못했습니다.", "복원본을 만들지 못했습니다"]) assert.equal(failLine(e), "복원본을 만들지 못했습니다.");
});

test("알림은 준비됨과 실패로 바뀔 때만", () => {
  assert.equal(announce("running", "ready"), READY);
  assert.equal(announce("queued", "failed"), "복원본을 만들지 못했습니다.");
  assert.equal(announce("ready", "ready"), "");
  assert.equal(announce("failed", "failed"), "");
  assert.equal(announce("ready", "none"), "");
  assert.equal(announce("none", "queued"), "");
  assert.ok(LOST.endsWith("대표 그림은 원본입니다."));
});

test("수치와 외 k개", () => {
  assert.equal(rate(0.8149), "0.81");
  assert.equal(rate(1), "1.00");
  assert.equal(rate(null), "—");
  assert.equal(more(4, 12), "외 8개");
  assert.equal(more(3, 3), "");
  assert.equal(more(0, 0), "");
});

test("서버의 글만 꺼낸다", () => {
  assert.equal(detailOf('API 409: {"detail":"복원본 기능이 꺼져 있습니다."}'), "복원본 기능이 꺼져 있습니다.");
  assert.equal(detailOf("API 500: Internal Server Error"), "Internal Server Error");
  assert.equal(detailOf("Failed to fetch"), "Failed to fetch");
});

test("등록 거절 글은 확인 필요 카드에만", () => {
  assert.equal(bounceNote("review", "복원본이 준비되지 않았습니다."), "복원본이 준비되지 않았습니다.");
  assert.equal(bounceNote("review", undefined), "");
  assert.equal(bounceNote("review", ""), "");
  for (const s of ["pending", "cleaning", "running", "done", "failed"]) assert.equal(bounceNote(s, "x"), "");
});

test("등록된 복원본의 안내 줄(양식 14.5)", () => {
  assert.equal(restoredNote(7), "모델이 다시 그린 그림입니다. 정리본과 복원본 가운데 한쪽에서만 읽힌 숫자가 7개 있습니다.");
  for (const n of [0, -1, 1.5, "7", null, undefined, NaN]) assert.equal(restoredNote(n), "모델이 다시 그린 그림입니다.");
});
