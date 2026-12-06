"""E2E 확인 스크립트(scripts/e2e_check.py)의 R7 판정 논리. 파이프라인·저장소·모델을 쓰지 않는다."""

from scripts.e2e_check import judge_latency, median_after_warmup


def _runs(seconds: list[float], score: float) -> list[dict]:
    return [
        {"query": f"q{i}", "seconds": s, "results": [["a", score], ["b", score / 2]]}
        for i, s in enumerate(seconds)
    ]


def test_median_drops_first_query_as_warmup():
    assert median_after_warmup([30.0, 1.0, 2.0, 3.0]) == 2.0


def test_same_scores_on_any_query_fails_without_times():
    on = _runs([5.0] + [0.5] * 9, score=0.9)
    off = _runs([5.0] + [0.1] * 9, score=0.4)
    off[3]["results"] = on[3]["results"]

    verdict = judge_latency(on, off)

    assert verdict["status"] == "FAIL"
    assert verdict["same_score_queries"] == ["q3"]
    assert "on_median_s" not in verdict


def test_on_median_over_threshold_fails_with_times():
    on = _runs([9.0] + [2.5] * 9, score=0.9)
    off = _runs([9.0] + [0.2] * 9, score=0.4)

    verdict = judge_latency(on, off, threshold=2.0)

    assert verdict["status"] == "FAIL"
    assert "R7 문턱 초과" in verdict["reason"]
    assert verdict["exceeded"] is True
    assert verdict["on_median_s"] == 2.5
    assert verdict["off_median_s"] == 0.2
    assert verdict["threshold_s"] == 2.0


def test_reranker_ran_and_fast_passes():
    on = _runs([9.0] + [1.2] * 9, score=0.9)
    off = _runs([9.0] + [0.2] * 9, score=0.4)

    verdict = judge_latency(on, off)

    assert verdict["status"] == "PASS"
    assert verdict["exceeded"] is False
    assert verdict["on_median_s"] == 1.2
    assert verdict["threshold_s"] == 2.0
    assert len(verdict["on_seconds"]) == 10
