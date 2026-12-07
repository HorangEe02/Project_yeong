// src/lib/markdown.ts 자체 점검. 쓰는 법: node scripts/check-markdown.mjs (npm test)
import assert from "node:assert/strict";
import { parseInline, parseMarkdown } from "../src/lib/markdown.ts";

// 굵게와 코드
assert.deepEqual(parseInline("재질은 **S45C**이고 `Ø40`"), [
  { text: "재질은 " },
  { text: "S45C", bold: true },
  { text: "이고 " },
  { text: "Ø40", code: true },
]);
assert.deepEqual(parseInline("**재질은 `S45C`**"), [{ text: "재질은 S45C", bold: true }]);
// 닫히지 않은 기호(글이 들어오는 중)는 글자 그대로 둔다
assert.deepEqual(parseInline("**재질"), [{ text: "**재질" }]);
assert.deepEqual(parseInline("2 * 3 * 4"), [{ text: "2 * 3 * 4" }]);

// LLM이 실제로 쓴 모양
const blocks = parseMarkdown(
  ["### **한국어 설명**", "", "**부품 유형:**  ", "하우징입니다.", "- 너비: 115 mm", "- 재료: **S45C**", "", "> **S45C**", "--- ", "결론"].join("\n")
);
assert.deepEqual(
  blocks.map((b) => b.kind),
  ["h", "p", "ul", "quote", "hr", "p"]
);
assert.deepEqual(blocks[0], { kind: "h", spans: [{ text: "한국어 설명", bold: true }] });
assert.deepEqual(blocks[1], { kind: "p", lines: [[{ text: "부품 유형:", bold: true }], [{ text: "하우징입니다." }]] });
assert.equal(blocks[2].items.length, 2);
assert.deepEqual(blocks[2].items[1], [{ text: "재료: " }, { text: "S45C", bold: true }]);

// 빈 줄은 문단을 나누고, 목록 뒤의 글은 목록에 붙지 않는다
assert.deepEqual(
  parseMarkdown("가\n\n나\n- 다\n라").map((b) => b.kind),
  ["p", "p", "ul", "p"]
);
// 굵은 글로 시작하는 줄은 목록이 아니다
assert.equal(parseMarkdown("**굵게** 시작")[0].kind, "p");
// HTML과 링크는 풀지 않고 글자로 남긴다
assert.deepEqual(parseMarkdown("<img src=x onerror=alert(1)>"), [{ kind: "p", lines: [[{ text: "<img src=x onerror=alert(1)>" }]] }]);
assert.deepEqual(parseInline("[x](javascript:alert(1))"), [{ text: "[x](javascript:alert(1))" }]);
assert.deepEqual(parseInline("`닫히지 않은 코드"), [{ text: "`닫히지 않은 코드" }]);
assert.deepEqual(parseMarkdown(""), []);

// 글이 들어오는 중: 마지막 줄이 기호뿐이면 다음 글자가 올 때까지 그리지 않는다
for (const tail of ["-", "*", "#", "###", "--", ">", "**"]) {
  assert.deepEqual(parseMarkdown("- 가\n" + tail).map((b) => b.kind), ["ul"], tail);
}
assert.deepEqual(parseMarkdown("- 가\n- 나").map((b) => b.kind), ["ul"]);
assert.equal(parseMarkdown("- 가\n- 나")[0].items.length, 2);
// 마지막 줄이 아닌 기호 줄과, 숫자만 있는 마지막 줄은 글자로 남는다
assert.deepEqual(parseMarkdown("-\n가").map((b) => b.kind), ["p"]);
assert.deepEqual(parseMarkdown("수량\n4"), [{ kind: "p", lines: [[{ text: "수량" }], [{ text: "4" }]] }]);

// 다른 글머리 기호와 윈도 줄바꿈, 번호 목록(풀지 않고 줄로 둔다)
assert.deepEqual(parseMarkdown("* 가\r\n• 나\r\n").map((b) => b.kind), ["ul"]);
assert.equal(parseMarkdown("* 가\r\n• 나\r\n")[0].items.length, 2);
assert.deepEqual(parseMarkdown("1. 가\n2. 나").map((b) => b.kind), ["p"]);

console.log("markdown: ok");
