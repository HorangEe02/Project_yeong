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

## 측정값 (모델 선택용)

날짜: 2026-12-04~05. 위치: `01_CAD/training`. 아래 표는 `../.venv/Scripts/python -m evalkit.runs`의 출력 그대로이고, 기록 파일은 `results/runs/`에 있다. 지표 열의 값은 `점추정 [95% 구간 하한, 상한]`이다.

| 날짜 | 과제 | 출처 | 모델 | 지표 | n | 비고 | 기록 |
|---|---|---|---|---|---|---|---|
| 2026-12-05 | classification | synth | YOLOv8s-cls (Ultralytics, 기준선 전용) | top1 1.000 [1.000, 1.000]; top5 1.000 [1.000, 1.000] | 260 | 합성 데이터만, 표제란·부품표 가림. ultralytics 8.4.226, 앱 학습 스크립트 기본값, 12 에폭에서 조기 종료(patience 10, 최고 2 에폭), workers 8. 천장값: 검증 Top-1이 2 에폭부터 1.000이라 모델 간 비교에는 쓸 수 없다 | yolov8s-cls__synth |
| 2026-12-05 | detection | synth | YOLOv8s (Ultralytics, 기준선 전용) | map50 1.000 [1.000, 1.000]; ap50_title_block 1.000 [1.000, 1.000]; ap50_dimension_area 1.000 [1.000, 1.000]; ap50_parts_table 1.000 [1.000, 1.000] | 260 | 합성 데이터만. ultralytics 8.4.226, 앱 학습 스크립트 기본값, 50 에폭에서 조기 종료(patience 15, 최고 35 에폭), workers 8. 예측은 conf 0.001, NMS IoU 0.5, max_det 300. 천장값: 표제란·부품표·치수 영역이 틀마다 같은 자리에 있어 모델 간 비교에는 쓸 수 없다 | yolov8s-det__synth |
| 2026-12-04 | retrieval | synth | OpenCLIP ViT-L-14 (datacomp_xl_s13b_b90k) | p_at_5 1.000 [1.000, 1.000]; ap_at_10 1.000 [1.000, 1.000] | 260 | 합성 데이터만, 표제란·부품표 가림. 천장값: 유형 13개가 형상만으로 갈려 유형 단위 P@10도 1.000(행을 섞은 대조는 P@5 0.125). 모델 간 비교에는 쓸 수 없다 | openclip-vit-l-14__synth |

### 이 수치를 읽는 법

세 수치는 모두 천장값이다. 전부 합성 도면만으로 쟀고, 합성 도면은 부품 유형 13개가 치수만 바뀌는 틀 13개다. 그래서 이 표로는 모델을 가릴 수 없다. 계획 3·4에서 후보 모델을 이 표와 비교해도 차이가 나오지 않는다.

- 옛 수치(v5.6 문서의 Recall, P@5)와 비교하지 않는다. 지표 정의와 데이터가 다르다.
- 합성 수치는 실제 도면보다 쉽게 나온다. 카테고리도 21개 중 9개뿐이다.
- 검색이 1.000인 것이 누출이나 평가기 오류가 아닌지 확인했다.
  - 가린 test 도면 3장(shaft, flange_coupling, valve_body)을 열어 봤다. 표제란과 부품표가 흰색이고 유형 이름이 남은 글자는 없다. 남는 글자는 치수와 풍선 번호다.
  - 같은 임베딩의 행을 섞으면 P@5가 0.125 [0.108, 0.144]로 무작위 수준(약 0.12)이 된다.
  - 유형 단위로 채점해도 P@5와 P@10이 1.000이다. 코사인 평균은 같은 유형 0.943, 같은 카테고리의 다른 유형 0.858, 다른 카테고리 0.809다. 질의별 여유(10번째 같은 유형과 가장 가까운 다른 카테고리의 차)는 최소 0.003, 중앙값 0.065다.
- 기어 도면에는 "m 4  z 20" 같은 주기가 그려진다. 표제란도 부품표도 아니어서 가리지 않는다.
- 탐지가 1.000인 것은 영역 배치 때문이다. 라이브러리가 val 분할로 낸 값도 mAP50 1.0, mAP50-95 1.0이었다. 평가기는 가짜 예측으로 따로 확인했다: 정답과 같은 상자 1.000, 예측 없음 0.000, 절반을 옆으로 민 상자 0.253 [0.225, 0.295].
- 지금 데이터 안에도 포화되지 않는 분할이 있다. 유형이 둘인 카테고리 넷(brackets, flanges, shafts, valves)에서 질의와 같은 유형을 인덱스에서 빼면 OpenCLIP의 P@5는 0.480이다(질의 160, 무작위 약 0.083). 유형별로는 valve 1.00, adapter 0.88, flange 0.87, valve_body 0.62, shaft 0.44, shaft_assembly 0.03, bracket 0.00, bracket_mount 0.00. 기록 파일로 남기지 않은 참고 계산이고, 이 분할을 평가기에 넣을지는 정하지 않았다.
- 위의 대조·참고 수치(행을 섞은 대조, 유형 단위 P@5·P@10, 코사인 평균과 여유, 가짜 예측으로 본 탐지 값, 유형을 뺀 분할의 P@5와 유형별 값)는 한 번 돌려 본 확인이고, 그 코드는 저장소에 없다. 지금 브랜치만으로는 다시 낼 수 없다.

### 지표 정의

- 검색의 질의는 한 출처의 test 행이고, 인덱스는 같은 출처의 나머지(train·val) 라벨 있는 행이다. 같은 카테고리면 관련 있다고 본다. 관련 행이 하나도 없는 질의는 빼고 그 수를 기록한다.
- 순위는 코사인 유사도 내림차순이고, 동점은 인덱스 순서(path 오름차순)다.
- P@5 = 상위 5건 중 관련 건수 ÷ 5. AP@10 = Σ(k≤10) P@k·rel_k ÷ min(R, 10)이고 mAP@10은 질의 평균이다. nDCG@10은 관련 여부만 쓰고, RR@10은 상위 10건 안 첫 관련 순위의 역수다.
- 분류의 Top-1, Top-5는 test 이미지마다 0 또는 1이다.
- 탐지의 AP50: 이미지와 클래스별로 예측을 점수 내림차순으로 보면서, 아직 짝이 없는 정답 중 IoU가 가장 큰 것과 IoU 0.5 이상이면 맞은 것으로 센다. 정답 하나에는 예측 하나만 붙는다. 정밀도-재현율 곡선은 전 구간 보간으로 넓이를 구한다. mAP50은 정답이 있는 클래스의 평균이다.
- 구간은 부트스트랩 백분위 2.5~97.5다. 질의나 이미지를 2,000번 다시 뽑고(탐지는 이미지 1,000번) seed는 0이다.
- 구간은 질의(이미지)가 서로 독립이라고 보고 구한다. 실제로는 합성 질의가 거의 같은 도면 20장씩 13묶음(유형)이고 텍스트 질의는 한국어·영어 짝이라, 구간과 짝 차이의 구간이 데이터가 받쳐 주는 것보다 좁게 나온다. 1.000에서 폭이 0인 구간은 확실하다는 뜻이 아니다.
- 두 기록의 비교(`evalkit.runs.compare_runs`)는 부분집합 다이제스트와 id가 같을 때만 된다. 탐지에는 짝 비교가 없다.

### 고정값

- 매니페스트 sha256 `f03f734a6335e01f883f708ae9ba3ecf761acc96a15678c358a028895d436bfe` (6,795행).
- 합성 부분집합 다이제스트 `8dfb75bd75de118c…` (라벨 있는 synth 행 2,600개, 세 기록 공통).
- 부분집합 다이제스트는 path, split, category만 해시한다. 이미지 내용과 영역 상자는 들어가지 않아서, 같은 id로 합성 이미지나 영역 라벨 파일을 다시 만들어도 다이제스트는 그대로다.
- test는 260장(유형마다 20장), 검색 인덱스는 2,340장이다.
- `training` 테스트는 523개가 통과한다(`../.venv/Scripts/python -m pytest`, 경고 없음, 2026-12-05).

### 보류

- 텍스트 기준선(multilingual-e5-small, 그리고 ms-marco-MiniLM-L-6-v2 리랭커를 더한 것): USPTO 행이 없어 재지 않았다. `python -m evalkit.textgold --name e5-small__uspto`는 "보류: uspto 행이 없다"를 출력하고 2로 끝난다. 두 모델은 내려받지 않았다.
- USPTO와 Kaggle 출처의 검색·분류 측정: 데이터가 없다.
- YOLO 분류 기준선은 합성 9개 카테고리로만 학습했다. USPTO가 들어오면 합친 데이터로 다시 학습해 다른 이름(예: `yolov8s-cls-all__synth`)으로 기록한다.

### 텍스트 정답셋

- `evalkit/data/ground_truth_v6.json`에 질의 128개가 있다. 의도 64개를 한국어와 영어로 한 번씩 썼고, 카테고리 14개에 언어마다 4~5개씩이다.
- 질의는 부품을 기능·형상·쓰임으로 설명하고, 자기 카테고리의 이름 단어는 쓰지 않는다(대소문자를 무시한 부분 문자열 검사).
- 손으로 썼고 IPC 분류 범위를 보고 라벨을 붙였다. 실제 특허 제목·초록과 대조한 적은 없다. USPTO 데이터가 들어오면 질의마다 관련 문서가 실제로 있는지부터 본다.
- 두 언어가 같은 의도의 짝이라 `_ko`와 `_en` 수치의 차이를 바로 읽을 수 있다. 대신 전체 질의의 구간은 짝을 독립으로 취급해 조금 좁게 나온다. 짝은 의도 기준이고 파일 안 위치가 정확히 64칸씩 맞지는 않는다.

### 쓴 패키지와 가중치

- 주 환경(`01_CAD/.venv`): open-clip-torch 2.32.0, sentence-transformers 2.7.0(모델은 쓰지 않음), PyYAML 6.0.4, torch 2.5.1+cu124, numpy 1.26.4. 계획 2는 open-clip-torch와 sentence-transformers를 새로 설치할 것으로 적었지만, 둘 다 계획 1의 환경 구성 때 이미 들어와 있어서 설치한 것이 없다.
- OpenCLIP 가중치: `ViT-L-14` / `datacomp_xl_s13b_b90k`. Hugging Face에서 받았고 사용자 캐시에 있다(약 1.6 GB).
- 기준선 환경(`01_CAD/.venv-yolo`, 4.8 GB, git 무시): torch 2.5.1+cu124, torchvision 0.20.1+cu124, numpy 2.5.4, ultralytics 8.4.226, opencv-python 5.1.0.95. ultralytics의 의존성으로 polars 2.2.0, matplotlib 3.11.2, ultralytics-platform 0.1.132, ultralytics-thop 2.2.5, requests, httpx 등 26개가 함께 들어왔다.
- YOLO 시작 가중치: `yolov8s-cls.pt`(12.9 MB), `yolov8s.pt`(22.6 MB). Ultralytics의 GitHub 릴리스(v8.4.0)에서 받았다. 글꼴 `Arial.ttf`(0.8 MB)도 받았다. AMP 확인용 가중치는 받지 않았다.
- YOLO 학습: 앱의 `scripts/train_yolo_cls.py`와 `train_yolo_det.py`를 고치지 않고 기본값으로 돌렸다. 분류는 12 에폭(조기 종료, 최고 2 에폭), 탐지는 50 에폭(조기 종료, 최고 35 에폭)이고 둘 다 `--workers` 8이다. 걸린 시간은 분류 5분, 탐지 16분이다(RTX 4090 Laptop).
- ultralytics는 주 환경에 없고, 앱 코드는 그대로다.

### 다음 계획으로 넘기는 것 (계획 2, 2026-12-05)

- 새 모델은 임베딩 npz나 예측 파일만 내면 같은 명령으로 잰다.
  - 검색: `evalkit.retrieval.save_embeddings`로 쓴 npz → `python -m evalkit.retrieval --emb FILE --source synth --name <모델>__synth --model "<이름>"`
  - 분류: 한 줄에 `{"path", "top": [[카테고리, 확률], …]}`인 JSONL → `python -m evalkit.classification --pred FILE --source synth --name … --model …`
  - 탐지: `{"file_name", "category", "bbox": [x, y, w, h], "score"}` 목록 JSON(원본 이미지 픽셀) → `python -m evalkit.detection --pred FILE --source synth --name … --model …`
  - 텍스트: `python -m evalkit.textgold --name … [--rerank]`. 다른 임베더는 `evaluate_text`에 질의·문서 임베딩 함수를 넘긴다.
  - 공통 옵션은 `--notes`, `--overwrite`, `--runs-dir`다. 기록 이름은 `<모델>__<출처>`로 쓴다.
  - 입력에 NaN이나 inf가 있거나, 분류·탐지에 잴 대상(test 행, 정답 상자)이 없으면 수치를 내지 않고 오류로 멈춘다.
- 채택은 `evalkit.runs.compare_runs(a, b, 지표)`가 내는 차이의 구간으로 판단한다. 탐지는 짝 비교가 없으니 두 탐지기 각자의 구간을 본다.
- 분류와 검색에 쓰는 이미지는 `evalkit.regions.load_eval_image`로 읽는다. 합성 도면은 표제란과 부품표가 가려져 나온다. 학습 데이터를 만들 때도 같다(`evalkit.export_yolo`가 그렇게 한다).
- 계획 3을 시작하기 전에 정할 것: 지금의 합성 벤치마크는 기준선이 이미 1.000이라 모델을 고르는 데 쓸 수 없다. 길은 셋이다. USPTO나 Kaggle 데이터를 기다린다. 위에 적은 "유형을 뺀 분할"을 검색 평가기에 넣는다. 합성 생성기를 어렵게 만든다(유형 안 변형을 늘리거나 같은 카테고리의 유형을 늘린다).
- 기준선 환경과 산출물의 위치: `01_CAD/.venv-yolo`, 그리고 데이터 루트 아래 `derived/yolo_cls`(166 MB), `derived/yolo_det`(291 MB), `derived/yolo_runs`(104 MB, 가중치·로그·예측 파일), `eval/emb/openclip-vit-l-14__synth.npz`. 전부 git이 무시한다.
- ultralytics를 다시 돌릴 때는 `YOLO_CONFIG_DIR`을 `derived/yolo_runs/config`로 두고 `YOLO_AUTOINSTALL=false`, `PYTHONUTF8=1`을 건다. 설정 파일에서 `sync`는 False이고 `datasets_dir`, `weights_dir`, `runs_dir`은 `derived/yolo_runs` 아래로 바꿔 두었다. 기본값은 저장소 옆 폴더를 가리킨다.
- 주 환경의 pytest는 `pytest.ini`가 이미 `-q`를 건다. 명령에 `-q`를 또 붙이면 "N passed" 줄이 사라진다.
