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

## 데이터 (계획 1)

### Archive.org 미 육군 기술 매뉴얼 (`archive_tm`, 2026-12-04)

- 명령: `cd 01_CAD/training && ../.venv/Scripts/python -m cadset.sources.archive_tm`. 실제 실행은 격리 모드(`-I`)에서 같은 `main()`을 불렀다. 목록은 `cadset/sources/archive_tm_items.txt`.
- 30건 중 30건을 받았고 경고는 없었다. PDF 487.4 MB(`raw/archive_tm`), 쪽 PNG 4,195장 1.39 GB(`images/archive_tm`).
- PNG는 전부 회색조이고 긴 변이 2,000px다. 200쪽을 넘는 매뉴얼은 균등 간격으로 200쪽만 뽑았다(8건이 상한에 걸림).
- 30건 모두 archive.org 메타데이터의 creator가 War Department 또는 Department of the Army다. 항목별 표기는 목록 파일의 주석에 있다.
- 표본 3쪽을 열어 확인했다: 부품 목록 표, 사진이 든 본문, 분해도와 부품표. 쪽을 거르지 않았으므로 본문·사진 쪽이 섞여 있고 라벨은 없다.

| identifier | 쪽 |
|---|---|
| TM9-1750K | 65 |
| TM9-1731K | 70 |
| TM9-2013 | 84 |
| TM9-1729C | 122 |
| TM9-1827B | 152 |
| TM9-1735C | 97 |
| TM9-1750 | 117 |
| TM9-1840A | 141 |
| TM9-2012 | 110 |
| TM9-1527_201211 | 56 |
| TM9-1015-211-34 | 107 |
| TM9-1729A | 189 |
| TM9-1731B | 200 |
| TM9-1751 | 200 |
| TM9-1225 | 31 |
| TM9-1270 | 56 |
| TM9-1320 | 183 |
| TM9-1803B | 148 |
| TM9-1575 | 200 |
| TechnicalManualTm9-803OperationMaintenanceMbGpw | 200 |
| TM9-1750G | 200 |
| TM9-1325 | 200 |
| TM_9-2320-208-20P | 156 |
| TM_9-2320-208-34P | 180 |
| 1942TM91235 | 107 |
| Tm9-1710HalfTrackOrdMaintenancePowerTrain | 192 |
| Tm9-1710cOrdnanceMaintenanceChassisAndBodyForHalf-trackVehicles | 200 |
| 1942TM9-1275 | 97 |
| TM9-803-G-503 | 200 |
| TM9-1826A | 135 |
| **합계** | **4,195** |
