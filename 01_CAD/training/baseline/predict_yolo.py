#!/usr/bin/env python3
"""YOLO 기준선 예측을 평가기가 읽는 파일 형식으로 쓴다. 이 폴더에서만 ultralytics(AGPL-3.0)를 쓴다."""
import argparse
import json
import sys
from pathlib import Path


def load_files(data: Path) -> dict[str, str]:
    path = data / "files.json"
    if not path.is_file():
        sys.exit(f"[ERROR] files.json 없음: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def list_test_images(data: Path, pattern: str) -> list[Path]:
    images = sorted(p for p in data.glob(pattern) if p.is_file())
    if not images:
        sys.exit(f"[ERROR] 테스트 이미지 없음: {data}/{pattern}")
    return images


def manifest_path(image: Path, data: Path, files: dict[str, str]) -> str:
    key = image.relative_to(data).as_posix()
    if key not in files:
        sys.exit(f"[ERROR] files.json에 없는 이미지: {key}")
    return files[key]


def xyxy_to_xywh(x1: float, y1: float, x2: float, y2: float) -> list[float] | None:
    w, h = x2 - x1, y2 - y1
    return [x1, y1, w, h] if w > 0 and h > 0 else None


def prepare_out(out: Path) -> None:
    if out.exists():
        sys.exit(f"[ERROR] 이미 있는 출력 파일: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)


def chunks(items: list[Path], size: int):
    for i in range(0, len(items), size):
        yield items[i:i + size]


def check_count(results, chunk: list[Path]) -> None:
    # 결과 수가 다르면 뒤 이미지의 매니페스트 path가 한 칸씩 밀린다
    if len(results) != len(chunk):
        raise RuntimeError(f"predict가 이미지 {len(chunk)}장에 결과 {len(results)}개를 돌려줌, 묶음 첫 이미지: {chunk[0]}")


def predict_cls(args) -> int:
    from ultralytics import YOLO

    data, out = Path(args.data), Path(args.out)
    files = load_files(data)
    images = list_test_images(data, "test/*/*")
    keys = [manifest_path(p, data, files) for p in images]
    prepare_out(out)
    model = YOLO(args.weights)
    n_lines = 0
    with open(out, "w", encoding="utf-8") as f:
        for chunk in chunks(images, args.batch):
            results = model.predict([str(p) for p in chunk], imgsz=args.imgsz, verbose=False)
            check_count(results, chunk)
            for result in results:
                top = [[model.names[int(i)], float(c)]
                       for i, c in zip(result.probs.top5, result.probs.top5conf.tolist())]
                f.write(json.dumps({"path": keys[n_lines], "top": top}, ensure_ascii=False) + "\n")
                n_lines += 1
    print(f"images={len(images)} lines={n_lines}")
    return 0


def predict_det(args) -> int:
    from ultralytics import YOLO

    data, out = Path(args.data), Path(args.out)
    files = load_files(data)
    images = list_test_images(data, "images/test/*")
    keys = [manifest_path(p, data, files) for p in images]
    prepare_out(out)
    model = YOLO(args.weights)
    preds, dropped, n_img = [], 0, 0
    for chunk in chunks(images, args.batch):
        results = model.predict([str(p) for p in chunk], imgsz=args.imgsz, conf=args.conf, iou=args.iou,
                                max_det=args.max_det, verbose=False)
        check_count(results, chunk)
        for result in results:
            b = result.boxes
            for xyxy, score, cls in zip(b.xyxy.tolist(), b.conf.tolist(), b.cls.tolist()):
                bbox = xyxy_to_xywh(*xyxy)
                if bbox is None:
                    dropped += 1
                    continue
                preds.append({"file_name": keys[n_img], "category": model.names[int(cls)],
                              "bbox": bbox, "score": float(score)})
            n_img += 1
    out.write_text(json.dumps(preds, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"images={n_img} boxes={len(preds)} dropped={dropped}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="YOLO 기준선 예측 내보내기")
    sub = ap.add_subparsers(dest="task", required=True)
    for name, func, imgsz, batch in (("cls", predict_cls, 224, 64), ("det", predict_det, 640, 16)):
        p = sub.add_parser(name)
        p.add_argument("--weights", required=True)
        p.add_argument("--data", required=True, help="evalkit.export_yolo가 만든 폴더")
        p.add_argument("--out", required=True)
        p.add_argument("--imgsz", type=int, default=imgsz)
        p.add_argument("--batch", type=int, default=batch)
        if name == "det":
            p.add_argument("--conf", type=float, default=0.001)
            p.add_argument("--iou", type=float, default=0.5)
            p.add_argument("--max-det", type=int, default=300)
        p.set_defaults(func=func)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
