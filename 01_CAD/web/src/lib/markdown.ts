// LLM이 쓴 글에 섞여 나오는 마크다운을 푼다. 자주 나오는 것만 다룬다: 제목, 굵게, 코드, 목록, 인용, 가로줄.
// 결과는 글자 조각뿐이라 HTML을 만들지 않는다(LLM이 쓴 글은 믿을 수 없는 입력이다).
// 글이 한 글자씩 들어오는 중에도 부른다. 닫히지 않은 기호는 닫힐 때까지 글자 그대로 둔다.

export type Span = { text: string; bold?: true; code?: true };
export type Block =
  | { kind: "h"; spans: Span[] }
  | { kind: "p" | "quote"; lines: Span[][] }
  | { kind: "ul"; items: Span[][] }
  | { kind: "hr" };

export function parseInline(s: string): Span[] {
  const out: Span[] = [];
  let last = 0;
  for (const m of s.matchAll(/\*\*(.+?)\*\*|`([^`]+)`/g)) {
    if (m.index > last) out.push({ text: s.slice(last, m.index) });
    // 굵은 글 안의 코드 표시(`)는 떼어 낸다. 겹친 꾸밈까지 풀지는 않는다
    out.push(m[1] !== undefined ? { text: m[1].replaceAll("`", ""), bold: true } : { text: m[2], code: true });
    last = m.index + m[0].length;
  }
  if (last < s.length) out.push({ text: s.slice(last) });
  return out;
}

export function parseMarkdown(text: string): Block[] {
  const blocks: Block[] = [];
  let open = false; // 바로 앞 줄이 같은 문단·목록에 이어 붙일 수 있는 줄인가
  const lines = text.split("\n");
  for (const [n, raw] of lines.entries()) {
    const t = raw.trim();
    const prev = open ? blocks.at(-1) : undefined;
    open = false;
    if (!t) continue;
    // 글이 들어오는 중에는 마지막 줄이 기호까지만 와 있을 수 있다. 문단으로 그렸다가 목록·제목으로 바뀌며 깜빡이지 않게 다음 글자를 기다린다
    if (n === lines.length - 1 && /^(#{1,6}|[-*•>]|-{2}|\*{2})$/.test(t)) continue;
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(t)) {
      blocks.push({ kind: "hr" });
      continue;
    }
    const h = /^#{1,6}\s+(.*)$/.exec(t);
    if (h) {
      blocks.push({ kind: "h", spans: parseInline(h[1]) });
      continue;
    }
    open = true;
    const li = /^[-*•]\s+(.*)$/.exec(t);
    if (li) {
      if (prev?.kind === "ul") prev.items.push(parseInline(li[1]));
      else blocks.push({ kind: "ul", items: [parseInline(li[1])] });
      continue;
    }
    const q = /^>\s?(.*)$/.exec(t);
    const spans = parseInline(q ? q[1] : t);
    if (q && prev?.kind === "quote") prev.lines.push(spans);
    else if (!q && prev?.kind === "p") prev.lines.push(spans);
    else blocks.push({ kind: q ? "quote" : "p", lines: [spans] });
  }
  return blocks;
}
