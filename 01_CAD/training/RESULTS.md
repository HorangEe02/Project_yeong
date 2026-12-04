# 학습 파이프라인 결과 기록

## 환경 (2026-12-04)

- Python 3.12.10. Smart App Control이 uv가 만든 venv의 python.exe를 차단해, python.org 3.12 설치본으로 표준 venv(`01_CAD/.venv`)를 만들어 사용한다.
- ezdxf 핀 문제: 앱의 `ezdxf>=0.19.0,<1.0.0`을 만족하는 배포본이 없다(0.19 미만(0.18.1이 최신) 또는 1.0 이상만 존재). 임시 요구사항 사본에서만 `>=0.18.0,<1.0.0`으로 바꿔 0.18.1을 설치했다. `01_CAD/app/requirements.txt`는 그대로다.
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
| pillow | 10.4.0 |
| pypdfium2 | 5.15.2 |
| matplotlib | 3.11.2 |
| httpx | 0.27.2 |
| kaggle | 2.2.5 |
| CUDA (`torch.cuda.is_available()`) | True (CUDA 12.4) |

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

- 17개 전부 `cv2` 없음(일부러 설치하지 않은 패키지): test_classifier 5, test_detector 4, test_security 8.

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

### 합성 도면 (`synth`, 2026-12-04)

- 명령: `cd 01_CAD/training && ../.venv/Scripts/python -m cadset.synth.generate --per-family 200 --seed 0`
- 합성 세트는 이 명령 그대로로 정의된다. 표본의 seed가 `seed + 전체 순번`이라 `--per-family`를 바꾸면 늘어난 표본만이 아니라 모든 표본이 바뀐다.
- 13개 부품 유형 × 200 = PNG 2,600장(281 MB), DXF 2,600개(112 MB), 영역 라벨 `labels/synth_regions.coco.json`.

### 매니페스트 (2026-12-04)

- 명령: `cd 01_CAD/training && ../.venv/Scripts/python -m cadset.build_manifest`. 오류 없이 6,795행을 썼다(`datasets/manifest.csv`, sha256 `f03f734a…436bfe`).
- 분할은 묶음 단위다. 매뉴얼은 identifier 30개가 24/3/3으로, 합성은 유형별로 160/20/20으로 나뉘었다. 두 분할에 걸친 묶음은 0개다.

| 출처 | train | val | test | 합계 | 라이선스 |
|---|---|---|---|---|---|
| archive_tm | 3,308 | 493 | 394 | 4,195 | PD |
| synth | 2,080 | 260 | 260 | 2,600 | own |
| **합계** | **5,388** | **753** | **654** | **6,795** | |

| 카테고리 | 합계 | train | val | test |
|---|---|---|---|---|
| brackets | 400 | 320 | 40 | 40 |
| clutches_couplings | 200 | 160 | 20 | 20 |
| covers | 200 | 160 | 20 | 20 |
| flanges | 400 | 320 | 40 | 40 |
| gears | 200 | 160 | 20 | 20 |
| housings | 200 | 160 | 20 | 20 |
| pulleys | 200 | 160 | 20 | 20 |
| shafts | 400 | 320 | 40 | 40 |
| valves | 400 | 320 | 40 | 40 |
| (라벨 없음) | 4,195 | 3,308 | 493 | 394 |

건너뛴 출처:

- `uspto`: 보류. 사용자가 2026-12-04에 주간 tar를 지금은 받을 수 없다고 해서 제외하고 진행했다. 수집기는 가짜 데이터로만 검증됐고 실제 파일로는 돌려 보지 못했다. tar가 생기면 `python -m cadset.sources.uspto --tar <파일>` 뒤에 매니페스트를 다시 만든다.
- `kaggle_2d`, `kaggle_airbag`: 보류. 이 PC에 Kaggle 인증이 없어 데이터셋 주소와 라이선스를 확인하지 못했다. Kaggle에 접속하는 두 함수는 실행해 본 적이 없다.

카테고리 21개 중 이미지가 있는 것은 9개이고 전부 합성 도면이다. train이 50장 미만인 카테고리는 이 9개 중에는 없다. 나머지 12개는 0장이다: USPTO에서만 오는 11개(bearings, brakes, fasteners, pipes, pistons, powertrain, suspension, tires, vehicle_accessories, vehicle_coupling, wheels)와 Kaggle에서 오는 airbag_module.

디스크 사용량: `datasets/` 전체 2.2 GB. 원본 PDF 487 MB, 매뉴얼 쪽 PNG 1.39 GB, 합성 PNG 281 MB, 합성 DXF 112 MB. USPTO tar는 없다.

### 다음 계획으로 넘기는 것 (2026-12-04)

브랜치 전체 검토와 그 수정(`bb8d599..ec1cbfe`)까지 끝난 상태다. `training` 테스트는 364개가 통과하고, 수정 뒤에 다시 만든 매니페스트의 sha256은 위와 같다.

- 계획 2가 기준선을 기록하기 전에 매니페스트 sha256을 고정한다. USPTO나 Kaggle 행이 나중에 들어와도 매뉴얼과 합성 행의 분할은 그대로다. 같은 출처·같은 라벨에 묶음을 더하면 그 층의 분할은 바뀐다.
- 합성 도면의 표제란에는 부품 유형 이름이 찍혀 있고, 단품 도면의 부품표에는 무작위 품명이 들어간다. 합성 도면으로 분류를 평가할 때(계획 2·3·5)는 `labels/synth_regions.coco.json`의 `title_block`과 `parts_table` 영역을 가린다. USPTO가 들어오기 전의 분류 수치에는 "합성 데이터만"이라고 적는다.
- 표제란의 `scale`은 항상 "1:1"이다. 텍스트 채널(계획 5)이 기대면 안 된다.
- 매뉴얼 페이지에는 글만 있는 쪽, 사진, 선으로 그린 도면이 섞여 있고 라벨이 없다(계획 3).
- 합성 DXF는 레이어가 SHEET(테두리·표제란·부품표), PART, DIM으로 나뉜다. 구조 그래프(계획 6)는 SHEET를 뺀다. 영역 라벨의 COCO 분류 번호는 1부터다(계획 4).
- USPTO tar가 생기면 실제 파일로 확인할 것: 외부 DTD에만 정의된 XML 엔티티, Pillow의 TIFF 디코딩, tar 끝 표시(0 블록 둘), 문서 번호와 분류 기호의 자릿수. 그때 함께 정할 것: 잘린 tar일 때의 종료 코드, `meta/uspto.jsonl` 마지막 줄이 끊겼을 때의 재개, 특허마다 메타를 다시 읽는 비용, UTF-8이 아닌 메타 파일.
- Kaggle 인증이 생기면 메타데이터 원문을 먼저 출력해 라이선스 표기와 크기를 확인한다(내려받기 전에 사용자 확인). 출처 하나에 데이터셋 주소는 하나다. 받은 파일의 이미지 모드를 보고, 투명색이 있는 팔레트 PNG가 있으면 축소 전 변환을 RGBA로 바꾼다. `kaggle_airbag`은 CC-BY-4.0이라 결과를 공개하는 곳에 출처 표기를 넣는다(계획 7).
- 계획 7: ezdxf를 올리면 `pytest.ini`의 경고 필터를 지운다. 앱의 `ezdxf>=0.19.0,<1.0.0` 고정에 맞는 릴리스가 없다. 이 PC에서는 Smart App Control이 grpcio를 막아 chromadb를 import할 수 없다(사용자 결정 필요).
- 매니페스트를 다시 만들려면 데이터 패키지(ezdxf, matplotlib, httpx, pypdfium2)가 설치된 환경이어야 한다. 읽기만 하는 쪽(`cadset.manifest`)은 필요 없다.
