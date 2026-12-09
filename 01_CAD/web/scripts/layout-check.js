// 브라우저에 넣어 도는 배치 점검(앱이 import하지 않는다). 쓰는 법은 구현계획의 "점검하는 법"에 있다.
// window.__lc: phone, saveDesktop, diffDesktop, exportDesktop, importDesktop, feed
(() => {
  const near = (a, b, tol = 0.5) => Math.abs(a - b) <= tol;
  const rect = (el) => el.getBoundingClientRect();
  // 1px로 잘라 둔 낭독기용 요소(.vh 따위)는 보이지 않는 것으로 본다
  const visible = (el) => {
    const r = rect(el);
    return r.width > 1 && r.height > 1 && getComputedStyle(el).visibility !== "hidden";
  };
  const all = (sel, root = document) => [...root.querySelectorAll(sel)].filter(visible);
  const name = (el) => {
    const cls = typeof el.className === "string" && el.className.trim() ? "." + el.className.trim().split(/\s+/).join(".") : "";
    const txt = (el.getAttribute("aria-label") || el.textContent || "").trim().slice(0, 16);
    return `${el.tagName.toLowerCase()}${cls}${txt ? ` "${txt}"` : ""}`;
  };

  function phone() {
    const out = [];
    const W = document.documentElement.clientWidth, H = innerHeight;
    const need = (ok, msg) => { if (!ok) out.push(msg); };

    need(document.documentElement.scrollWidth <= W, `가로 스크롤: scrollWidth ${document.documentElement.scrollWidth} > ${W}`);

    const tabs = document.querySelector(".tabs");
    if (!tabs) out.push(".tabs 없음");
    else {
      const r = rect(tabs);
      need(getComputedStyle(tabs).position === "fixed", ".tabs position이 fixed가 아님");
      need(near(r.left, 16) && near(W - r.right, 16) && near(H - r.bottom, 12) && near(r.height, 56),
        `.tabs 자리 왼${r.left} 오${W - r.right} 아래${H - r.bottom} 높이${r.height}`);
      const as = [...tabs.querySelectorAll("a")];
      need(as.length === 6, `.tabs a ${as.length}개`);
      const ws = as.map((a) => rect(a).width);
      need(Math.max(...ws) - Math.min(...ws) <= 1, `.tabs a 폭이 다름 ${ws.map(Math.round).join(",")}`);
      for (const a of as) {
        need(near(rect(a).height, 48), `${name(a)} 높이 ${rect(a).height}`);
        const ic = a.querySelector(".ic");
        need(ic && visible(ic) && near(rect(ic).width, 20) && near(rect(ic).height, 20), `${name(a)} .ic 20×20이 아님`);
      }
    }

    const heights = [
      [".btn:not(.sm)", 44], [".btn.sm, .chip, .pair button", 36], [".input, .file, .node", 44], [".search", 48],
      [".seg", 44], [".seg button", 40], [".select:not(.block) select", 36], [".select.block select", 44], [".cta", 48],
    ];
    for (const [sel, h] of heights) for (const el of all(sel)) need(near(rect(el).height, h), `${name(el)} 높이 ${rect(el).height} (${sel}: ${h})`);
    const boxes = [[".icon-btn:not(.search .icon-btn), .eye, .tool", 44], [".search .icon-btn", 40], [".chat-fab", 48]];
    for (const [sel, s] of boxes) for (const el of all(sel)) {
      const r = rect(el);
      need(near(r.width, s) && near(r.height, s), `${name(el)} ${r.width}×${r.height} (${sel}: ${s})`);
    }

    for (const el of all('a[href], button, select, textarea, input:not([type="hidden"])'))
      need(rect(el).height >= 36 - 0.5, `${name(el)} 누르는 높이 ${rect(el).height} < 36`);
    for (const el of all('input:not([type="checkbox"], [type="radio"], [type="file"], [type="hidden"]), select, textarea'))
      need(parseFloat(getComputedStyle(el).fontSize) >= 16, `${name(el)} 글자 ${getComputedStyle(el).fontSize} < 16`);

    for (const el of all(".chat-fab")) {
      const r = rect(el);
      need(near(W - r.right, 16) && near(H - r.bottom, 80), `.chat-fab 자리 오${W - r.right} 아래${H - r.bottom}`);
    }
    const ctas = all(".cta");
    for (const el of ctas) {
      const r = rect(el);
      need(near(r.left, 16) && near(W - r.right, 76) && near(H - r.bottom, 80), `${name(el)} 자리 왼${r.left} 오${W - r.right} 아래${H - r.bottom}`);
    }
    const app = document.querySelector(".app");
    if (app) {
      const pb = parseFloat(getComputedStyle(app).paddingBottom), want = ctas.length ? 156 : 96;
      need(near(pb, want), `.app 아래 여백 ${pb} (${want})`);
    }

    for (const el of all(".canvas")) {
      if (el.querySelector(".cmp")) continue;
      const r = rect(el);
      need((near(r.height, r.width, 1) || near(r.height, H * 0.56, 1)) && r.height >= 240 - 0.5, `.canvas ${r.width}×${r.height}`);
      if (el.closest(".view[data-empty]")) need(r.height >= 320 - 0.5, `빈 화면 .canvas 높이 ${r.height} < 320`);
    }

    for (const el of all(".readout")) out.push(`${name(el)} 보임`);
    for (const el of document.querySelectorAll(".only-phone")) if (!el.closest("[hidden]")) need(visible(el), `${name(el)} 안 보임`);
    for (const el of all(".no-phone")) out.push(`${name(el)} 보임`);
    for (const el of document.querySelectorAll(".back")) {
      const detail = !!el.closest(".view")?.hasAttribute("data-detail");
      need(visible(el) === detail, `${name(el)} ${detail ? "안 보임" : "보임"}`);
      if (visible(el)) need(near(rect(el).height, 44), `${name(el)} 높이 ${rect(el).height}`);
    }
    return out;
  }

  const key = (label) => `lc:${location.pathname}:${innerWidth}x${innerHeight}:${label}`;
  function snap() {
    scrollTo(0, 0);
    const rows = [];
    for (const el of document.body.querySelectorAll("*")) {
      if (el.ownerSVGElement) continue; // svg 안쪽은 세지 않는다
      if (!visible(el)) continue;
      const r = rect(el), s = getComputedStyle(el);
      rows.push([
        el.tagName.toLowerCase(),
        [r.x, r.y, r.width, r.height].map((v) => Math.round(v * 10) / 10).join(","),
        s.color, s.backgroundColor, `${s.fontWeight} ${s.fontSize}`, s.borderRadius, s.boxShadow,
      ].join("|"));
    }
    return rows;
  }
  function saveDesktop(label = "page") {
    const rows = snap();
    localStorage.setItem(key(label), JSON.stringify(rows));
    return { key: key(label), count: rows.length };
  }
  function diffDesktop(label = "page") {
    const saved = localStorage.getItem(key(label));
    if (!saved) return { key: key(label), error: "기준선 없음" };
    const left = new Map();
    for (const r of JSON.parse(saved)) left.set(r, (left.get(r) || 0) + 1);
    const added = [];
    for (const r of snap()) {
      const n = left.get(r) || 0;
      if (n) left.set(r, n - 1); else added.push(r);
    }
    const removed = [...left].flatMap(([r, n]) => Array(n).fill(r));
    // 글이 커지지 않게 앞의 10개만 돌려준다
    return { key: key(label), removed: removed.slice(0, 10), added: added.slice(0, 10), nRemoved: removed.length, nAdded: added.length };
  }
  function exportDesktop() {
    const o = {};
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (k.startsWith("lc:")) o[k] = JSON.parse(localStorage.getItem(k));
    }
    return JSON.stringify(o);
  }
  function importDesktop(json) {
    const o = typeof json === "string" ? JSON.parse(json) : json;
    for (const [k, v] of Object.entries(o)) localStorage.setItem(k, JSON.stringify(v));
    return Object.keys(o).length;
  }

  const PNG_1x1 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==";
  function feed(selector, file) {
    const input = document.querySelector(selector);
    if (!input) throw new Error(`${selector} 없음`);
    const dt = new DataTransfer();
    if (file.name !== null) {
      const body = file.text ?? Uint8Array.from(atob(PNG_1x1), (c) => c.charCodeAt(0));
      dt.items.add(new File([body], file.name, { type: file.type, lastModified: file.lastModified ?? Date.now() }));
    }
    input.files = dt.files;
    input.dispatchEvent(new Event("change", { bubbles: true }));
  }

  window.__lc = { phone, saveDesktop, diffDesktop, exportDesktop, importDesktop, feed };
})();
