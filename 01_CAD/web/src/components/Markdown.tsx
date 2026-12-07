import { Fragment, memo } from "react";
import { parseMarkdown, type Span } from "@/lib/markdown";

function Spans({ spans }: { spans: Span[] }) {
  return spans.map((s, i) =>
    s.bold ? <strong key={i}>{s.text}</strong> : s.code ? <code key={i}>{s.text}</code> : <Fragment key={i}>{s.text}</Fragment>
  );
}

function Lines({ lines }: { lines: Span[][] }) {
  return lines.map((line, i) => (
    <Fragment key={i}>
      {i > 0 && <br />}
      <Spans spans={line} />
    </Fragment>
  ));
}

/**
 * LLM이 쓴 글을 그린다. 마크다운 기호(#, **, - 등)가 글자 그대로 보이지 않게 한다.
 * heading은 제목 줄에 쓸 태그다. 채팅처럼 문서의 제목 구조에 넣지 않을 곳은 p로 둔다.
 */
function Markdown({ text, className = "", heading: H = "p" }: { text: string; className?: string; heading?: "h3" | "p" }) {
  return (
    <div className={`md ${className}`}>
      {parseMarkdown(text).map((b, i) => {
        switch (b.kind) {
          case "h":
            return (
              <H key={i} className="md-h">
                <Spans spans={b.spans} />
              </H>
            );
          case "ul":
            return (
              <ul key={i}>
                {b.items.map((item, j) => (
                  <li key={j}>
                    <Spans spans={item} />
                  </li>
                ))}
              </ul>
            );
          case "quote":
            return (
              <blockquote key={i}>
                <Lines lines={b.lines} />
              </blockquote>
            );
          case "hr":
            return <hr key={i} />;
          default:
            return (
              <p key={i}>
                <Lines lines={b.lines} />
              </p>
            );
        }
      })}
    </div>
  );
}

// 채팅은 글자가 올 때마다 모든 말풍선을 다시 그린다. 글이 그대로인 말풍선은 다시 풀지 않는다
export default memo(Markdown);
