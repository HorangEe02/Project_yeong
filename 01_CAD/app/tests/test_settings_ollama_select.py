"""_auto_select_ollama_model: 설치된 이름에 꼬리표가 붙어도 선호 모델을 알아본다."""

from types import SimpleNamespace

import pytest

from config.settings import _auto_select_ollama_model

GB = 1024 ** 3


def _fake_ollama(monkeypatch, names):
    """RAM을 32GB로 고정하고 Ollama 설치 목록을 정한다. names가 None이면 연결 실패."""
    monkeypatch.setattr("psutil.virtual_memory", lambda: SimpleNamespace(total=32 * GB))

    def fake_get(url, **kwargs):
        if names is None:
            raise ConnectionError("ollama down")
        return SimpleNamespace(
            status_code=200,
            json=lambda: {"models": [{"name": n} for n in names]},
        )

    monkeypatch.setattr("httpx.get", fake_get)


@pytest.mark.parametrize(
    "installed, expected",
    [
        # 이 PC의 실제 목록: 꼬리표가 붙은 9b만 있다. 짧은 이름이 먼저다
        (
            ["bge-m3:latest", "qwen3.5:9b-axokotl-64k", "qwen3.5:9b-q4_K_M", "qwen3.5:0.8b"],
            "qwen3.5:9b-q4_K_M",
        ),
        # 정확히 같은 이름이 꼬리표 붙은 이름보다 먼저다
        (["qwen3.5:9b-q4_K_M", "qwen3.5:9b"], "qwen3.5:9b"),
        # 선호 순서는 그대로다(gemma4:12b가 qwen3.5:9b보다 앞)
        (["qwen3.5:9b-q4_K_M", "gemma4:12b-it-qat"], "gemma4:12b-it-qat"),
    ],
)
def test_installed_model_is_recognised(monkeypatch, installed, expected):
    _fake_ollama(monkeypatch, installed)
    assert _auto_select_ollama_model() == expected


@pytest.mark.parametrize(
    "installed",
    [
        None,  # Ollama에 닿지 못함
        ["bge-m3:latest", "qwen3.5:0.8b", "qwen3.5:90b"],  # 선호 모델 없음. 90b는 9b가 아니다
    ],
)
def test_falls_back_to_ram_default(monkeypatch, installed):
    _fake_ollama(monkeypatch, installed)
    assert _auto_select_ollama_model() == "qwen3.5:4b"
