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
| 2026-12-05 | classification | synth | OpenCLIP ViT-L-14 (datacomp_xl_s13b_b90k) + kNN(k=10) | top1 1.000 [1.000, 1.000]; top5 1.000 [1.000, 1.000] | 260 | 합성 데이터만, 표제란·부품표 가림. 얼린 임베딩 위 kNN 투표(이웃은 train·val) | openclip-vit-l-14-knn10__synth |
| 2026-12-05 | classification | synth | OpenCLIP ViT-L-14 (datacomp_xl_s13b_b90k) + 선형 헤드 | top1 1.000 [1.000, 1.000]; top5 1.000 [1.000, 1.000] | 260 | 합성 데이터만, 표제란·부품표 가림. 얼린 임베딩 위 로지스틱 회귀(train 학습, val로 C 선택) | openclip-vit-l-14-linear__synth |
| 2026-12-05 | classification | synth | YOLOv8s-cls (Ultralytics, 기준선 전용) | top1 1.000 [1.000, 1.000]; top5 1.000 [1.000, 1.000] | 260 | 합성 데이터만, 표제란·부품표 가림. ultralytics 8.4.226, 앱 학습 스크립트 기본값, 12 에폭에서 조기 종료(patience 10, 최고 2 에폭), workers 8. 천장값: 검증 Top-1이 2 에폭부터 1.000이라 모델 간 비교에는 쓸 수 없다 | yolov8s-cls__synth |
| 2026-12-05 | detection | synth | YOLOv8s (Ultralytics, 기준선 전용) | map50 1.000 [1.000, 1.000]; ap50_title_block 1.000 [1.000, 1.000]; ap50_dimension_area 1.000 [1.000, 1.000]; ap50_parts_table 1.000 [1.000, 1.000] | 260 | 합성 데이터만. ultralytics 8.4.226, 앱 학습 스크립트 기본값, 50 에폭에서 조기 종료(patience 15, 최고 35 에폭), workers 8. 예측은 conf 0.001, NMS IoU 0.5, max_det 300. 천장값: 표제란·부품표·치수 영역이 틀마다 같은 자리에 있어 모델 간 비교에는 쓸 수 없다 | yolov8s-det__synth |
| 2026-12-05 | detection | synth_layout | D-FINE S (ustc-community/dfine-small-coco, ONNX Runtime) | map 1.000 [1.000, 1.000]; map50 1.000 [1.000, 1.000]; ap_title_block 1.000 [1.000, 1.000]; ap_dimension_area 1.000 [1.000, 1.000]; ap_parts_table 1.000 [1.000, 1.000]; ap50_title_block 1.000 [1.000, 1.000]; ap50_dimension_area 1.000 [1.000, 1.000]; ap50_parts_table 1.000 [1.000, 1.000] | 240 | synth_layout train 1,920장으로 미세조정(재시도 설정). 23 에폭에서 조기 종료(patience 10), 최고 에폭 12(0부터 셈). 배치 8, lr 5e-5(백본 1e-5), AMP 없음. ONNX sha256 240a53e7. 예측은 min_score 0.001, max_det 100, NMS 없음 | dfine-s-r2__synth_layout |
| 2026-12-05 | detection | synth_layout | D-FINE S (ustc-community/dfine-small-coco, ONNX Runtime) | map 0.991 [0.986, 0.995]; map50 0.991 [0.986, 0.995]; ap_title_block 1.000 [1.000, 1.000]; ap_dimension_area 0.973 [0.958, 0.988]; ap_parts_table 0.999 [0.996, 1.000]; ap50_title_block 1.000 [1.000, 1.000]; ap50_dimension_area 0.973 [0.958, 0.988]; ap50_parts_table 0.999 [0.996, 1.000] | 240 | synth_layout train 1,920장으로 미세조정. 18 에폭에서 조기 종료(patience 10), 최고 에폭 7(0부터 셈). 배치 8, lr 1e-4(백본 1e-5), AMP 없음. ONNX sha256 01d0e8ac. 예측은 min_score 0.001, max_det 100, NMS 없음 | dfine-s__synth_layout |
| 2026-12-05 | detection | synth_layout | 위치 사전분포 (이미지를 보지 않음) | map 0.097 [0.089, 0.109]; map50 0.235 [0.214, 0.259]; ap_title_block 0.239 [0.218, 0.267]; ap_dimension_area 0.015 [0.012, 0.020]; ap_parts_table 0.038 [0.029, 0.051]; ap50_title_block 0.505 [0.455, 0.565]; ap50_dimension_area 0.074 [0.061, 0.094]; ap50_parts_table 0.125 [0.097, 0.163] | 240 | 학습 분할 상자 위치만 사용 | prior__synth_layout |
| 2026-12-05 | detection | synth_layout | YOLOv8s (Ultralytics, 기준선 전용) | map 0.623 [0.582, 0.666]; map50 0.718 [0.676, 0.760]; ap_title_block 0.609 [0.557, 0.662]; ap_dimension_area 0.538 [0.475, 0.600]; ap_parts_table 0.723 [0.659, 0.786]; ap50_title_block 0.756 [0.701, 0.808]; ap50_dimension_area 0.573 [0.515, 0.637]; ap50_parts_table 0.827 [0.766, 0.884] | 240 | 옛 합성 세트로만 학습한 가중치 | yolov8s-det-oldfit__synth_layout |
| 2026-12-05 | detection | synth_layout | YOLOv8s (Ultralytics, 기준선 전용) | map 1.000 [0.999, 1.000]; map50 1.000 [1.000, 1.000]; ap_title_block 1.000 [1.000, 1.000]; ap_dimension_area 0.999 [0.998, 1.000]; ap_parts_table 0.999 [0.998, 1.000]; ap50_title_block 1.000 [1.000, 1.000]; ap50_dimension_area 1.000 [1.000, 1.000]; ap50_parts_table 1.000 [1.000, 1.000] | 240 | 새 세트로 재학습, 앱 스크립트 기본값 | yolov8s-det__synth_layout |
| 2026-12-05 | detection | synth_layout_ood | D-FINE S (ustc-community/dfine-small-coco, ONNX Runtime) | map 0.891 [0.865, 0.914]; map50 0.929 [0.910, 0.946]; ap_title_block 0.891 [0.865, 0.916]; ap_dimension_area 1.000 [1.000, 1.000]; ap_parts_table 0.780 [0.723, 0.832]; ap50_title_block 0.951 [0.934, 0.967]; ap50_dimension_area 1.000 [1.000, 1.000]; ap50_parts_table 0.835 [0.786, 0.880] | 400 | synth_layout train 1,920장으로 미세조정(재시도 설정). 23 에폭에서 조기 종료(patience 10), 최고 에폭 12(0부터 셈). 배치 8, lr 5e-5(백본 1e-5), AMP 없음. ONNX sha256 240a53e7. 예측은 min_score 0.001, max_det 100, NMS 없음 | dfine-s-r2__synth_layout_ood |
| 2026-12-05 | detection | synth_layout_ood | D-FINE S (ustc-community/dfine-small-coco, ONNX Runtime) | map 0.850 [0.825, 0.875]; map50 0.876 [0.856, 0.896]; ap_title_block 0.881 [0.850, 0.912]; ap_dimension_area 0.962 [0.949, 0.975]; ap_parts_table 0.708 [0.646, 0.759]; ap50_title_block 0.945 [0.924, 0.964]; ap50_dimension_area 0.963 [0.950, 0.976]; ap50_parts_table 0.722 [0.662, 0.774] | 400 | synth_layout train 1,920장으로 미세조정. 18 에폭에서 조기 종료(patience 10), 최고 에폭 7(0부터 셈). 배치 8, lr 1e-4(백본 1e-5), AMP 없음. ONNX sha256 01d0e8ac. 예측은 min_score 0.001, max_det 100, NMS 없음 | dfine-s__synth_layout_ood |
| 2026-12-05 | detection | synth_layout_ood | 위치 사전분포 (이미지를 보지 않음) | map 0.002 [0.001, 0.002]; map50 0.008 [0.006, 0.011]; ap_title_block 0.000 [0.000, 0.000]; ap_dimension_area 0.003 [0.003, 0.005]; ap_parts_table 0.001 [0.000, 0.003]; ap50_title_block 0.000 [0.000, 0.000]; ap50_dimension_area 0.019 [0.015, 0.025]; ap50_parts_table 0.005 [0.001, 0.012] | 400 | 학습 분할 상자 위치만 사용 | prior__synth_layout_ood |
| 2026-12-05 | detection | synth_layout_ood | YOLOv8s (Ultralytics, 기준선 전용) | map 0.304 [0.276, 0.335]; map50 0.396 [0.364, 0.431]; ap_title_block 0.152 [0.123, 0.184]; ap_dimension_area 0.454 [0.405, 0.506]; ap_parts_table 0.306 [0.243, 0.371]; ap50_title_block 0.308 [0.258, 0.358]; ap50_dimension_area 0.468 [0.418, 0.520]; ap50_parts_table 0.411 [0.338, 0.490] | 400 | 옛 합성 세트로만 학습한 가중치 | yolov8s-det-oldfit__synth_layout_ood |
| 2026-12-05 | detection | synth_layout_ood | YOLOv8s (Ultralytics, 기준선 전용) | map 0.876 [0.859, 0.893]; map50 0.900 [0.883, 0.917]; ap_title_block 0.682 [0.642, 0.721]; ap_dimension_area 0.999 [0.998, 1.000]; ap_parts_table 0.946 [0.917, 0.972]; ap50_title_block 0.735 [0.693, 0.777]; ap50_dimension_area 1.000 [1.000, 1.000]; ap50_parts_table 0.964 [0.935, 0.988] | 400 | 새 세트로 재학습, 앱 스크립트 기본값 | yolov8s-det__synth_layout_ood |
| 2026-12-05 | retrieval (유형 제외) | synth | DINOv3 ViT-B/16 (lvd1689m) @224 | p_at_5 0.253 [0.000, 0.505]; ap_at_10 0.218 [0.000, 0.436] | 160 | 합성 데이터만, 표제란·부품표 가림, 유형 제외 분할 | dinov3-vitb16-224__synth-lfo |
| 2026-12-05 | retrieval (유형 제외) | synth | DINOv3 ViT-B/16 (lvd1689m) @448 | p_at_5 0.374 [0.000, 0.748]; ap_at_10 0.353 [0.000, 0.705] | 160 | 합성 데이터만, 표제란·부품표 가림, 유형 제외 분할 | dinov3-vitb16-448__synth-lfo |
| 2026-12-05 | retrieval (유형 제외) | synth | DINOv3 ViT-L/16 (lvd1689m) @224 | p_at_5 0.391 [0.010, 0.773]; ap_at_10 0.360 [0.004, 0.716] | 160 | 합성 데이터만, 표제란·부품표 가림, 유형 제외 분할 | dinov3-vitl16-224__synth-lfo |
| 2026-12-05 | retrieval (유형 제외) | synth | DINOv3 ViT-L/16 (lvd1689m) @448 | p_at_5 0.439 [0.000, 0.878]; ap_at_10 0.417 [0.000, 0.834] | 160 | 합성 데이터만, 표제란·부품표 가림, 유형 제외 분할 | dinov3-vitl16-448__synth-lfo |
| 2026-12-05 | retrieval (유형 제외) | synth | OpenCLIP ViT-L-14 (datacomp_xl_s13b_b90k) | p_at_5 0.480 [0.117, 0.843]; ap_at_10 0.438 [0.093, 0.783] | 160 | 합성 데이터만, 표제란·부품표 가림, 유형 제외 분할 | openclip-vit-l-14__synth-lfo |
| 2026-12-04 | retrieval | synth | OpenCLIP ViT-L-14 (datacomp_xl_s13b_b90k) | p_at_5 1.000 [1.000, 1.000]; ap_at_10 1.000 [1.000, 1.000] | 260 | 합성 데이터만, 표제란·부품표 가림. 천장값: 유형 13개가 형상만으로 갈려 유형 단위 P@10도 1.000(행을 섞은 대조는 P@5 0.125). 모델 간 비교에는 쓸 수 없다 | openclip-vit-l-14__synth |
| 2026-12-05 | retrieval | synth | DINOv3 ViT-L/16 (lvd1689m) @224 | p_at_5 1.000 [1.000, 1.000]; ap_at_10 1.000 [1.000, 1.000] | 260 | 합성 데이터만, 표제란·부품표 가림. 후보 기록(채택 안 함). 천장값이라 모델 간 비교에는 쓸 수 없다 | dinov3-vitl16-224__synth |

### 이 수치를 읽는 법

출처가 `synth`인 표준 분할의 수치(분류 셋, 탐지, 표준 검색 둘)는 모두 천장값이다. 전부 합성 도면만으로 쟀고, 합성 도면은 부품 유형 13개가 치수만 바뀌는 틀 13개다. 그래서 이 행들로는 모델을 가릴 수 없다. `synth`에서 모델 사이에 차이가 나는 것은 `retrieval (유형 제외)` 행뿐이고, 그 내용은 아래 "이미지 인코더 선택" 절에 있다. 출처가 `synth_layout`과 `synth_layout_ood`인 탐지 행 열 개는 계획 4에서 더한 것이고 아래 "탐지기 선택" 절에서 읽는다.

- 옛 수치(v5.6 문서의 Recall, P@5)와 비교하지 않는다. 지표 정의와 데이터가 다르다.
- 합성 수치는 실제 도면보다 쉽게 나온다. 카테고리도 21개 중 9개뿐이다.
- 검색이 1.000인 것이 누출이나 평가기 오류가 아닌지 확인했다.
  - 가린 test 도면 3장(shaft, flange_coupling, valve_body)을 열어 봤다. 표제란과 부품표가 흰색이고 유형 이름이 남은 글자는 없다. 남는 글자는 치수와 풍선 번호다.
  - 같은 임베딩의 행을 섞으면 P@5가 0.125 [0.108, 0.144]로 무작위 수준(약 0.12)이 된다.
  - 유형 단위로 채점해도 P@5와 P@10이 1.000이다. 코사인 평균은 같은 유형 0.943, 같은 카테고리의 다른 유형 0.858, 다른 카테고리 0.809다. 질의별 여유(10번째 같은 유형과 가장 가까운 다른 카테고리의 차)는 최소 0.003, 중앙값 0.065다.
- 기어 도면에는 "m 4  z 20" 같은 주기가 그려진다. 표제란도 부품표도 아니어서 가리지 않는다.
- 탐지가 1.000인 것은 영역 배치 때문이다. 라이브러리가 val 분할로 낸 값도 mAP50 1.0, mAP50-95 1.0이었다. 평가기는 가짜 예측으로 따로 확인했다: 정답과 같은 상자 1.000, 예측 없음 0.000, 절반을 옆으로 민 상자 0.253 [0.225, 0.295].
- 지금 데이터 안에도 포화되지 않는 분할이 있다. 유형이 둘인 카테고리 넷(brackets, flanges, shafts, valves)에서 질의와 같은 유형을 인덱스에서 빼면 OpenCLIP의 P@5는 0.480이다(질의 160, 무작위 약 0.083). 계획 3에서 이 분할을 평가기에 넣었다(`--leave-family-out`). 기록은 `openclip-vit-l-14__synth-lfo`이고 유형별 값은 아래 "이미지 인코더 선택" 절의 표에 있다.
- 위의 대조·참고 수치(행을 섞은 대조, 유형 단위 P@5·P@10, 코사인 평균과 여유, 가짜 예측으로 본 탐지 값)는 한 번 돌려 본 확인이고, 그 코드는 저장소에 없다. 지금 브랜치만으로는 다시 낼 수 없다. 유형을 뺀 분할은 이제 명령으로 다시 낼 수 있다.

### 이미지 인코더 선택 (계획 3, 2026-12-05)

결론: 이미지 인코더는 OpenCLIP ViT-L-14를 유지한다. DINOv3는 네 구성 모두 유형 제외 분할에서 OpenCLIP을 넘지 못했다. B/16은 분명히 낮고, L/16은 낮게 나왔지만 구간이 0을 포함해 우열을 가릴 수 없다. 사용자가 2026-12-05에 "OpenCLIP 유지"로 정했다. DINOv3 기록은 후보로 남기고, 실제 도면 데이터가 생기면 같은 명령으로 다시 잰다.

**유형 제외 분할.** 질의는 synth의 test 행이고, 색인(train·val)에서 질의와 같은 유형(`raw_label`)의 행을 뺀다. 같은 카테고리면 관련 있다고 보므로, 같은 카테고리의 다른 유형을 찾아야 맞는다. 유형이 둘인 카테고리 넷(brackets, flanges, shafts, valves)의 유형 8개, 질의 160개만 잰다. 유형이 하나뿐인 카테고리 다섯의 질의 100개는 관련 행이 없어 빠진다. 우연 수준의 P@5는 0.083이다. 기록의 `config`에 있는 `n_queries` 260과 `n_categories` 9는 빠진 질의까지 센 값이고, 잰 질의 수는 표의 n(160)이다.

**구간.** 유형 제외 기록의 구간과 두 기록의 차이 구간은 카테고리 4개를 다시 뽑는 부트스트랩이다(2,000번, seed 0). 질의 160개는 거의 같은 도면 20장씩 8묶음이라 질의를 독립으로 보면 구간이 지나치게 좁다. 다만 카테고리가 4개뿐이라 이것도 거친 근사이고, 실제보다 좁게 나오는 쪽으로 틀린다. 두 모델이 모두 0점인 카테고리가 둘이면 차이의 하한은 0에서 더 올라가지 못한다.

**모델별·유형별 P@5.** 유형 열은 그 유형의 질의 20개 평균이다.

| 모델 | P@5 | mAP@10 | adapter | flange | bracket | bracket_mount | shaft | shaft_assembly | valve | valve_body |
|---|---|---|---|---|---|---|---|---|---|---|
| OpenCLIP ViT-L-14 (기준선) | 0.480 | 0.438 | 0.88 | 0.87 | 0.00 | 0.00 | 0.44 | 0.03 | 1.00 | 0.62 |
| DINOv3 B/16 @224 | 0.253 | 0.218 | 0.32 | 0.55 | 0.00 | 0.00 | 0.00 | 0.00 | 0.77 | 0.38 |
| DINOv3 B/16 @448 | 0.374 | 0.353 | 0.47 | 0.94 | 0.00 | 0.00 | 0.00 | 0.00 | 0.59 | 0.99 |
| DINOv3 L/16 @224 | 0.391 | 0.360 | 0.47 | 0.87 | 0.00 | 0.01 | 0.03 | 0.00 | 1.00 | 0.75 |
| DINOv3 L/16 @448 | 0.439 | 0.417 | 0.65 | 0.97 | 0.00 | 0.00 | 0.00 | 0.00 | 1.00 | 0.89 |

**DINOv3 구성.** 가중치는 `facebook/dinov3-vitb16-pretrain-lvd1689m`(리비전 `5931719e67bbdb9737e363e781fb0c67687896bc`)과 `facebook/dinov3-vitl16-pretrain-lvd1689m`(리비전 `ea8dc2863c51be0a264bab82070e3e8836b02d51`)이다. 백본은 얼렸고 학습하지 않았다. 임베딩은 CLS 토큰(`pooler_output`)을 L2 정규화한 것이다. 전처리는 모델의 공식 설정 그대로다: 정사각 리사이즈(자르지 않음, bilinear), ImageNet 평균·표준편차. 448은 같은 방식으로 448×448이다.

**선택 절차와 판정.** B/16 @224에서 출발해 두 비교만 규칙에 쓴다. 채택 조건은 P@5 차이 ≥ 0.02, 차이의 구간 하한 > 0, mAP@10 차이 ≥ 0이다. 아래는 `python -m evalkit.runs --compare A B [--metric ap_at_10]`의 출력이다.

① 해상도, B/16 @448 − B/16 @224:

```
dinov3-vitb16-448__synth-lfo - dinov3-vitb16-224__synth-lfo p_at_5: +0.1212 [+0.0000, +0.2425] (카테고리 단위)
카테고리별: brackets +0.0000 · flanges +0.2700 · shafts +0.0000 · valves +0.2150
dinov3-vitb16-448__synth-lfo - dinov3-vitb16-224__synth-lfo ap_at_10: +0.1349 [+0.0000, +0.2699] (카테고리 단위)
카테고리별: brackets +0.0000 · flanges +0.3145 · shafts +0.0000 · valves +0.2252
```

P@5가 0.121 오르지만 하한이 0이라 채택하지 않았다. 224를 유지한다. bracket·shaft 계열은 두 해상도 모두 0점이라 차이가 0이고, 그래서 하한이 0에서 올라가지 못한다.

② 크기, L/16 @224 − B/16 @224:

```
dinov3-vitl16-224__synth-lfo - dinov3-vitb16-224__synth-lfo p_at_5: +0.1388 [+0.0100, +0.2675] (카테고리 단위)
카테고리별: brackets +0.0050 · flanges +0.2350 · shafts +0.0150 · valves +0.3000
dinov3-vitl16-224__synth-lfo - dinov3-vitb16-224__synth-lfo ap_at_10: +0.1426 [+0.0044, +0.2808] (카테고리 단위)
카테고리별: brackets +0.0006 · flanges +0.2405 · shafts +0.0081 · valves +0.3210
```

세 조건을 모두 채워 L/16을 채택했다. 규칙이 고른 구성은 L/16 @224다. 다만 이 통과는 약하다. 카테고리가 4개라 "하한 > 0"은 사실상 네 카테고리의 차이가 모두 양수라는 뜻인데, brackets의 +0.005는 상위 5건 200칸 가운데 1건이고 shafts의 +0.015는 3건이다. 이 두 값이 0이었다면 ①처럼 떨어졌다.

규칙에 쓰지 않은 나머지 두 비교(L/16 @448 − L/16 @224, L/16 @448 − B/16 @448):

```
dinov3-vitl16-448__synth-lfo - dinov3-vitl16-224__synth-lfo p_at_5: +0.0475 [-0.0100, +0.1050] (카테고리 단위)
카테고리별: brackets -0.0050 · flanges +0.1400 · shafts -0.0150 · valves +0.0700
dinov3-vitl16-448__synth-lfo - dinov3-vitl16-224__synth-lfo ap_at_10: +0.0567 [-0.0044, +0.1184] (카테고리 단위)
카테고리별: brackets -0.0006 · flanges +0.1580 · shafts -0.0081 · valves +0.0775
dinov3-vitl16-448__synth-lfo - dinov3-vitb16-448__synth-lfo p_at_5: +0.0650 [+0.0000, +0.1300] (카테고리 단위)
카테고리별: brackets +0.0000 · flanges +0.1050 · shafts +0.0000 · valves +0.1550
dinov3-vitl16-448__synth-lfo - dinov3-vitb16-448__synth-lfo ap_at_10: +0.0644 [+0.0000, +0.1300] (카테고리 단위)
카테고리별: brackets +0.0000 · flanges +0.0841 · shafts +0.0000 · valves +0.1733
```

**기준선과 비교.** DINOv3 − OpenCLIP, 순서는 B/16 @224, B/16 @448, L/16 @224, L/16 @448이다.

```
dinov3-vitb16-224__synth-lfo - openclip-vit-l-14__synth-lfo p_at_5: -0.2275 [-0.3887, -0.0588] (카테고리 단위)
카테고리별: brackets +0.0000 · flanges -0.4400 · shafts -0.2350 · valves -0.2350
dinov3-vitb16-448__synth-lfo - openclip-vit-l-14__synth-lfo p_at_5: -0.1062 [-0.2025, -0.0100] (카테고리 단위)
카테고리별: brackets +0.0000 · flanges -0.1700 · shafts -0.2350 · valves -0.0200
dinov3-vitl16-224__synth-lfo - openclip-vit-l-14__synth-lfo p_at_5: -0.0887 [-0.2125, +0.0350] (카테고리 단위)
카테고리별: brackets +0.0050 · flanges -0.2050 · shafts -0.2200 · valves +0.0650
dinov3-vitl16-224__synth-lfo - openclip-vit-l-14__synth-lfo ap_at_10: -0.0777 [-0.1875, +0.0321] (카테고리 단위)
카테고리별: brackets +0.0006 · flanges -0.1975 · shafts -0.1775 · valves +0.0636
dinov3-vitl16-448__synth-lfo - openclip-vit-l-14__synth-lfo p_at_5: -0.0412 [-0.1762, +0.0850] (카테고리 단위)
카테고리별: brackets +0.0000 · flanges -0.0650 · shafts -0.2350 · valves +0.1350
dinov3-vitl16-448__synth-lfo - openclip-vit-l-14__synth-lfo ap_at_10: -0.0210 [-0.1393, +0.0960] (카테고리 단위)
카테고리별: brackets +0.0000 · flanges -0.0395 · shafts -0.1857 · valves +0.1411
```

- 규칙이 고른 L/16 @224는 P@5가 0.089 낮다. 구간이 0을 포함해서 이 시험으로는 우열을 가릴 수 없다. L/16 @448도 같다(0.041 낮음). B/16은 두 해상도 모두 구간이 0 아래에 있다.
- 차이는 shaft 계열에서 난다. OpenCLIP은 shaft 질의에서 0.44인데 DINOv3는 네 구성 모두 0.03 이하다. valve 계열은 DINOv3 L/16이 높다. bracket 계열은 모든 모델이 0.01 이하다.
- 이 차이에는 전처리 차이가 섞여 있다. 합성 도면은 2000×1414인데 OpenCLIP은 짧은 변을 맞춘 뒤 가운데를 잘라 좌우 약 29%를 버리고, DINOv3는 눌러서 넣는다. 따로 떼어 재지 않았다.
- 이 결과는 잠정이다. 합성 도면뿐이고 카테고리가 4개이며, 규칙으로 구성을 고른 바로 그 질의로 기준선과 비교했다. "같은 카테고리의 다른 틀을 찾는가"를 재는 시험이라 실제 도면에서의 순위를 말해 주지 않는다.
- 패치 평균 결합 풀링과 파인튜닝은 재지 않았다.

**표준 분할.** L/16 @224의 표준 분할은 P@5 1.000, mAP@10 1.000이다(`dinov3-vitl16-224__synth`). 나머지 세 구성도 한 번 재 보니 같았다(기록은 남기지 않았다). 천장값이다.

**분류 헤드 (OpenCLIP 임베딩 위).** YOLO 분류기 없이, 검색에 쓰는 임베딩만으로 분류가 되는지 봤다. 둘 다 얼린 임베딩을 쓴다.

- kNN: test 행마다 train·val 2,340행에서 코사인이 가장 가까운 10개의 카테고리를 투표한다. Top-1 1.000(`openclip-vit-l-14-knn10__synth`).
- 선형 헤드: scikit-learn `LogisticRegression`(max_iter 2000)을 train 2,080행으로 학습하고, C는 val 260행의 Top-1로 0.1, 1, 10, 100 중에서 고른다(같으면 작은 값). 고른 값은 C 100이고 val Top-1 1.000, test Top-1 1.000이다(`openclip-vit-l-14-linear__synth`). C별 val Top-1은 0.965, 0.996, 0.996, 1.000이다. 격자의 위쪽 끝이 뽑혔으니 어려운 데이터에서는 격자를 넓혀야 한다.
- 헤드 파일은 데이터 루트의 `models/cls_head/openclip-vit-l-14__synth9.npz`다(git 무시). 키는 `classes`(9개), `weight`(9×768), `bias`, `meta`이고 pickle을 쓰지 않는다. sha256 `4a53a39e4698fb1f8708966e8c6bbfc6569dbea7a9f968a174a39bfcb193d4da`.
- YOLOv8s-cls와의 Top-1 차이는 둘 다 0이다.

```
openclip-vit-l-14-knn10__synth - yolov8s-cls__synth top1: +0.0000 [+0.0000, +0.0000]
openclip-vit-l-14-linear__synth - yolov8s-cls__synth top1: +0.0000 [+0.0000, +0.0000]
```

- 셋 다 천장값이다. "임베딩 위 헤드가 이 데이터에서 YOLO만큼 맞힌다"까지만 말할 수 있고, 어느 쪽이 나은지는 말할 수 없다.
- 분류 기록의 `config.predictor`에 어떤 임베딩·방식·k 또는 C·헤드 sha256으로 낸 예측인지 적혀 있다. YOLO 기록에는 없다.

**OpenCLIP 임베딩 파일.** 선형 헤드는 인코더·해상도·가중치가 적힌 임베딩만 받는다. 그래서 기준선 추출기가 이 셋을 적게 고치고 2026-12-05에 다시 뽑았다. 값은 계획 2 때의 파일과 비트 단위로 같다. 앞서 낸 두 OpenCLIP 기록(`openclip-vit-l-14__synth`, `openclip-vit-l-14__synth-lfo`)은 그대로 두었다. 다시 내면 지표는 같고 `config`에 세 키가 더 붙는다.

### 탐지기 선택 (계획 4, 2026-12-05)

결론: 탐지기는 D-FINE S를 채택한다. 가중치는 재시도 설정으로 학습한 것이다(기록 `dfine-s-r2__synth_layout`, `dfine-s-r2__synth_layout_ood`, ONNX sha256 `240a53e7…`). 배치를 흔든 새 합성 세트 둘에서 YOLOv8s 기준선에 대한 비열등성 규칙을 통과했다. 첫 설정은 분포 밖 세트에서 통과하지 못했고, 계획이 미리 정해 둔 재시도 설정으로 한 번 바꿔서 통과했다. 분포 밖 통과는 여유까지 0.0016이 남은 좁은 통과다. 앱 코드는 고치지 않았다. 앱의 탐지기 교체는 계획 7이 한다.

이 결론을 쓸 때 같이 봐야 하는 것이 셋 있다.

- 판정은 합성 도면에서만 했다. 실제 매뉴얼 그림 24장에서는 부품 목록 표가 있는 3장을 하나도 잡지 못했다("실제 그림 육안 확인").
- val로 고른 운영 임계값 0.963은 처음 보는 배치에서 재현율을 0.73으로 떨어뜨린다("운영점").
- 판정을 두 번 했고, 다시 학습했을 때 같은 값이 나온다는 보장이 없다("한계").

**후보와 라이선스.** 조사한 후보 전체와 출처는 계획서(`2026-12-05_구현계획_4_탐지.md`)의 "후보 조사" 표에 있다. 아래는 요약이다.

| 후보 | 코드 | 가중치와 학습 데이터 | 판정 |
|---|---|---|---|
| D-FINE S | Apache-2.0 | 모델 카드에 apache-2.0, COCO. Hugging Face `ustc-community/dfine-small-coco`, 41.5 MB | 기본. 채택 |
| RT-DETRv2 R18 | Apache-2.0 | 모델 카드에 apache-2.0, COCO. Hugging Face `PekingU/rtdetr_v2_r18vd`, 80.9 MB | 대안. D-FINE S가 통과해서 내려받지 않았다 |
| DEIM S | Apache-2.0 | 가중치 라이선스 문구가 없고 Google Drive에만 있다 | 뺌 |
| DEIMv2, EdgeCrafter, YOLO-NAS | - | 비상업 조건 | 제외 |
| RF-DETR Nano/Small | Apache-2.0 | Apache-2.0. Objects365 의사 라벨 사전학습 이력이 있다 | 뒤로 미룸 |
| LW-DETR | Apache-2.0 | 모든 체크포인트가 Objects365 사전학습 | 뺌 |
| YOLOv9 / v10 이후 | GPL-3.0 / AGPL-3.0 | - | 제외 |

- 원문을 직접 연 것은 D-FINE의 LICENSE·모델 카드·파일 목록, RT-DETRv2의 모델 카드·파일 목록, DEIM의 README, DEIMv2의 라이선스 문구다. 나머지 칸은 조사 보고를 옮긴 것이고 원문을 다시 열지 않았다.
- D-FINE README는 Objects365로 학습하거나 사전학습한 체크포인트(`*_obj365`, `*_obj2coco`)가 그 데이터의 약관을 따를 수 있다고 적는다. Objects365 약관은 학술 목적만 허용한다. 그래서 COCO 전용 체크포인트만 썼다.
- 닫지 못한 것: COCO나 ImageNet 같은 학습 데이터의 약관이 가중치에 어디까지 미치는지는 법률 판단이다. 확인한 것은 "배포자가 가중치에 Apache-2.0을 명시했고, 비상업 조건이 붙은 데이터 이력이 문서에 없다"까지다.

**벤치마크를 바꾼 이유.** 옛 합성 세트 `synth`는 YOLO가 mAP50 1.000을 내고, 표제란 상자가 2,600장 모두 같은 자리에 있다. 이미지를 열지 않고 학습 분할의 상자 위치만으로 낸 예측(위치 사전분포)이 이 세트에서 mAP50 0.570을 낸다(표제란 1.000, 부품표 0.608, 치수 영역 0.101). `python -m evalkit.det_prior --train-source synth --test-source synth --out FILE` 뒤에 `python -m evalkit.detection --pred FILE --source synth --point`로 한 번 잰 값이고 기록은 남기지 않았다. 이 세트에서 표제란과 부품표를 맞히는 것은 위치를 외운 것과 구분되지 않는다. 그래서 표제란과 부품표의 자리, 양식, 용지 크기를 흔든 출처 둘을 새로 만들었다. 옛 세트와 옛 기록은 그대로다.

**새 출처 둘.**

| 출처 | 쓰임 | 프리셋 | 장수 | 분할 |
|---|---|---|---|---|
| `synth_layout` | 학습·검증·시험 | 6개 × 400 (`br_grid`, `bl_grid`, `br_compact`, `bottom_strip`, `tr_grid`, `a2_br_grid`) | 2,400 | 프리셋마다 320 / 40 / 40 |
| `synth_layout_ood` | 시험 전용. 학습 때 보지 못한 배치 | 4개 × 100 (`tl_grid`, `bc_compact`, `a2_br_stack`, `a2_portrait_strip`) | 400 | 전부 test |

- 명령: `cd 01_CAD/training && ../.venv/Scripts/python -m cadset.synth.generate_layout`(기본값 `--per-preset 400 --ood-per-preset 100 --seed 0`), 이어서 `python -m cadset.build_manifest`. 세트는 이 명령 그대로로 정의된다.
- 프리셋은 용지(A3, A2, A2 세로), 표제란의 위치와 양식(grid, compact, strip, stack), 부품표의 위치와 열 구성을 정한다. 폭과 높이는 프리셋의 범위 안에서 장마다 뽑는다. 부품 유형은 기존 13개를 돌려 쓴다. 분포 밖 프리셋의 표제란 상자는 학습 프리셋의 어느 표제란 상자와도 IoU 0.5 미만이다(시험이 강제한다).
- 장마다 확률 0.5로 부품표가 붙고, 확률 0.5로 주기 문단(라벨 없음)이 들어가고, 확률 0.3으로 뷰 하나의 치수를 지운다. 치수를 지운 뷰에는 `dimension_area` 라벨이 없다. 이 클래스는 "치수가 붙은 뷰"다. 확률 0.5로 열화(바탕 밝기, 얼룩, 블러, 옅은 잉크)를 건다.
- 실제 개수: `synth_layout`은 표제란 2,400, 치수 붙은 뷰 4,088, 부품표 1,251, 열화 1,201장, 치수를 지운 뷰 712개. `synth_layout_ood`는 표제란 400, 치수 붙은 뷰 683, 부품표 206, 열화 206장, 치수를 지운 뷰 117개.
- 라이선스는 `own`이고 카테고리는 비어 있어 검색·분류 벤치마크에 들어가지 않는다. `raw_label`은 프리셋 이름이다. 프리셋 10개마다 한 장과 열화 표본 2장에 라벨 상자를 그려 눈으로 확인했다(상자가 잉크에 붙고 서로 겹치지 않는다).

**벤치마크 관문.** 위치 사전분포의 mAP50은 `synth_layout`에서 0.235 [0.214, 0.259], `synth_layout_ood`에서 0.008 [0.006, 0.011]이다. 미리 정한 관문(0.30 미만, 0.10 미만)을 통과했다. 새 세트는 위치를 외워서는 풀리지 않는다.

**YOLO 기준선.** YOLOv8s를 새 세트로 다시 학습했다(앱 학습 스크립트 기본값, 별도 환경). mAP50-95는 분포 안 1.000 [0.999, 1.000], 분포 밖 0.876 [0.859, 0.893]이다. 옛 합성 세트로만 학습한 가중치는 같은 두 세트에서 0.623과 0.304다. 옛 세트가 배치를 외우게 했다는 뜻이다. 분포 안 세트는 새로 학습한 두 모델 모두 0.999 이상이라 여전히 천장이고, 모델을 가르는 것은 분포 밖 세트다.

**채택 규칙.** 두 예측 파일을 같은 재추출 이미지에서 재서 (D-FINE − YOLO)의 mAP50-95 차이와 95% 구간을 낸다. 구간 하한이 −0.02보다 크면 통과이고, 두 세트 모두 통과해야 채택한다. 묻는 것은 "YOLO보다 나은가"가 아니라 "YOLO를 내려도 손해가 없는가"다. 통과하지 못하면 계획이 데이터를 보기 전에 정해 둔 설정(60 에폭, 학습률 5e-5)으로 한 번 다시 학습하고, 그래도 안 되면 RT-DETRv2 R18로 간다. 다시 학습할지는 test 판정이 정한다. 설정 값, 에폭, 임계값은 test로 고르지 않았다. 여유는 넓히지 않는다.

**D-FINE S 학습.** `python -m evalkit.candidates.detr_finetune --source synth_layout --model dfine-s --out DIR`. transformers 4.57.6의 구현에 COCO 가중치(개정 `f79e65b5fbb33ceb9d3ebba042955d7410c608f8`)를 올리고 분류 층만 3 클래스로 새로 만든다. 입력은 640×640으로 늘린 RGB(0~1, 평균·표준편차 없음)다. 증강은 torchvision의 `RandomPhotometricDistort`(밝기·대비·색), `RandomZoomOut`(흰 바탕, 1.0~1.5배), `RandomIoUCrop`이고 각각 확률 0.5다. 좌우 뒤집기는 표제란 위치의 뜻을 바꾸므로 뺐다. AdamW, weight decay 1e-4, 백본 학습률 1e-5, 워밍업 300 스텝 뒤 학습률 고정, 배치 8, AMP와 EMA 없음, val mAP50-95가 10 에폭 동안 오르지 않으면 멈춘다. 학습은 train 1,920장, 에폭 선택은 val 240장이다.

| 설정 | 학습률 | 에폭 상한 | 멈춘 에폭 | 최고 에폭(0부터) | val mAP50-95 | val에서 고른 임계값 (val F1) | 걸린 시간 |
|---|---|---|---|---|---|---|---|
| 첫 설정 | 1e-4 | 40 | 18 | 7 | 0.9935 | 0.039 (0.870) | 56분 |
| 재시도 (`-r2`) | 5e-5 | 60 | 23 | 12 | 1.0000 | 0.963 (1.000) | 74분 |

첫 설정은 val mAP50-95가 에폭 3 이후에도 0.69~0.99 사이에서 흔들렸고, 가장 좋은 체크포인트도 점수가 잘 갈리지 않았다(F1이 가장 큰 임계값이 0.039). 재시도는 에폭 3부터 0.98 이상을 유지했고 에폭 12부터 1.000이다. 두 학습은 서로, 그리고 YOLO 학습과 시간이 겹쳐서 걸린 시간은 단독 실행 값이 아니다.

**판정.** `python -m evalkit.detection --compare <D-FINE 예측> <YOLO 예측> --source S --margin 0.02`의 출력이다.

첫 설정, `synth_layout`:

```
map: -0.0089 [-0.0138, -0.0043]
map50: -0.0094 [-0.0144, -0.0046]
ap_title_block: +0.0000 [+0.0000, +0.0000]
ap_dimension_area: -0.0261 [-0.0408, -0.0120]
ap_parts_table: -0.0006 [-0.0034, +0.0018]
비열등성(map, 여유 0.0200): 하한 -0.0138 > -0.0200 → 통과
```

첫 설정, `synth_layout_ood`:

```
map: -0.0255 [-0.0565, +0.0051]
map50: -0.0235 [-0.0527, +0.0032]
ap_title_block: +0.1992 [+0.1482, +0.2528]
ap_dimension_area: -0.0374 [-0.0501, -0.0240]
ap_parts_table: -0.2383 [-0.3020, -0.1844]
비열등성(map, 여유 0.0200): 하한 -0.0565 > -0.0200 → 통과 못 함
```

재시도, `synth_layout`:

```
map: +0.0005 [-0.0000, +0.0013]
map50: -0.0000 [-0.0001, +0.0000]
ap_title_block: +0.0000 [+0.0000, +0.0000]
ap_dimension_area: +0.0006 [-0.0001, +0.0016]
ap_parts_table: +0.0008 [+0.0000, +0.0024]
비열등성(map, 여유 0.0200): 하한 -0.0000 > -0.0200 → 통과
```

재시도, `synth_layout_ood`:

```
map: +0.0146 [-0.0184, +0.0468]
map50: +0.0290 [+0.0014, +0.0551]
ap_title_block: +0.2093 [+0.1626, +0.2602]
ap_dimension_area: +0.0004 [-0.0003, +0.0017]
ap_parts_table: -0.1660 [-0.2262, -0.1093]
비열등성(map, 여유 0.0200): 하한 -0.0184 > -0.0200 → 통과
```

- 재시도는 두 세트 모두 통과해서 채택했다. RT-DETRv2 R18은 쓰지 않았다.
- 분포 밖에서 두 모델은 서로 다른 곳이 약하다. D-FINE S는 표제란이 0.209 높고 부품표가 0.166 낮다. 치수 영역은 같다. 전체 mAP50-95 차이 +0.015는 구간이 0을 포함해서 어느 쪽이 낫다고 말할 수 없다.
- 부품표 차이는 한 클래스의 구간이 0 아래에 있다. 채택 규칙은 전체 `map`만 보므로 통과했지만, 처음 보는 배치의 부품표는 D-FINE S가 YOLO보다 못 잡는다고 읽어야 한다.

**프리셋별 mAP50-95.** 기록의 `config.by_label` 값이고 구간은 없다. 분포 밖 프리셋은 100장씩, 분포 안 프리셋은 40장씩이다.

| 프리셋 | 위치 사전분포 | YOLO 옛 가중치 | YOLO | D-FINE S 첫 설정 | D-FINE S 재시도 |
|---|---|---|---|---|---|
| `a2_br_grid` | 0.145 | 0.758 | 0.997 | 0.983 | 1.000 |
| `bl_grid` | 0.068 | 0.792 | 1.000 | 0.992 | 1.000 |
| `bottom_strip` | 0.176 | 0.253 | 1.000 | 0.993 | 1.000 |
| `br_compact` | 0.269 | 0.376 | 1.000 | 0.991 | 1.000 |
| `br_grid` | 0.127 | 0.830 | 1.000 | 0.999 | 1.000 |
| `tr_grid` | 0.067 | 0.633 | 1.000 | 0.999 | 1.000 |
| `a2_br_stack` (분포 밖) | 0.001 | 0.367 | 0.635 | 0.959 | 0.999 |
| `a2_portrait_strip` (분포 밖) | 0.004 | 0.180 | 0.924 | 0.841 | 0.956 |
| `bc_compact` (분포 밖) | 0.006 | 0.367 | 0.995 | 0.971 | 1.000 |
| `tl_grid` (분포 밖) | 0.001 | 0.359 | 0.965 | 0.690 | 0.605 |

YOLO는 세로로 긴 표제란(`a2_br_stack`)에서, D-FINE S는 표제란이 좌상단이고 부품표가 그 아래 붙는 `tl_grid`에서 떨어진다. `tl_grid`에서 D-FINE S가 왜 낮은지는 파헤치지 않았다.

**운영점.** 운영 임계값은 val에서 F1이 가장 큰 점수인 0.963이다(`python -m evalkit.detection --pred <val 예측> --source synth_layout --point --split val`의 `best_threshold 0.9631091952323914`). 이 값을 test에 그대로 썼다.

| 세트 | 정밀도 | 재현율 | F1 |
|---|---|---|---|
| `synth_layout` val (임계값을 고른 곳) | 1.000 | 1.000 | 1.000 |
| `synth_layout` test | 0.999 | 0.998 | 0.998 |
| `synth_layout_ood` test | 0.997 | 0.734 | 0.845 |

- 처음 보는 배치에서는 예측 점수가 낮아져서, 이 임계값으로는 영역의 27%를 놓친다. 잡은 것은 거의 다 맞다. val이 분포 안 프리셋뿐이라 val로 고른 임계값은 분포 안에 맞춰진다.
- 참고로 분포 밖 세트에서 F1이 가장 큰 임계값은 D-FINE S가 0.169(정밀도 0.897, 재현율 0.941, F1 0.918), YOLO가 0.593(정밀도 0.971, 재현율 0.905, F1 0.937)이다. test에서 고른 값이라 운영 임계값으로 쓰지 않는다. 임계값을 낮추면 재현율이 돌아온다는 것만 보여 준다.
- val에서 F1이 1.000인 임계값은 0.888부터 0.963까지다(0.887에서 오탐 하나가 생기고 0.9632에서 정탐 하나를 잃는다). 평가기는 동점이면 높은 쪽을 고르므로 0.963은 이 구간의 위쪽 끝이고, val에서 점수가 가장 낮은 정탐의 점수 그 자체다. 문턱이 이보다 조금만 높아도 그 정탐을 잃는다. 같은 val 근거로 아래 끝(0.889)을 골랐다면 test는 F1 0.999, 분포 밖은 정밀도 0.987, 재현율 0.797, F1 0.882다. 기록한 운영 임계값은 바꾸지 않았다. 임계값 규칙을 다시 정할 때 볼 값이다.
- 계획 7이 앱의 임계값을 정할 때 0.963을 그대로 쓰면 낯선 양식의 도면에서 영역을 놓친다. 실제 도면의 검증 세트 없이는 맞는 값을 정할 수 없다.

**속도와 자원.** 전부 이 PC(RTX 4090 Laptop 16 GB, 논리 코어 32개)에서 잰 값이다.

| 항목 | 실측 |
|---|---|
| ONNX Runtime CPU 예측 | 장당 396~410ms. 이미지 읽기와 전처리 포함, 배치 8, onnxruntime 1.32.0 `CPUExecutionProvider`, 다른 작업 없이 잼(val 240장 98.2초, test 240장 98.4초, 분포 밖 400장 158.5초) |
| ONNX 내보내기 | 30초 안팎(torch와의 일치 확인 포함). `detector.onnx` 41,409,236 B |
| D-FINE S 학습 VRAM | 5.3 GB(배치 8, AMP 없음, nvidia-smi, 단독으로 돌 때) |
| D-FINE S 학습 시간 | 첫 설정 3,377초, 재시도 4,450초(서로 겹쳐 돈 값) |
| YOLO 재학습 | 1,332초, 65 에폭에서 조기 종료(최고 50 에폭), GPU 메모리 4.17 GB(라이브러리 표시) |
| 세트 생성 2,800장 | 1,947초 |
| 디스크 | 새 PNG 370 MB + 61 MB, 새 DXF 107 MB + 18 MB, YOLO용 내보내기 사본 381 MB + 63 MB, YOLO 학습 산출물 48 MB, `derived/detr` 194 MB(두 설정의 가중치·ONNX·예측) |

GPU 실행기의 속도와 YOLO의 CPU 속도는 재지 않았다. 속도 비교는 없다.

**ONNX가 학습 때 수치를 내는지.** 내보낼 때마다 무작위 입력 2장으로 torch와 ONNX Runtime의 결과를 견준다(재시도: 점수 차 최대 9.24e-06, 상자 차 최대 0.036px). ONNX로 val 240장을 예측해 잰 mAP50-95는 1.0000이고 학습 로그의 최고 값은 1.0이다(첫 설정은 0.9928과 0.9935). 전처리와 후처리가 학습 때 평가와 맞는다.

**실제 그림 육안 확인.** 채택한 ONNX로 `archive_tm`(미 육군 기술 매뉴얼, 퍼블릭 도메인)의 쪽 24장을 뽑아(`--n 24 --seed 0`) 임계값 0.963 이상인 상자를 그렸다. 그림은 저장소 밖 `취준/CAD_Vision_업데이트/2026-12-05_탐지_육안확인/`에 있다. 24장을 모두 열어 봤다. 정량 수치가 아니고, 이 출처에는 표제란이 없다.

- 24장 가운데 괘선이 있는 부품 목록 표는 3장이다(TM9-803-G-503 p0126, TM 9-2320-208-34P p0023, TM 9-2320-208-20P p0051). 나머지는 본문, 사진, 분해도다.
- 부품표를 잡은 장수: 3장 중 0장. 세 장에서 가장 높은 점수는 부품표가 아니라 `dimension_area`였다(0.756, 0.168, 0.183).
- 표 아닌 곳을 부품표로 잡은 장수: 0장. 표제란 상자: 0개.
- 그 밖의 상자: `dimension_area` 3개, 3장에 하나씩. 치수선(22-3/4")이 있는 팬 그림 하나는 맞다고 볼 수 있다. 치수가 없는 엔진 단면도 하나와 사진 하나는 오탐이다.
- 임계값 0.5 이상 0.963 미만인 상자는 24장에 19개 있었다. 그리지 않았고 맞는지 보지 않았다.
- 이 매뉴얼의 부품 목록 표는 쪽 전체를 채우는 목록이라 도면 구석의 부품표와 생김새가 다르다. 그래도 "합성 도면으로만 학습한 이 모델은 실제 문서의 표를 부품표로 보지 않는다"는 것은 분명하다. YOLO는 같은 24장에 돌리지 않았으므로 YOLO보다 못하다는 말은 아니다.

**한계.**

- 합성 도면뿐이고 프리셋이 학습 6개, 분포 밖 4개다. 구간은 이 프리셋들에서 뽑은 이미지에 대한 것이고, 처음 보는 배치 전반에 대한 것이 아니다. 실제 도면의 정량 평가는 없다.
- 분포 안 세트는 천장이라, 판정은 사실상 분포 밖 세트 하나(400장)가 정한다.
- 판정을 두 번 했다. 재시도 설정은 계획이 데이터를 보기 전에 정한 값이고 에폭은 val로만 골랐지만, "떨어지면 한 번 더"라는 절차는 통과 쪽으로 기운다. 한 번의 구간이 말하는 것보다 확신이 낮다.
- 설정마다 한 번씩만 학습했다. `--seed`는 섞는 순서와 증강만 정하고, 새로 만드는 분류 층의 초기값과 학습 중 잡음 쿼리의 난수는 정하지 않는다. 같은 명령으로 다시 학습하면 값이 달라질 수 있고, 분포 밖 여유가 0.0016뿐이라 판정이 뒤집힐 수 있다. 다시 학습했을 때의 흔들림은 재지 않았다.
- 학습 설정과 증강이 YOLO 기본값과 다르다. 이 비교는 구조의 우열이 아니라 "바꿔도 되는가"를 잰다. 예측 수 상한도 다르다(YOLO는 이미지당 300개, D-FINE S는 100개).
- 세트가 다루지 않는 것: 부품표와 비슷한 다른 표(개정 이력 표), 손글씨, 스캔 기울기. 조립 유형 도면의 부품표 행은 무작위 값이라 풍선 번호와 맞지 않는다. 탐지에는 영향이 없지만 이 세트를 부품표 읽기 평가에 쓰면 안 된다.

### 텍스트 벤치마크 (HUPD, 계획 5, 2026-12-05)

USPTO 벌크 tar가 여전히 없어서 텍스트 검색을 잴 말뭉치를 Harvard USPTO Patent Dataset(HUPD)에서 따로 만들었다. 문서는 미국 특허 출원의 제목과 초록이고 전부 영어다. 질의는 "텍스트 정답셋" 절의 128개(의도 64개의 한국어·영어 짝)를 그대로 쓴다. 매니페스트에는 행을 더하지 않았고 이미지 쪽 기록과 섞이지 않는다.

**말뭉치.**

- 출처: Hugging Face 데이터셋 `HUPD/hupd`, 개정 `f570a84b03663180b6034c1f7f4c15864f94385e`, CC BY-SA 4.0. 접근 승인이 필요 없고 토큰을 보내지 않았다.
- 받은 파일은 셋이다. tar는 디스크에 풀지 않고 스트림으로 읽는다.

| 파일 | 크기 (B) | sha256 |
|---|---|---|
| `data/sample-jan-2016.tar.gz` | 387,636,489 | `c8db7a2e730f04a95946847d39a74b4a9ea53b0f4fd357bb8789abd77684e37f` |
| `data/2018.tar.gz` | 513,083,549 | `6dba7afe6a78b76301a90d6a5a6a00bac095b222d8a221c44cdb08b948e8cfbe` |
| `data/2017.tar.gz` | 4,668,629,038 | `688a44e3a09b2ae2e0012278d040accb3d407e87940548ae29e1eb22e39cc86a` |

- 처음에는 표본(2016년 1월)과 2018년분만 받았다. 그 둘로는 B60D가 15건이라 "카테고리마다 30건 이상"을 채우지 못해서, 미리 승인받아 둔 2017년분을 더 받았다.
- 고르는 규칙(`cadset/sources/hupd.py`): 주 IPC(`main_ipcr_label`)의 앞 네 글자가 아래 14개 서브클래스 중 하나이고 초록이 50자 이상인 출원만 남긴다. 서브클래스마다 출원 번호의 sha256 순으로 앞 300건까지 남긴다. 받은 순서나 날짜에 기대지 않으므로 같은 tar면 같은 문서가 나온다.
- 결과: 3,930건. 남긴 문서가 온 파일은 2017년분 3,243건, 2018년분 395건, 표본 292건이다. 초록 길이는 최소 67자, 중앙 731자, 최대 4,707자다. 추출에 2분 48초 걸렸다.

| 서브클래스 | 카테고리 | 본 건수 | 남긴 건수 |
|---|---|---|---|
| B60B | wheels | 235 | 235 |
| B60C | tires | 900 | 300 |
| B60D | vehicle_coupling | 95 | 95 |
| B60G | suspension | 332 | 300 |
| B60K | powertrain | 782 | 300 |
| B60R | vehicle_accessories | 1,813 | 300 |
| B60T | brakes | 534 | 300 |
| F16B | fasteners | 626 | 300 |
| F16C | bearings | 672 | 300 |
| F16D | clutches_couplings | 820 | 300 |
| F16H | gears | 1,531 | 300 |
| F16J | pistons | 310 | 300 |
| F16K | valves | 892 | 300 |
| F16L | pipes | 986 | 300 |

- 건너뛴 것: 다른 IPC 343,982건, 제목이나 초록이 없거나 짧은 것 1건. 깨진 JSON, 너무 큰 멤버, 중복 출원 번호는 0건이다.
- 산출물은 데이터 루트의 `meta/hupd.jsonl`(3,930줄, 3.5 MB)과 `meta/hupd.source.json`(위 표의 원본)이고 둘 다 git 밖이다. 제목과 초록은 저장소, 이 문서, 커밋 메시지 어디에도 옮겨 적지 않았다.
- 말뭉치 다이제스트는 `2bca084963bcfd8963732a4292aca196f33bbf48928477cdea24893b8345386f`다. 계획 5의 기록은 전부 이 값을 쓰고, `--compare`는 다이제스트와 질의 id가 같은 기록끼리만 비교한다.
- 관련성은 카테고리 수준이다. 질의의 카테고리와 문서의 서브클래스가 가리키는 카테고리가 같으면 관련 있다고 본다. 질의마다 관련 문서가 95~300건이라 P@5와 nDCG@10은 "상위에 같은 분류의 문서가 오는가"를 재고, 그 질의가 찾던 바로 그 부품인지는 재지 않는다.
- F16J는 IPC에서 피스톤, 실린더, 밀봉을 함께 다룬다. 그래서 `pistons` 문서에 밀봉(seal, gasket) 출원이 섞여 있다. 문서를 훑어서 확인했고 걸러 내지 않았다.

**기준선.** 지금 앱이 쓰는 조합 둘을 쟀다. 임베딩은 `intfloat/multilingual-e5-small`(개정 `614241f6…`, 접두어 `query: `/`passage: `), 리랭커는 `cross-encoder/ms-marco-MiniLM-L6-v2`(개정 `233902d2…`)다. 리랭커는 임베딩 상위 30건을 다시 점수 매기고 `0.7 × 리랭커 점수 + 0.3 × 코사인`으로 섞는다(리랭커 원점수에 시그모이드 한 번). 질의 확장은 껐다. 값 뒤의 대괄호는 질의를 2,000번 다시 뽑은 95% 구간이다.

| 기록 | 지표 | 전체 (128) | 한국어 (64) | 영어 (64) |
|---|---|---|---|---|
| `e5-small__hupd` | nDCG@10 | 0.480 [0.423, 0.538] | 0.300 [0.234, 0.367] | 0.661 [0.595, 0.725] |
| | P@5 | 0.497 [0.434, 0.559] | 0.306 [0.231, 0.381] | 0.688 [0.613, 0.756] |
| | RR@10 | 0.665 [0.595, 0.732] | 0.502 [0.398, 0.601] | 0.828 [0.747, 0.899] |
| `e5-small_ms-marco-minilm__hupd` | nDCG@10 | 0.511 [0.455, 0.567] | 0.295 [0.230, 0.361] | 0.726 [0.668, 0.784] |
| | P@5 | 0.538 [0.475, 0.600] | 0.303 [0.231, 0.375] | 0.772 [0.709, 0.831] |
| | RR@10 | 0.708 [0.644, 0.771] | 0.480 [0.386, 0.573] | 0.935 [0.891, 0.974] |

- 건너뛴 질의는 0개다. 14개 카테고리 모두 문서가 있다.
- 한국어 질의가 영어 질의의 절반에 못 미친다(nDCG@10 0.300 대 0.661). 문서가 전부 영어라 한국어 질의는 언어를 건너 찾아야 한다. 이 격차가 계획 5에서 임베딩을 바꿀지 따지는 주된 근거다.
- 지금 리랭커는 영어 전용 모델이다. 영어는 0.661에서 0.726으로 올랐고 한국어는 0.300에서 0.295로 그대로다. 이 차이의 구간은 "리랭커와 질의 확장" 절에서 짝 비교로 본다.

카테고리별 nDCG@10(한국어/영어, 구간 없음, 질의는 언어마다 4~5개뿐이다):

| 카테고리 | e5-small | e5-small + ms-marco |
|---|---|---|
| bearings | 0.265 / 0.730 | 0.258 / 0.642 |
| brakes | 0.114 / 0.433 | 0.112 / 0.592 |
| clutches_couplings | 0.290 / 0.533 | 0.289 / 0.671 |
| fasteners | 0.379 / 0.760 | 0.369 / 0.785 |
| gears | 0.177 / 0.533 | 0.179 / 0.609 |
| pipes | 0.168 / 0.663 | 0.153 / 0.651 |
| pistons | 0.161 / 0.630 | 0.183 / 0.709 |
| powertrain | 0.853 / 0.776 | 0.853 / 0.857 |
| suspension | 0.479 / 0.847 | 0.474 / 0.908 |
| tires | 0.170 / 0.616 | 0.169 / 0.771 |
| valves | 0.377 / 0.646 | 0.358 / 0.665 |
| vehicle_accessories | 0.301 / 0.750 | 0.301 / 0.853 |
| vehicle_coupling | 0.277 / 0.795 | 0.207 / 0.862 |
| wheels | 0.304 / 0.631 | 0.339 / 0.711 |

- `e5-small__hupd`에서 nDCG@10이 0인 질의는 12개다(상위 10건에 같은 카테고리 문서가 하나도 없다). 한국어 11개, 영어 1개: `ko:011`(vehicle_coupling), `ko:014`(suspension), `ko:024` `ko:026` `ko:027`(brakes), `ko:029`(fasteners), `ko:035`(bearings), `ko:040`(clutches_couplings), `ko:045`(gears), `ko:049` `ko:052`(pistons), `en:104`(clutches_couplings). 질의 id는 `언어:정답셋 파일 안 순번`이다. 한국어 brakes 질의는 5개 중 3개가 0점이다.
- 리랭커를 더한 기록에서는 0점이 9개이고 전부 한국어다. 리랭커는 상위 30건 안에서만 순서를 바꾸므로, 30건 안에 관련 문서가 없는 질의는 그대로 0점이다.

**판정에 쓸 수 있는 벤치마크인지.** 계획이 미리 정한 조건 셋을 채웠다. 건너뛴 질의 0개, 기준선의 영어 nDCG@10이 0.30 이상(0.661), 한국어와 영어가 둘 다 0.95 이상은 아니다(천장이 아니다). 이미지 쪽 합성 벤치마크와 달리 기준선이 1.000이 아니어서 모델 사이의 차이를 볼 여지가 있다.

**재현.** `e5-small__hupd`를 같은 명령으로 한 번 더 돌려(저장소 밖 임시 폴더) 질의별 점수, 요약, 다이제스트가 전부 같은지 봤다. 같다. GPU에서 돌린 값이다.

**걸린 시간**(RTX 4090 Laptop, 모델을 읽는 시간은 빼고): e5-small은 문서 3,930건 임베딩 6.5초, 질의 128개 0.6초. ms-marco 리랭커는 질의 128개 × 30건에 7.9초, 질의 하나당 0.062초다. 이 값을 잴 때 BGE-M3의 CPU 측정이 같은 PC에서 돌고 있었다. 토크나이저가 CPU를 쓰므로 조용한 PC에서는 더 짧을 수 있다.

**명령.**

```bash
PYTHONUTF8=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 ../.venv/Scripts/python -m cadset.sources.hupd --fetch --with-2017
PYTHONUTF8=1 ../.venv/Scripts/python -m cadset.sources.hupd --extract
PYTHONUTF8=1 HF_HUB_OFFLINE=1 ../.venv/Scripts/python -m evalkit.text_models --check e5-small ms-marco-minilm
PYTHONUTF8=1 HF_HUB_OFFLINE=1 ../.venv/Scripts/python -m evalkit.textgold --source hupd --embedder e5-small --name e5-small__hupd --notes "기준선: 지금 앱의 임베딩"
PYTHONUTF8=1 HF_HUB_OFFLINE=1 ../.venv/Scripts/python -m evalkit.textgold --source hupd --embedder e5-small --reranker ms-marco-minilm --name e5-small_ms-marco-minilm__hupd --notes "기준선: 지금 앱의 임베딩과 리랭커"
```

### 텍스트 임베딩 선택 (계획 5, 2026-12-05)

**결론.** 텍스트 임베딩은 `Snowflake/snowflake-arctic-embed-l-v2.0`(등록부 키 `arctic-l-v2`, 1024차원)으로 바꾼다. 미리 정한 규칙이 고른 것이다. 앱 코드는 계획 5에서 건드리지 않았고 교체는 계획 7의 일이다.

**후보와 설정.** 기준선과 후보 셋을 같은 말뭉치, 같은 질의로 쟀다. 리랭커와 질의 확장은 껐다. 글은 512 토큰에서 자르고, 임베딩은 L2 정규화한 뒤 코사인으로 순위를 매긴다. 접두어는 각 저장소의 모델 카드와 설정을 따랐다.

| 키 | 저장소 @ 개정 | 차원 | 질의 접두어 | 문서 접두어 | 실행 |
|---|---|---|---|---|---|
| `e5-small` | `intfloat/multilingual-e5-small` @ `614241f6` | 384 | `query: ` | `passage: ` | sentence-transformers, GPU |
| `arctic-l-v2` | `Snowflake/snowflake-arctic-embed-l-v2.0` @ `ac6544c8` | 1024 | `query: ` | 없음 | sentence-transformers, GPU |
| `bge-m3` | `BAAI/bge-m3` @ `5617a9f6` | 1024 | 없음 | 없음 | 공식 ONNX 파일, ONNX Runtime CPU |
| `qwen3-emb-0.6b` | `Qwen/Qwen3-Embedding-0.6B` @ `97b0c614` | 1024 | `Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:` | 없음 | sentence-transformers, GPU |

- 모델을 처음 읽을 때의 점검(`python -m evalkit.text_models --check`)은 넷 다 통과했다. 차원이 맞고, 뜻이 같은 한국어·영어 문장이 무관한 문장보다 가깝고, 배치 안에서 구한 임베딩과 따로 구한 임베딩의 코사인이 1.00000이다. 짝과 무관 문장의 코사인은 e5-small 0.822 대 0.750, arctic 0.498 대 −0.013, BGE-M3 0.684 대 0.312, Qwen3 0.655 대 0.262다.
- BGE-M3의 저장소에는 torch 가중치가 pickle(`pytorch_model.bin`)로만 있어서 받지 않았다. 공식 ONNX의 `sentence_embedding` 출력을 쓴다. 이 출력은 첫 토큰(CLS) 벡터를 정규화한 것과 같다(최대 차이 2.98e-08).
- Qwen3는 마지막 토큰으로 풀링한다. 토크나이저가 글 끝에 `<|endoftext|>`를 붙이는 것을 확인했다. 지시문은 저장소 기본값을 그대로 썼고 이 과제에 맞게 고치지 않았다.
- 받은 가중치는 전부 safetensors이거나 ONNX다. 캐시의 여섯 모델 폴더에 `*.bin`, `*.pt`, `*.pkl`, `*.msgpack`, `*.ckpt`가 없는 것을 확인했다.

**값.** 대괄호는 질의를 2,000번 다시 뽑은 95% 구간이다.

| 기록 | 지표 | 전체 (128) | 한국어 (64) | 영어 (64) |
|---|---|---|---|---|
| `e5-small__hupd` | nDCG@10 | 0.480 [0.423, 0.538] | 0.300 [0.234, 0.367] | 0.661 [0.595, 0.725] |
| | P@5 | 0.497 [0.434, 0.559] | 0.306 [0.231, 0.381] | 0.688 [0.613, 0.756] |
| | RR@10 | 0.665 [0.595, 0.732] | 0.502 [0.398, 0.601] | 0.828 [0.747, 0.899] |
| `arctic-l-v2__hupd` | nDCG@10 | 0.662 [0.610, 0.711] | 0.557 [0.478, 0.632] | 0.767 [0.707, 0.826] |
| | P@5 | 0.686 [0.630, 0.741] | 0.566 [0.478, 0.647] | 0.806 [0.744, 0.866] |
| | RR@10 | 0.823 [0.768, 0.872] | 0.727 [0.635, 0.812] | 0.919 [0.870, 0.961] |
| `bge-m3__hupd` | nDCG@10 | 0.591 [0.539, 0.642] | 0.492 [0.415, 0.565] | 0.690 [0.624, 0.753] |
| | P@5 | 0.614 [0.558, 0.667] | 0.509 [0.425, 0.588] | 0.719 [0.650, 0.784] |
| | RR@10 | 0.794 [0.736, 0.850] | 0.681 [0.583, 0.768] | 0.907 [0.849, 0.957] |
| `qwen3-emb-0.6b__hupd` | nDCG@10 | 0.660 [0.610, 0.709] | 0.533 [0.464, 0.599] | 0.788 [0.731, 0.841] |
| | P@5 | 0.677 [0.622, 0.730] | 0.550 [0.466, 0.631] | 0.803 [0.747, 0.859] |
| | RR@10 | 0.835 [0.783, 0.884] | 0.736 [0.645, 0.821] | 0.935 [0.893, 0.977] |

네 기록 모두 건너뛴 질의가 0개이고 말뭉치 다이제스트가 같다.

**짝 비교.** `python -m evalkit.textgold --compare A B`의 출력이다. A − B의 nDCG@10 차이이고, 구간은 한국어 64개와 영어 64개를 따로, 두 기록에 같은 재추출을 써서 구한다.

```
arctic-l-v2__hupd - e5-small__hupd ndcg_at_10
all: +0.1818 [+0.1362, +0.2285]
ko: +0.2572 [+0.1794, +0.3373]
en: +0.1064 [+0.0668, +0.1491]
비열등(여유 0.0200): 통과
우위: 통과

bge-m3__hupd - e5-small__hupd ndcg_at_10
all: +0.1109 [+0.0686, +0.1561]
ko: +0.1922 [+0.1208, +0.2636]
en: +0.0296 [-0.0163, +0.0747]
비열등(여유 0.0200): 통과
우위: 통과

qwen3-emb-0.6b__hupd - e5-small__hupd ndcg_at_10
all: +0.1801 [+0.1343, +0.2234]
ko: +0.2329 [+0.1604, +0.3073]
en: +0.1272 [+0.0809, +0.1780]
비열등(여유 0.0200): 통과
우위: 통과

bge-m3__hupd - arctic-l-v2__hupd ndcg_at_10
all: -0.0709 [-0.1057, -0.0343]
ko: -0.0650 [-0.1291, -0.0082]
en: -0.0768 [-0.1150, -0.0404]
비열등(여유 0.0200): 통과 못 함
우위: 통과 못 함

qwen3-emb-0.6b__hupd - arctic-l-v2__hupd ndcg_at_10
all: -0.0017 [-0.0366, +0.0328]
ko: -0.0243 [-0.0823, +0.0328]
en: +0.0209 [-0.0154, +0.0593]
비열등(여유 0.0200): 통과 못 함
우위: 통과 못 함

qwen3-emb-0.6b__hupd - bge-m3__hupd ndcg_at_10
all: +0.0691 [+0.0292, +0.1086]
ko: +0.0407 [-0.0214, +0.1055]
en: +0.0976 [+0.0527, +0.1463]
비열등(여유 0.0200): 통과 못 함
우위: 통과 못 함
```

마지막 비교는 규칙이 요구하지 않은 참고 값이다.

**규칙을 적용한 과정.** 규칙은 측정 전에 계획서에 적어 둔 것이다.

1. 후보 셋을 각각 e5-small과 비교한다. 위의 앞 세 비교다.
2. e5-small을 상대로 우위인 후보만 남긴다. 셋 다 우위다. 한국어에서는 셋 다 하한이 0.12 이상이고, 영어에서는 arctic과 Qwen3가 하한이 0보다 크다. BGE-M3는 영어 차이의 구간이 0을 걸치지만(−0.016에서 +0.075) 여유 −0.02 안이고 한국어에서 우위라 조건을 채운다.
3. 남은 후보를 arctic → BGE-M3 → Qwen3 순으로 본다. 먼저 arctic을 고른 것으로 둔다. BGE-M3는 arctic을 상대로 우위가 아니다. 두 언어 모두 차이의 상한이 0보다 작아서 오히려 arctic보다 낮다. Qwen3도 arctic을 상대로 우위가 아니다. 두 언어 모두 구간이 0을 걸친다. 그래서 arctic이 그대로 남는다.
4. 사용자에게 묻는 예외(BGE-M3가 골라졌는데 arctic이 2번에서 떨어진 경우)에는 해당하지 않는다.

**이 결론을 읽을 때 알아 둘 것.**

- arctic과 Qwen3는 이 벤치마크에서 구분되지 않는다. 한국어는 arctic이 0.024 높고 영어는 Qwen3가 0.021 높은데 둘 다 구간이 0을 걸친다. arctic이 된 것은 순서를 arctic 먼저로 정해 뒀기 때문이다. 계획서가 적은 순서의 근거는 이렇다. arctic은 지금 환경(torch 2.5.1, sentence-transformers 2.7.0)에서 그대로 읽히고, Qwen3는 설계가 비교 대상으로 둔 것이다. Qwen3를 먼저 두었다면 Qwen3가 골라졌을 것이다. 같은 기록으로 순서만 바꿔 다시 판정할 수 있다.
- 설계 문서는 BGE-M3를 기본으로 적었다. 여기서는 BGE-M3가 arctic보다 한국어 0.065, 영어 0.077 낮았고 두 구간 모두 0을 포함하지 않는다. 다만 BGE-M3의 값은 ONNX 파일로 잰 것이다(아래 한계).
- 기준선과의 차이는 세 후보 모두 한국어에서 크다(+0.19 ~ +0.26). 영어 문서를 한국어로 찾는 일을 e5-small이 가장 못한다는 뜻이다.

카테고리별 nDCG@10(한국어/영어, 구간 없음, 질의는 언어마다 4~5개뿐이다):

| 카테고리 | e5-small | arctic-l-v2 | bge-m3 | qwen3-emb-0.6b |
|---|---|---|---|---|
| bearings | 0.265 / 0.730 | 0.547 / 0.781 | 0.664 / 0.772 | 0.566 / 0.754 |
| brakes | 0.114 / 0.433 | 0.326 / 0.515 | 0.258 / 0.525 | 0.508 / 0.736 |
| clutches_couplings | 0.290 / 0.533 | 0.247 / 0.556 | 0.297 / 0.458 | 0.205 / 0.553 |
| fasteners | 0.379 / 0.760 | 0.808 / 0.900 | 0.459 / 0.770 | 0.606 / 0.897 |
| gears | 0.177 / 0.533 | 0.452 / 0.617 | 0.392 / 0.614 | 0.534 / 0.675 |
| pipes | 0.168 / 0.663 | 0.630 / 0.915 | 0.382 / 0.784 | 0.489 / 0.760 |
| pistons | 0.161 / 0.630 | 0.744 / 0.683 | 0.637 / 0.680 | 0.484 / 0.629 |
| powertrain | 0.853 / 0.776 | 0.806 / 0.865 | 0.795 / 0.782 | 0.887 / 0.907 |
| suspension | 0.479 / 0.847 | 0.773 / 1.000 | 0.735 / 0.947 | 0.703 / 1.000 |
| tires | 0.170 / 0.616 | 0.430 / 0.796 | 0.184 / 0.650 | 0.416 / 0.930 |
| valves | 0.377 / 0.646 | 0.429 / 0.688 | 0.571 / 0.568 | 0.551 / 0.697 |
| vehicle_accessories | 0.301 / 0.750 | 0.914 / 0.858 | 0.820 / 0.810 | 0.827 / 0.945 |
| vehicle_coupling | 0.277 / 0.795 | 0.505 / 0.933 | 0.532 / 0.852 | 0.518 / 0.923 |
| wheels | 0.304 / 0.631 | 0.254 / 0.754 | 0.232 / 0.542 | 0.243 / 0.775 |

- 한국어 `clutches_couplings`와 `wheels`는 네 모델 모두 0.20~0.31에 머문다. 모델을 바꿔도 풀리지 않는 약한 곳이다. 질의 글의 문제인지 IPC 분류 범위의 문제인지는 보지 않았다(정답셋은 결과를 본 뒤에 고치지 않는다).
- arctic은 한국어 `clutches_couplings`, `powertrain`, `wheels`에서 e5-small보다 낮다(0.04~0.05 차이). 질의가 4~5개라 이 차이를 읽을 수는 없다.

**0점 질의.** nDCG@10이 0인 질의의 수는 e5-small 12개, arctic 3개, BGE-M3 5개, Qwen3 1개다. 네 모델 모두 0점인 질의는 없다.

- arctic: `ko:000`(wheels), `ko:026`(brakes), `ko:040`(clutches_couplings)
- BGE-M3: `ko:000`(wheels), `ko:005`(tires), `ko:026` `ko:027` `ko:028`(brakes)
- Qwen3: `ko:043`(clutches_couplings)
- `ko:026`은 Qwen3를 뺀 세 모델에서 0점이다.

**걸린 시간**(기록의 `config.seconds`, 모델을 읽는 시간은 빼고):

| 키 | 문서 3,930건 | 질의 128개 | 질의 하나 | 실행 |
|---|---|---|---|---|
| `e5-small` | 6.5초 | 0.6초 | 5 ms | GPU |
| `arctic-l-v2` | 38.2초 | 0.6초 | 5 ms | GPU |
| `qwen3-emb-0.6b` | 65.8초 | 2.5초 | 19 ms | GPU |
| `bge-m3` | 1,557초 (26분) | 10.7초 | 83 ms | CPU, ONNX |

- BGE-M3는 CPU에서 잰 값이라 GPU에서 잰 나머지와 속도를 견줄 수 없다. onnxruntime의 GPU 실행기는 설치하지 않았다.
- GPU 세 모델은 BGE-M3의 CPU 측정이 같은 PC에서 돌 때 쟀다. 토크나이저가 CPU를 쓰므로 조용한 PC에서는 더 짧을 수 있다.
- arctic의 가중치는 2.27 GB(safetensors)이고 e5-small은 0.47 GB다. 색인 시간은 문서 글 길이에 따라 다르고, 여기 문서는 초록 중앙 731자다.

**뺀 후보.** 점검에서 떨어진 후보는 없다. 계획 단계에서 재지 않기로 한 것은 다음과 같다. gte-multilingual-base(지금 환경에서는 옛 개정 고정과 `trust_remote_code`가 필요하다), KURE-v2(벡터 하나로 나오지 않고 sentence-transformers 2.7.0에서 돌지 않는다), EmbeddingGemma 300m(Gemma 약관이고 접근 승인제다), jina-embeddings-v4(비상업 라이선스). KURE-v1과 multilingual-e5-large-instruct는 검토만 하고 재지 않았다. 재려면 `evalkit/text_models.py`의 등록부에 한 줄을 더하고 내려받기 승인을 받는다.

**한계.**

- 문서가 영어뿐이다. 한국어 문서를 한국어로 찾는 경우는 재지 못했다. 한국어 질의의 수치는 전부 "한국어로 영어 문서 찾기"다.
- 문서 글은 특허 초록이다. 도면에서 OCR로 읽은 글(짧은 표제란, 부품표, 치수 주기)은 없다. 앱이 색인하는 글과 길이도 생김새도 다르다.
- 관련성은 카테고리 수준이다. 같은 카테고리 안에서 어떤 문서가 더 맞는지는 재지 않았다.
- BGE-M3는 공식 ONNX 파일을 CPU에서 돌린 값이다. torch 가중치가 pickle이라 받지 않았으므로 두 실행의 결과가 같은지는 이 PC에서 확인하지 못했다. BGE-M3의 희소 벡터와 다중 벡터 출력은 쓰지 않았다(밀집 벡터 하나만).
- 후보 셋을 언어 둘로 따로 본다. 비교가 여럿이라 "우위"가 우연히 나올 확률은 구간의 명목값 2.5%보다 크다. 세 후보와 기준선의 한국어 차이는 하한이 0.12 이상이라 이 걱정이 닿지 않지만, 후보끼리의 작은 차이에는 닿는다.
- 구간은 질의 64개를 다시 뽑아 구했다. 말뭉치를 다시 뽑는 변동과 질의를 쓴 사람이 한 명이라는 점은 들어가지 않는다.
- 설정은 전부 미리 고정했고 조정하지 않았다. Qwen3의 지시문을 이 과제에 맞게 쓰면 달라질 수 있지만 시험 질의밖에 없어서 해 보지 않았다.

### 리랭커와 질의 확장 (계획 5, 2026-12-05)

**결론.**

- 리랭커는 `BAAI/bge-reranker-v2-m3`(등록부 키 `bge-reranker-v2-m3`)를 둔다. arctic 위에 붙였을 때 nDCG@10이 한국어 +0.063, 영어 +0.021이고 두 언어 모두 차이의 하한이 0보다 크다.
- 한국어 질의 확장(앱의 `expand_query`)은 지금 동작대로 켜 둔다. 켠 것과 끈 것의 차이를 확인하지 못했다.
- 리랭커는 GPU에서 질의 하나에 0.47초를 쓴다. 이 시간을 감당할지는 계획 7에서 정한다.

둘 다 미리 정한 규칙이 낸 결론이고, 사용자에게 물어야 하는 경우에는 해당하지 않았다.

**설정.** 임베딩은 앞 절에서 고른 `arctic-l-v2`다. 리랭커는 임베딩 순위의 상위 30건을 다시 점수 매긴다. 원점수에 시그모이드를 한 번 걸어 `0.7 × 리랭커 점수 + 0.3 × 코사인`으로 섞고, 31위부터는 그대로 둔다. 리랭커에 주는 글은 질의 원문과 문서의 제목·초록이고 512 토큰에서 자른다. 질의 확장은 임베딩에 넣는 질의에만 쓰고 리랭커에는 원래 질의를 준다(앱의 `pipeline.py`와 같다).

| 키 | 저장소 @ 개정 | 라이브러리 기본 출력 | 점검 문장의 원점수 → 우리 값 |
|---|---|---|---|
| `ms-marco-minilm` | `cross-encoder/ms-marco-MiniLM-L6-v2` @ `233902d2` | 원점수 | −8.6005 → 0.0002 |
| `bge-reranker-v2-m3` | `BAAI/bge-reranker-v2-m3` @ `953dc6f6` | 시그모이드를 건 값 | 7.6745 → 0.9995 |

- "라이브러리 기본 출력"은 sentence-transformers 2.7.0의 `CrossEncoder.predict()`를 인자 없이 불렀을 때 나오는 값이다. 두 모델이 다르다. 평가기는 어느 쪽이든 원점수를 받아 시그모이드를 한 번만 건다.
- 점검 문장은 한국어 질의와 영어 문서의 짝이다. 영어 전용인 ms-marco는 이 짝에 0.0002를 주고 bge-reranker는 0.9995를 준다.

**값.** 대괄호는 95% 구간이다.

| 기록 | 지표 | 전체 (128) | 한국어 (64) | 영어 (64) |
|---|---|---|---|---|
| `arctic-l-v2__hupd` (리랭커 없음) | nDCG@10 | 0.662 [0.610, 0.711] | 0.557 [0.478, 0.632] | 0.767 [0.707, 0.826] |
| | P@5 | 0.686 [0.630, 0.741] | 0.566 [0.478, 0.647] | 0.806 [0.744, 0.866] |
| | RR@10 | 0.823 [0.768, 0.872] | 0.727 [0.635, 0.812] | 0.919 [0.870, 0.961] |
| `arctic-l-v2_bge-reranker-v2-m3__hupd` | nDCG@10 | 0.704 [0.652, 0.754] | 0.620 [0.540, 0.693] | 0.789 [0.725, 0.848] |
| | P@5 | 0.711 [0.656, 0.766] | 0.616 [0.531, 0.697] | 0.806 [0.741, 0.869] |
| | RR@10 | 0.857 [0.805, 0.905] | 0.780 [0.688, 0.862] | 0.934 [0.885, 0.977] |
| `arctic-l-v2_ms-marco-minilm__hupd` (참고: 지금 앱의 리랭커) | nDCG@10 | 0.674 [0.623, 0.721] | 0.555 [0.475, 0.630] | 0.793 [0.736, 0.848] |
| | P@5 | 0.694 [0.639, 0.747] | 0.559 [0.475, 0.641] | 0.828 [0.772, 0.881] |
| | RR@10 | 0.832 [0.778, 0.881] | 0.724 [0.631, 0.810] | 0.940 [0.893, 0.979] |
| `arctic-l-v2_bge-reranker-v2-m3_dblsig__hupd` (참고: 시그모이드 두 번) | nDCG@10 | 0.693 [0.640, 0.743] | 0.601 [0.518, 0.677] | 0.785 [0.725, 0.843] |
| | P@5 | 0.714 [0.659, 0.767] | 0.625 [0.541, 0.703] | 0.803 [0.738, 0.863] |
| | RR@10 | 0.850 [0.798, 0.899] | 0.761 [0.667, 0.847] | 0.939 [0.893, 0.977] |
| `arctic-l-v2_bge-reranker-v2-m3_koexp__hupd` (질의 확장 켬) | nDCG@10 | 0.700 [0.648, 0.748] | 0.611 [0.533, 0.686] | 0.789 [0.725, 0.848] |
| | P@5 | 0.720 [0.666, 0.772] | 0.634 [0.550, 0.713] | 0.806 [0.741, 0.869] |
| | RR@10 | 0.855 [0.802, 0.902] | 0.775 [0.683, 0.856] | 0.934 [0.885, 0.977] |

다섯 기록 모두 건너뛴 질의가 0개다. 지금 앱의 조합(`e5-small_ms-marco-minilm__hupd`)은 한국어 0.295, 영어 0.726이었다.

**리랭커 짝 비교.**

```
arctic-l-v2_bge-reranker-v2-m3__hupd - arctic-l-v2__hupd ndcg_at_10
all: +0.0422 [+0.0217, +0.0639]
ko: +0.0631 [+0.0254, +0.0987]
en: +0.0213 [+0.0031, +0.0403]
비열등(여유 0.0200): 통과
우위: 통과

arctic-l-v2_ms-marco-minilm__hupd - arctic-l-v2_bge-reranker-v2-m3__hupd ndcg_at_10
all: -0.0304 [-0.0533, -0.0096]
ko: -0.0653 [-0.1024, -0.0270]
en: +0.0045 [-0.0150, +0.0255]
비열등(여유 0.0200): 통과 못 함
우위: 통과 못 함

arctic-l-v2_ms-marco-minilm__hupd - arctic-l-v2__hupd ndcg_at_10
all: +0.0118 [+0.0001, +0.0243]
ko: -0.0022 [-0.0067, +0.0023]
en: +0.0259 [+0.0044, +0.0497]
비열등(여유 0.0200): 통과
우위: 통과

arctic-l-v2_bge-reranker-v2-m3_dblsig__hupd - arctic-l-v2_bge-reranker-v2-m3__hupd ndcg_at_10
all: -0.0113 [-0.0202, -0.0025]
ko: -0.0196 [-0.0368, -0.0043]
en: -0.0030 [-0.0123, +0.0063]
비열등(여유 0.0200): 통과 못 함
우위: 통과 못 함
```

**리랭커 규칙을 적용한 과정.** D는 첫째 비교, 곧 (arctic + bge-reranker) − arctic이다. 한 언어에서 D의 상한이 0보다 작으면 "해가 확인됐다", 하한이 0보다 크면 "이득이 확인됐다"고 한다.

- 한국어 D는 +0.063 [+0.025, +0.099], 영어 D는 +0.021 [+0.003, +0.040]이다. 두 언어 모두 이득이 확인됐고 해가 확인된 언어는 없다.
- 사용자에게 묻는 경우 셋(규칙 3)을 먼저 본다. 한 언어에서는 해가, 다른 언어에서는 이득이 확인된 경우가 아니다. ms-marco를 붙인 것이 bge-reranker를 붙인 것보다 우위도 아니다(둘째 비교. 한국어에서 0.065 낮고 구간이 0 아래다). 셋째 경우는 규칙 2에 해당할 때만 보는데 해당하지 않는다.
- 규칙 1: 어느 언어에서도 해가 확인되지 않았으므로 bge-reranker-v2-m3를 둔다. 비열등과 우위도 둘 다 채운다.
- 참고(규칙 4): 지금 앱의 리랭커(ms-marco)를 arctic에 붙이면 영어는 +0.026 [+0.004, +0.050]으로 오르고 한국어는 −0.002 [−0.007, +0.002]로 그대로다. 한국어에서는 차이가 보이지 않는다(구간이 0을 걸친다). 왜 그런지는 이 측정으로 가르지 못했다.
- 참고: 지금 앱의 조합에서도 같다. `e5-small_ms-marco-minilm__hupd` − `e5-small__hupd`는 한국어 −0.005 [−0.014, +0.004], 영어 +0.065 [+0.030, +0.104]다(전체 +0.030 [+0.011, +0.050], 비열등 통과, 우위 통과).

**시그모이드를 두 번 걸면.** bge-reranker의 `predict()`는 기본으로 시그모이드를 건 값을 낸다. 앱의 `core/reranker.py:134-137`은 `predict()` 결과에 시그모이드를 한 번 더 건다. ms-marco에서는 그것이 한 번이지만, 모델 이름만 bge-reranker로 바꾸면 두 번이 된다. 두 번 건 기록은 한 번 건 것보다 한국어에서 0.020 낮고 구간이 0 아래다(−0.037에서 −0.004). 영어는 구간이 0을 걸친다. 두 번 걸면 점수가 0.5~0.73 사이로 눌려서 섞을 때 리랭커의 몫이 줄어든다. 계획 7에서 모델을 바꿀 때 원점수를 받아 한 번만 걸도록 고쳐야 한다.

**리랭커가 쓴 시간**(RTX 4090 Laptop, 다른 측정이 돌지 않을 때, 질의 128개 × 30건):

| 리랭커 | 전체 | 질의 하나 |
|---|---|---|
| `bge-reranker-v2-m3` | 60.5초 | 0.473초 |
| `bge-reranker-v2-m3` (시그모이드 두 번) | 59.1초 | 0.462초 |
| `bge-reranker-v2-m3` (질의 확장 켬) | 58.9초 | 0.460초 |
| `ms-marco-minilm` | 4.5초 | 0.035초 |

- bge-reranker는 ms-marco보다 질의 하나에 13배쯤 걸린다. 가중치는 2.27 GB와 0.09 GB다.
- 문서 글이 특허 초록(중앙 731자)이라 길다. 앱의 리랭커 문서 글은 OCR 글 300자까지라 더 짧을 것이고 시간도 덜 들 것으로 보이지만 재지 않았다. CPU 시간도 재지 않았다.
- 규칙은 "해가 없으면 둔다"까지만 정한다. 질의마다 0.5초 가까이 쓰고 nDCG@10 0.02~0.06을 얻는 것이 앱에서 맞는 거래인지는 계획 7이 판단한다.

**질의 확장.** 최종 조합(arctic + bge-reranker)에서 앱의 `core/ko_en_dict.py`의 `expand_query`를 켠 것과 끈 것을 비교했다. 앱 파일을 고치지 않고 읽어서 썼다(sha256 `a6407234773bb605f0cfede2a5a8c88e857950e273ee3fa0b527ba6695c30096`).

```
arctic-l-v2_bge-reranker-v2-m3_koexp__hupd - arctic-l-v2_bge-reranker-v2-m3__hupd ndcg_at_10
all: -0.0044 [-0.0200, +0.0098]
ko: -0.0088 [-0.0387, +0.0207]
en: +0.0000 [+0.0000, +0.0000]
비열등(여유 0.0200): 통과 못 함
우위: 통과 못 함
```

- 확장으로 글이 바뀐 질의는 한국어 64개 중 34개, 영어 64개 중 0개다(`config.expand_changed`). 영어 질의는 하나도 바뀌지 않았고 점수 차이도 정확히 0이다. 사전이 한국어 낱말만 본다는 전제가 맞다.
- 한국어 차이는 −0.009 [−0.039, +0.021]로 구간이 0을 걸친다. 규칙의 셋째 경우다. 지금 앱의 동작(켬)을 유지하고 "차이를 확인하지 못함"으로 적는다. 이득이 확인된 것이 아니다.
- 확장한 뒤에야 자기 카테고리의 이름 단어가 생긴 질의는 1개다(`config.expand_name_word_hits`). 사전이 정답 이름을 넣어 줘서 점수가 오르는 일은 거의 없었다.
- 비교 출력의 "비열등: 통과 못 함"은 한국어 하한(−0.039)이 여유 −0.02 아래라서다. 질의 확장 규칙은 비열등 판정을 쓰지 않는다.
- 이 사전은 e5-small의 약한 한국어를 메우려고 넣은 것이다. arctic은 확장 없이도 한국어 0.557이라(e5-small 0.300) 사전이 할 일이 줄었을 수 있다. e5-small 위에서 확장이 얼마나 돕는지는 재지 않았다.

카테고리별 nDCG@10(한국어/영어, 구간 없음):

| 카테고리 | arctic | + bge-reranker | + ms-marco | + bge-reranker, 확장 켬 |
|---|---|---|---|---|
| bearings | 0.547 / 0.781 | 0.742 / 0.723 | 0.546 / 0.731 | 0.693 / 0.723 |
| brakes | 0.326 / 0.515 | 0.281 / 0.598 | 0.326 / 0.651 | 0.266 / 0.598 |
| clutches_couplings | 0.247 / 0.556 | 0.400 / 0.598 | 0.246 / 0.666 | 0.525 / 0.598 |
| fasteners | 0.808 / 0.900 | 0.832 / 0.872 | 0.808 / 0.856 | 0.814 / 0.872 |
| gears | 0.452 / 0.617 | 0.358 / 0.614 | 0.451 / 0.599 | 0.354 / 0.614 |
| pipes | 0.630 / 0.915 | 0.695 / 0.933 | 0.617 / 0.941 | 0.602 / 0.933 |
| pistons | 0.744 / 0.683 | 0.695 / 0.703 | 0.730 / 0.715 | 0.737 / 0.703 |
| powertrain | 0.806 / 0.865 | 0.853 / 0.883 | 0.806 / 0.857 | 0.827 / 0.883 |
| suspension | 0.773 / 1.000 | 0.888 / 1.000 | 0.774 / 1.000 | 0.888 / 1.000 |
| tires | 0.430 / 0.796 | 0.451 / 0.852 | 0.430 / 0.868 | 0.423 / 0.852 |
| valves | 0.429 / 0.688 | 0.571 / 0.705 | 0.435 / 0.692 | 0.593 / 0.705 |
| vehicle_accessories | 0.914 / 0.858 | 0.918 / 0.927 | 0.914 / 0.880 | 0.918 / 0.927 |
| vehicle_coupling | 0.505 / 0.933 | 0.714 / 1.000 | 0.498 / 0.982 | 0.572 / 1.000 |
| wheels | 0.254 / 0.754 | 0.379 / 0.771 | 0.255 / 0.790 | 0.422 / 0.771 |

- 최종 조합에서 nDCG@10이 0인 질의는 `ko:026`, `ko:027`(brakes), `ko:040`(clutches_couplings) 셋이다. 확장을 켜면 `ko:040`이 빠져 둘이 된다. 한국어 brakes는 arctic을 쓴 어느 조합에서도 0.33을 넘지 못했다(임베딩 후보 중에서는 Qwen3만 0.508이었다).
- bge-reranker를 붙이면 한국어 `gears`(0.452 → 0.358)와 `brakes`(0.326 → 0.281)는 내려간다. 질의가 5개씩이라 이 차이를 읽을 수는 없다.

**한계.**

- 관련성이 카테고리 수준이다. 리랭커가 실제로 하는 일은 같은 카테고리 안에서 더 맞는 문서를 위로 올리는 것인데 그 순서는 재지 못했다. 여기서 확인한 것은 "상위 10건에 같은 카테고리 문서가 더 많이 온다"까지다.
- 리랭커에 준 문서 글은 특허의 제목과 초록이다. OCR 글이 없다.
- 앱은 리랭커 문서 글 맨 앞에 카테고리명을 넣는다(`core/reranker.py:74-100`). 여기서는 넣지 않았다. 카테고리명을 넣으면 카테고리 수준 지표가 정답을 미리 본 값이 된다.
- 언어마다 질의가 64개라 구간이 넓다. 질의 확장처럼 효과가 작은 것은 이 벤치마크로 가를 수 없다.
- 후보 수 30, 가중 0.7은 앱의 지금 값을 그대로 고정했다. 다른 값은 재지 않았다.

**명령.**

```bash
PYTHONUTF8=1 HF_HUB_OFFLINE=1 ../.venv/Scripts/python -m evalkit.textgold --source hupd --embedder arctic-l-v2 --reranker bge-reranker-v2-m3 --name arctic-l-v2_bge-reranker-v2-m3__hupd
PYTHONUTF8=1 HF_HUB_OFFLINE=1 ../.venv/Scripts/python -m evalkit.textgold --source hupd --embedder arctic-l-v2 --reranker ms-marco-minilm --name arctic-l-v2_ms-marco-minilm__hupd --notes "참고: 지금 앱의 리랭커"
PYTHONUTF8=1 HF_HUB_OFFLINE=1 ../.venv/Scripts/python -m evalkit.textgold --source hupd --embedder arctic-l-v2 --reranker bge-reranker-v2-m3 --double-sigmoid --name arctic-l-v2_bge-reranker-v2-m3_dblsig__hupd --notes "참고: 시그모이드를 두 번 건 경우"
PYTHONUTF8=1 HF_HUB_OFFLINE=1 ../.venv/Scripts/python -m evalkit.textgold --source hupd --embedder arctic-l-v2 --reranker bge-reranker-v2-m3 --expand-ko --name arctic-l-v2_bge-reranker-v2-m3_koexp__hupd
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.textgold --compare arctic-l-v2_bge-reranker-v2-m3__hupd arctic-l-v2__hupd
```

### 지표 정의

- 검색의 질의는 한 출처의 test 행이고, 인덱스는 같은 출처의 나머지(train·val) 라벨 있는 행이다. 같은 카테고리면 관련 있다고 본다. 관련 행이 하나도 없는 질의는 빼고 그 수를 기록한다.
- 순위는 코사인 유사도 내림차순이고, 동점은 인덱스 순서(path 오름차순)다.
- P@5 = 상위 5건 중 관련 건수 ÷ 5. AP@10 = Σ(k≤10) P@k·rel_k ÷ min(R, 10)이고 mAP@10은 질의 평균이다. nDCG@10은 관련 여부만 쓰고, RR@10은 상위 10건 안 첫 관련 순위의 역수다.
- 분류의 Top-1, Top-5는 test 이미지마다 0 또는 1이다.
- 탐지의 AP50: 이미지와 클래스별로 예측을 점수 내림차순으로 보면서, 아직 짝이 없는 정답 중 IoU가 가장 큰 것과 IoU 0.5 이상이면 맞은 것으로 센다. 정답 하나에는 예측 하나만 붙는다. 정밀도-재현율 곡선은 전 구간 보간으로 넓이를 구한다. mAP50은 정답이 있는 클래스의 평균이다.
- 탐지의 `map`(mAP50-95): 같은 AP를 IoU 문턱 0.50, 0.55, …, 0.95 열 개에서 구해 평균한 값이다. `ap_<클래스>`는 그 클래스의 열 문턱 평균, `map`은 정답이 있는 클래스의 평균이다. 계획 4부터 탐지 기록에 `map`, `map50`, `ap_*`, `ap50_*`가 함께 들어가고, 계획 2의 기록 `yolov8s-det__synth`에는 `map50`과 `ap50_*`만 있다.
- 탐지 기록의 `config.by_label`은 test 이미지를 `raw_label`(새 합성 출처에서는 배치 프리셋)로 나눠 잰 `map`과 `map50`이다. 구간은 없다.
- 탐지 짝 비교(`python -m evalkit.detection --compare A B --source S [--margin 0.02]`): 두 예측 파일을 같은 test 이미지에서 재고 A − B의 `map`, `map50`, `ap_<클래스>`를 낸다. 구간은 이미지를 1,000번 다시 뽑되 두 예측에 같은 재추출을 써서 구한다(seed 0). 기록은 남기지 않는다.
- 비열등성 여유: 짝 비교의 `map` 차이 구간 하한이 −0.02보다 크면 "통과"다. 새 탐지기가 기준선보다 mAP50-95로 0.02 넘게 나쁘다고 볼 근거가 없다는 뜻이고, 더 낫다는 뜻은 아니다.
- 탐지 운영점(`python -m evalkit.detection --pred F --source S --point [--split val] [--at-threshold T]`): 모든 클래스를 합쳐 IoU 0.5로 센 정밀도, 재현율, F1이다. 정답이 없는 클래스의 예측도 오탐으로 센다. 임계값을 주지 않으면 F1이 가장 큰 예측 점수를 고른다(동점이면 높은 쪽). 운영 임계값은 val 분할에서 고르고 test에는 그 값을 그대로 쓴다.
- 구간은 부트스트랩 백분위 2.5~97.5다. 질의나 이미지를 2,000번 다시 뽑고(탐지는 이미지 1,000번) seed는 0이다.
- 표준 분할의 구간은 질의(이미지)가 서로 독립이라고 보고 구한다. 실제로는 합성 질의가 거의 같은 도면 20장씩 13묶음(유형)이고 텍스트 질의는 한국어·영어 짝이라, 구간과 짝 차이의 구간이 데이터가 받쳐 주는 것보다 좁게 나온다. 1.000에서 폭이 0인 구간은 확실하다는 뜻이 아니다.
- 유형 제외 분할(`python -m evalkit.retrieval … --leave-family-out`)은 색인에서 질의와 같은 유형을 뺀다. 구간과 비교는 카테고리 단위로 다시 뽑는다. 정의와 한계는 "이미지 인코더 선택" 절에 있다.
- 두 기록의 비교(`evalkit.runs.compare_runs`, 명령은 `python -m evalkit.runs --compare A B [--metric 지표]`)는 부분집합 다이제스트와 id가 같을 때만 된다. 분할(표준, 유형 제외)이 다른 기록끼리도 비교하지 않는다. 탐지 기록은 이 명령으로 비교하지 않고(이미지별 점수가 기록에 없다) 위의 탐지 짝 비교를 예측 파일에 쓴다.
- 텍스트 검색(계획 5): 질의는 정답셋의 글이고 문서는 한 출처의 글 전부다. 질의의 카테고리와 문서의 카테고리가 같으면 관련 있다고 본다. 지표는 P@5, nDCG@10, RR@10이고 정의는 위와 같다. 주 지표는 nDCG@10이다. 기록의 `summary`에는 전체 값 옆에 `_ko`와 `_en`이 따로 있다.
- 텍스트 기록의 `config`: `by_category`(카테고리·언어별 nDCG@10 평균, 구간 없음), `docs_by_category`, `seconds`(임베딩과 리랭크 호출에 쓴 시간, 모델을 읽는 시간은 빼고), 그리고 질의 확장을 켰을 때의 `expand_changed`(확장으로 글이 바뀐 질의 수, 언어별), `expand_name_word_hits`(확장한 뒤에야 자기 카테고리의 이름 단어가 생긴 질의 수), `expand_sha256`(앱 사전 파일의 해시).
- 텍스트의 언어별 짝 비교(`python -m evalkit.textgold --compare A B [--metric ndcg_at_10] [--margin 0.02]`): 두 기록의 질의별 점수 차이 A − B를 전체, 한국어 64개, 영어 64개로 따로 낸다. 구간은 각 묶음 안에서 질의를 2,000번 다시 뽑되 두 기록에 같은 재추출을 써서 구한다(seed 0). 다이제스트와 질의 id가 같은 기록끼리만 되고, 기록은 남기지 않는다.
- 텍스트 판정의 두 조건. **비열등**: 두 언어 모두 A − B의 하한이 −0.02보다 크다. **우위**: 비열등이고, 적어도 한 언어에서 하한이 0보다 크다. 여유 0.02는 nDCG@10의 절대값이다. 둘 다 만점이거나 둘 다 0점이면 차이가 0이라 비열등은 통과하고 우위는 통과하지 못한다. "전체" 줄은 판정에 쓰지 않는다.
- 리랭커 규칙이 쓰는 말. 한 언어에서 (리랭커 있음 − 없음)의 상한이 0보다 작으면 그 언어에서 **해가 확인됐다**, 하한이 0보다 크면 **이득이 확인됐다**고 한다. 구간이 0을 걸치면 둘 다 아니다. 해가 없다는 뜻이 아니라 확인하지 못했다는 뜻이다.

### 고정값

- 매니페스트 sha256 `6f6117610dc88a886fee05affa8b1529cc5d727d095182a058cd40717c87e6af` (9,595행, 계획 4에서 `synth_layout` 2,400행과 `synth_layout_ood` 400행을 더한 뒤). 계획 3까지는 `f03f734a6335e01f883f708ae9ba3ecf761acc96a15678c358a028895d436bfe` (6,795행)였다. 옛 6,795행의 분할과 카테고리는 그대로다.
- 합성 부분집합 다이제스트 `8dfb75bd75de118c…` (라벨 있는 synth 행 2,600개, 계획 2·3의 기록 공통).
- 새 출처의 부분집합 다이제스트: `synth_layout` `5a6a625b5414e43f…` (2,400행: train 1,920, val 240, test 240. 프리셋 여섯 개가 각각 320, 40, 40), `synth_layout_ood` `e15b96d623d14754…` (400행 전부 test, 프리셋 네 개가 100씩).
- 부분집합 다이제스트는 path, split, category만 해시한다. 이미지 내용과 영역 상자는 들어가지 않아서, 같은 id로 합성 이미지나 영역 라벨 파일을 다시 만들어도 다이제스트는 그대로다.
- test는 260장(유형마다 20장), 검색 인덱스는 2,340장이다.
- `training` 테스트는 794개가 통과한다(`../.venv/Scripts/python -m pytest`, 경고 없음, 307초, 2026-12-05, 계획 4의 과제 8까지). 계획 3 끝에는 596개였다.
- 계획 5 뒤에는 881개가 통과한다(같은 명령, 경고 없음, 185초, 2026-12-05, 측정이 전부 끝난 뒤).
- 텍스트(HUPD) 다이제스트 `2bca084963bcfd8963732a4292aca196f33bbf48928477cdea24893b8345386f`. 정답셋 파일의 해시와 문서 3,930건의 id, 카테고리, 글을 함께 해시한다. 이미지 쪽 부분집합 다이제스트와 달리 글 내용이 들어가서, 같은 출원 번호에 초록만 바뀌어도 값이 달라진다. 계획 5의 기록 9개가 이 값을 쓴다.
- `results/runs`의 기록은 30개다(계획 4까지 21개, 계획 5가 9개). 앞의 21개는 바뀌지 않았다(`git diff --stat 9434d41 -- results/runs`가 새 파일 9개만 낸다). 매니페스트도 그대로다(계획 5는 행을 더하지 않았다).

### 보류

- 텍스트 기준선(multilingual-e5-small, 그리고 ms-marco-MiniLM-L-6-v2 리랭커를 더한 것): HUPD로 쟀다("텍스트 벤치마크 (HUPD, 계획 5, 2026-12-05)" 절). USPTO로는 여전히 재지 못했다. `python -m evalkit.textgold --name e5-small__uspto`는 "보류: uspto 행이 없다"를 출력하고 2로 끝난다.
- USPTO와 Kaggle 출처의 검색·분류 측정: 데이터가 없다.
- YOLO 분류 기준선은 합성 9개 카테고리로만 학습했다. USPTO가 들어오면 합친 데이터로 다시 학습해 다른 이름(예: `yolov8s-cls-all__synth`)으로 기록한다.
- 탐지의 실도면 정량 평가: 부품표 실데이터 100장의 라벨링이 사용자 작업으로 남아 있어 하지 않았다. 표제란, 치수 영역, 부품표 어느 것도 실제 도면에서 잰 수치가 없다. 계획 4가 실제 그림으로 본 것은 육안 확인 24장이 전부다.
- 대안 탐지기 RT-DETRv2 R18: D-FINE S가 채택 규칙을 통과해서 내려받지도 학습하지도 않았다. 러너는 `--model rtdetrv2-r18`을 받지만 실제 가중치로 돌려 본 적이 없다.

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
- 계획 3이 주 환경에서 쓴 패키지: transformers 4.57.6, huggingface_hub 0.36.2, scikit-learn 1.9.1.
- DINOv3 가중치: B/16 343 MB, L/16 1.21 GB. Hugging Face에서 받았고 사용자 캐시에 있다. 두 저장소는 접근 승인제라 사용자가 직접 승인받고 이 PC에서 로그인했다. 라이선스는 DINOv3 License(Meta 자체 약관)다. 가중치는 저장소에 넣지 않는다.
- 임베딩 추출 시간(synth 2,600장, RTX 4090 Laptop): DINOv3 B/16 @224 2.5분, @448 3분, L/16 @224 3.5분, @448 4.5분(@224 두 번은 가중치 내려받기 포함), OpenCLIP 3분.
- 계획 4가 주 환경에 새로 설치한 패키지: onnx 1.23.2와 그 의존성 ml-dtypes 0.5.4(둘 다 Apache-2.0). `torch.onnx.export`가 onnx를 요구한다. numpy 1.26.4, onnxruntime 1.32.0(CPU 실행기), protobuf 7.36.2는 바뀌지 않았다. Smart App Control은 막지 않았다. 학습에는 이미 있던 transformers 4.57.6과 torchvision 0.20.1을 썼다.
- D-FINE S 가중치: Hugging Face `ustc-community/dfine-small-coco`, 개정 `f79e65b5fbb33ceb9d3ebba042955d7410c608f8`. 받은 파일은 `config.json`과 `model.safetensors` 둘이고 약 41.5 MB다. 사용자 캐시에 있다. 코드와 가중치 모두 Apache-2.0이고 COCO로 학습한 체크포인트다. 접근 승인이 필요 없고 토큰을 보내지 않았다. 가중치와 ONNX는 저장소에 넣지 않는다.
- YOLO 탐지 재학습(계획 4): 시작 가중치 `yolov8s.pt`는 계획 2 때 받은 것을 그대로 썼고 새로 받은 것이 없다. 명령은 `baseline/README.md`의 "배치 흔든 세트" 절에 있다.
- 계획 5는 패키지를 설치하거나 올리지 않았다. 쓴 것은 이미 있던 sentence-transformers 2.7.0, transformers 4.57.6, tokenizers 0.22.2, huggingface_hub 0.36.2, onnxruntime 1.32.0(CPU 실행기), torch 2.5.1+cu124, numpy 1.26.4, loguru 0.8.0이다. `requirements-eval.txt`에 `loguru` 한 줄을 더했다(앱의 `core/ko_en_dict.py`가 import한다. 설치는 이미 돼 있었다). 내려받을 때 huggingface_hub가 `hf_xet`을 설치하라고 안내했지만 설치하지 않았다.
- 계획 5가 받은 모델 여섯(합계 8.65 GB, 사용자의 Hugging Face 캐시). 전부 접근 승인이 필요 없고, 받을 때 `HF_HUB_DISABLE_IMPLICIT_TOKEN=1`로 토큰을 보내지 않았다. 받은 가중치는 safetensors와 ONNX뿐이고 pickle 파일(`*.bin`, `*.pt`, `*.pkl`, `*.msgpack`)은 받지 않았다. `trust_remote_code`는 쓰지 않았다. 측정은 전부 `HF_HUB_OFFLINE=1`로 돌렸다.

| 키 | 저장소 | 개정 | 받은 것 | 크기 (B) | 가중치 라이선스 |
|---|---|---|---|---|---|
| `e5-small` | `intfloat/multilingual-e5-small` | `614241f622f53c4eeff9890bdc4f31cfecc418b3` | `model.safetensors`, 토크나이저, 설정 | 487,726,239 | MIT |
| `ms-marco-minilm` | `cross-encoder/ms-marco-MiniLM-L6-v2` | `233902d25c440f23af6f7d6e94d2946bac0bee0a` | `model.safetensors`, 토크나이저, 설정 | 91,815,758 | Apache-2.0 |
| `arctic-l-v2` | `Snowflake/snowflake-arctic-embed-l-v2.0` | `ac6544c8a46e00af67e330e85a9028c66b8cfd9a` | `model.safetensors`, 토크나이저, 설정 | 2,288,151,500 | Apache-2.0 |
| `qwen3-emb-0.6b` | `Qwen/Qwen3-Embedding-0.6B` | `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` | `model.safetensors`, 토크나이저, 설정 | 1,207,470,234 | Apache-2.0 |
| `bge-m3` | `BAAI/bge-m3` | `5617a9f61b028005a4858fdac845db406aefb181` | `onnx/model.onnx`, `onnx/model.onnx_data`, `onnx/Constant_7_attr__value`, `tokenizer.json` | 2,284,709,191 | MIT |
| `bge-reranker-v2-m3` | `BAAI/bge-reranker-v2-m3` | `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e` | `model.safetensors`, 토크나이저, 설정 | 2,288,173,057 | Apache-2.0 |

- 앱 설정은 리랭커를 `cross-encoder/ms-marco-MiniLM-L-6-v2`로 적는다. 등록부의 `cross-encoder/ms-marco-MiniLM-L6-v2`와 같은 모델이고, 하이픈이 든 이름은 옛 이름이다.
- HUPD: 데이터셋 `HUPD/hupd`, 개정 `f570a84b03663180b6034c1f7f4c15864f94385e`, CC BY-SA 4.0. 받은 파일 셋은 합계 5.57 GB(5,569,349,076 B)이고 데이터 루트의 `raw/hupd/data/`에 있다. 파일별 크기와 sha256은 "텍스트 벤치마크" 절에 있다. 데이터와 거기서 뽑은 글은 저장소에 넣지 않는다.

### 다음 계획으로 넘기는 것 (계획 2, 2026-12-05)

- 새 모델은 임베딩 npz나 예측 파일만 내면 같은 명령으로 잰다.
  - 검색: `evalkit.retrieval.save_embeddings`로 쓴 npz → `python -m evalkit.retrieval --emb FILE --source synth --name <모델>__synth --model "<이름>"`
  - 분류: 한 줄에 `{"path", "top": [[카테고리, 확률], …]}`인 JSONL → `python -m evalkit.classification --pred FILE --source synth --name … --model …`
  - 탐지: `{"file_name", "category", "bbox": [x, y, w, h], "score"}` 목록 JSON(원본 이미지 픽셀) → `python -m evalkit.detection --pred FILE --source synth --name … --model …`
  - 텍스트: `python -m evalkit.textgold --name … [--rerank]`. 다른 임베더는 `evaluate_text`에 질의·문서 임베딩 함수를 넘긴다. → 계획 5에서 --source, --embedder, --reranker, --compare를 더했고 --rerank는 없앴다
  - 공통 옵션은 `--notes`, `--overwrite`, `--runs-dir`다. 기록 이름은 `<모델>__<출처>`로 쓴다.
  - 입력에 NaN이나 inf가 있거나, 분류·탐지에 잴 대상(test 행, 정답 상자)이 없으면 수치를 내지 않고 오류로 멈춘다.
- 채택은 `evalkit.runs.compare_runs(a, b, 지표)`가 내는 차이의 구간으로 판단한다. 탐지는 짝 비교가 없으니 두 탐지기 각자의 구간을 본다. → 계획 4에서 탐지 짝 비교(`python -m evalkit.detection --compare`)를 더했다.
- 분류와 검색에 쓰는 이미지는 `evalkit.regions.load_eval_image`로 읽는다. 합성 도면은 표제란과 부품표가 가려져 나온다. 학습 데이터를 만들 때도 같다(`evalkit.export_yolo`가 그렇게 한다).
- 계획 3을 시작하기 전에 정할 것: 지금의 합성 벤치마크는 기준선이 이미 1.000이라 모델을 고르는 데 쓸 수 없다. 길은 셋이다. USPTO나 Kaggle 데이터를 기다린다. 위에 적은 "유형을 뺀 분할"을 검색 평가기에 넣는다. 합성 생성기를 어렵게 만든다(유형 안 변형을 늘리거나 같은 카테고리의 유형을 늘린다). → 계획 3에서 둘째 길을 택했다.
- 기준선 환경과 산출물의 위치: `01_CAD/.venv-yolo`, 그리고 데이터 루트 아래 `derived/yolo_cls`(166 MB), `derived/yolo_det`(291 MB), `derived/yolo_runs`(104 MB, 가중치·로그·예측 파일), `eval/emb/openclip-vit-l-14__synth.npz`. 전부 git이 무시한다.
- ultralytics를 다시 돌릴 때는 `YOLO_CONFIG_DIR`을 `derived/yolo_runs/config`로 두고 `YOLO_AUTOINSTALL=false`, `PYTHONUTF8=1`을 건다. 설정 파일에서 `sync`는 False이고 `datasets_dir`, `weights_dir`, `runs_dir`은 `derived/yolo_runs` 아래로 바꿔 두었다. 기본값은 저장소 옆 폴더를 가리킨다.
- 주 환경의 pytest는 `pytest.ini`가 이미 `-q`를 건다. 명령에 `-q`를 또 붙이면 "N passed" 줄이 사라진다.

### 다음 계획으로 넘기는 것 (계획 3, 2026-12-05)

- 결정: 이미지 인코더는 OpenCLIP ViT-L-14(`datacomp_xl_s13b_b90k`)를 유지한다. 앱 코드는 계획 3에서 건드리지 않았다.
- 계획 7, 임베더: 앱 `ImageEmbedder`와 `embed_text` 호출부 세 곳(`pipeline.py:916`, `weight_tuner.py:127`, `benchmark.py:336`), `open_clip`을 직접 import하는 세 파일 다섯 곳(`core/benchmark.py:212,481`, `core/embeddings.py:60,98`, `scripts/preload_models.py:15`)은 그대로 둔다. 텍스트로 이미지를 찾는 경로도 그대로다. 대신 앱의 임베더가 같은 가린 이미지에서 데이터 루트의 `eval/emb/openclip-vit-l-14__synth.npz`와 코사인 0.999 이상으로 맞는지 확인한다. 분류 헤드가 이 임베딩으로 학습됐기 때문이다.
- 계획 7, 분류: `DrawingClassifier`를 YOLO 분류기에서 임베딩 위 헤드로 바꿀 수 있다. 헤드 `.npz`(키 `classes`, `weight`, `bias`, `meta`)를 `softmax(x·Wᵀ + b)`로 쓰고, `x`는 색인에 넣는 것과 같은 L2 정규화 임베딩이다. 헤드의 `meta`(encoder, resolution, revision)를 임베더 설정과 대조한다. kNN으로 할지 선형 헤드로 할지는 정하지 않았다(둘 다 1.000). 이 헤드는 표제란·부품표를 가린 합성 도면 9개 카테고리로 학습했고, 앱은 가리지 않은 도면을 넣는다. 앱 쪽 분류 테스트는 계획 7의 몫이다.
- 계획 7, 벡터DB: 컬렉션 메타데이터 검사에 차원만이 아니라 모델 이름을 넣는다. OpenCLIP ViT-L-14와 DINOv3 B/16이 둘 다 768차원이다.
- 실제 도면(USPTO 등)이 들어오면: 같은 명령으로 OpenCLIP과 DINOv3를 표준 분할에서 다시 재고, 이 결정을 다시 본다. 후보는 L/16이다(규칙이 고른 것은 @224, 기준선에 가장 가까운 것은 @448). 헤드도 그때 다시 학습하고 C 격자를 넓힌다. DINOv3로 바꾸게 되면 텍스트로 이미지를 찾는 경로를 따로 마련해야 한다(DINOv3에는 텍스트 인코더가 없다).
- 계획 4~6: 유형 제외 분할과 `--compare`를 같은 방식으로 쓸 수 있다. 규칙을 정할 때 알아 둘 점: 두 모델이 모두 0점인 카테고리가 둘 이상이면 "차이의 하한 > 0" 조건은 채울 수 없다.
- 데이터 루트에 새로 생긴 것(전부 git 무시): `eval/emb/dinov3-vit{b,l}16-{224,448}__synth.npz` 네 개(약 39 MB), `eval/preds/openclip-vit-l-14-{knn10,linear}__synth.jsonl`과 옆의 `.meta.json`, `models/cls_head/openclip-vit-l-14__synth9.npz`.
- 새 임베딩 추출기를 만들면 `Embeddings.meta`에 `encoder`, `resolution`, `revision`을 적는다. 없으면 선형 헤드가 받지 않는다.

### 다음 계획으로 넘기는 것 (계획 4, 2026-12-05)

- 결정: 탐지기는 D-FINE S이고, 재시도 설정으로 학습한 가중치를 쓴다. 앱 코드는 계획 4에서 건드리지 않았다.
- 채택한 ONNX: `<데이터 루트>/derived/detr/dfine-s__synth_layout-r2/onnx/detector.onnx`, 41,409,236 B, sha256 `240a53e7971ad55769f899a9e90bb236220393563abc82a6130db92e77395e9d`. 옆의 `detector.json`이 계약을 적는다(키 `format`, `classes`, `input_size`, `resize`, `mean`, `std`, `inputs`, `outputs`, `num_queries`, `opset`, `onnx_sha256`, `model_id`, `revision`, `trained_on`, `subset_digest`). 둘 다 git에 없다. 앱에 넣을 때는 두 파일을 같이 옮기고 sha256을 대조한다. `detector.json`의 `subset_digest`(`ab2509ea…`)는 학습에 쓴 train 1,920행의 것이라, 출처 전체로 구한 기록의 다이제스트와 다르다.
- 클래스 순서: 0 `title_block`, 1 `dimension_area`, 2 `parts_table`. `dimension_area`는 "치수가 붙은 뷰"다.
- 입력 계약: `images`는 float32 (N, 3, 640, 640), RGB, 0~1이고 비율을 지키지 않고 640×640으로 늘린다(BILINEAR). 평균·표준편차 정규화는 없다. 투명도가 있는 이미지는 흰 바탕에 합성한다. `orig_target_sizes`는 int64 (N, 2)이고 순서는 (너비, 높이)다.
- 출력 계약: `labels` int64 (N, 300), `boxes` float32 (N, 300, 4) xyxy 원본 픽셀, `scores` float32 (N, 300). NMS는 그래프에도 없고 뒤에 붙일 필요도 없다. 배치 축만 동적이고 opset 17이다. 상자가 이미지 밖으로 조금 나갈 수 있어 `to_detections`가 잘라 낸다.
- 추론 코드: `evalkit/onnx_detect.py`는 torch와 transformers를 import하지 않는다(시험이 강제한다). `load_detector(경로)`가 곁 파일을 읽고 sha256을 대조하고, `detect(det, [PIL 이미지])`가 이미지마다 `[{"category", "bbox": [x, y, w, h], "score"}]`를 돌려준다. 기본값은 점수 0.001 이상, 이미지당 100개다. 앱은 이 모듈을 그대로 쓰거나 `to_rgb`, `preprocess_image`, `to_detections` 세 함수를 옮기면 된다.
- 실행 환경: onnxruntime 1.32.0의 `CPUExecutionProvider`만 써 봤다. CPU에서 장당 0.4초다(읽기와 전처리 포함, 배치 8). GPU 실행기는 설치하지도 재지도 않았다.
- 운영 임계값: val에서 고른 값은 `0.9631091952323914`다. 분포 안 test에서 F1 0.998이고, 처음 보는 배치에서는 재현율이 0.734다. 앱의 기본 임계값으로 그대로 쓰지 않는다. 실제 도면의 검증 세트가 생기면 거기서 다시 고른다. val에서 F1이 1.000인 구간은 0.888~0.963이고 0.963은 그 위쪽 끝이다(아래 끝 0.889에서는 분포 밖 재현율 0.797). 지금 아는 것은 임계값을 낮추면 재현율이 돌아온다는 것까지다(분포 밖 test에서 0.169일 때 재현율 0.941, 정밀도 0.897. test에서 본 값이라 채택한 값이 아니다).
- 알고 넘기는 약점: 처음 보는 배치의 부품표(AP 0.780으로 YOLO보다 0.166 낮고, 프리셋 `tl_grid`의 mAP50-95는 0.605), 실제 매뉴얼의 부품 목록 표(3장 중 0장), 치수 없는 그림을 `dimension_area`로 잡는 오탐(24장에 2개). 실도면 정량 평가는 없다. 부품표 실데이터 100장의 라벨링이 끝나면 그 출처로 `python -m evalkit.onnx_detect --out`과 `python -m evalkit.detection --pred`를 같은 방식으로 돌린다.
- 다시 학습할 때: `python -m evalkit.candidates.detr_finetune --source synth_layout --model dfine-s --out DIR --epochs 60 --lr 5e-5 --workers 8`, 이어서 `python -m evalkit.candidates.detr_export --model-dir DIR/best --out DIR/onnx`. 같은 명령이 같은 가중치를 내지 않는다(`--seed`가 새 분류 층의 초기값을 정하지 않는다). 다시 학습하기 전에 `detr_finetune.main`에서 `load_model` 앞에 `torch.manual_seed(args.seed)`를 넣어 모델 쪽 난수도 고정한다(계획 4에서는 하지 않았다. 채택한 가중치는 고정하지 않은 코드로 학습했다). 다시 학습하면 판정부터 다시 한다.
- 탐지를 다시 학습하게 되면 먼저 검토할 것: val이 분포 안 프리셋뿐이라 체크포인트와 임계값이 분포 안에 맞춰진다(재시도 학습은 에폭 12부터 val이 1.000이라 그 뒤 에폭을 가를 수 없었다). test의 분포 밖 프리셋과 겹치지 않는 "처음 보는 배치" 프리셋을 val에 따로 두는 방법이 있다. 마지막 검토의 권고이고 계획 4에서는 하지 않았다.
- 사용자 결정(2026-12-05): 다시 학습해도 판정이 유지되는지는 계획 7에서 탐지기를 앱에 넣기 전에 확인한다. 계획 4에서는 하지 않았다. 순서는 seed 고정 한 줄, 같은 재시도 설정으로 한두 번 더 학습, 같은 짝 비교다. 여러 번의 결과를 어떻게 합쳐 판정할지는 돌리기 전에 정한다. YOLO 기준선도 한 번 학습한 값이라는 점을 그때 같이 본다.
- 다른 탐지기 후보를 잴 때: 예측 JSON만 내면 `python -m evalkit.detection --compare <후보 예측> <데이터 루트>/derived/yolo_runs/det_layout_test_preds.json --source synth_layout --margin 0.02`와, 같은 명령에 `det_layout_ood_test_preds.json`과 `--source synth_layout_ood`를 넣은 것으로 같은 판정을 한다. D-FINE S의 예측은 `derived/detr/dfine-s__synth_layout-r2/preds_{val,test,ood}.json`에 있다.
- 데이터 루트에 새로 생긴 것(전부 git 무시): `images/synth_layout`, `images/synth_layout_ood`, `dxf/synth_layout`, `dxf/synth_layout_ood`, `labels/synth_layout_regions.coco.json`, `labels/synth_layout_ood_regions.coco.json`, `derived/det_prior/`(위치 사전분포 예측 둘), `derived/yolo_det_layout`, `derived/yolo_det_layout_ood`(YOLO용 내보내기 사본), `derived/yolo_runs` 아래의 `det_layout_*`·`det_oldfit_layout_*` 예측과 `train_det_layout.log`, `derived/detr/`(두 설정의 `best`, `onnx`, `log.jsonl`, `run.json`, 예측 파일, 학습 로그), `derived/manifest_before_plan4.json`(계획 4 전의 매니페스트 사본).

### 다음 계획으로 넘기는 것 (계획 5, 2026-12-05)

- 결정 셋. 전부 측정 전에 적어 둔 규칙이 낸 것이고, 사용자에게 물어 정한 것은 없다. 앱 코드는 계획 5에서 건드리지 않았다.
  - 텍스트 임베딩: `intfloat/multilingual-e5-small`에서 `Snowflake/snowflake-arctic-embed-l-v2.0`으로 바꾼다. nDCG@10이 한국어 0.300 → 0.557, 영어 0.661 → 0.767이다.
  - 리랭커: `cross-encoder/ms-marco-MiniLM-L6-v2`에서 `BAAI/bge-reranker-v2-m3`로 바꿔서 둔다. arctic 위에서 한국어 +0.063, 영어 +0.021이다. GPU에서 질의 하나에 0.47초를 쓰므로, 켠 채로 둘지는 앱의 응답 시간을 보고 계획 7에서 정한다.
  - 한국어 질의 확장(`core/ko_en_dict.py`의 `expand_query`): 지금대로 켜 둔다. 켠 것과 끈 것의 차이를 확인하지 못했다(한국어 −0.009 [−0.039, +0.021]).
  - 최종 조합(arctic + bge-reranker, 확장 끔)은 한국어 0.620, 영어 0.789다. 지금 앱의 조합(e5-small + ms-marco)은 한국어 0.295, 영어 0.726이었다.
  - 앱이 실제로 돌릴 구성(확장 켬, `arctic-l-v2_bge-reranker-v2-m3_koexp__hupd`)의 nDCG@10은 전체 0.700, 한국어 0.611, 영어 0.789다. 위의 확장 끈 값(전체 0.704, 한국어 0.620)과 구간이 겹쳐 차이를 읽을 수 없다.
- 고른 모델의 계약.
  - 임베딩: `Snowflake/snowflake-arctic-embed-l-v2.0`, 개정 `ac6544c8a46e00af67e330e85a9028c66b8cfd9a`, 1024차원, CLS 풀링(저장소의 `1_Pooling/config.json`), L2 정규화 뒤 코사인. 측정은 512 토큰에서 잘랐다(`evalkit/text_models.py:9, 115`의 `max_seq_length = 512`). arctic 저장소에는 `sentence_bert_config.json`이 없어서 앱이 그대로 읽으면 토크나이저 한계 8,192 토큰이 쓰인다. 측정과 맞추려면 앱도 임베더에 `max_seq_length = 512`를 줘야 한다(지금 앱은 주지 않는다. `core/embeddings.py:238`은 `SentenceTransformer(self.model_name)`만 부른다). 가중치는 `model.safetensors` 2.27 GB, Apache-2.0.
  - 리랭커: `BAAI/bge-reranker-v2-m3`, 개정 `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`. 원점수에 시그모이드를 한 번 걸고, 임베딩 상위 30건에 `0.7 × 리랭커 + 0.3 × 코사인`. 측정은 512 토큰에서 잘랐다. 앱의 식은 다르다. 0.3을 하이브리드 점수(이미지+텍스트+GNN)에 걸고(`core/reranker.py:139-154`, `config/settings.py:117`) 후보는 하이브리드 순위의 `top_k × 3`이다(`core/pipeline.py:928, 940-941`). 측정은 텍스트 코사인만으로 했고 앱의 식은 이 측정으로 잰 것이 아니다. 이 측정을 근거로 앱의 식을 코사인으로 바꾸지 않는다. 가중치는 `model.safetensors` 2.27 GB, Apache-2.0.
  - 접두어 규칙(네 모델):

| 모델 | 질의 앞 | 문서 앞 |
|---|---|---|
| `intfloat/multilingual-e5-small` | `query: ` | `passage: ` |
| `Snowflake/snowflake-arctic-embed-l-v2.0` | `query: ` | 없음 |
| `BAAI/bge-m3` | 없음 | 없음 |
| `Qwen/Qwen3-Embedding-0.6B` | `Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:` (뒤에 공백 없이 질의) | 없음 |

- 앱에서 고칠 곳과 이유.
  - `core/embeddings.py:208-` `TextEmbedder`: 접두어를 모델별 규칙으로 바꾼다. 지금의 `_E5_PREFIXES`(218줄)는 모델 이름이 `intfloat/e5-`나 `intfloat/multilingual-e5-`로 시작할 때만 접두어를 붙인다. 이름만 arctic으로 바꾸면 질의에 `query: `가 붙지 않는다. arctic 저장소의 설정에는 `prompts: {"query": "query: "}`가 있지만 `default_prompt_name`이 null이라 저절로 붙지도 않는다. arctic은 질의에만 `query: `를 붙이고 문서(`embed_passage`)에는 아무것도 붙이지 않는다. 주석의 "384차원"도 고친다.
  - `config/settings.py:71` `text_embedding_model`을 실제로 연결한다. 설정값은 있는데 `TextEmbedder()`를 인자 없이 만드는 곳이 다섯 군데라 기본값(e5-small)이 쓰인다: `core/pipeline.py:212`, `core/benchmark.py:316`, `scripts/enhance_embeddings.py:115`, `scripts/rebuild_embeddings.py:147`, `scripts/reindex_embeddings.py:130`. 모델 이름이 박힌 곳이 더 있다: `core/embeddings.py:220`(기본 인자), `scripts/preload_models.py:26-29`.
  - `core/reranker.py:134-137`: `predict(pairs, activation_fct=torch.nn.Identity())`로 원점수를 받아 시그모이드를 한 번만 건다. 지금 코드는 `predict(pairs)`의 결과에 시그모이드를 건다. ms-marco는 기본 출력이 원점수라 한 번이지만, bge-reranker는 기본 출력에 이미 시그모이드가 걸려 있어서 모델 이름만 바꾸면 두 번 걸린다. 두 번 건 기록은 한 번 건 것보다 한국어 nDCG@10이 0.020 낮았다(−0.037에서 −0.004).
  - 리랭커 이름이 적힌 곳: `config/settings.py:116`, `core/pipeline.py:193`, `core/reranker.py:44`와 7줄 docstring("사용 모델: …(22MB, 빠름)"). 모두 옛 이름 `cross-encoder/ms-marco-MiniLM-L-6-v2`다. `core/reranker.py:62`는 `CrossEncoder`에 `max_length`를 주지 않는다. 두 새 모델의 토크나이저 한계는 8,192 토큰이라, 측정과 맞추려면 512를 준다(앱의 글은 OCR 300~500자라 평소에는 닿지 않는다).
  - `core/reranker.py:74-100` `_build_document_text`: 리랭커 문서 글 맨 앞에 카테고리명을 넣는다. `core/pipeline.py:370-393` `_build_rich_text`: 색인하는 글이 OCR + 카테고리명 + 카테고리 키워드다. 설계 6.5대로 OCR + 출처 메타데이터(특허는 제목·초록)로 바꾸고 카테고리명과 키워드는 뺀다. `core/pipeline.py:919-921`은 질의에 카테고리 키워드를 붙인다. 함께 비울 것: `app/data/category_keywords.json`, `CATEGORY_MATERIAL_MAP`(`core/pipeline.py:39`), `core/category_prompts.py`. 이 계획의 수치는 전부 이런 보강 없이 잰 값이다.
  - 그대로 두면 되는 것: 질의 확장은 임베딩에 넣는 질의에만 쓰고(`core/pipeline.py:912-913`) 리랭커에는 원래 질의를 준다(`core/pipeline.py:941`). 측정도 그렇게 했다.
  - 차원이 384에서 1024로 바뀐다. 텍스트 컬렉션(`core/vector_store.py:49-52`, 이름은 `<chroma_collection_name>_text`이고 기본은 `drawings_text`)을 다시 만들어야 한다. 컬렉션 메타데이터에 모델 이름과 개정을 넣는다(계획 3의 인계와 같다). 문서 쪽 접두어가 `passage: `에서 없음으로 바뀌므로 옛 임베딩을 섞어 쓸 수 없다.
  - 환경: 고른 두 모델은 safetensors라 앱의 핀(`torch>=2.0.0,<2.6.0`, `sentence-transformers>=2.2.0,<3.0.0`) 안에서 읽힌다. ONNX 실행이나 torch 2.6은 필요 없다(그것은 BGE-M3를 골랐을 때의 일이었다). 측정한 판은 sentence-transformers 2.7.0과 transformers 4.57.6이다. arctic의 설정이 2.7.0.dev0으로 만들어져 있어 읽을 때 판이 다르다는 안내가 stderr에 한 줄 찍힌다(결과에는 영향이 없었다). 앱의 `requirements.txt`에는 transformers 줄이 없고 sentence-transformers의 하한이 2.2.0이라, 더 낮은 판에서 arctic이 읽히는지는 확인하지 않았다.
  - 앱 시험 `tests/test_embeddings.py`는 모델 이름으로 접두어 규칙을 시험한다. 규칙을 바꾸면 같이 고친다.
  - 크기와 속도: 두 모델 모두 2.27 GB다(지금은 0.47 GB와 0.09 GB). GPU에서 arctic은 질의 하나 5 ms, 문서 3,930건 33~38초였다. CPU 속도와 GPU 메모리는 재지 않았다.
- 재지 못한 것.
  - 한국어 문서. 말뭉치가 영어뿐이라 한국어 질의의 수치는 전부 "한국어로 영어 문서 찾기"다.
  - OCR 글이 든 문서. 앱이 실제로 색인하는 짧고 깨진 글에서 순위가 같을지는 모른다. 합성 도면의 글로 하는 평가도 하지 않았다(매니페스트에 글이 없다). OCR 글이 생기면 `meta/<출처>.jsonl` 형식(`doc_id`, `title`, `abstract`, `ipc`)으로 넣고 `evalkit/textgold.py`의 `TEXT_SOURCES`에 출처 이름을 더해 같은 평가기로 잰다. `load_meta_corpus`(142~143줄)의 `except KeyError`는 `try` 안에서 난 모든 `KeyError`(행에 키가 없는 경우 포함)를 "알 수 없는 IPC 분류"로 보고하므로, 출처를 더할 때 오류 메시지가 원인을 잘못 가리킬 수 있다. 그때 좁힌다.
  - 같은 카테고리 안의 세부 순서. 리랭커의 본래 일이지만 정답셋이 카테고리 수준이다.
  - USPTO 실데이터. `--source uspto`는 여전히 "보류"를 낸다.
  - BGE-M3의 torch 값. ONNX 파일로만 쟀다.
  - e5-small 위에서 질의 확장이 돕는지, 리랭커의 CPU 속도, 후보 수 30과 가중 0.7 말고 다른 값.
- 알고 넘기는 약점: 한국어 `brakes`, `clutches_couplings`, `gears`, `wheels` 질의는 최종 조합에서도 0.28~0.40이다(확장을 켠 기록에서는 한국어 brakes 0.266, gears 0.354, wheels 0.422, clutches_couplings 0.525라 이 범위를 벗어나는 것이 있다). 한국어 brakes 질의 `ko:026`은 arctic을 쓴 다섯 조합 모두에서 0점이고, `ko:027`은 bge-reranker를 붙인 세 조합에서 0점이다. 정답셋의 질의 글을 실제 문서와 대조해 본 적이 없어서, 모델의 한계인지 질의의 문제인지 가르지 못했다.
- 닫지 못한 것: MS MARCO 약관(비상업 연구용 데이터)이 그것으로 학습한 가중치에 어디까지 미치는가. 법률 판단이라 닫지 못했다. 고른 리랭커 bge-reranker-v2-m3는 BGE-M3에서 출발했고 BGE-M3의 학습 자료 목록에 MS MARCO가 있으므로 여기에 해당한다. 고른 임베딩 arctic은 모델 카드가 학습 데이터를 밝히지 않아 해당하는지 모른다("없다"가 확인된 것이 아니다). 바꾸기 전의 두 모델(e5-small, ms-marco 리랭커)도 해당하므로 이 결정으로 새로 생긴 문제는 아니다. 확인한 것은 배포자가 가중치에 Apache-2.0을 명시했다는 데까지다.
- 같은 기록으로 판정만 다시 하는 법. 다시 잴 필요가 없다.
  - 임베딩 순서를 바꾼다(예: Qwen3 먼저). arctic과 Qwen3는 서로 우위가 아니므로 먼저 둔 쪽이 남는다.
  - 여유를 바꾼다: `--compare A B --margin 0.01`.
  - 리랭커를 "이득이 보일 때만 둔다"로 바꿔도 결론은 같다(두 언어 모두 이득이 확인됐다).
- 다른 후보를 재는 법: `evalkit/text_models.py`의 등록부에 한 줄을 더하고(저장소, 40자 개정, 차원, 접두어, 받을 파일), 내려받기 승인을 받은 뒤 `python -m evalkit.text_models --fetch KEY`, `--check KEY`, `python -m evalkit.textgold --source hupd --embedder KEY --name KEY__hupd`, `--compare KEY__hupd arctic-l-v2__hupd` 순으로 돌린다. 받기는 `HF_HUB_DISABLE_IMPLICIT_TOKEN=1`, 측정은 `HF_HUB_OFFLINE=1`로 한다.
- 새로 생긴 것(전부 git 밖).
  - 데이터 루트: `raw/hupd/data/`의 tar 셋(5.57 GB. 말뭉치를 다시 만들 일이 없으면 지워도 된다. `meta/hupd.source.json`에 sha256이 있다), `meta/hupd.jsonl`(3.5 MB, 측정에 필요하다), `meta/hupd.source.json`.
  - Hugging Face 캐시(`~/.cache/huggingface/hub/`) 아래 `models--intfloat--multilingual-e5-small`, `models--cross-encoder--ms-marco-MiniLM-L6-v2`, `models--Snowflake--snowflake-arctic-embed-l-v2.0`, `models--Qwen--Qwen3-Embedding-0.6B`, `models--BAAI--bge-m3`, `models--BAAI--bge-reranker-v2-m3`. 합계 8.65 GB다. 앱에 쓸 것은 arctic과 bge-reranker 둘이고, 떨어진 후보 둘(Qwen3 1.21 GB, BGE-M3 2.28 GB)은 폴더째 지워도 된다.
