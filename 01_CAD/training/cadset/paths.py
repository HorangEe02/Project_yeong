import os
from pathlib import Path

COCO_REL = Path("labels") / "synth_regions.coco.json"  # 합성 도면 영역 라벨, 데이터 루트 기준


def data_root() -> Path:
    env = os.environ.get("CAD_DATA_ROOT")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "datasets"
