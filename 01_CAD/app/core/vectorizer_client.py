"""
SVG 변환 워커 호출.

앱은 모델을 직접 올리지 않는다. 별도 워커(보통 WSL 안의 vectorize.py)를 인자 목록으로, 셸 없이 부른다.
워커의 표준 출력·오류는 해석하지 않는다(wsl.exe 자체 글은 인코딩이 달라 깨진다). 결과는 result.json으로만 읽는다.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path, PureWindowsPath

_WSL_NAMES = {"wsl", "wsl.exe"}


def to_worker_path(path: Path, cmd: list[str]) -> str:
    """cmd가 wsl이면 윈도 경로를 /mnt/<드라이브>/... 로 바꾸고, 아니면 절대 경로 문자열을 돌려준다."""
    if cmd and PureWindowsPath(cmd[0]).name.lower() in _WSL_NAMES:
        win = PureWindowsPath(Path(path).resolve())
        drive = win.drive
        if len(drive) != 2 or drive[1] != ":":  # UNC 같은 경로는 /mnt 아래에 없다
            raise ValueError(f"WSL로 넘길 수 없는 경로: {path}")
        return "/".join(["/mnt", drive[0].lower(), *win.parts[1:]])
    return str(Path(path).resolve())


def _run(args: list[str], timeout: int) -> int | None:
    """셸 없이 부르고 종료 코드를 돌려준다. 시간 초과면 None."""
    try:
        return subprocess.run(args, shell=False, timeout=timeout, capture_output=True).returncode
    except subprocess.TimeoutExpired:
        return None


def run_vectorizer(cmd: list[str], image: Path, out_dir: Path, timeout_s: int = 600, grace_s: int = 30) -> dict:
    """사진 한 장을 SVG로 바꾸게 하고 out_dir/result.json을 dict로 돌려준다. 실패는 {"ok": False, "error": ...}."""
    if not cmd:
        raise ValueError("cmd가 비어 있다")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    result_path = out_dir / "result.json"
    result_path.unlink(missing_ok=True)  # 이전 실행의 결과를 이번 것으로 착각하지 않게 한다
    args = [*cmd, "--image", to_worker_path(image, cmd), "--out", to_worker_path(out_dir, cmd),
            "--timeout-s", str(timeout_s)]
    try:
        code = _run(args, timeout_s + grace_s)  # 워커가 timeout_s를 스스로 지키므로 앱 쪽은 grace_s만큼 더 기다린다
    except OSError as e:
        return {"ok": False, "error": f"워커를 시작하지 못했다: {e}"}
    if code is None:
        return {"ok": False, "error": "timeout"}
    try:
        return json.loads(result_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"ok": False, "error": f"result.json이 없다 (종료 코드 {code})"}
    except (OSError, ValueError) as e:
        return {"ok": False, "error": f"result.json을 읽지 못했다: {e}"}


def render_svg(cmd: list[str], svg: Path, png: Path, size: int = 2048, timeout_s: int = 120) -> bool:
    """워커에게 SVG를 PNG로 그리게 한다. 종료 코드 0이고 PNG가 있을 때만 True."""
    if not cmd:
        raise ValueError("cmd가 비어 있다")
    png = Path(png)
    png.parent.mkdir(parents=True, exist_ok=True)
    args = [*cmd, "--render", to_worker_path(svg, cmd), "--out", to_worker_path(png, cmd), "--size", str(size)]
    try:
        code = _run(args, timeout_s)
    except OSError:
        return False
    return code == 0 and png.exists()
