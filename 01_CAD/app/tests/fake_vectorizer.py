"""가짜 SVG 변환 워커. 진짜 워커(vectorize.py)와 같은 인자를 받는다. 시험과 브라우저 확인이 함께 쓴다.

--image IN --out DIR --timeout-s N  → DIR에 raw.txt, vector.raw.svg, result.json
--render IN.svg --out OUT.png --size N → N×N 흰 그림에 검은 선 하나
FAKE_MODE=dtd면 SVG 앞에 DTD를, badbox면 정사각이 아닌 viewBox를 쓴다. FAKE_SLEEP(초)만큼 기다린 뒤 결과를 쓴다.
"""

import json
import os
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">'
    '<defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="5" refY="5" orient="auto">'
    '<path d="M0,0 L10,5 L0,10 z"/></marker></defs>'
    '<line x1="100" y1="512" x2="924" y2="512" stroke="black" stroke-width="4" marker-end="url(#arrow)"/>'
    '<text x="480" y="480" font-size="40">Ø25</text>'
    "</svg>"
)


def opt(args: list[str], name: str) -> str:
    return args[args.index(name) + 1]


def main(args: list[str]) -> int:
    mode = os.environ.get("FAKE_MODE", "")
    time.sleep(float(os.environ.get("FAKE_SLEEP", "0") or 0))
    out = Path(opt(args, "--out"))
    if "--render" in args:
        size = int(opt(args, "--size"))
        img = Image.new("L", (size, size), 255)
        ImageDraw.Draw(img).line([(size // 10, size // 2), (size * 9 // 10, size // 2)], fill=0, width=max(1, size // 256))
        out.parent.mkdir(parents=True, exist_ok=True)
        img.save(out, "PNG")
        return 0
    svg = SVG.format(box="0 0 1024 512" if mode == "badbox" else "0 0 1024 1024")
    if mode == "dtd":
        svg = "<!DOCTYPE svg>" + svg
    out.mkdir(parents=True, exist_ok=True)
    (out / "raw.txt").write_text(svg, encoding="utf-8")
    (out / "vector.raw.svg").write_text(svg, encoding="utf-8")
    result = {"ok": True, "error": "", "closed": True, "seconds_load": 0.0, "seconds_generate": 0.0,
              "output_tokens": len(svg), "peak_vram_mib": 0, "peak_alloc_mib": 0,
              "model": "fake/model", "revision": "0" * 40}
    (out / "result.json").write_text(json.dumps(result), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
