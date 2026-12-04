# 학습 파이프라인 결과 기록

## 환경 (2026-12-04)

- Python 3.12.10. Smart App Control이 uv가 만든 venv의 python.exe를 차단해, python.org 3.12 설치본으로 표준 venv(`01_CAD/.venv`)를 만들어 사용한다.
- ezdxf 핀 문제: 앱의 `ezdxf>=0.19.0,<1.0.0`을 만족하는 배포본이 없다(0.18 이하 또는 1.0 이상만 존재). 임시 요구사항 사본에서만 `>=0.18.0,<1.0.0`으로 바꿔 0.18.1을 설치했다. `01_CAD/app/requirements.txt`는 그대로다.
- Smart App Control이 `grpc/_cython/cygrpc.cp312-win_amd64.pyd`를 차단한다. 그래서 이 PC에서는 `chromadb`를 import할 수 없고, 이를 쓰는 테스트는 수집되지 않는다. 계획 1에는 영향 없음. 벡터DB를 쓰는 계획 전에 사용자 결정이 필요하다.
- ultralytics, paddlepaddle, paddleocr는 뒤 계획에서 다루므로 설치하지 않았다(`uv pip list`에 없음). 이 때문에 opencv(`cv2`)도 없다.

설치된 버전:

| 패키지 | 버전 |
|---|---|
| torch | 2.5.1+cu124 |
| torchvision | 0.20.1+cu124 |
| torch-geometric | 2.8.1 |
| numpy | 1.26.4 |
| ezdxf | 0.18.1 |
| chromadb | 1.5.9 (설치만 됨, import 불가) |
| grpcio | 1.86.0 (cygrpc 차단) |

## 테스트 기준선 (v5.6)

날짜: 2026-12-04. 위치: `01_CAD/app`.

**(a) 명령 그대로**: `../.venv/Scripts/python -m pytest -q 2>&1 | tail -5`
→ `5 errors during collection`으로 중단(실행된 테스트 0건).

**(b) 수집 오류를 넘기고 실행**: `../.venv/Scripts/python -m pytest -q --continue-on-collection-errors 2>&1 | tail -15`
→ **통과 393 / 실패 17 / 오류 21** (오류 21 = 수집 오류 5 + test_api 설정 오류 16)

수집 오류 5개 모듈의 원인:

- `tests/test_ocr.py`, `tests/test_ocr_batch.py`, `tests/test_pipeline.py`: `No module named 'cv2'` — 일부러 설치하지 않은 패키지(paddleocr/ultralytics 계열이 끌어오는 opencv) 때문.
- `tests/test_reranker.py`, `tests/test_vector_store.py`: `DLL load failed while importing cygrpc` — Windows 응용 프로그램 제어 정책 차단(grpc → chromadb).

실패 17개의 원인(묶음):

- 17 중 `cv2` 없음 → 일부러 설치하지 않은 패키지: test_classifier 5, test_detector 4, test_security 8.
- 실제 실패는 실행된 테스트에서는 없음.

오류 16개(test_api.py, fixture 설정):

- `app.api.main`에 `get_pipeline` 속성이 없다는 AttributeError. 테스트가 패치하는 이름이 `app/api/main.py`에 없다 → 코드와 테스트 불일치(실제 실패, 환경 탓 아님). 고치지 않았다.

실패와 오류는 기준선으로 기록만 했고 고치지 않았다.
