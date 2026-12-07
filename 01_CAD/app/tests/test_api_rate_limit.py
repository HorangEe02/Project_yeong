"""
요청 수 제한(rate limit) 시험.

조회(GET·HEAD)와 계산이 드는 요청(POST·PUT·DELETE)을 따로 센다. 웹 화면 하나가 썸네일을
15장씩 받으므로, 둘을 한 한도에 같이 세면 화면을 몇 번 옮기는 것만으로 제한에 걸린다.
"""

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

WEB_ORIGIN = "http://localhost:3000"
WRITE_LIMIT = 3
READ_LIMIT = 30


@pytest.fixture
def client(monkeypatch):
    from app.api import main
    from app.api.dependencies import get_pipeline

    pipeline = MagicMock()
    pipeline.search_by_text.return_value = []
    pipeline.get_record.return_value = None  # BOM 조회가 404로 끝나 LLM까지 가지 않는다
    main.app.dependency_overrides[get_pipeline] = lambda: pipeline
    monkeypatch.setattr(main, "API_RATE_LIMIT_RPM", WRITE_LIMIT)
    monkeypatch.setattr(main, "API_READ_RATE_LIMIT_RPM", READ_LIMIT)
    main._rate_limit_store.clear()
    yield TestClient(main.app)
    main._rate_limit_store.clear()
    main.app.dependency_overrides.clear()


def _search(client, **kwargs):
    return client.post("/api/v1/drawings/search/text", json={"query": "shaft", "top_k": 5}, **kwargs)


def test_get_has_its_own_higher_limit(client):
    """조회는 계산 요청의 한도를 넘겨도 되고, 조회 한도를 넘으면 막힌다."""
    codes = [client.get("/api/v1/health").status_code for _ in range(READ_LIMIT + 1)]
    assert codes == [200] * READ_LIMIT + [429]


def test_post_is_limited(client):
    """계산이 드는 요청은 제한을 넘으면 429다."""
    codes = [_search(client).status_code for _ in range(WRITE_LIMIT + 1)]
    assert codes == [200] * WRITE_LIMIT + [429]


def test_gets_do_not_use_up_the_post_budget(client):
    """조회를 많이 한 뒤에도 검색은 제한 횟수만큼 된다."""
    for _ in range(20):
        client.get("/api/v1/health")
    codes = [_search(client).status_code for _ in range(WRITE_LIMIT)]
    assert codes == [200] * WRITE_LIMIT


def test_posts_do_not_use_up_the_get_budget(client):
    """검색이 막힌 뒤에도 조회는 된다. 막힌 화면이 목록과 썸네일까지 잃지 않는다."""
    for _ in range(WRITE_LIMIT + 1):
        _search(client)
    assert client.get("/api/v1/health").status_code == 200


def test_get_that_calls_the_llm_uses_the_post_budget(client):
    """LLM을 부르는 조회(use_llm)는 조회 한도가 아니라 계산 요청 한도로 센다."""
    codes = [client.get("/api/v1/drawings/x/bom?use_llm=true").status_code for _ in range(WRITE_LIMIT + 1)]
    assert codes == [404] * WRITE_LIMIT + [429]
    assert client.get("/api/v1/drawings/x/bom").status_code == 404  # use_llm 없는 조회는 조회 한도


def test_head_counts_as_get(client):
    """HEAD는 GET과 같은 한도를 쓴다."""
    for _ in range(READ_LIMIT):
        client.get("/api/v1/health")
    assert client.head("/api/v1/health").status_code == 429


def test_preflight_is_not_counted(client):
    """브라우저가 JSON POST 앞에 보내는 사전 요청(OPTIONS)은 어느 쪽에도 세지 않는다."""
    preflight = {"Origin": WEB_ORIGIN, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
    for _ in range(READ_LIMIT + 5):
        assert client.options("/api/v1/drawings/search/text", headers=preflight).status_code == 200
    codes = [_search(client).status_code for _ in range(WRITE_LIMIT)]
    assert codes == [200] * WRITE_LIMIT
    assert client.get("/api/v1/health").status_code == 200


def test_429_reaches_the_web_app(client):
    """막힌 응답에도 CORS 헤더가 붙어야 화면이 서버의 안내문을 읽는다. 없으면 브라우저는 'Failed to fetch'만 보여 준다."""
    for _ in range(WRITE_LIMIT):
        _search(client)
    blocked = _search(client, headers={"Origin": WEB_ORIGIN})
    assert blocked.status_code == 429
    assert blocked.headers.get("access-control-allow-origin") == WEB_ORIGIN
    assert "요청이 너무 많습니다" in blocked.json()["detail"]
