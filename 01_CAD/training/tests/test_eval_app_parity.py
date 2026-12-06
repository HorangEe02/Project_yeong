"""앱 수락 검사(evalkit.app_parity)의 판정과 종료 코드. 실제 모델·데이터는 읽지 않는다."""
import numpy as np

from evalkit import app_parity


def test_parity_reports_failure(tmp_path, monkeypatch):
    rng = np.random.default_rng(0)
    ref = rng.normal(size=(5, 8)).astype(np.float32)
    far = ref + rng.normal(scale=0.5, size=ref.shape).astype(np.float32)

    same = app_parity.compare_cosine("text", ref.copy(), ref)
    assert same["ok"] is True and same["n"] == 5 and same["threshold"] == 0.999
    bad = app_parity.compare_cosine("image", far, ref)
    assert bad["ok"] is False and bad["value"] < 0.999
    assert set(bad) == {"name", "ok", "value", "threshold", "n"}

    monkeypatch.setattr(app_parity, "CHECKS", {
        "image": lambda app: app_parity.compare_cosine("image", far, ref),
        "text": lambda app: app_parity.compare_cosine("text", ref.copy(), ref),
    })
    assert app_parity.main(["--app", str(tmp_path), "--checks", "text"]) == 0
    assert app_parity.main(["--app", str(tmp_path), "--checks", "image", "text"]) == 1
