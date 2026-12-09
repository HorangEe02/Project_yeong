// globals.css의 폰 배치 점검. 쓰는 법: npm test
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

const root = join(import.meta.dirname, "..");
const css = readFileSync(join(root, "src/app/globals.css"), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
const flat = css.replace(/\s+/g, "");
const srcs = readdirSync(join(root, "src"), { recursive: true })
  .filter((f) => f.endsWith(".tsx"))
  .map((f) => [f, readFileSync(join(root, "src", f), "utf8")]);
const tsx = srcs.map(([, t]) => t).join("\n");

// 1. :hover는 마우스가 있는 기기에서만 건다(폰에서 누른 뒤 색이 남지 않게)
const hover = css.split("\n").map((l) => l.replace(/\s+/g, "")).filter((l) => l.includes(":hover"));
assert.equal(hover.length, 13, `:hover 줄 ${hover.length}개`);
// 12는 @media (hover:hover)로 감싼 :hover 규칙의 개수다. 감싼 규칙을 더하면 이 수도 올린다.
assert.equal(hover.filter((l) => l.startsWith("@media(hover:hover){")).length, 12, `@media(hover:hover)로 감싸지 않은 줄: ${hover.join("\n")}`);
assert.equal(hover.filter((l) => l.startsWith(".icon-btn.send,.icon-btn.send:hover")).length, 1);

// 2. 묶음 다섯이 이 순서로 한 번씩, 뒤의 넷은 @layer 밖에
const MEDIA = ["@media(max-width:1100px)", "@medianotalland(max-width:979px)", "@media(max-width:979px)", "@media(hover:none)", "@media(prefers-reduced-motion:reduce)"];
const depth = (i) => [...flat.slice(0, i)].reduce((d, c) => d + (c === "{") - (c === "}"), 0);
const at = MEDIA.map((m) => {
  assert.equal(flat.split(m).length - 1, 1, `${m}가 한 번이 아님`);
  return flat.indexOf(m);
});
assert.deepEqual([...at].sort((a, b) => a - b), at, "묶음 순서가 다름");
for (const i of at.slice(1)) assert.equal(depth(i), 0, `${flat.slice(i, i + 40)}가 중괄호 안에 있음`);

// 3. 폰 묶음의 선택자가 가리키는 것이 실제로 있다. 자손 결합자(공백)가 남도록 공백을 지우지 않은 글에서 찾는다
const block = (m) => {
  const i = css.search(new RegExp(m.split("").map((c) => c.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("\\s*")));
  let d = 0;
  for (let k = css.indexOf("{", i); k < css.length; k++) {
    d += (css[k] === "{") - (css[k] === "}");
    if (d === 0) return [i, k + 1];
  }
  throw new Error("닫히지 않은 묶음");
};
const spans = MEDIA.slice(1, 4).map(block);
const phone = spans.map(([a, b]) => css.slice(a, b)).join("");
const rest = spans.reduceRight((s, [a, b]) => s.slice(0, a) + s.slice(b), css);
const selectors = [...phone.matchAll(/([^{}]+)\{/g)].map((m) => m[1]).filter((s) => !s.startsWith("@"));
const classes = new Set(selectors.flatMap((s) => [...s.matchAll(/\.([a-zA-Z_][\w-]*)/g)].map((m) => m[1])));
const PENDING = [];
// className에 쓴 글자만 센다: className="…"와 className={…} 안의 문자열(조건식, 템플릿 리터럴 포함)
const expr = (i) => {
  let d = 0;
  for (let k = i; k < tsx.length; k++) {
    d += (tsx[k] === "{") - (tsx[k] === "}");
    if (d === 0) return tsx.slice(i + 1, k);
  }
  throw new Error("닫히지 않은 className");
};
// 식 안의 문자열 조각: "…", '…', 템플릿 리터럴의 글 부분(안의 ${…}에 든 문자열까지)
// shortcut: 중괄호와 따옴표를 세기만 해서 주석과 중첩 문자열을 모르고 className 식 안의 문자열은 모두 클래스 이름으로 센다, 그런 식이 생기면 TS 파서로 바꾼다.
const literals = (s) => {
  const out = [];
  const stack = ["code"];
  let buf = "";
  for (let k = 0; k < s.length; k++) {
    const c = s[k];
    if (stack.at(-1) === "tpl") {
      if (c === "`") stack.pop();
      else if (c === "$" && s[k + 1] === "{") {
        stack.push("code");
        k++;
      } else {
        buf += c;
        continue;
      }
      out.push(buf);
      buf = "";
    } else if (c === '"' || c === "'") {
      const e = s.indexOf(c, k + 1);
      if (e < 0) throw new Error(`닫히지 않은 문자열: ${srcs.find(([, t]) => t.includes(s))?.[0] ?? "?"} … ${s.slice(k, k + 30)}`);
      out.push(s.slice(k + 1, e));
      k = e;
    } else if (c === "`") stack.push("tpl");
    else if (c === "{") stack.push("code");
    else if (c === "}" && stack.length > 1) stack.pop();
  }
  return out;
};
// 매개변수 이름이 className인 함수에 넘긴 문자열도 센다(tools/page.tsx의 seg("…"))
const helpers = [...tsx.matchAll(/const (\w+) = \(className\b/g)].map((m) => m[1]);
const used = new Set(
  [
    ...[...tsx.matchAll(/className=(?:"([^"]*)"|\{)/g)].flatMap((m) => (m[1] !== undefined ? [m[1]] : literals(expr(m.index + 10)))),
    ...helpers.flatMap((h) => [...tsx.matchAll(new RegExp(`\\b${h}\\("([^"]*)"`, "g"))].map((m) => m[1])),
  ].flatMap((s) => s.split(/\s+/))
);
const missing = [...classes].filter((c) => !PENDING.includes(c) && !new RegExp(`\\.${c}(?![\\w-])`).test(rest) && !used.has(c));
assert.deepEqual(missing, [], `마크업에 없는 클래스: ${missing.join(", ")}`);
const views = new Set(selectors.flatMap((s) => [...s.matchAll(/\[data-view="([^"]+)"\]/g)].map((m) => m[1])));
const noView = [...views].filter((v) => !tsx.includes(` data-view="${v}"`)); // 앞의 공백: JSX 속성만 센다(선택자 글 "[data-view=…]"는 빼고)
assert.deepEqual(noView, [], `마크업에 없는 data-view: ${noView.join(", ")}`);

console.log("css: ok");
