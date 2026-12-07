const SVG_NS = "http://www.w3.org/2000/svg";
// 서버(core/dxf_to_svg.py)가 내보내는 요소와 속성이다. id, class, style은 화면이 쓰지 않아 뺐다
const TAGS = new Set(["svg", "g", "line", "circle", "ellipse", "path", "text"]);
const ATTRS = new Set([
  "viewBox", "width", "height", "transform", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "d",
  "fill", "stroke", "stroke-width", "font-size",
]);

/**
 * 서버가 만든 DXF SVG를 화면에 넣기 전에 거른다. 서버가 레이어 이름의 따옴표를 이스케이프하지 않으므로
 * 아는 요소와 속성(과 data-*)만 남기고 나머지(스크립트, 링크, 이벤트 속성, 주석)는 버린다.
 * XML로 읽히지 않으면 빈 글을 돌려준다.
 */
export function cleanSvg(svg: string): string {
  const root = new DOMParser().parseFromString(svg, "image/svg+xml").documentElement;
  if (root.localName !== "svg" || root.namespaceURI !== SVG_NS || root.querySelector("parsererror")) return "";
  const keep = (el: Element) => {
    for (const a of [...el.attributes]) {
      if (!ATTRS.has(a.name) && !a.name.startsWith("data-")) el.removeAttributeNode(a);
    }
    for (const n of [...el.childNodes]) {
      if (n.nodeType === Node.TEXT_NODE) continue;
      if (n instanceof Element && n.namespaceURI === SVG_NS && TAGS.has(n.localName)) keep(n);
      else n.remove();
    }
  };
  keep(root);
  return new XMLSerializer().serializeToString(root);
}
