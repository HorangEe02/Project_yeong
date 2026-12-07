"""
요청 수 제한(rate limit) 시험.

조회(GET)는 세지 않는다. 웹 화면 하나가 썸네일을 15장씩 받으므로, 조회까지 세면
화면을 몇 번 옮기는 것만으로 제한에 걸린다. 계산이 드는 요청(POST·PUT·DELETE)만 센다.
"""

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

WEB_ORIGIN = "http://localhost:3000"


@pytest.fixture
def client(monkeypatch):
    from app.api import main
    from app.api.dependencies import get_pipeline

    pipeline = MagicMock()
    pipeline.search_by_text.return_value = []
    main.app.dependency_overrides[get_pipeline] = lambda: pipeline
    monkeypatch.setattr(main, "API_RATE_LIMIT_RPM", 3)
    main._rate_limit_store.clear()
    yield TestClient(main.app)
    main._rate_limit_store.clear()
    main.app.dependency_overrides.clear()


def _search(client, **kwargs):
    return client.post("/api/v1/drawings/search/text", json={"query": "shaft", "top_k": 5}, **kwargs)


def test_get_is_not_counted(client):
    """조회는 제한(3회)을 넘겨도 막히지 않는다."""
    codes = [client.get("/api/v1/health").status_code for _ in range(20)]
    assert codes == [200] * 20


def test_post_is_limited(client):
    """계산이 드는 요청은 제한을 넘으면 429다."""
    codes = [_search(client).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_gets_do_not_use_up_the_post_budget(client):
    """조회를 많이 한 뒤에도 검색은 제한 횟수만큼 된다."""
    for _ in range(20):
        client.get("/api/v1/health")
    codes = [_search(client).status_code for _ in range(3)]
    assert codes == [200, 200, 200]


def test_preflight_does_not_use_up_the_post_budget(client):
    """브라우저가 JSON POST 앞에 보내는 사전 요청(OPTIONS)은 세지 않는다."""
    preflight = {"Origin": WEB_ORIGIN, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
    for _ in range(20):
        assert client.options("/api/v1/drawings/search/text", headers=preflight).status_code == 200
    codes = [_search(client).status_code for _ in range(3)]
    assert codes == [200, 200, 200]


def test_429_reaches_the_web_app(client):
    """막힌 응답에도 CORS 헤더가 붙어야 화면이 서버의 안내문을 읽는다. 없으면 브라우저는 'Failed to fetch'만 보여 준다."""
    for _ in range(3):
        _search(client)
    blocked = _search(client, headers={"Origin": WEB_ORIGIN})
    assert blocked.status_code == 429
    assert blocked.headers.get("access-control-allow-origin") == WEB_ORIGIN
    assert "요청이 너무 많습니다" in blocked.json()["detail"]
