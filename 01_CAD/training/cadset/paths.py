import os
from pathlib import Path


def data_root() -> Path:
    env = os.environ.get("CAD_DATA_ROOT")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "datasets"
