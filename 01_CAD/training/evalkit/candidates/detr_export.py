"""미세조정한 DETR 계열 탐지기를 후처리(decode)까지 넣은 ONNX로 내보내고, onnxruntime 결과가 torch와 맞는지 확인한다."""
import argparse
import hashlib
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import torch

from evalkit.candidates.detr_finetune import decode
from evalkit.onnx_detect import INPUT_SIZE
from evalkit.runs import use_utf8_stdout

INPUTS = ["images", "orig_target_sizes"]
OUTPUTS = ["labels", "boxes", "scores"]
SCORE_TOL = 1e-3
BOX_TOL = 0.5


class Deploy(torch.nn.Module):
    """images (N, 3, 640, 640) RGB 0~1, orig_target_sizes (N, 2) (W, H) → labels, boxes(xyxy 원본 픽셀), scores."""

    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, images, orig_target_sizes):
        out = self.model(pixel_values=images)
        return decode(out.logits, out.pred_boxes, orig_target_sizes, self.model.config.num_queries)


def _parity(want: list[np.ndarray], got: list[np.ndarray]) -> tuple[float, float]:
    """(순위별 점수 차 최대, 뚜렷한 항목마다 가장 가까운 짝의 상자 차 중 최대). 점수가 붙은 이웃 순위는
    torch와 onnxruntime에서 자리가 바뀔 수 있어 상자는 순위가 아니라 (라벨, 점수)가 맞는 짝과 견준다."""
    (tl, tb, ts), (ol, ob, os_) = want, got
    score_diff = float(np.abs(np.sort(ts, axis=1) - np.sort(os_, axis=1)).max())
    box_diff = 0.0
    for b in range(len(ts)):
        for i in np.flatnonzero(ts[b] > ts[b, -1] + SCORE_TOL):
            same = (ol[b] == tl[b, i]) & (np.abs(os_[b] - ts[b, i]) <= SCORE_TOL)
            d = float(np.abs(ob[b][same] - tb[b, i]).max(axis=1).min()) if same.any() else float("inf")
            box_diff = max(box_diff, d)
    return score_diff, box_diff


def _run_meta(model_dir: Path) -> dict:
    path = model_dir.parent / "run.json"
    run = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return {"model_id": run.get("model_id"), "revision": run.get("revision"), "trained_on": run.get("source"),
            "subset_digest": run.get("subset_digest")}


def export(model_dir: Path, out_dir: Path, *, opset: int = 17) -> dict:
    import onnx
    import onnxruntime
    from transformers import AutoModelForObjectDetection

    model_dir, out_dir = Path(model_dir), Path(out_dir)
    model = AutoModelForObjectDetection.from_pretrained(model_dir).eval()
    deploy = Deploy(model).eval()
    x = torch.rand(2, 3, INPUT_SIZE, INPUT_SIZE, generator=torch.Generator().manual_seed(0))
    sizes = torch.tensor([[2000, 1414], [1414, 2000]], dtype=torch.int64)

    out_dir.mkdir(parents=True, exist_ok=True)
    onnx_path, sidecar = out_dir / "detector.onnx", out_dir / "detector.json"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", torch.jit.TracerWarning)
        warnings.filterwarnings("ignore", message="Constant folding - Only steps=1 can be constant folded", category=UserWarning)
        torch.onnx.export(deploy, (x, sizes), str(onnx_path), opset_version=opset, input_names=INPUTS,
                          output_names=OUTPUTS, dynamic_axes={k: {0: "N"} for k in INPUTS + OUTPUTS})
    graph = onnx.load(str(onnx_path))
    for o in graph.graph.output:  # k가 파이썬 정수여도 추적기는 TopK 뒤의 Q 축을 기호 차원으로 남긴다
        o.type.tensor_type.shape.dim[1].dim_value = model.config.num_queries
    onnx.save(graph, str(onnx_path))

    with torch.no_grad():
        want = [t.numpy() for t in deploy(x, sizes)]
    session = onnxruntime.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    got = session.run(OUTPUTS, {"images": x.numpy(), "orig_target_sizes": sizes.numpy()})
    del session  # Windows에서 열린 세션이 파일을 잡고 있으면 지우지 못한다
    score_diff, box_diff = _parity(want, got)
    if not (score_diff <= SCORE_TOL and box_diff <= BOX_TOL):
        onnx_path.unlink()
        sidecar.unlink(missing_ok=True)
        raise RuntimeError(f"onnxruntime 결과가 torch와 다름: 점수 차 {score_diff:.2e}, 상자 차 {box_diff:.3f}px")

    digest = hashlib.sha256(onnx_path.read_bytes()).hexdigest()
    id2label = model.config.id2label
    meta = {"format": 1, "classes": [id2label[k] for k in sorted(id2label, key=int)],
            "input_size": [INPUT_SIZE, INPUT_SIZE], "resize": "stretch", "mean": None, "std": None,
            "inputs": INPUTS, "outputs": OUTPUTS, "num_queries": model.config.num_queries, "opset": opset,
            "onnx_sha256": digest, **_run_meta(model_dir)}
    sidecar.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"onnx": str(onnx_path), "sidecar": str(sidecar), "onnx_sha256": digest,
            "max_score_diff": score_diff, "max_box_diff": box_diff}


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="미세조정한 탐지기를 후처리까지 넣은 ONNX로 내보낸다")
    ap.add_argument("--model-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)

    if args.out.exists() and any(args.out.iterdir()) and not args.overwrite:
        print(f"비어 있지 않음: {args.out} (덮어쓰려면 --overwrite)", file=sys.stderr)
        return 1
    try:
        res = export(args.model_dir, args.out)
    except RuntimeError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"{res['onnx']}: 점수 차 최대 {res['max_score_diff']:.2e}, 상자 차 최대 {res['max_box_diff']:.3f}px")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
