"""baidu/Unlimited-SVG 작업자 명령줄. 앱과 다른 환경(WSL)에서 따로 돈다.

  python vectorize.py --download MODEL_DIR [--code-only]
  python vectorize.py --image IN.png --out OUT_DIR --model MODEL_DIR [--timeout-s 600]
  python vectorize.py --render IN.svg --out OUT.png [--size 2048]

끝 코드: 0 성공, 1 그 밖, 2 SVG 없음·잘림, 3 시간 초과, 4 그리기 거부.
torch·transformers·huggingface_hub는 쓰는 함수 안에서만 불러온다(앱 쪽 시험이 모델 없이 돈다).
"""
import argparse
import json
import os
import re
import signal
import sys
import threading
from pathlib import Path

MODEL_ID = "baidu/Unlimited-SVG"
REVISION = "b639846504cd82058351bd2db65da17c4a848b6c"
FALLBACK_FONT = "DejaVu Sans"  # 작업자 환경(WSL Ubuntu)에 깔려 있는 글꼴
CODE_PATTERNS = ["*.py", "*.json", "*.md", "LICENSE*"]
MAX_RENDER_SIZE = 4096
RENDER_ALARM_S = 110  # 앱 쪽 render_svg의 기본 제한(120초)보다 조금 작게
# 카드의 정규식 그대로. 닫는 태그가 없으면 잘린 출력이라 None이다.
_SVG_RE = re.compile(r"<svg\b.*?</svg>", re.DOTALL)


_LOCAL_HREF_RE = re.compile(r"""href\s*=\s*(?:"#[^"]*"|'#[^']*')""")


def extract_svg(raw: str) -> str | None:
    m = _SVG_RE.search(raw)
    return m.group(0) if m else None


def render_allowed(svg: str) -> bool:
    # shortcut: use가 겹겹이 든 SVG도 깊이를 보지 않고 그린다. --render의 자체 알람(RENDER_ALARM_S)과 --size 상한으로 끝을 낸다. 앱이 거르기 전 SVG를 그리게 되면 깊이 검사를 더한다.
    # 바깥 파일·주소를 끌어오는 길(이미지, DTD, 엔티티)은 막고, href는 같은 문서 안(#) 참조만 허용한다.
    low = svg.lower()
    if any(t in low for t in ("<image", "<!doctype", "<!entity")):
        return False
    return len(_LOCAL_HREF_RE.findall(low)) == low.count("href")


def _result(**fields) -> dict:
    base = {"ok": False, "error": None, "closed": False, "seconds_load": 0.0, "seconds_generate": 0.0,
            "output_tokens": None, "peak_vram_mib": None, "peak_alloc_mib": None,
            "model": MODEL_ID, "revision": REVISION}
    return {**base, **fields}


def _write_result(out_dir: Path, **fields) -> None:
    (out_dir / "result.json").write_text(json.dumps(_result(**fields), ensure_ascii=False, indent=2), encoding="utf-8")


def _download(model_dir: str, code_only: bool) -> None:
    from huggingface_hub import snapshot_download
    # token=False: 공개 저장소라 저장된 토큰이 요청에 실리지 않게 한다.
    snapshot_download(repo_id=MODEL_ID, revision=REVISION, local_dir=model_dir, token=False,
                      allow_patterns=CODE_PATTERNS if code_only else None)


def _run_model(image: Path, out_dir: Path, model_dir: str) -> int:
    import time
    import torch
    from safetensors import safe_open
    from safetensors.torch import load_file
    from transformers import AutoModel, AutoTokenizer

    t0 = time.perf_counter()
    tokenizer = AutoTokenizer.from_pretrained(model_dir, trust_remote_code=True, local_files_only=True)
    options = {"low_cpu_mem_usage": True}
    weights = list(Path(model_dir).glob("model*.safetensors"))
    if len(weights) == 1:
        with safe_open(weights[0], framework="pt", device="cpu") as shard:
            metadata = shard.metadata()
        if metadata is None:  # 카드의 분기: 메타데이터가 없는 한 덩어리 가중치는 state_dict로 직접 올린다.
            options = {"low_cpu_mem_usage": False, "state_dict": load_file(weights[0])}
    model = AutoModel.from_pretrained(
        model_dir, trust_remote_code=True, use_safetensors=True, torch_dtype=torch.bfloat16,
        attn_implementation="eager", local_files_only=True, **options,
    ).eval().cuda()
    original_generate = model.generate

    def generate(*args, **kwargs):
        kwargs.pop("temperature", None)
        kwargs.update(max_new_tokens=30000, no_repeat_ngram_size=0, do_sample=False, repetition_penalty=1)
        return original_generate(*args, **kwargs)

    model.generate = generate
    seconds_load = time.perf_counter() - t0

    t1 = time.perf_counter()
    with torch.inference_mode():
        # save_results는 절대 True로 주지 않는다: 모델 코드가 그 블록에서 모델 출력에 eval()을 돌린다.
        raw = model.infer(
            tokenizer, prompt="<image> SVG:", image_file=str(image), output_path=str(out_dir / "infer"),
            base_size=2048, image_size=2048, crop_mode=False, eval_mode=True, save_results=False,
        )
    seconds_generate = time.perf_counter() - t1

    (out_dir / "raw.txt").write_text(raw, encoding="utf-8")
    svg = extract_svg(raw)
    if svg is not None:
        (out_dir / "vector.raw.svg").write_text(svg, encoding="utf-8")
    _write_result(
        out_dir, ok=svg is not None, closed=svg is not None, error=None if svg else "no closed svg",
        seconds_load=round(seconds_load, 2), seconds_generate=round(seconds_generate, 2),
        output_tokens=len(tokenizer.encode(raw, add_special_tokens=False)),
        peak_vram_mib=torch.cuda.max_memory_reserved() // 2**20,
        peak_alloc_mib=torch.cuda.max_memory_allocated() // 2**20,
    )
    return 0 if svg else 2


def _render(svg: str, out: Path, size: int) -> None:
    import io
    import resvg_py
    from PIL import Image
    # width와 height를 함께 주면 resvg는 비율을 지키며 안에 들어맞게(meet) 그려 정사각형이 아닌 쪽이 작아진다.
    # resvg의 기본 글꼴(Times New Roman 등)이 WSL에 없으면 <text>가 아무것도 안 그려진다. 있는 글꼴로 돌린다.
    png = resvg_py.svg_to_bytes(
        svg_string=svg, width=size, height=size, font_family=FALLBACK_FONT, serif_family=FALLBACK_FONT,
        sans_serif_family=FALLBACK_FONT, monospace_family=FALLBACK_FONT)
    drawn = Image.open(io.BytesIO(bytes(png))).convert("RGBA")
    canvas = Image.new("RGB", (size, size), (255, 255, 255))
    canvas.paste(drawn, ((size - drawn.width) // 2, (size - drawn.height) // 2), drawn)
    canvas.save(out)


def _image_mode(args) -> int:
    if not args.model or not args.out:
        raise SystemExit("--image에는 --model과 --out이 필요하다")
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    # 오프라인 고정은 transformers를 불러오기 전에 건다.
    os.environ["HF_HUB_OFFLINE"] = "1"

    def on_timeout():
        _write_result(out_dir, ok=False, error="timeout")
        os._exit(3)  # 모델이 GPU에서 멈춰 있을 수 있어 정상 종료를 기다리지 않는다.

    timer = threading.Timer(args.timeout_s, on_timeout)
    timer.daemon = True
    timer.start()
    if hasattr(signal, "SIGALRM"):
        # 주 스레드가 GIL을 쥔 C 코드에 멈춰 타이머가 못 돌 때의 뒷받침(기본 동작: 프로세스 종료).
        # 15초는 앱 쪽 여유 grace_s(30초)보다 작아야 앱이 기다림을 끝내기 전에 워커가 먼저 죽는다.
        signal.alarm(args.timeout_s + 15)
    try:
        return _run_model(Path(args.image), out_dir, args.model)
    except Exception as e:
        # result.json이 없으면 앱이 이유를 알 수 없으므로 남기고 다시 던진다.
        _write_result(out_dir, ok=False, error=f"{type(e).__name__}: {e}")
        raise
    finally:
        timer.cancel()
        if hasattr(signal, "SIGALRM"):
            signal.alarm(0)


def _render_mode(args) -> int:
    if not args.out:
        raise SystemExit("--render에는 --out이 필요하다")
    if not 1 <= args.size <= MAX_RENDER_SIZE:
        raise SystemExit(f"--size는 1~{MAX_RENDER_SIZE}이어야 한다")
    svg = Path(args.render).read_text(encoding="utf-8")
    if not render_allowed(svg):
        print("바깥 참조가 있는 SVG라 그리지 않는다", file=sys.stderr)
        return 4
    if hasattr(signal, "SIGALRM"):
        signal.alarm(RENDER_ALARM_S)  # 기본 동작(프로세스 종료). 그리기가 GIL을 쥔 C 코드라 다른 방법으로는 못 끊는다
    _render(svg, Path(args.out), args.size)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Unlimited-SVG 작업자")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--download", metavar="MODEL_DIR")
    mode.add_argument("--image", metavar="IN.png")
    mode.add_argument("--render", metavar="IN.svg")
    p.add_argument("--code-only", action="store_true")
    # 앱이 `--model DIR`을 모든 호출에 붙이므로 --render·--download에서는 받고 버린다.
    p.add_argument("--model")
    p.add_argument("--out")
    p.add_argument("--timeout-s", type=int, default=600)
    p.add_argument("--size", type=int, default=2048)
    args = p.parse_args(argv)
    if args.code_only and not args.download:
        raise SystemExit("--code-only는 --download와 함께만 쓴다")
    try:
        if args.download:
            _download(args.download, args.code_only)
            return 0
        if args.image:
            return _image_mode(args)
        return _render_mode(args)
    except Exception as e:  # 그 밖의 실패는 끝 코드 1
        print(f"{type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
