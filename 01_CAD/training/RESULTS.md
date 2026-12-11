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

### 계획 7: OCR 설치 (2026-12-06)

- `pip install "paddlepaddle>=3.0,<4" "paddleocr>=3.0,<4"`로 paddlepaddle 3.3.1(CPU 빌드), paddleocr 3.8.0, paddlex 3.8.0, opencv-contrib-python 4.10.0.84를 포함한 새 패키지 26개를 설치했다. Smart App Control은 막지 않았다.
- 기존 패키지 중 바뀐 것은 PyYAML 하나다(6.0.4 → 6.0.2). paddlex 3.0~3.8이 모두 `PyYAML==6.0.2`를 고정하기 때문이고, 사용자가 2026-12-06에 이 내림을 승인했다. 설치 전후 `pip freeze`를 견주면 지워진 줄은 `PyYAML==6.0.4` 하나이고 더해진 줄은 27개다.
- `pip check`는 `kubernetes 37.0.3 has requirement PyYAML>=6.0.3, but you have pyyaml 6.0.2.` 한 줄을 낸다. kubernetes는 chromadb의 전이 의존성이고, 앱이 쓰는 chromadb 로컬 클라이언트는 kubernetes를 import하지 않으므로 앱에는 영향이 없다.
- 한 프로세스에서 `torch.zeros(1).cuda()`, `paddle.utils.run_check()`, `import cv2`를 차례로 돌렸고 오류 없이 끝났다(paddle은 CPU에서 돈다).
- `01_CAD/app/requirements.txt`의 핀을 `paddlepaddle>=3.3.0,<4.0.0`, `paddleocr>=3.8.0,<4.0.0`, `opencv-contrib-python>=4.10.0,<5.0.0`, `ezdxf>=0.18.0,<1.0.0`으로 맞췄다.

OCR 모델(모두 `https://huggingface.co/PaddlePaddle/<이름>`에서 받았고, 라이선스는 apache-2.0, 형식은 json·yml·`inference.pdiparams`):

| 모델 | 쓰는 모드 | 크기(바이트) | 저장소 sha |
|---|---|---|---|
| PP-OCRv5_server_det | 기본 | 88,356,628 | ca867c897ecbca8873081573a802ad70d499cb94 |
| korean_PP-OCRv5_mobile_rec | 기본, 빠른 | 13,894,248 | c02ecaf1f22bfd1c618cce154fd19185b47e663a |
| PP-LCNet_x1_0_doc_ori | 기본 | 6,870,359 | d3b95a6dff5fe8a94f2748e12b61cb26818a0df8 |
| UVDoc | 기본 | 32,253,154 | 16c3f0ea9c2f0c6a57e24160f7eeaa7574613fa3 |
| PP-LCNet_x1_0_textline_ori | 기본 | 6,856,668 | cd237a44b0e359d4fe38310a416203cf7403faa5 |
| PP-OCRv5_mobile_det | 빠른 | 4,944,306 | 0d63e78e2b680928f6b1747d76a08db6e645efb7 |

- 빠른 모드가 한국어 인식 모델을 쓰도록 고쳤다. paddleocr 3.x는 모델 이름을 하나라도 받으면 `lang`을 버린다. 빠른 모드는 검출 모델 이름만 주었기 때문에 인식 모델이 파이프라인 기본값 PP-OCRv6_medium_rec로 떨어졌고, 이 모델의 문자 사전에는 한글이 없다. 이제 인식 모델도 `korean_PP-OCRv5_mobile_rec`로 이름을 준다. 그래서 빠른 모드는 `lang`과 상관없이 이 한국어 인식 모델을 쓴다. PP-OCRv6_medium_rec는 받지 않았다.
- 캐시 폴더 `~/.paddlex/official_models`에는 위 여섯 폴더만 있다. 파일마다 크기가 Hugging Face 목록과 같다. 각 폴더의 hf 메타데이터에 적힌 sha도 위 표와 같다. `inference.pdiparams`의 첫 바이트는 여섯 개 모두 `0x00`이다(pickle 표지 `0x80`이 아니다). `*.pdparams`, `*.pkl`, `*.pt`, `*.bin`, `*.msgpack` 파일은 없다.
- paddle 3.3.1 CPU 빌드의 oneDNN 실행기는 이 모델들에서 `NotImplementedError: (Unimplemented) ConvertPirAttribute2RuntimeAttribute not support [pir::ArrayAttribute<pir::DoubleAttribute>]`를 낸다. 그래서 `core/ocr.py`의 두 `PaddleOCR(...)` 호출에 `enable_mkldnn=False`를 준다. 이것은 진행자의 결정이고, 설치된 paddle 판은 바꾸지 않았다.
- synth 도면(`images/synth/adapter/adapter_00000.png`)을 `DrawingOCR(lang="korean")`으로 읽었다. 빠른 모드는 34.6초, 기본 모드는 89.9초가 걸렸고 둘 다 16줄을 읽었다. 시간은 CPU에서 엔진 생성과 모델 적재를 포함한 `extract()` 한 번의 값이다. 기본 모드 앞 200자는 `0100 / 00IØ / 090 / 58 / PART NAME / ADAPTER / MATERIAL / SCALE / SCM440 / 1:1 / DRAWING NO / DATE / SYN-ADA-00000 / 2020-02-25 / SYNTHETIC DRAWING / SHEET 1/1`이다. 이 도면에는 한글이 없다.

앱 시험(`01_CAD/app`, `python -m pytest`):

- 과제 3 전: 17 failed, 439 passed, 9 warnings, 19 errors.
- 과제 3 뒤: 579 passed, 9 warnings(실패 0, 오류 0). 경고 9개의 출처는 starlette testclient 1개, ezdxf의 pyparsing 7개, pydantic `class Config` 1개다. paddle에서 새로 생긴 경고는 없다.
- 시험에서 고친 것은 두 곳이다. `tests/test_api.py`의 fixture를 `app.dependency_overrides[get_pipeline]`로 바꿨다. 또 mock 파이프라인에 `_llm.model` 문자열을 주었다(`StatsResponse.ollama_model`은 str이어야 한다).
- 뒤 과제로 넘긴 실패는 없다. 사용자에게 넘긴 앱 코드 문제는 oneDNN 오류 한 건이었고, 위와 같이 `enable_mkldnn=False`로 고쳤다.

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

날짜: 2026-12-04~06. 위치: `01_CAD/training`. 아래 표는 `../.venv/Scripts/python -m evalkit.runs`의 출력 그대로이고, 기록 파일은 `results/runs/`에 있다. 지표 열의 값은 `점추정 [95% 구간 하한, 상한]`이다.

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
| 2026-12-06 | retrieval (유형 제외) | synth | GIN 4층 256차원 (학습 안 함, 무작위 초기값) | p_at_5 0.377 [0.000, 0.753]; ap_at_10 0.370 [0.000, 0.740] | 160 | 합성 데이터만, SHEET 레이어 제외, seed 3개 평균, 학습 없음 | gin-untrained__synth-lfo |
| 2026-12-06 | retrieval (유형 제외) | synth | GIN 4층 256차원 (SupCon, 합성 DXF) | p_at_5 0.449 [0.000, 0.897]; ap_at_10 0.448 [0.000, 0.896] | 160 | 합성 데이터만, SHEET 레이어 제외, seed 3개 평균, 질의의 유형은 학습에서도 뺌 | gin__synth-lfo |
| 2026-12-06 | retrieval (유형 제외) | synth | GINE 4층 256차원 (엣지 특징 3개, SupCon, 합성 DXF) | p_at_5 0.397 [0.000, 0.794]; ap_at_10 0.397 [0.000, 0.793] | 160 | 합성 데이터만, SHEET 레이어 제외, seed 3개 평균, 질의의 유형은 학습에서도 뺌 | gine__synth-lfo |
| 2026-12-04 | retrieval | synth | OpenCLIP ViT-L-14 (datacomp_xl_s13b_b90k) | p_at_5 1.000 [1.000, 1.000]; ap_at_10 1.000 [1.000, 1.000] | 260 | 합성 데이터만, 표제란·부품표 가림. 천장값: 유형 13개가 형상만으로 갈려 유형 단위 P@10도 1.000(행을 섞은 대조는 P@5 0.125). 모델 간 비교에는 쓸 수 없다 | openclip-vit-l-14__synth |
| 2026-12-05 | retrieval | synth | DINOv3 ViT-L/16 (lvd1689m) @224 | p_at_5 1.000 [1.000, 1.000]; ap_at_10 1.000 [1.000, 1.000] | 260 | 합성 데이터만, 표제란·부품표 가림. 후보 기록(채택 안 함). 천장값이라 모델 간 비교에는 쓸 수 없다 | dinov3-vitl16-224__synth |
| 2026-12-06 | retrieval | synth | GIN 4층 256차원 (학습 안 함, 무작위 초기값) | p_at_5 1.000 [1.000, 1.000]; ap_at_10 1.000 [1.000, 1.000] | 260 | 합성 데이터만, SHEET 레이어 제외, seed 3개 평균 | gin-untrained__synth |
| 2026-12-06 | retrieval | synth | GIN 4층 256차원 (SupCon, 합성 DXF) | p_at_5 1.000 [1.000, 1.000]; ap_at_10 1.000 [1.000, 1.000] | 260 | 합성 데이터만, SHEET 레이어 제외, seed 3개 평균 | gin__synth |
| 2026-12-06 | retrieval | synth | GINE 4층 256차원 (엣지 특징 3개, SupCon, 합성 DXF) | p_at_5 1.000 [1.000, 1.000]; ap_at_10 1.000 [1.000, 1.000] | 260 | 합성 데이터만, SHEET 레이어 제외, seed 3개 평균 | gine__synth |

### 이 수치를 읽는 법

출처가 `synth`인 표준 분할의 수치(분류 셋, 탐지, 표준 검색 다섯)는 모두 천장값이다. 전부 합성 도면만으로 쟀고, 합성 도면은 부품 유형 13개가 치수만 바뀌는 틀 13개다. 그래서 이 행들로는 모델을 가릴 수 없다. 표준 검색 다섯 가운데 구조 채널 행 셋(GIN 무작위 초기값, GIN, GINE)은 학습하지 않은 모델도 1.000인 천장값이라 모델 간 비교에 쓸 수 없다. `synth`에서 모델 사이에 차이가 나는 것은 `retrieval (유형 제외)` 행뿐이다. 이미지 인코더 행은 아래 "이미지 인코더 선택" 절에, 구조 채널 행(GIN, GINE)은 아래 "구조 채널 기준"과 "GINEConv 비교" 절에 설명이 있다. 출처가 `synth_layout`과 `synth_layout_ood`인 탐지 행 열 개는 계획 4에서 더한 것이고 아래 "탐지기 선택" 절에서 읽는다.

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

### 구조 채널 기준 (계획 6, 2026-12-06)

**결론.** 이 절의 수치는 모두 합성 데이터만으로 잰 값이다.

앱의 구조 채널 인코더(GIN)를 합성 DXF로 다시 학습했다. 표준 분할에서는 학습한 모델과 학습하지 않은 무작위 초기값이 모두 P@5 1.000 [1.000, 1.000]이고 차이가 0이다. 표준 분할은 천장이라 학습이 더한 것을 이 분할로는 볼 수 없다. 유형 보류 분할에서는 학습한 쪽이 P@5 0.449, 무작위 초기값이 0.377로 0.072 높지만, 차이의 구간이 [−0.099, +0.315]로 0을 걸쳐 학습의 이득을 확인하지 못했다. 해가 확인된 것도 아니다(상한이 0보다 크다). 그래서 "학습한 가중치를 쓸지" 규칙에 걸리지 않고, 규칙대로 고른 후보는 GIN의 표준·seed 0 가중치다. 다만 계획에 없던 사후 관찰에서 이 후보 파일은 유형 보류와 같은 질의에서 무작위 초기값보다 낮았고(아래 한계의 "사후 관찰" 항목), 이 가중치를 쓸지는 정해지지 않았다(사용자가 정한다). → 2026-12-06 사용자 결정: 그 파일을 쓰지 않고, 계획 7에서 표준 모델을 카테고리 라벨로 다시 학습한다(인계 절). GINE와의 비교는 "GINEConv 비교" 절에 있고, 거기서 GIN을 유지했다. 관문 G1과 G2는 통과했고, G3은 "표준 분할은 천장"이다.

**그래프.** 매니페스트의 `synth` 행 가운데 라벨이 있는 2,600행의 DXF로 만든다. SHEET 레이어의 엔티티를 빼고, 그 밖은 앱 빌더 그대로다(k-NN 8, 끝점 허용 오차 0.01). `dxf_path`가 없는 행, 읽지 못하는 DXF, SHEET를 빼고 남는 엔티티가 0개인 DXF는 오류로 멈춘다. 이번 측정에서 멈춘 행은 없다.

**두 분할.**

| 분할 | 학습에 쓰는 행 | 질의 | 색인 | 구간 |
|---|---|---|---|---|
| **표준** (설계 6.2) | train 2,080행, 유형 13개 | test 260 | train + val 2,340 | 질의 재추출 |
| **유형 보류** | 아래 두 벌. 벌마다 유형 넷을 학습에서 뺀다 | test 가운데 유형이 둘인 카테고리의 160 | train + val에서 질의와 같은 유형을 뺀 것 | 카테고리(4개) 재추출 |

- 벌 a: `adapter`, `bracket_mount`, `shaft_assembly`, `valve_body`를 학습에서 뺀다(train 1,440행).
- 벌 b: `flange`, `bracket`, `shaft`, `valve`를 뺀다(train 1,440행).

질의마다 그 질의의 유형을 학습에서 뺀 벌의 모델로 질의와 색인을 임베딩해 유형 제외 평가를 하고, 두 벌의 결과를 질의 160개로 합친다. 이미지 쪽 유형 제외 기록과 질의, 색인 구성, 관련성, 우연 수준이 같아서 `compare_runs`로 견줄 수 있다. 무작위 초기값은 학습하지 않으므로 벌이 없고, 유형 보류 기록도 seed마다 표준 폴더의 모델 하나로 잰다. 관련성은 두 분할 모두 카테고리 일치다.

**고정 설정.** 결과를 보고 바꾼 값은 없다.

| 항목 | 값 |
|---|---|
| 인코더 | hidden 128, 4층, 256차원, dropout 0.1 (앱 `GINEncoder` 기본값) |
| 학습 라벨 | 유형(`raw_label`) |
| 손실, 최적화 | SupCon 온도 0.07, AdamW lr 1e-3·weight decay 1e-4, cosine, 기울기 자르기 1.0, 노이즈 증강 0.01 |
| 배치, 에폭당 표본 | 256, `min(n, max(512, 0.3 × n))` |
| hard negative | 비율 0.3, k 32, 에폭 번호 5(0부터 세므로 여섯째 에폭)부터 5에폭마다 갱신 |
| 에폭 | 200, 조기 종료 없음, 마지막 에폭의 가중치 |
| seed | 0, 1, 2. 수치는 질의별 평균 |
| 장치 | CPU, `torch.set_num_threads(1)` |

**값.** 대괄호는 95% 구간이다. 유형 보류의 우연 수준 P@5는 0.083이다(기록의 `config.chance_p_at_5`).

| 기록 | 분할 | n | P@5 | mAP@10 | seed별 P@5 (0 · 1 · 2) |
|---|---|---|---|---|---|
| `gin-untrained__synth` | 표준 | 260 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 · 1.000 · 1.000 |
| `gin__synth` | 표준 | 260 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 · 1.000 · 1.000 |
| `gin-untrained__synth-lfo` | 유형 보류 | 160 | 0.377 [0.000, 0.753] | 0.370 [0.000, 0.740] | 0.370 · 0.280 · 0.480 |
| `gin__synth-lfo` | 유형 보류 | 160 | 0.449 [0.000, 0.897] | 0.448 [0.000, 0.896] | 0.409 · 0.469 · 0.469 |

**유형별 P@5 (유형 보류).** 유형 열은 그 유형의 질의 20개 평균이다(seed 평균을 낸 질의별 값으로 구했다). OpenCLIP 행은 "이미지 인코더 선택" 절의 값이고 참고로 둔다.

| 모델 | P@5 | adapter | flange | bracket | bracket_mount | shaft | shaft_assembly | valve | valve_body |
|---|---|---|---|---|---|---|---|---|---|
| GIN 무작위 초기값 | 0.377 | 1.00 | 0.85 | 0.00 | 0.00 | 0.00 | 0.00 | 0.76 | 0.40 |
| GIN 학습 | 0.449 | 0.84 | 0.75 | 0.00 | 0.00 | 0.00 | 0.00 | 1.00 | 1.00 |
| OpenCLIP ViT-L-14 (참고) | 0.480 | 0.88 | 0.87 | 0.00 | 0.00 | 0.44 | 0.03 | 1.00 | 0.62 |

- 학습하면 valves(valve, valve_body)는 1.00으로 오르고 flanges(adapter, flange)는 내려간다. brackets와 shafts는 학습 여부와 상관없이 0점이다.
- 두 모델이 모두 0점인 카테고리가 둘(brackets, shafts)이라, 카테고리 재추출 구간의 하한은 0에서 올라가지 못한다.

**비교.** `python -m evalkit.runs --compare A B [--metric ap_at_10]`의 출력이다.

학습 − 무작위 초기값, 표준 분할:

```
gin__synth - gin-untrained__synth p_at_5: +0.0000 [+0.0000, +0.0000]
gin__synth - gin-untrained__synth ap_at_10: +0.0000 [+0.0000, +0.0000]
```

학습 − 무작위 초기값, 유형 보류 분할:

```
gin__synth-lfo - gin-untrained__synth-lfo p_at_5: +0.0721 [-0.0988, +0.3150] (카테고리 단위)
카테고리별: brackets +0.0000 · flanges -0.1317 · shafts +0.0000 · valves +0.4200
gin__synth-lfo - gin-untrained__synth-lfo ap_at_10: +0.0777 [-0.0905, +0.3237] (카테고리 단위)
카테고리별: brackets +0.0000 · flanges -0.1207 · shafts +0.0000 · valves +0.4316
```

구조 − 이미지, 유형 보류 분할:

```
gin__synth-lfo - openclip-vit-l-14__synth-lfo p_at_5: -0.0312 [-0.1762, +0.1225] (카테고리 단위)
카테고리별: brackets +0.0000 · flanges -0.0800 · shafts -0.2350 · valves +0.1900
gin__synth-lfo - openclip-vit-l-14__synth-lfo ap_at_10: +0.0097 [-0.1377, +0.1638] (카테고리 단위)
카테고리별: brackets +0.0000 · flanges +0.0062 · shafts -0.1857 · valves +0.2184
```

- 구조 − 이미지는 P@5가 0.031 낮고 구간이 0을 걸친다. 우열을 가릴 수 없다. shafts는 이미지 쪽이 높고 valves는 구조 쪽이 높다. 아래 한계에 적은 대로 이 비교는 조건이 같지 않다.

**관문.**

| # | 조건 | 결과 | 근거 |
|---|---|---|---|
| G1 | 모든 학습 로그에서 첫 에폭 뒤의 최소 손실 < 첫 에폭 손실, (`gin__synth` − `gin-untrained__synth`)의 P@5 상한 ≥ 0 | 통과 | 로그 아홉 개 모두 손실이 내려갔다(아래 표). P@5 차이 +0.0000 [+0.0000, +0.0000], 상한 0 |
| G2 | 표준·seed 0을 다른 폴더에 다시 학습해 임베딩이 비트 단위로 같다 | 통과 | `np.array_equal`이 참(2,600 × 256, float32). 체크포인트 sha256도 같다 |
| G3 | `gin__synth`의 P@5 하한 ≥ 0.98이면 "표준 분할은 천장" | 천장 | P@5 1.000 [1.000, 1.000]. GIN이 1.000 [1.000, 1.000]이라 GINE 채택 규칙의 조건 A는 성립할 수 없다 |

G1의 손실(`train_log.json`의 `epochs[i].loss`, 에폭 200개):

| 모델 | 학습 행 | 첫 에폭 | 첫 에폭 뒤 최소 | 마지막 에폭 |
|---|---|---|---|---|
| std-s0 | 2,080 | 3.2176 | 2.6454 | 2.6576 |
| std-s1 | 2,080 | 3.2353 | 2.6492 | 2.6799 |
| std-s2 | 2,080 | 3.2205 | 2.6478 | 2.6610 |
| hoa-s0 | 1,440 | 4.0245 | 3.3187 | 3.3223 |
| hoa-s1 | 1,440 | 4.0243 | 3.3175 | 3.3350 |
| hoa-s2 | 1,440 | 4.0124 | 3.3170 | 3.3301 |
| hob-s0 | 1,440 | 3.9386 | 3.3192 | 3.3225 |
| hob-s1 | 1,440 | 3.9671 | 3.3192 | 3.3352 |
| hob-s2 | 1,440 | 3.9849 | 3.3169 | 3.3301 |

**학습한 가중치를 쓸지.** (`gin__synth-lfo` − `gin-untrained__synth-lfo`)의 P@5 상한은 +0.315로 0보다 크다. 적어 둔 규칙은 걸리지 않았다. 계획 7에 넘길 후보는 GIN 표준·seed 0 가중치다. 다만 다른 비교(표준 모델을 유형 제외 구성으로 본 사후 관찰)에서는 학습한 쪽이 낮았고 차이의 상한이 0이다. 자세한 것은 아래 한계의 "사후 관찰" 항목에 있다. GINE는 채택하지 않아서("GINEConv 비교" 절) 이 규칙을 GINE에 다시 적용하는 비교는 돌리지 않았다.

**체크포인트**(규칙대로 고른 후보, 쓸지는 정해지지 않음). `<데이터 루트>/derived/gnn/gin/std-s0/gnn_encoder.pt`, 756,818 B, sha256 `6d9358d7912a1570b262e01f42bd559578564f0f2b890d08bb0b37f81431a48c`. `train_log.json`의 `checkpoint_sha256`과 파일을 직접 해시한 값이 같다. git 밖이다.

**걸린 시간**(CPU, 스레드 1개).

| 항목 | 시간 | 잰 방법 |
|---|---|---|
| 모델 하나, 표준 | 65.7~89.2초 | 로그의 `seconds`(학습과 전체 2,600행 임베딩). 그래프 만들기와 파일 쓰기는 들어 있지 않다 |
| 모델 하나, 유형 보류 | 41.7~61.1초 | 같음 |
| 학습 전체(모델 아홉) | 572초 | 명령 하나의 벽시계 시간 |
| 무작위 초기값 전체(모델 셋) | 42초 | 같음. 모델마다 `seconds`는 0.5~0.7초 |
| 그래프 만들기(2,600개) | 약 40초 | 어림. 무작위 초기값 명령의 벽시계 42초에서 `seconds` 합 1.8초를 뺐다. 학습 명령에서도 572초 − `seconds` 합 530.2초 = 약 42초다. 둘 다 import와 파일 쓰기가 섞여 있고, 그래프 만들기만 따로 재지 않았다 |

같은 모델(std-s0)을 G2에서 다시 학습했을 때 `seconds`는 67.1초였다(처음은 89.2초). 한 번 잰 시간은 같은 PC에서도 이만큼 흔들린다.

**한계.**

- 합성 데이터만이라 실제 도면보다 쉽게 나올 수 있다(설계 6.6). 합성 도면은 유형마다 노드 수가 거의 고정이다.
- **조건이 같지 않다.** 이미지 인코더(OpenCLIP)는 합성 도면으로 학습한 적이 없다. 구조 쪽 벌 모델은 합성 유형 9개로 지도 학습했고, 그 가운데 질의와 같은 카테고리의 형제 유형이 들어 있다. 구조 쪽이 유리한 조건이다.
- **넘기는 가중치의 값이 아니다.** 계획 7에 넘길 후보 가중치(표준·seed 0)는 유형 13개를 모두 봤다. 유형 보류 수치는 벌 안에서 유형과 카테고리가 1:1인 라벨로 학습한 모델의 추정이다. 넘기는 가중치는 형제 유형을 서로 밀어내도록 학습했으므로 이 추정이 그대로 옮겨 가지 않는다.
- **사후 관찰: 후보 파일은 유형 제외 구성에서 무작위 초기값보다 낮았다.** 계획에 없던 측정이고, 전체 검토에서 나왔고, 기록 파일로 남기지 않았다(아래 재현 명령은 메모리에서만 채점한다). 표준 폴더의 임베딩(`<구조>/std-s<seed>/emb.npz`)을 유형 보류 기록과 같은 질의 160개, 같은 색인 구성(질의의 유형을 색인에서 뺀다), 같은 관련성(카테고리)으로 채점했다. 우연 수준 P@5는 0.083이다. 합성 데이터만이다.

  | 모델(표준 폴더), P@5 | seed 0 | seed 1 | seed 2 | seed 평균 |
  |---|---|---|---|---|
  | GIN 학습 (seed 0이 후보 파일) | 0.000 | 0.000 | 0.255 | 0.085 |
  | GIN 무작위 초기값 | 0.370 | 0.280 | 0.480 | 0.377 |
  | GINE 학습 | 0.250 | 0.000 | 0.278 | 0.176 |

  - 학습한 GIN − 무작위 초기값 GIN(카테고리 재추출 구간): seed 평균 P@5 −0.2917 [−0.5833, +0.0000], mAP@10 −0.2857 [−0.5713, +0.0000]. seed 0 하나의 P@5는 −0.3700 [−0.7400, +0.0000]이고, seed 0의 학습한 쪽은 네 카테고리 모두 P@5 0점이다(mAP@10 0.0005). seed 평균의 카테고리별 P@5 차이는 brackets 0, flanges −0.593, shafts 0, valves −0.573이다.
  - 상한이 정확히 0인 이유: brackets와 shafts는 두 모델 모두 0점이고 나머지 두 카테고리의 차이는 음수다. 카테고리 넷을 다시 뽑을 때 이 둘만 뽑히는 확률은 1/16이고(같은 난수로 2,000번 가운데 106번, 5.3%), 2.5%보다 커서 97.5 백분위가 0이 된다.
  - 학습 라벨은 유형(`raw_label`)이고 관련성은 카테고리다. 그래서 표준 모델은 같은 카테고리의 형제 유형(adapter와 flange, valve와 valve_body 등)을 SupCon의 음성으로 놓고 학습했고, 벌 모델은 벌 안에서 유형과 카테고리가 1:1이라 그런 쌍이 없었다. 이것이 낮은 점수의 원인이라는 것은 검토에서 나온 설명이고, 따로 실험해 확인하지 않았다.
  - 무게: 계획에 없던 비교이고, 카테고리가 4개뿐이며 그 가운데 둘은 두 모델 모두 늘 0점이다. 상한이 0에 닿아 학습한 쪽이 낮다고 확인한 것도 아니다. 사전에 정한 비교("학습한 가중치를 쓸지")와 같은 무게로 읽지 않는다. 다만 후보 파일이 유형 보류 질의에서 무작위 초기값보다 나았다는 측정은 없다.
  - 재현(`01_CAD/training`에서. 기록을 쓰지 않는다):

    ```
    PYTHONUTF8=1 ../.venv/Scripts/python -c "
    from cadset.manifest import ManifestIndex
    from evalkit.candidates.gnn_train import run_dir
    from evalkit.retrieval import evaluate_retrieval, load_embeddings
    ix = ManifestIndex.load(); root = ix.root / 'derived' / 'gnn'
    for arch in ('gin-untrained', 'gin', 'gine'):
        for s in (0, 1, 2):
            r = evaluate_retrieval(ix, 'synth', load_embeddings(run_dir(root, arch, 'none', s) / 'emb.npz'), name='x', model='m', config={}, notes='', date='2026-12-06', leave_family_out=True)
            print(arch, s, r.summary['p_at_5'][0], r.summary['ap_at_10'][0])"
    ```

    차이와 구간은 seed마다 낸 기록을 `evalkit.structure_runs.seed_mean`으로 평균 내고 `evalkit.runs.compare_runs(a, b, metric)`에 넣어 구했다. 그 스크립트는 저장소에 없다.
- 유형 보류의 구간은 카테고리 4개를 다시 뽑은 거친 근사다.
- seed 평균 기록의 구간은 질의(또는 카테고리)를 다시 뽑은 것이고, 학습 seed의 변동은 들어 있지 않다. seed의 변동은 `config.per_seed`로만 본다. 유형 보류에서 seed별 P@5는 무작위 초기값이 0.280~0.480, 학습한 쪽이 0.409~0.469다.
- 옛 문서의 GNN 수치(R@5 0.765)와는 견주지 않는다. 데이터, 분할, 지표가 다르다.

**명령.**

```bash
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.candidates.gnn_train --arch gin --untrained --out ../datasets/derived/gnn
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.candidates.gnn_train --arch gin --out ../datasets/derived/gnn
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.structure_runs --root ../datasets/derived/gnn --arch gin-untrained
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.structure_runs --root ../datasets/derived/gnn --arch gin
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gin__synth gin-untrained__synth
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gin__synth gin-untrained__synth --metric ap_at_10
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gin__synth-lfo gin-untrained__synth-lfo
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gin__synth-lfo gin-untrained__synth-lfo --metric ap_at_10
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gin__synth-lfo openclip-vit-l-14__synth-lfo
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gin__synth-lfo openclip-vit-l-14__synth-lfo --metric ap_at_10
```

G2는 같은 학습 명령에 `--out <다른 폴더> --seeds 0 --holdouts none`을 주고, 두 `gin/std-s0/emb.npz`의 `emb`를 `np.array_equal`로 견줬다. 그 스크립트는 저장소에 없다.

### GINEConv 비교 (계획 6, 2026-12-06)

**결론.** GIN을 유지한다. 채택 규칙의 조건 A와 B가 모두 성립하지 않아 규칙 3에 해당하고, GINE와 GIN의 차이를 확인하지 못했다. 이 절의 수치는 모두 합성 데이터만으로 잰 값이다.

엣지 특징 3개를 쓰는 변형(GINEConv)을 "구조 채널 기준" 절과 같은 그래프, 두 분할, 고정 설정으로 학습했다. 결과를 보고 바꾼 설정은 없다. 학습 행은 표준 2,080, 유형 보류 1,440이고, 로그 아홉 개 모두 첫 에폭 뒤의 최소 손실이 첫 에폭 손실보다 작다(아래 표).

**값.** 대괄호는 95% 구간이다. 유형 보류의 우연 수준 P@5는 0.083이다.

| 기록 | 분할 | n | P@5 | mAP@10 | seed별 P@5 (0 · 1 · 2) |
|---|---|---|---|---|---|
| `gin__synth` | 표준 | 260 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 · 1.000 · 1.000 |
| `gine__synth` | 표준 | 260 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 · 1.000 · 1.000 |
| `gin__synth-lfo` | 유형 보류 | 160 | 0.449 [0.000, 0.897] | 0.448 [0.000, 0.896] | 0.409 · 0.469 · 0.469 |
| `gine__synth-lfo` | 유형 보류 | 160 | 0.397 [0.000, 0.794] | 0.397 [0.000, 0.793] | 0.398 · 0.375 · 0.419 |

seed별 값은 기록의 `config.per_seed`에서 읽었다.

**유형별 P@5 (유형 보류).** 유형 열은 그 유형의 질의 20개 평균이다(seed 평균을 낸 질의별 값으로 구했다).

| 모델 | P@5 | adapter | flange | bracket | bracket_mount | shaft | shaft_assembly | valve | valve_body |
|---|---|---|---|---|---|---|---|---|---|
| GIN 학습 | 0.449 | 0.84 | 0.75 | 0.00 | 0.00 | 0.00 | 0.00 | 1.00 | 1.00 |
| GINE 학습 | 0.397 | 0.44 | 0.73 | 0.00 | 0.00 | 0.00 | 0.00 | 1.00 | 1.00 |

- 두 모델이 갈리는 카테고리는 flanges뿐이다. adapter가 GIN 0.84, GINE 0.44다.
- 두 모델이 모두 0점인 카테고리가 둘(brackets, shafts)이고, valves는 둘 다 1.00이다. 그래서 카테고리 재추출 구간은 flanges가 뽑히지 않은 표본에서 차이가 0이 되고, 상한이 0에 붙는다.

**비교.** `python -m evalkit.runs --compare A B [--metric ap_at_10]`의 출력이다.

GINE − GIN, 표준 분할(D_std):

```
gine__synth - gin__synth p_at_5: +0.0000 [+0.0000, +0.0000]
gine__synth - gin__synth ap_at_10: +0.0000 [+0.0000, +0.0000]
```

GINE − GIN, 유형 보류 분할(D_lfo):

```
gine__synth-lfo - gin__synth-lfo p_at_5: -0.0517 [-0.1550, +0.0000] (카테고리 단위)
카테고리별: brackets +0.0000 · flanges -0.2067 · shafts +0.0000 · valves +0.0000
gine__synth-lfo - gin__synth-lfo ap_at_10: -0.0511 [-0.1533, +0.0000] (카테고리 단위)
카테고리별: brackets +0.0000 · flanges -0.2044 · shafts +0.0000 · valves +0.0000
```

- D_lfo의 P@5는 −0.052이고 구간이 [−0.155, +0.000]이다. 상한이 0이라 GINE가 낮다고 확인한 것은 아니다(규칙 2의 "상한 < 0"에 해당하지 않는다). seed 셋 모두에서 유형 보류 P@5 평균은 GIN 쪽이 높았고(seed 0·1·2에서 GIN 0.409·0.469·0.469, GINE 0.398·0.375·0.419), 구간은 상한에서 0에 닿는다. 그래도 구간이 0을 포함하므로 우열을 가릴 수 없다.

**채택 규칙의 판정.** D_std는 (`gine__synth` − `gin__synth`), D_lfo는 (`gine__synth-lfo` − `gin__synth-lfo`)이다.

조건 A (D_std의 P@5 하한 > 0, D_std의 mAP@10 평균 ≥ 0, seed 셋 모두에서 표준 P@5 평균이 GINE 쪽이 높다):

| 항목 | 값 | 판정 |
|---|---|---|
| D_std의 P@5 하한 > 0 | +0.0000 | 거짓 |
| D_std의 mAP@10 평균 ≥ 0 | +0.0000 | 참 |
| seed 셋 모두에서 표준 P@5 평균이 GINE 쪽이 높다 | seed 0: 1.000 대 1.000, seed 1: 1.000 대 1.000, seed 2: 1.000 대 1.000 (GINE 대 GIN) | 거짓 |
| **조건 A** | | **거짓** |

조건 B (D_lfo의 P@5 하한 > 0, D_lfo의 mAP@10 평균 ≥ 0, seed 셋 모두에서 유형 보류 P@5 평균이 GINE 쪽이 높다, D_std의 P@5 하한 > −0.02):

| 항목 | 값 | 판정 |
|---|---|---|
| D_lfo의 P@5 하한 > 0 | −0.1550 | 거짓 |
| D_lfo의 mAP@10 평균 ≥ 0 | −0.0511 | 거짓 |
| seed 셋 모두에서 유형 보류 P@5 평균이 GINE 쪽이 높다 | seed 0: 0.398 대 0.409, seed 1: 0.375 대 0.469, seed 2: 0.419 대 0.469 (GINE 대 GIN) | 거짓 |
| D_std의 P@5 하한 > −0.02 | +0.0000 | 참 |
| **조건 B** | | **거짓** |

- 규칙 1(A나 B가 성립하면 채택): 해당하지 않는다.
- 규칙 2(A가 성립하는데 D_lfo의 P@5 상한 < 0, 또는 B가 성립하는데 D_std의 P@5 상한 < 0): A와 B가 모두 거짓이라 해당하지 않는다.
- 규칙 3: 해당한다. GIN을 유지하고 "차이를 확인하지 못함"으로 적는다.

GINE를 채택하지 않았으므로 "학습한 가중치를 쓸지" 규칙은 GINE에 다시 적용하지 않았다(`--compare gine__synth-lfo gin-untrained__synth-lfo`를 돌리지 않았다). 계획 7에 넘길 후보는 "구조 채널 기준" 절의 판정대로 GIN 표준·seed 0 가중치이고, 쓸지는 정해지지 않았다(그 절 한계의 "사후 관찰" 항목).

**학습 손실**(`train_log.json`의 `epochs[i].loss`, 에폭 200개):

| 모델 | 학습 행 | 첫 에폭 | 첫 에폭 뒤 최소 | 마지막 에폭 |
|---|---|---|---|---|
| std-s0 | 2,080 | 3.2385 | 2.6458 | 2.6578 |
| std-s1 | 2,080 | 3.3102 | 2.6498 | 2.6792 |
| std-s2 | 2,080 | 3.2451 | 2.6477 | 2.6612 |
| hoa-s0 | 1,440 | 3.9912 | 3.3189 | 3.3224 |
| hoa-s1 | 1,440 | 4.0285 | 3.3191 | 3.3349 |
| hoa-s2 | 1,440 | 4.0791 | 3.3171 | 3.3304 |
| hob-s0 | 1,440 | 3.9338 | 3.3193 | 3.3225 |
| hob-s1 | 1,440 | 4.1720 | 3.3190 | 3.3348 |
| hob-s2 | 1,440 | 4.0150 | 3.3170 | 3.3302 |

**걸린 시간**(CPU, 스레드 1개).

| 항목 | 시간 | 잰 방법 |
|---|---|---|
| 모델 하나, 표준 | 104.0~114.7초 | 로그의 `seconds`(학습과 전체 2,600행 임베딩). 그래프 만들기와 파일 쓰기는 들어 있지 않다 |
| 모델 하나, 유형 보류 | 64.1~105.4초 | 같음 |
| 학습 전체(모델 아홉) | 866초 | 명령 하나의 벽시계 시간. `seconds` 합은 828.0초다 |

같은 PC에서 GIN 학습 전체는 572초였다. 한 번씩 잰 값이라 둘의 차이를 GINE의 비용으로 단정하지 않는다.

**한계.**

- 합성 데이터만이라 실제 도면보다 쉽게 나올 수 있다(설계 6.6).
- 유형 보류의 구간은 카테고리 4개를 다시 뽑은 거친 근사다. 두 모델이 모두 0점인 카테고리가 둘(brackets, shafts)이라 카테고리 재추출 구간의 하한은 0에서 올라가지 못한다.
- 표준 분할은 천장이다(GIN과 GINE 모두 1.000 [1.000, 1.000]). 그래서 조건 A는 처음부터 성립할 수 없었다.
- 규칙을 본 비교는 넷(D_std와 D_lfo, 각각 P@5와 mAP@10)이다.
- seed 평균 기록의 구간에는 학습 seed의 변동이 들어 있지 않다. seed의 변동은 `config.per_seed`로만 본다.
- 지금 앱의 인코더는 GINE 가중치를 읽지 못하고, 읽기에 실패하면 오류 없이 무작위 초기값으로 돈다(채택하면 앱의 인코더 클래스를 바꿔야 한다).
- 옛 문서의 GNN 수치와는 견주지 않는다. 데이터, 분할, 지표가 다르다.

**명령.**

```bash
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.candidates.gnn_train --arch gine --out ../datasets/derived/gnn
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.structure_runs --root ../datasets/derived/gnn --arch gine
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gine__synth gin__synth
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gine__synth gin__synth --metric ap_at_10
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gine__synth-lfo gin__synth-lfo
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gine__synth-lfo gin__synth-lfo --metric ap_at_10
```

유형별 P@5와 손실 표는 기록(`evalkit.runs.load_run`)과 `train_log.json`을 읽는 임시 스크립트로 뽑았고, 그 스크립트는 저장소에 없다.

### 구조 채널 카테고리 라벨 재학습 (계획 7, 2026-12-06)

**결론.** 사전에 적은 규칙(R2)의 S0·S1·S2가 모두 성립했다. 판정대로 `gin-cat/std-s0/gnn_encoder.pt`를 앱에 넣을 구조 채널 가중치로 정한다. 이 절의 수치는 모두 합성 데이터만으로 잰 값이다. 관문을 통과했다는 것이 본 적 없는 유형에서 낫다는 뜻은 아니다(아래 "이 관문이 막는 것과 못 막는 것").

계획 6의 고정 설정(GIN hidden 128·4층·256차원, SupCon 온도 0.07, 200에폭, 조기 종료 없음, CPU 스레드 1, seed 0·1·2)을 그대로 쓰고 학습 라벨만 유형(`raw_label`)에서 카테고리(`category`)로 바꿨다. 표준 분할의 train 2,080행, 유형 13개 전부(카테고리 9개)다. 유형 보류 벌은 다시 학습하지 않았다. 벌 안에서는 남은 유형 9개가 카테고리 9개와 1:1이라 카테고리 라벨로 학습해도 유형 라벨 학습과 같다(`tests/test_eval_structure.py`의 `test_holdout_folds_make_family_category_one_to_one`). 측정 명령에 `--epochs`를 주지 않았고, 결과를 보고 바꾼 설정이나 문턱은 없다.

`-sib` 기록은 표준 폴더의 임베딩을 유형 제외 구성(질의 160개, 질의의 유형을 색인에서 뺀다)으로 채점한 것이다. 질의의 유형은 학습에 들어 있으므로 "본 유형의 도면이 같은 카테고리의 형제 유형 곁에 놓이는가"를 잰다. 무작위 초기값의 형제 찾기 기록은 이미 있는 `gin-untrained__synth-lfo`다(학습하지 않은 모델은 보류 벌이 없어 그 기록이 표준 폴더의 임베딩을 유형 제외로 채점했다).

**값(합성 데이터만).** 대괄호는 95% 구간이다. 유형 제외 구성의 우연 수준 P@5는 0.083이다.

| 기록 | 내용 | n | P@5 | mAP@10 | seed별 P@5 (0 · 1 · 2) | seed별 mAP@10 (0 · 1 · 2) |
|---|---|---|---|---|---|---|
| `gin-cat__synth` | 재학습 모델, 표준 분할 | 260 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 · 1.000 · 1.000 | 1.000 · 1.000 · 1.000 |
| `gin-cat__synth-sib` | 재학습 모델, 형제 찾기 | 160 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 · 1.000 · 1.000 | 1.000 · 1.000 · 1.000 |
| `gin__synth-sib` | 유형 라벨 모델, 형제 찾기 | 160 | 0.085 [0.000, 0.250] | 0.084 [0.000, 0.250] | 0.000 · 0.000 · 0.255 | 0.000 · 0.000 · 0.253 |
| `gin-untrained__synth-lfo` | 무작위 초기값, 형제 찾기(상대 기록) | 160 | 0.377 [0.000, 0.753] | 0.370 [0.000, 0.740] | 0.370 · 0.280 · 0.480 | 0.366 · 0.271 · 0.473 |

seed별 값은 기록의 `config.per_seed`에서 읽었다. `gin__synth-sib`는 계획 6에서 기록 없이 낸 사후 관찰을 기록으로 남긴 것이다.

**도구 확인(판정 전, 합성 데이터만).**

- (1) `--arch gin --kinds sib`가 낸 `gin__synth-sib`의 seed별 P@5는 0.000 · 0.000 · 0.255다. 계획 6의 사후 관찰 값과 같다.
- (2) `--arch gin-untrained --kinds sib`를 저장소 밖 폴더에 낸 기록의 seed별 P@5는 0.370 · 0.280 · 0.480이고, `per_item`(과 `ids`, `summary`)이 `results/runs/gin-untrained__synth-lfo.json`의 것과 같다. 이 기록은 저장소에 남기지 않았다.

**재현 확인.** seed 0을 저장소 밖 폴더에 한 번 더 학습했다. 두 `train_log.json`의 `checkpoint_sha256`이 `351fb3d238763e18ec9597d55e99415e41b124b271e82e2afa410d7c4712dfa7`로 같다. 같은 때 유형 라벨 표준 seed 0도 다시 학습했고 sha256이 계획 6의 `6d9358d7…a48c`와 같았다(유형 라벨 경로는 체크포인트에 키를 더하지 않는다).

**비교.** `python -m evalkit.runs --compare A B [--metric ap_at_10]`의 출력이다(합성 데이터만).

D = 재학습 형제 찾기 − 무작위 초기값 형제 찾기:

```
gin-cat__synth-sib - gin-untrained__synth-lfo p_at_5: +0.6233 [+0.2467, +1.0000] (카테고리 단위)
카테고리별: brackets +1.0000 · flanges +0.0733 · shafts +1.0000 · valves +0.4200
gin-cat__synth-sib - gin-untrained__synth-lfo ap_at_10: +0.6299 [+0.2599, +1.0000] (카테고리 단위)
카테고리별: brackets +1.0000 · flanges +0.0881 · shafts +1.0000 · valves +0.4316
```

참고(판정에 쓰지 않는다), 재학습 − 유형 라벨 모델, 형제 찾기:

```
gin-cat__synth-sib - gin__synth-sib p_at_5: +0.9150 [+0.7500, +1.0000] (카테고리 단위)
카테고리별: brackets +1.0000 · flanges +0.6667 · shafts +1.0000 · valves +0.9933
```

**R2의 판정.**

| 조건 | 값(합성 데이터만) | 판정 |
|---|---|---|
| S0: 모든 학습 로그에서 첫 에폭 뒤의 최소 손실 < 첫 에폭 손실 | 아래 손실 표, 셋 모두 | 참 |
| S1: `gin-cat__synth`의 P@5 하한 ≥ 0.98 | 1.000 | 참 |
| S2: D의 P@5 하한 > 0 | +0.2467 | 참 |
| S2: D의 mAP@10 평균 ≥ 0 | +0.6299 | 참 |
| S2: seed 0·1·2 각각에서 P@5가 재학습 쪽이 높다 | seed 0: 1.000 대 0.370, seed 1: 1.000 대 0.280, seed 2: 1.000 대 0.480 (재학습 대 무작위 초기값) | 참 |
| **판정** | | **S0·S1·S2 성립. `gin-cat/std-s0/gnn_encoder.pt`를 앱에 넣는다** |

**학습 손실**(`train_log.json`의 `epochs[i].loss`, 에폭 200개):

| 모델 | 학습 행 | 첫 에폭 | 첫 에폭 뒤 최소 | 마지막 에폭 |
|---|---|---|---|---|
| gin-cat/std-s0 | 2,080 | 3.8193 | 3.0705 | 3.0826 |
| gin-cat/std-s1 | 2,080 | 3.8168 | 3.0710 | 3.1175 |
| gin-cat/std-s2 | 2,080 | 3.8185 | 3.0663 | 3.1043 |

로그의 `seconds`는 248.5초, 176.7초, 121.8초이고 명령 하나의 벽시계 시간은 약 10분 46초다. 같은 때 시험 전체와 재현 학습이 함께 돌아서 계획 6의 시간과 견주지 않는다.

**넣기로 한 파일.** `<데이터 루트>/derived/gnn/gin-cat/std-s0/gnn_encoder.pt`(이 저장소에서는 `01_CAD/datasets/derived/gnn/gin-cat/std-s0/gnn_encoder.pt`), 756,754 B, sha256 `351fb3d238763e18ec9597d55e99415e41b124b271e82e2afa410d7c4712dfa7`. 같은 폴더 `train_log.json`의 `checkpoint_sha256`과 파일을 직접 해시한 값이 같다. git 밖이다. 형식은 계획 6의 후보 파일과 같은 dict이고, 다른 점은 `config`에 `label` "category"가 더해진 것과 `categories`가 학습한 카테고리 9개(brackets, clutches_couplings, covers, flanges, gears, housings, pulleys, shafts, valves)라는 것이다. 같은 폴더의 `emb.npz` meta에도 `label` "category"가 있다.

**이 관문이 막는 것과 못 막는 것.** S0~S2는 도구 오류와 학습 붕괴(손실이 줄지 않음, 표준 분할이 망가짐, 형제를 당기지 못함)를 막는다. 통과가 "본 적 없는 유형에서 낫다"를 뜻하지는 않는다.

**한계.**

- S2는 통과하기 쉬운 관문이다. 카테고리 라벨은 형제 유형을 서로 당기도록 학습하므로, S2는 학습 목표가 이뤄졌는지를 test 질의로 확인하는 데 가깝다.
- 본 적 없는 유형에서의 추정은 여전히 `gin__synth-lfo`의 0.449(합성 데이터만)이고, 무작위 초기값 0.377보다 낫다고 확인하지 못했다(+0.072 [−0.099, +0.315]). 재학습은 이것을 바꾸지 않는다.
- 카테고리가 4개라 구간이 거칠다. 이번에는 무작위 초기값이 brackets와 shafts에서 0점이고 재학습이 만점이라 하한이 0 위에 있다.
- 전부 합성 데이터만이다.

**명령.** `01_CAD/training`에서:

```bash
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.candidates.gnn_train --arch gin --label category --out ../datasets/derived/gnn
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.structure_runs --root ../datasets/derived/gnn --arch gin --kinds sib
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.structure_runs --root ../datasets/derived/gnn --arch gin-cat --kinds std sib
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gin-cat__synth-sib gin-untrained__synth-lfo
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gin-cat__synth-sib gin-untrained__synth-lfo --metric ap_at_10
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gin-cat__synth-sib gin__synth-sib
```

도구 확인 (2)는 `--arch gin-untrained --kinds sib --runs-dir <저장소 밖 폴더>`로 내고 두 JSON의 `per_item`을 파이썬 한 줄로 견줬다. 손실 표는 `train_log.json`을 읽는 임시 스크립트로 뽑았고, 그 스크립트는 저장소에 없다.

### 탐지기 재학습 안정성 (계획 7, 2026-12-06)

**결론.** 사전에 적은 규칙(R1)의 판정은 "유지되지 않음"이다. 채택한 재시도 설정으로 seed 0과 seed 1을 새로 학습해 YOLOv8s 기준선과 짝 비교를 네 번 했고, 네 번 중 하나만 통과했다(seed 0의 분포 안 세트). 이 절의 수치는 모두 합성 데이터만으로 잰 값이다. R1은 "하나라도 실패하면 멈추고 사용자에게 묻는다"이므로 이 절은 선택지를 적고 사용자에게 물었다. 2026-12-06 사용자가 (가)를 골랐다(아래 "사용자 결정").

**설정.** `--source synth_layout --model dfine-s --epochs 60 --lr 5e-5 --workers 8`, `--seed 0`과 `--seed 1`이다. 계획 4에서 채택한 가중치를 낸 재시도 설정 그대로이고, `detr_finetune.main`이 모델 초기값 전에 `torch.manual_seed(args.seed)`를 부르도록 고친 뒤에 돌렸다. 설정, 에폭, 임계값은 결과를 보고 바꾸지 않았다. 판정에 쓴 규칙은 짝 비교의 (D-FINE S − YOLO) mAP50-95 하한이 −0.02보다 큰 것이고, 두 세트(`synth_layout`, `synth_layout_ood`)에서 두 재학습이 모두 통과해야 "유지"다.

**학습 기록.** `run.json`과 `log.jsonl`에서 읽었다. 에폭은 0부터 센다. 두 학습 모두 val mAP50-95가 10 에폭 동안 엄격히 오르지 않아 멈췄다.

| seed | 돈 에폭 | `best_epoch` | `best_map` (val mAP50-95) |
|---|---|---|---|
| 0 | 19 (0~18) | 8 | 1.0000 |
| 1 | 24 (0~23) | 13 | 0.9520 |

- seed 0: val mAP는 에폭 0에서 0.5513, 에폭 1에서 0.9861이었다. 에폭 2부터는 0.9979 이상이었고(최저는 에폭 3의 0.99796), 에폭 4부터는 0.9999 이상이었다. 에폭 8에서 처음 1.0000이 됐고, 에폭 18까지 0.9999와 1.0000 사이에 머물렀다(에폭 8 이후 최저는 에폭 11의 0.99991).
- seed 1: val mAP가 에폭 1부터 에폭 23까지 0.71~0.95 사이에서 오르내렸고 안정되지 않았다. 가장 높은 값 0.9520은 에폭 13에서 한 번 나왔고, 다음으로 높은 값은 에폭 18의 0.9369다. 학습 손실은 에폭 1의 12.50에서 에폭 23의 6.03으로 줄었다.

**기록.** `results/runs/`에 네 개를 더했다(기존 39개는 바꾸지 않았다). 점추정은 `mAP50-95`다(합성 데이터만).

| 기록 | n | mAP50-95 | mAP50 |
|---|---|---|---|
| `dfine-s-r2-s0__synth_layout` | 240 | 1.000 | 1.000 |
| `dfine-s-r2-s0__synth_layout_ood` | 400 | 0.874 | 0.918 |
| `dfine-s-r2-s1__synth_layout` | 240 | 0.955 | 0.956 |
| `dfine-s-r2-s1__synth_layout_ood` | 400 | 0.776 | 0.810 |

**짝 비교.** `python -m evalkit.detection --compare <D-FINE 예측> <YOLO 예측> --source S --margin 0.02`의 출력이다. 값은 (D-FINE S − YOLO)이고 대괄호는 95% 구간이다(합성 데이터만). 상대는 계획 4와 같은 YOLO 예측 파일이다.

| seed | 세트 | mAP50-95 차이 | 하한 > −0.0200 | 판정 |
|---|---|---|---|---|
| 0 | `synth_layout` | +0.0005 [−0.0000, +0.0013] | −0.0000 | 통과 |
| 0 | `synth_layout_ood` | −0.0020 [−0.0344, +0.0313] | −0.0344 | 통과 못 함 |
| 1 | `synth_layout` | −0.0448 [−0.0629, −0.0268] | −0.0629 | 통과 못 함 |
| 1 | `synth_layout_ood` | −0.1004 [−0.1365, −0.0563] | −0.1365 | 통과 못 함 |

클래스별 차이는 다음과 같다(합성 데이터만).

| seed | 세트 | 표제란 | 치수 영역 | 부품표 |
|---|---|---|---|---|
| 0 | `synth_layout` | +0.0000 [+0.0000, +0.0000] | +0.0007 [−0.0000, +0.0016] | +0.0008 [+0.0000, +0.0024] |
| 0 | `synth_layout_ood` | +0.1252 [+0.0736, +0.1822] | +0.0003 [−0.0006, +0.0014] | −0.1316 [−0.1851, −0.0806] |
| 1 | `synth_layout` | −0.0501 [−0.0743, −0.0262] | +0.0007 [+0.0000, +0.0017] | −0.0850 [−0.1278, −0.0430] |
| 1 | `synth_layout_ood` | +0.0702 [+0.0149, +0.1421] | +0.0003 [−0.0006, +0.0014] | −0.3716 [−0.4383, −0.2881] |

**R1의 판정.** 네 비교 가운데 통과는 seed 0의 분포 안 세트 하나다. seed 0의 분포 밖 세트와 seed 1의 두 세트는 하한이 −0.02에 닿지 못했다. R1은 "하나라도 실패하면 유지되지 않음"이므로 판정은 **유지되지 않음**이다.

**R1이 사용자에게 묻는 선택지.** R1이 사용자에게 낸 선택지는 아래 셋이다.

- (가) D-FINE S를 이 단서와 함께 그대로 쓴다.
- (나) RT-DETRv2 R18도 같은 방식으로 다시 본다.
- (다) val에 처음 보는 배치 프리셋을 따로 두고 다시 학습한다(계획 4 마지막 검토의 권고).

**사용자 결정 (2026-12-06).** 사용자가 (가) "채택본 그대로"를 골랐다. D-FINE S를 위 단서와 함께 그대로 쓰고, 앱에는 이미 채택한 ONNX(sha256 `240a53e7971ad55769f899a9e90bb236220393563abc82a6130db92e77395e9d`)를 넣는다. (나)와 (다)는 하지 않았다. R1의 판정은 바뀌지 않았고 "유지되지 않음"이다.

**앱에 넣는 파일.** 사용자가 달리 정하지 않는 한 이미 채택한 ONNX다. sha256은 `240a53e7971ad55769f899a9e90bb236220393563abc82a6130db92e77395e9d`이다. 재학습본 두 개 가운데에서 test 수치로 고르지 않았다.

**읽을 때의 한계.**

- 채택한 가중치의 분포 밖 하한이 −0.0184로 여유 −0.02에 가깝다. 그래서 다시 학습하면 실패가 나올 수 있었고, 실제로 나왔다.
- YOLO 기준선도 한 번 학습한 값이다. YOLO 쪽의 seed 변동은 재지 않았다. 그래서 위 차이가 D-FINE S의 변동만으로 생겼다고 읽을 수 없다.
- YOLO는 AGPL이라 어느 결과가 나와도 앱에 남지 않는다. 이 비교는 "YOLO를 내려도 손해가 없는가"를 묻는 기준일 뿐이다.
- 학습이 중간에 죽으면 같은 seed로 한 번 다시 돌리고 또 죽으면 멈추기로 했다. 이번에는 두 학습 모두 조기 종료로 끝났고 죽은 적이 없다.
- seed는 둘뿐이다. 두 값이 크게 갈렸다는 것(seed 0의 분포 안 세트는 통과, seed 1은 둘 다 실패)만 말할 수 있고, 변동의 크기는 추정하지 못한다.
- 전부 합성 데이터만이다.

**명령.** `01_CAD/training`에서 `S`는 0과 1, `D=../datasets/derived/detr/dfine-s__synth_layout-r2-s$S`다:

```bash
HF_HUB_OFFLINE=1 PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.candidates.detr_finetune --source synth_layout --model dfine-s --out $D --epochs 60 --lr 5e-5 --workers 8 --seed $S
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.candidates.detr_export --model-dir $D/best --out $D/onnx
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.onnx_detect --onnx $D/onnx/detector.onnx --source synth_layout --split test --out $D/preds_test.json
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.onnx_detect --onnx $D/onnx/detector.onnx --source synth_layout_ood --split test --out $D/preds_ood.json
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.detection --pred $D/preds_test.json --source synth_layout --name dfine-s-r2-s${S}__synth_layout --model "D-FINE S (재시도 설정, seed $S 고정)" --notes "합성 데이터만, 계획 7 재학습"
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.detection --pred $D/preds_ood.json --source synth_layout_ood --name dfine-s-r2-s${S}__synth_layout_ood --model "D-FINE S (재시도 설정, seed $S 고정)" --notes "합성 데이터만, 계획 7 재학습"
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.detection --compare $D/preds_test.json ../datasets/derived/yolo_runs/det_layout_test_preds.json --source synth_layout --margin 0.02
PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.detection --compare $D/preds_ood.json ../datasets/derived/yolo_runs/det_layout_ood_test_preds.json --source synth_layout_ood --margin 0.02
```

### 채널 가중치 (계획 7)

**결론.** 앱의 채널 가중치를 이미지 0.21, 텍스트 0.60, 구조 0.19로 정했다. 사전에 적은 규칙(R3)을 그대로 적용한 값이고, 결과를 보고 바꾸지 않았다. 구조 채널의 규칙(R2)이 통과했으므로 R3의 본래 값을 쓴다. 이 수치는 합성 데이터만으로 잰 P@5에서 나왔다.

**규칙(R3).** 설계 6.8은 "채널 단독 P@5에 비례"다. 같은 구성(유형 제외, 질의 160개)의 채널 단독 P@5는 이미지와 구조에만 있고, 텍스트에는 같은 구성의 수치가 없다. 텍스트는 특허 글로 쟀고, 합성 도면의 글은 표제란에 유형 이름이 찍혀 있어 잴 수 없다. 그래서 텍스트는 지금 값 0.60을 그대로 두고, 나머지 0.40을 이미지와 구조의 P@5 비율로 나눠 소수 둘째 자리로 반올림한다.

**쓴 수치.** 아래 두 기록의 P@5다(합성 데이터만). 대괄호는 95% 구간이다.

| 채널 | 기록 | P@5 | 질의 | 가중치 |
|---|---|---|---|---|
| 이미지 | `openclip-vit-l-14__synth-lfo` | 0.480 [0.117, 0.843] | 160 | 0.40 × 0.480 / (0.480 + 0.449) = 0.207 → 0.21 |
| 구조 | `gin__synth-lfo` | 0.449 [0.000, 0.897] | 160 | 0.40 × 0.449 / (0.480 + 0.449) = 0.193 → 0.19 |
| 텍스트 | 없음 | 같은 구성의 수치 없음 | - | 0.60 (지금 값 유지) |

**넣은 곳.** `app/config/settings.py`의 `image_weight`·`text_weight`·`gnn_weight`와 `app/core/search_engine.py`의 `DEFAULT_WEIGHTS` 두 곳이다. 두 곳의 옆 주석이 이 절을 가리킨다. 세 값의 합은 1.00이다.

**이 값은 R2의 결과와 무관하다.** 0.449는 계획 6의 유형 보류 벌 모델(`gin__synth-lfo`)이 낸 값이고, 앱에 넣는 표준 모델은 유형 13개를 모두 보고 학습해 "본 적 없는 유형"으로 잴 수가 없다. 계획 6의 인계는 "이 표의 0.449로 구조 채널 가중치를 정하면 넘기는 파일이 같은 질의에서 내지 못한 값에 맞추는 것"이라고 적었다. 이 계획은 위 1:1 논증(벌 모델은 카테고리 라벨로 학습한 것과 같은 학습 문제다)으로 0.449를 "카테고리 라벨 방식의 추정"으로 받아들였다. 논증이 닿는 것은 벌 모델까지이고, 넣는 파일 자체의 값은 아니다.

**읽을 때의 한계.**

- 두 수치의 구간은 크게 겹친다([0.117, 0.843], [0.000, 0.897]). 이 값은 측정으로 맞춘 것이 아니라 한 번 정한 대략의 규칙이다.
- `image_weight`는 텍스트 질의 경로(`search_by_text`의 텍스트→이미지 점수)에도 쓰인다. 그래서 그 경로의 이미지 비중이 0.10에서 0.21로 오르는데, 그 경로는 다시 재지 않았다.
- 유사 도면 알림은 점수를 채널 수로 나누지 않는다. 그래서 DXF 없이 등록한 도면은 점수가 0.81을 넘지 못해 문턱 0.85에 닿지 않는다(바꾸기 전에는 0.70이었다). 고치지 않고 후속으로 적는다.
- 전부 합성 데이터만이다.

### 앱 수락 검사 (계획 7)

**결론.** 여섯 검사가 모두 통과했다(통과 6/6). 앱의 모듈이 측정 도구와 같은 값을 낸다. 이 검사는 앱이 학습 쪽과 같은 값을 내는지를 보는 것이고, 검색이나 분류의 성능을 재지 않는다. 색인은 이 검사가 통과한 뒤에 만들었다.

**돌린 명령.** `01_CAD/training`에서 실행했다.

```
HF_HUB_OFFLINE=1 PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.app_parity --app ../app
```

첫 실행은 HEAD `bfe535d`, 둘째 실행은 `1668d8f`에서 돌렸고 두 번의 JSON 결과 줄이 같다. 둘째는 GPU판 paddle 설치를 시도했다가 CPU판으로 되돌린 뒤의 환경에서 다시 돌린 것이다. 아래 표는 둘째 실행이다. 그 뒤 HEAD `330aff9`까지 `01_CAD/app/core`와 `01_CAD/app/config`에서 바뀐 것은 `core/benchmark.py`의 한 줄뿐이다(`git diff --stat 1668d8f..HEAD -- 01_CAD/app/core 01_CAD/app/config`로 다시 확인했다). 검사는 `core.embeddings`, `core.classifier`, `core.detector`, `core.gnn`과 `config.settings`를 읽고 `core/benchmark.py`는 읽지 않는다. 검사를 다시 돌리지는 않았다. 로그는 저장소 밖에 있고 커밋하지 않았다.

**결과.** 값은 로그의 JSON 줄에서 그대로 옮겼다.

| 검사 | 견준 것 | 표본 | 잰 값 | 문턱 | 통과 |
|---|---|---|---|---|---|
| 이미지 임베더 | 표제란을 가린 합성 이미지 50장(seed 0)을 앱 `ImageEmbedder`(이 PC는 cuda)에 넣은 임베딩 대 측정 도구가 저장해 둔 `eval/emb/openclip-vit-l-14__synth.npz`의 같은 행 | 50 | 최소 코사인 0.99940 | ≥ 0.999 | 통과 |
| 분류 헤드(같은 입력) | 저장된 임베딩 test 260행을 앱 `classify_embedding`에 넣은 결과 대 `eval/preds/openclip-vit-l-14-linear__synth.jsonl`의 선형 헤드 예측 | 260 | top-1 260/260 일치, 확률 차 최대 1.24e-08 | 260/260 일치, 확률 차 ≤ 1e-5 | 통과 |
| 분류(가리지 않은 이미지) | 합성 test 이미지를 가리지 않고 앱 `classify(이미지 경로)`에 넣은 Top-1(라벨 있는 행) | 260 | Top-1 0.99615(259/260) | ≥ 0.95 | 통과 |
| 탐지 | `synth_layout` test 20장(seed 0)에서 앱 `DrawingDetector` 대 `evalkit.onnx_detect`, 같은 ONNX 파일과 같은 임계값. 측정 도구의 `[x, y, w, h]`를 `[x, y, x+w, y+h]`로 바꿔 견줌 | 20장, 상자 67 | 상자 수 불일치 0, 클래스 불일치 0, 좌표 차 최대 0.994 px, 점수 차 최대 4.99e-05 | 불일치 0, 좌표 차 ≤ 1 px, 점수 차 ≤ 1e-4 | 통과 |
| 구조 | 합성 DXF 전부를 앱 `GNNEmbedder`(CPU)에 넣은 임베딩 대 앱에 넣은 구조 모델의 `derived/gnn/gin-cat/std-s0/emb.npz` | 2,600 | 최대 절대 차 7.45e-08, 임베딩을 못 낸 DXF 0 | `np.allclose(atol=1e-6)` | 통과 |
| 텍스트 임베더 | 고정 문장 질의 5개와 문서 5개를 앱 `TextEmbedder`에 넣은 임베딩 대 `evalkit.text_models`의 같은 모델 | 10 | 최소 코사인 0.99999999999908 | ≥ 0.999 | 통과 |

**같은 장치, 같은 파일.** 구조 임베더는 설정 `gnn_device`의 기본값 `"cpu"`로 돌려 검사와 색인과 질의가 같은 장치를 쓴다. 이미지와 텍스트 임베더는 앱이 고르는 장치 그대로 돌렸고 이 PC에서는 cuda였다. 모델 경로는 `--app` 폴더 기준의 절대 경로로 만들었다.

**읽을 때의 한계.**

- 이 검사는 앱이 측정 도구와 같은 값을 내는지를 본다. 분류나 검색이 얼마나 잘 맞는지는 재지 않는다.
- 문턱에 가까운 값이 둘 있다. 이미지 임베더의 최소 코사인 0.99940은 문턱 0.999와 0.0004 차이이고, 탐지의 좌표 차 0.994 px는 문턱 1.0 px와 0.006 px 차이다. 둘 다 통과했지만 여유가 작다. 두 번 돌린 결과는 같았다. 탐지 쪽은 여유의 문제가 아니다. 앱은 좌표를 `int()`로 자르고 점수를 `round(…, 4)`로 맞추는데(`01_CAD/app/core/detector.py` 249~254줄) 측정 도구는 실수를 그대로 두고 견준다(`evalkit/app_parity.py`의 `check_detector`). 그래서 좌표 차는 구조상 1 px 미만, 점수 차는 5e-5 이하이고, 0.994 px와 4.99e-05는 그 상한에 닿은 값이다. 이미지 쪽 0.99940의 원인은 찾지 못했다.
- 가리지 않은 이미지의 Top-1은 정확도 수치로 읽지 않는다. 합성 도면의 표제란에는 유형 이름이 찍혀 있고 헤드는 가린 이미지로 학습했으므로, 가리지 않은 입력에 헤드가 무너지지 않는지만 본 것이다.
- 이미지는 50장, 탐지는 20장, 텍스트는 10문장을 seed 0으로 뽑은 일부(텍스트는 고정 문장)만 견줬다.
- 합성 데이터만이다. `archive_tm` 같은 공개 도면으로는 이 검사를 하지 않았다.

### 색인 (계획 7)

**결론.** 색인은 `synth` train·val 2,340장과 `archive_tm` 500장, 모두 2,840장이다. 2,840장 모두 등록됐고 건너뜀 0, 실패 0이다. 걸린 시간은 42,454초(11시간 47분 34초)였다. 사전 규칙(R5)의 본래 범위는 `archive_tm` 3,801장이었는데, 시간 관문에 걸려 500장으로 줄였다. 색인은 fast OCR로 만들었고, API로 하나씩 등록하는 도면은 기본 OCR로 들어간다.

**건수.** 값은 `--verify`의 출력에서 옮겼다.

| 항목 | 건수 |
|---|---|
| 고른 행 | 2,840 (`synth` 2,340, `archive_tm` 500) |
| 이미지 컬렉션 | 2,840 |
| 텍스트 컬렉션 | 2,837 |
| 구조 컬렉션 | 2,340 |
| 레코드 저장소(SQLite) | 2,840 |
| OCR 글이 빈 도면 | `archive_tm` 3, `synth` 0 |
| 실패 | 0 |
| 검증 문제 | 0건 |

텍스트 컬렉션 2,837은 2,840에서 OCR 글이 빈 3장을 뺀 값이다. 구조 컬렉션 2,340은 `dxf_path`가 있는 행(`synth` 전부)이다. 출처별로 나누면 텍스트는 `synth` 2,340과 `archive_tm` 497, 구조는 `synth` 2,340이고 `archive_tm`은 DXF가 없어 0이다. 실패 목록은 비어 있다.

**걸린 시간.** 매니페스트 순서가 `archive_tm`이 먼저라 처음 500장이 `archive_tm`이다.

| 구간 | 장수 | 걸린 시간 | 장당 평균 |
|---|---|---|---|
| `archive_tm` | 500 | 9,355초 | 18.7초 |
| `synth` | 2,340 | 33,099초(42,454 − 9,355) | 14.1초 |
| 전체 | 2,840 | 42,454초 | 14.9초 |

저장소 크기는 색인이 끝난 뒤 검증 직전에 `du`로 잰 값이 48 MB다. `chroma.sqlite3` 27 MB, `records.db` 4.7 MB, 컬렉션 폴더 셋이 8.2 MB, 6.3 MB, 2.4 MB다. 이 폴더는 git이 무시한다.

**색인 범위가 줄어든 경위.**

1. 시간 재기(`--time-only 10`, HEAD `bfe535d`): `synth` 장당 중앙값 13.45초로 2,340장 524.4분, `archive_tm` 장당 중앙값 18.07초로 3,801장 1,144.8분, 전체 예상 1,669.3분(약 27.8시간)이었다. 임시 저장소의 검증은 문제 0건, 빈 OCR 0장이었다.
2. R5의 시간 관문은 전체 예상이 2시간을 넘으면 멈추고 묻는 것이다. 여기에 걸려 멈추고 사용자에게 물었다. 사용자가 정한 것은 GPU로 돌릴 수 있는지를 먼저 보고, 안 되면 (나) `archive_tm`을 500장으로 줄이는 것이었다.
3. GPU 시도: GPU판 paddle(`paddlepaddle-gpu` 3.3.1)을 설치해 봤으나 Windows의 응용 프로그램 제어 정책이 그 빌드의 `libpaddle.pyd`를 막아 불러오지 못했다(`DLL load failed`). 우회하지 않고 CPU판(`paddlepaddle` 3.3.1)으로 되돌렸다. 그래서 OCR은 CPU에서 돈다.
4. `scripts/build_index.py`에 `--source-limit NAME=N`을 넣었다(커밋 `968d916`). 그 출처의 행을 `path`로 정렬한 뒤 `random.Random(0).sample`로 N개를 고른다. 앞에서 자르지 않는 것은 매뉴얼 몇 권에 쏠리지 않게 하려는 것이다.
5. 줄인 범위의 시간 재기(`--time-only 2 --source-limit archive_tm=500`, HEAD `968d916`): `synth` 장당 중앙값 13.17초로 2,340장 513.8분, `archive_tm` 장당 중앙값 10.91초로 500장 90.9분, 전체 예상 604.7분이었다. 이 범위로 색인을 돌렸다.

**색인을 만든 명령.** `01_CAD/app`에서 실행했다. 시작 HEAD는 `968d916`이고, 도는 동안 문서와 스크립트 커밋이 더 쌓였지만(`ed0e528`부터 `330aff9`까지) 색인 프로세스는 시작할 때 읽은 코드로 돌았다. 그 사이 `scripts/build_index.py`와 `core/`·`config/`의 색인 경로는 바뀌지 않았다.

```
HF_HUB_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 PYTHONUTF8=1 ../.venv/Scripts/python scripts/build_index.py --data-root ../datasets --sources synth archive_tm --splits train val --source-limit archive_tm=500 --reset
```

등록 설정은 R5와 같다. `use_llm=False`, `copy_to_store=False`, `strict=True`(OCR·탐지·임베딩·저장의 예외를 삼키지 않고 그 행을 실패로 센다)이고, OCR은 fast 모드, 구조 임베딩은 CPU다. fast 모드는 `PP-OCRv5_mobile_det`와 `korean_PP-OCRv5_mobile_rec`를 쓰고(`app/core/ocr.py`), 문서 방향 분류·펼침·글줄 방향 분류를 끈다. 레코드마다 `source`, `license`, `source_url`, `source_id`, `split`, `manifest_path`를 넣었고, 카테고리는 매니페스트 값이다. 라벨이 없는 행은 `unlabeled`다.

**검증 명령과 결과.** 색인이 끝난 뒤(HEAD `330aff9`) 같은 명령의 `--reset` 자리에 `--verify`를 넣어 돌렸다(18초). R5의 채널 관문(이미지 id 집합 = 레코드 id 집합 = 고른 행, 텍스트 id 집합 = OCR 글이 비지 않은 레코드, 구조 id 집합 = `dxf_path`가 있는 행)에서 어긋남이 없었고 검증 문제는 0건이다. `synth`의 빈 OCR은 0장이어서 문턱 23장(1%)에 걸리지 않았고, 실패 0건도 문턱 5건에 걸리지 않았다.

**고른 행 집합을 다시 만드는 법.** `--sources synth archive_tm --splits train val --source-limit archive_tm=500`을 주면 같은 행이 뽑힌다(`archive_tm` 행을 `path`로 정렬하고 seed 0). 색인 전과 검증 전에 같은 인자로 행을 다시 골라 `path` 집합의 sha256을 견줬고 둘 다 `144d4ffd377bc77875b0c72f039314a41fb8c98b3f375a69ac6e3022eb82350e`였다. 같은 때의 매니페스트(`datasets/manifest.csv`) sha256도 둘 다 `6f6117610dc88a886fee05affa8b1529cc5d727d095182a058cd40717c87e6af`였다. 매니페스트가 바뀌면 같은 행이 뽑히지 않는다.

**예상과 실제의 차이.** 예상 604.7분에 실제는 707.6분으로 약 103분 길었다. 이유로 적을 수 있는 것은 둘이다.

- `archive_tm`의 시간 재기 표본이 2장뿐이었다. 실제 500장은 장마다 시간이 들쭉날쭉했다. 로그에서 100장마다 걸린 시간은 2,864, 1,619, 1,353, 1,916, 1,603초였다. 첫 구간(2,864초)에는 모델 읽기 약 30초와, 같은 PC에서 다른 시험 실행이 CPU를 나눠 쓴 시간이 들어 있다. 30초는 색인 로그의 첫 줄(`시작 2026-12-06 16:57:16`)과 첫 `도면 등록 완료` 줄(16:57:47)의 차 31초다. 나머지 네 구간은 1,353초에서 1,916초까지 달랐다. 색인을 돌린 쪽은 글이 빽빽한 도면이 느리다고 보았으나 로그로 확인하지 못했다.
- 색인이 도는 동안 같은 PC에서 다른 작업(시험 실행)이 CPU를 나눠 썼다. 이는 색인을 돌린 쪽의 기록이고 로그에는 남아 있지 않다.

그 밖의 원인은 확인하지 못했다.

**읽을 때의 한계.**

- 색인은 `archive_tm` train·val 3,801장 가운데 500장만 담는다. 검색 결과에 나오는 공개 도면은 그 표본 안에서만 나온다.
- OCR 글이 빈 3장(`archive_tm`)은 텍스트 채널에 없고 이미지 채널로만 찾힌다. 어떤 장인지는 확인하지 못했다.
- 색인은 fast OCR이고 API로 하나씩 등록하는 도면은 기본 OCR 모드로 들어간다(`app/app/api/routers/drawings.py`의 등록 경로가 `get_pipeline`을 쓰고, 설정 `ocr_fast_mode`의 기본값은 `False`다). 그래서 색인 글과 API로 등록한 글은 OCR 방식이 다르다. 두 방식의 글이 얼마나 다른지는 재지 않았다.
- OCR은 CPU에서 `enable_mkldnn=False`로 돈다. 이 PC의 paddlepaddle 3.3.1 CPU 빌드는 oneDNN 실행기에서 `predict`가 죽는다.
- 시간은 이 PC 한 대에서 한 번 잰 값이고, 도는 동안 다른 작업이 CPU를 나눠 썼다.
- 이 절은 색인의 건수와 시간만 적는다. 검색 품질, E2E 확인, 응답 시간은 이 절에 없다.

### E2E와 응답 시간 (계획 7)

**결론.** `scripts/e2e_check.py`로 상태 확인, 등록, 텍스트·이미지·DXF 검색, LLM 분석, 응답 시간, 삭제의 여덟 단계를 실제 파이프라인과 위 색인으로 돌렸다. 두 번 돌렸다. 첫 실행은 7/8이었고 LLM 분석이 실패했다. 앱 코드는 고치지 않고 환경 변수 `OLLAMA_MODEL` 하나만 정해 다시 돌린 재실행은 8/8 통과다. R7의 판정은 리랭커를 켠 채로 두는 것이다. 켠 쪽 응답 시간 중앙값 0.130초가 문턱 2.0초 아래다. 이 확인은 도면 한 장으로 기능이 도는지를 본 것이고 품질을 잰 것이 아니다.

**돌린 명령.** `01_CAD/app`에서 실행했다.

```
HF_HUB_OFFLINE=1 PYTHONUTF8=1 ../.venv/Scripts/python scripts/e2e_check.py --data-root ../datasets --out e2e.json
OLLAMA_MODEL=qwen3.5:9b-q4_K_M HF_HUB_OFFLINE=1 PYTHONUTF8=1 ../.venv/Scripts/python scripts/e2e_check.py --data-root ../datasets --out e2e_run2.json
```

| 실행 | 시작 HEAD | 시각 (2026-12-07) | 바꾼 것 | 결과 | 종료 코드 |
|---|---|---|---|---|---|
| 첫 실행 | `330aff9` | 04:48:30~04:50:45 | 없음 | 7/8, 6번 LLM 분석 `FAIL` | 1 |
| 재실행 | `7a661b8` | 04:52:05~04:56:15 | `OLLAMA_MODEL=qwen3.5:9b-q4_K_M` | 8/8 `PASS`, 전체 249.5초 | 0 |

재실행 도중(04:54:45)에 `01695ea`가 커밋됐다. `330aff9`부터 `01695ea`까지 바뀐 파일은 이 RESULTS.md 하나다(`git diff --stat 330aff9..01695ea`). 그래서 두 실행의 코드는 같다. 스크립트는 FastAPI의 `TestClient`로 같은 프로세스 안에서 API를 부르고 HTTP 서버를 띄우지 않는다. LLM 호출은 시간 제한 300초, 재시도 0번으로 둔다. 로그와 보고서 JSON은 저장소 밖에 있고 커밋하지 않았다.

**첫 실행에서 LLM 분석이 실패한 원인.** 로그에 `Ollama API 오류 (시도 1/1): HTTP 404: model 'qwen3.5:4b' not found`가 찍혔다. 응답은 200이고 본문이 `[오류]`로 시작해서 6번 단계가 `FAIL`을 줬다. 앱 설정의 `_auto_select_ollama_model()`(`app/config/settings.py:10-51`)은 RAM이 16 GB 이상 48 GB 미만이면 선호 목록 `gemma4:12b`, `qwen3.5:9b`, `gemma4:4b`, `qwen3.5:4b`를 Ollama에 설치된 이름과 글자 그대로 견준다. 이 PC에 받아 둔 모델은 `qwen3.5:9b-q4_K_M`처럼 꼬리표가 붙은 이름이라 하나도 맞지 않았고, 함수는 목록의 맨 끝 `qwen3.5:4b`를 돌려줬다. 그 모델은 받아 두지 않았다. 이 함수는 이 브랜치에서 바뀌지 않았다. `git log 1b4b900..HEAD -- app/config/settings.py`에 커밋 여섯이 있지만 `git diff 1b4b900..HEAD`의 변경 구간은 모두 68줄부터이고 함수는 10~51줄이다. 재실행에서는 설정이 읽는 환경 변수 `OLLAMA_MODEL`로 받아 둔 모델을 정했다. 새로 받은 모델은 없다.

**단계별 결과(재실행).** 값은 재실행 보고서 JSON에서 옮겼다. `PASS` 조건은 `scripts/e2e_check.py`의 각 단계 함수에 있는 것이다.

| 단계 | `PASS` 조건 | 결과 |
|---|---|---|
| 1 상태 | 200이고 `version`이 `"6.0"` | 200, `{"status": "ok", "version": "6.0"}` |
| 2 등록 | 200, 카테고리가 9개 안, 탐지 영역 1개 이상, OCR 글이 비지 않음 | `images/synth/adapter/adapter_00001.png`(`synth` test 행을 `path`로 정렬한 첫 행). 96.4초(모델 읽기 포함). 분류 `flanges`, 매니페스트 카테고리도 `flanges`. 탐지 영역 4, OCR 글 202자 |
| 3 텍스트 검색 | 질의마다 200이고 결과 1건 이상, 결과의 메타데이터에 `source`와 `license`가 있음(스크립트가 등록한 도면은 뺀다) | 질의 10개(플랜지, 축, 기어, 브래킷, 밸브, flange, shaft, gear, bracket, valve) 모두 200, 5건. 열 질의에 4.2초 |
| 4 이미지 검색 | 200이고 결과 1건 이상 | `adapter_00017.png`(카테고리 `flanges`), 5건, 상위 5건의 카테고리 모두 `flanges` |
| 5 DXF 검색 | 구조 채널이 켜져 있고 200이고 결과 1건 이상 | `dxf/synth/adapter/adapter_00021.dxf`, 5건, 상위 5건의 카테고리 모두 `flanges` |
| 6 LLM 분석 | 200이고 답이 비지 않고 `[오류]`로 시작하지 않음 | 200, 답 2,632자, 134.1초, 모델 `qwen3.5:9b-q4_K_M` |
| 7 응답 시간 | 아래 R7 | 켠 쪽 중앙값 0.130초, 끈 쪽 0.036초 |
| 8 삭제 | 200이고 세 채널과 레코드 저장소에 그 id가 없음 | 200, 남은 곳 없음 |

- 등록한 도면은 `adapter` 유형인데 카테고리가 `flanges`인 것은 매니페스트의 카테고리가 그렇기 때문이다(보고서의 `expected_category`). 2번 단계는 카테고리가 맞는지를 판정에 쓰지 않는다.
- 상위 5건의 카테고리는 성능 근거가 아니다. 합성 도면은 파일 이름과 표제란에 유형 이름이 있다(결정 25). 이미지와 DXF 질의도 색인과 같은 합성 유형의 도면이다.
- 텍스트 질의의 상위 5건 카테고리는 보고서에 남기지 않았다. 건수만 있다.
- 3번 단계의 `source`·`license` 확인은 각 질의의 상위 5건에만 걸린다.

**R7 판정.** 질의 10개를 리랭커를 켠 채로 한 번, 같은 파이프라인의 `_reranker`를 잠깐 `None`으로 두고 한 번 돌렸다. `judge_latency`는 열 질의 모두에서 켠 것과 끈 것의 결과(id와 점수)가 달라야 시간을 적는다. 하나라도 같으면 리랭커가 돌지 않은 것으로 보고 `FAIL`이다. 재실행에서 이 확인을 통과했다. 중앙값은 첫 질의를 예열로 버린 9개의 값이다.

| | 켠 쪽 | 끈 쪽 |
|---|---|---|
| 중앙값 (9개) | 0.130초 | 0.036초 |
| 문턱 | 2.0초 | - |

켠 쪽 중앙값이 2.0초를 넘지 않아 멈춰 묻는 관문에 걸리지 않았고, `reranker_enabled`는 켠 채로 둔다. 첫 실행의 7번도 켠 쪽 0.124초, 끈 쪽 0.055초로 문턱 아래였다. 이 PC(GPU)의 값이고, GPU 없는 환경의 값은 재지 않았다.

**GPU 메모리.** 재실행 동안 `nvidia-smi --query-gpu=memory.used`를 2초마다 받았다. 앱과 Ollama를 합친 GPU 전체의 사용량이다. 이 GPU의 메모리는 16,376 MiB다(첫 실행 로그의 `nvidia-smi` 줄).

| 시점 | 사용량 |
|---|---|
| 시작 직후(앱 모델이 GPU에 오르기 전) | 26 MiB |
| 앱 모델을 다 올린 뒤, LLM 호출 전 | 6,605 MiB |
| LLM 호출 중 최대 | 13,036 MiB |

재실행 로그의 끝줄은 표본 118개의 최대를 13,036 MiB로 적었다. 표본 파일에는 시각이 없어서 6,605 MiB 구간이 LLM 호출 전이라는 것은 값의 순서(6,605 MiB에서 11,626 MiB로 뛴 뒤 13,036 MiB까지 오름)로 읽은 것이다. 재실행에 해당하는 것은 앞 118개 표본이다(로그 끝줄). 파일에는 그 뒤의 기록도 이어져 있으나 측정에 넣지 않았다. Ollama가 올린 `qwen3.5:9b-q4_K_M`은 `ollama ps`로 5.5 GB, `100% GPU`, 컨텍스트 4096이었다.

**쓴 Ollama 모델.** `qwen3.5:9b-q4_K_M`(이미 받아 둔 모델). 첫 실행의 자동 선택 값은 `qwen3.5:4b`였다.

**E2E 뒤 색인 재검증.** 재실행이 끝난 뒤(04:56:41) "색인 (계획 7)" 절과 같은 `--verify`를 다시 돌렸다. 검증 문제 0건이고, 건수는 이미지 2,840, 텍스트 2,837, 구조 2,340, 레코드 2,840, 고른 행 2,840이다. OCR 글이 빈 도면은 `archive_tm` 3, `synth` 0이고 실패는 0이다. 등록했다가 지운 도면이 색인에 흔적을 남기지 않았다. 등록 API는 올린 파일의 사본을 `data/sample_drawings/`에 두고 삭제 API는 그 사본을 지우지 않는다(`core/pipeline.py`의 `register_drawing` 499~501줄, `delete_drawing` 1094줄부터). E2E가 남긴 PNG 둘은 진행자가 손으로 지웠다.

**서버 기동.** `01_CAD/app`에서 `../.venv/Scripts/python run_api.py --host 127.0.0.1 --port 8011`을 띄우고 `GET /api/v1/health`가 200 `{"status":"ok","version":"6.0"}`인 것을 본 뒤 멈췄다. 서버 로그에는 상태 코드 200만 남고, 본문은 진행자가 그 요청의 응답으로 직접 받은 것이다. 프론트엔드(`web/`)는 띄우지 않았다.

**마지막 전체 시험.** HEAD `01695ea`에서 각 폴더의 `PYTHONUTF8=1 ../.venv/Scripts/python -m pytest`다.

| 위치 | 결과 |
|---|---|
| `01_CAD/app` | 685 passed, 9 warnings (실패·오류 0) |
| `01_CAD/training` | 933 passed (실패·오류 0, 경고 0) |

앱 시험의 경고 9건은 starlette의 `TestClient` 1건, ezdxf가 쓰는 pyparsing 7건, 앱 설정의 pydantic `class Config` 1건이다.

위 표는 그때(HEAD `01695ea`)의 기록이다. 브랜치 전체 검토 뒤 수정 회차를 마친 HEAD `cebf135`에서 같은 명령으로 다시 돌린 결과는 앱 695 passed, 9 warnings(실패·오류 0, 경고는 위와 같은 9건), `training` 933 passed(실패·오류 0, 경고 0)다. 앱이 10 는 것은 수정 회차가 더한 시험이다. E2E는 수정 뒤에 다시 돌리지 않았다.

**읽을 때의 한계.**

- 도면 한 장(`synth` test의 `adapter` 유형)으로 한 번 돌렸다. 기능이 도는지를 본 것이고 검색이나 분류의 품질을 잰 것이 아니다.
- LLM 답의 내용은 평가하지 않았다. 비어 있지 않고 `[오류]`로 시작하지 않는 것만 봤다.
- 기본 설정으로는 이 PC에서 LLM 분석이 실패한다. 재실행은 `OLLAMA_MODEL`로 모델을 정해서 통과했다.
- DXF 검색은 통과했지만 로그에 `DXF 프로파일 추출 실패: 'EntityInfo' object has no attribute 'get'`(DEBUG)이 찍혔다. 질의 DXF의 프로파일 재정렬은 빈 프로파일로 돌았다("남은 한계와 후속" 절).
- 응답 시간은 이 PC(GPU)에서 질의 10개를 한 번씩 잰 값이고 같은 프로세스 안의 호출이다. HTTP 왕복은 들어 있지 않다.
- API로 등록한 도면은 기본 OCR 모드를 거치고, 색인은 fast OCR로 만들었다.

### 사진 도면 정리와 벡터화 (사진 도면 계획 1)

**결론.** 판정 세트 26장 × 3단계(사진 78장)에서 C1은 못 넘었다. 정리본의 M1은 약 0.742(사진 0.777), 중 0.686(사진 0.738)으로 사진보다 낮고, 강에서만 0.328로 사진 0.036보다 높다. 벡터본은 V2(글자)만 넘고 V1(숫자)과 V3(선)을 못 넘어서 대표 그림으로 고를 수 없다. 벡터본의 M1은 약 0.928, 중 0.877로 정리본보다 0.19 높다. 그러나 읽힌 토큰의 6~8%가 정답에 없고(문턱 2%), 선 재현율 0.80~0.81과 정밀도 0.74~0.77은 문턱 0.90과 0.95에 못 미친다. 78장 가운데 5장은 벡터화가 실패했고 규칙대로 0으로 셌다. 실패한 장을 빼고 봐도 V1과 V3은 못 넘는다. 문턱과 규칙은 재기 전에 정한 그대로다. 브랜치 전체 검토 뒤에 거르기를 고쳐 같은 모델 출력을 다시 걸러 잰 값은 아래 "고친 뒤"에 있고 판정은 같다.

**무엇을 왜 쟀나.** 바랜 종이 도면을 휴대폰으로 찍어 등록하면 OCR과 검색이 잘 안 된다. 사진을 펴고 조명을 고르게 한 그림(정리본)과, 그 정리본을 `baidu/Unlimited-SVG` 모델로 SVG로 바꾼 그림(벡터본)이 사진 그대로보다 나은지를 쟀다. 정리본을 기본으로 켤지(C1)와 벡터본을 대표 그림으로 고를 수 있게 할지(V1~V3)를 이 수치로 가른다. 진짜 바랜 도면이 없어서 합성 도면(`synth`)을 사진처럼 망가뜨려 썼다. 정답이 DXF로 있어서 숫자와 선을 셀 수 있다.

**환경.** 2026-12-08, 이 PC 한 대에서 한 번 쟀다. GPU는 RTX 4090 Laptop(16,376 MiB, 드라이버 621.47)이다. 정리, OCR, 채점은 Windows의 앱 가상환경(Python 3.12.10, paddleocr 3.8.0, paddlepaddle 3.3.1 CPU)에서 돌렸다. 워커(`01_CAD/vectorizer/vectorize.py`)는 WSL Ubuntu-24.04의 따로 만든 가상환경(Python 3.12.3, torch 2.6.0+cu124, transformers 4.46.3)에서 사진 한 장마다 새 프로세스로 돌렸다. 가상환경은 워크트리에 없어서 원래 체크아웃의 `01_CAD/.venv`를 썼고, 합성 도면도 원래 체크아웃의 `01_CAD/datasets`에서 읽었다. 측정 세트와 결과물은 워크트리의 `01_CAD/datasets/derived/scanbench*`에 두었고 커밋하지 않았다. 측정 중 앱 서버는 띄우지 않았다. 같은 PC에서 다른 작업의 Ollama(GPU 약 6.1 GB)가 도구 점검 때 돌았고 본 측정 동안에는 돌지 않았다. 아래 "시간"에 적었다.

**세트와 고정한 설정.**

- 판정 세트: `synth`의 `test` 분할에서 유형(`raw_label`)마다 `source_id`가 작은 순으로 2장, 13유형 26장. 장마다 약(`mild`)·중(`medium`)·강(`strong`) 세 단계로 사진 78장을 만들었다. seed 0. 계획은 유형마다 3장(39장)이었고 시간 규칙에 따라 2장으로 줄였다(아래 "시간 재기").
- 고르는 세트: `val` 분할에서 유형마다 1장, 13장 × 3단계. 정리 값 다듬기와 정리 조합 고르기에만 썼다.
- 사진 흉내: 캔버스 3000×2250, 책상색 RGB (92, 74, 58), 종이 긴 변 2400 픽셀. 잉크 흐리기, 바탕색, 얼룩, 비스듬히 놓기, 조명, 그림자, 흐림, 잡음, JPEG 차례다.

| 값 | 약 | 중 | 강 |
|---|---|---|---|
| 남는 잉크 대비 | 0.60 | 0.35 | 0.20 |
| 바탕색 | (246, 242, 230) | (236, 226, 200) | (224, 208, 170) |
| 얼룩 수 | 300 | 1000 | 2000 |
| 가장 어두운 구석의 밝기 배수 | 0.90 | 0.75 | 0.60 |
| 그림자 띠의 밝기 배수 | 1.00 | 0.85 | 0.70 |
| 흐림 시그마 | 0.5 | 1.0 | 1.5 |
| 잡음 시그마 | 2 | 5 | 8 |
| JPEG 품질 | 85 | 70 | 55 |
| 모서리 흔들기(종이 긴 변 대비) | 0.02 | 0.05 | 0.08 |

- 조건: 사진 그대로(`photo`), 정리본(`clean-gray`), 벡터본(`unlimited-svg`).
- 정리(`app/core/scan_cleanup.py`): 밝은 덩어리로 종이를 찾아 긴 변 4096까지로 펴고, 512로 줄인 그림에 닫기(타원 15×15)와 중앙값(21)을 걸어 얻은 조명으로 나눈다. `gray`는 0.1 백분위를 검은 점으로 잡아 늘리고, `binary`는 가우시안 적응 이진화(창은 긴 변의 1/80, C 10)다.
- 벡터화: `baidu/Unlimited-SVG` 개정 `b639846504cd82058351bd2db65da17c4a848b6c`. 정리본을 2048×2048에 맞춰 넣고 남는 띠는 회색 127로 채운다. 프롬프트 `<image> SVG:`, 샘플링 없음, 최대 3만 토큰, bfloat16. 모델 파일은 고치지 않았다. 한 장의 시간 한도는 600초이고 넘기면 실패로 센다.
- 거르기(`app/core/svg_sanitize.py`): 허용한 요소와 속성만 남기고 `<use>`의 문서 안 참조를 풀어 넣는다. 벡터본의 수치는 거른 SVG를 워커의 resvg로 그린 그림에서 냈다.
- OCR은 모든 조건에서 `DrawingOCR(fast_mode=True)`다. 앱 기본값은 fast가 아니다.

**재기 전에 정한 규칙.** 문턱은 설계 문서의 값 그대로이고 근거 수치 없이 정한 것이다. 판정 세트를 재기 전에 굳혔고 잰 뒤에 바꾸지 않았다.

- 숫자 토큰: 글을 공백으로 나눈 조각 가운데 숫자가 든 것. NFKC로 고르고 대문자로 바꾸고 `φ Φ ⌀ ∅`는 `Ø`로 바꾼 뒤 앞뒤 문장부호를 뗀다.
- M1 숫자 토큰 재현율: 정답(DXF) 토큰 가운데 읽힌 비율. 사진과 정리본은 OCR 글에서, 벡터본은 SVG의 `<text>`에서 뽑는다. `<text>`가 하나도 없을 때만 벡터본 그림을 OCR한다.
- M2 지어낸 숫자 비율: 읽힌 토큰 가운데 정답에 없는 비율. 벡터본의 M2 평균은 성공한 장만으로 낸다.
- M3 선 재현율·정밀도: 정답 틀(2000×1414)에서 허용 거리 3픽셀로 잰다. 재현율은 글자를 뺀 정답 잉크 가운데 덮인 비율, 정밀도는 견줄 그림의 잉크에서 정답 글자 둘레를 뺀 것 가운데 정답 잉크가 덮은 비율이다. 사진을 만들 때 아는 진짜 모서리로 정답 틀에 옮겨서, 모서리 검출 오차가 선 수치에 섞이지 않게 했다.
- 요약값은 장별 값의 평균이고 `bootstrap_ci`의 95% 구간을 붙인다. 실패한 벡터화는 M1과 선 수치를 0으로 센다.

| 규칙 | 조건 | 못 넘으면 |
|---|---|---|
| 정리 조합 | 고르는 세트의 세 단계를 합친 M1 평균이 높은 쪽. 차이가 0.01보다 작으면 `gray` | 없음 |
| C1 정리본 | 세 단계 모두 M1(정리본) ≥ M1(사진) | 그 단계에서 정리를 기본으로 켜지 않고 묻는다 |
| V1 숫자 | 약·중에서 M2(벡터본) ≤ 0.02 | 벡터본을 대표 그림으로 고르지 못하게 하고 묻는다 |
| V2 글자 | 약·중에서 M1(벡터본) ≥ M1(정리본) − 0.02 | 위와 같음 |
| V3 선 | 약·중에서 정밀도 ≥ 0.95, 재현율 ≥ 0.90 | 위와 같음 |

강 단계의 V 수치는 적기만 한다. 규칙은 점 추정값으로 가른다.

재는 동안 규칙에 더한 것이 둘 있고 둘 다 판정 세트를 재기 전에 정했다. 벡터본의 선 수치에서 모델 입력의 회색 띠 자리는 흰색으로 본다(정리본은 종이 밖이 처음부터 흰색이라 같은 대접이 되게 한 것이다). 차이를 문턱에 견줄 때는 소수 9자리로 반올림한다(부동소수 오차가 경계에서 답을 뒤집지 않게 한 것이고 문턱 값은 그대로다).

**돌린 명령.** `01_CAD/training`에서 단계마다 한 번씩 돌렸다. `<단계>`는 `build`, `clean`, `vectorize`, `ocr`, `score`, `look`, `verdict`다.

```
PYTHONUTF8=1 CAD_DATA_ROOT=<Windows 저장소>/01_CAD/datasets ../.venv/Scripts/python -m evalkit.scan_runs --step <단계> --out ../datasets/derived/scanbench --levels mild,medium,strong --per-family 2 --recipe gray
```

`vectorize`에는 워커 명령을 더 준다. `--worker-cmd '["wsl.exe","-d","Ubuntu-24.04","--exec","<WSL 홈>/cad-vectorizer/venv/bin/python","<WSL에서 본 저장소>/01_CAD/vectorizer/vectorize.py","--model","<WSL 홈>/cad-vectorizer/model"]'`다. 고르는 세트는 `--split val --per-family 1 --out ../datasets/derived/scanbench-val`로 `build`, `clean`, `ocr`, `recipe`를, 도구 점검은 `--levels none --per-family 1 --out ../datasets/derived/scanbench-check`로 돌렸다. `--out`을 주지 않으면 데이터 루트 아래에 쓴다.

**고르는 세트에서 정한 것.** `val` 13장 × 3단계, 사진 39장이다. 처음 값(검은 점 0.5 백분위)으로 재고, 한 번 다듬어(0.1 백분위) `gray`만 다시 쟀다. 값은 M1 / M2의 장별 평균이다.

| 단계 | 사진 | `gray` 처음 값 | `gray` 다듬은 값 | `binary` |
|---|---|---|---|---|
| 약 | 0.785 / 0.193 | 0.763 / 0.179 | 0.761 / 0.193 | 0.717 / 0.196 |
| 중 | 0.735 / 0.210 | 0.638 / 0.216 | 0.673 / 0.234 | 0.674 / 0.225 |
| 강 | 0.038 / 0.423 | 0.195 / 0.598 | 0.289 / 0.520 | 0.109 / 0.780 |
| 세 단계 합 M1 | 0.519 | 0.532 | 0.574 | 0.500 |

- 조합은 `gray`다. 다듬은 값에서 `gray` 0.574, `binary` 0.500이다. 처음 값에서도 `gray`(0.532)였다.
- 다듬은 까닭: 조명을 나눈 그림의 0.5 백분위는 흐린 도면에서 잉크의 밝은 가장자리에 걸렸다. 검은 점이 약 156, 중 212, 강 225(0~255)로 잡혀 대비를 2.6배, 5.9배, 8.5배로 당겼고 획이 뭉개졌다. 잉크의 짙은 쪽은 0.01~0.1 백분위에 있었다. 0.1로 낮추자 중이 0.638 → 0.673, 강이 0.195 → 0.289가 됐다. 약은 그대로다(0.763 → 0.761).
- 다듬기는 두 번까지로 정했는데 한 번만 썼다. 약과 중에서 정리본이 사진에 못 미치는 것이 남았지만, 남은 손실은 한 자리 숫자(`4`, `3`, `1`)를 놓치는 것이라 이 값을 더 내려서 얻을 것이 작다고 봤다. 잡음 줄이기 같은 구조 변경은 값 다듬기가 아니라서 하지 않았다.
- 다듬은 뒤 종이가 어두워진 장은 없다. 종이 밝기 중앙값은 약 252, 중 248~249, 강 226~231이고 128보다 어두운 화소는 장마다 1.0~2.4%다.
- 종이를 찾은 장은 약·중 13/13, 강 12/13이다. 못 찾으면 그림 전체를 종이로 본다.

**도구 점검.** 열화가 없는 `none` 사진 13장(판정 세트의 유형마다 첫 장)으로 재는 도구부터 확인했다. `none`은 판정에 쓰지 않는다.

| 조건 | M1 | M2 | 선 재현율 | 선 정밀도 |
|---|---|---|---|---|
| 사진 | 0.809 [0.755, 0.866] | 0.163 | - | - |
| 정리본 `gray` | 0.806 [0.759, 0.857] | 0.168 | 1.000 | 1.000 |
| 벡터본 | 0.966 [0.938, 0.990] | 0.058 [0.023, 0.097] | 0.782 [0.743, 0.818] | 0.738 [0.701, 0.776] |

- 정리본의 선 수치가 13장 모두 1.000이라 문턱 0.98을 넘었다. 정답 틀로 옮기는 변환이 맞다는 뜻이다. 모서리 검출 오차(장마다 네 모서리 가운데 최댓값)는 평균 8.3픽셀(7.3~9.5, 사진 좌표)이다.
- 벡터본은 13장 모두 닫힌 SVG로 끝났고 선 재현율이 좌표 틀 확인의 문턱 0.5를 넘었다(장별 0.630~0.898).
- 이 점검의 정리본은 처음 값(0.5 백분위)으로 만든 것이다. 다듬은 값으로 다시 만들어 견주면 크기가 같고 화소 값 차이는 평균 0.75, 128을 기준으로 잉크가 바뀐 화소는 0.3% 아래다. 변환은 같아서 다시 돌리지 않았다.
- 열화가 없는데도 벡터본의 선 수치는 V3 문턱(정밀도 0.95, 재현율 0.90)에 못 미쳤다. 재는 도구 탓인지 따로 봤다. 장마다 ±10픽셀 안에서 재현율이 가장 높아지는 이동은 (+2, 0), (0, −2), (−2, +1)처럼 제각각이고, 그렇게 옮겨도 평균이 0.782에서 0.80쯤으로만 오른다. 한쪽으로 밀린 것이 아니다. 허용 거리를 넓히면 재현율 / 정밀도가 3픽셀 0.782 / 0.738, 5픽셀 0.828 / 0.801, 8픽셀 0.875 / 0.858, 12픽셀 0.912 / 0.908이다. 12픽셀(가로의 0.6%)까지 넓혀도 9%가 남으니, 몇 픽셀 어긋난 선과 정답에 없는 선이 섞여 있다. 벡터본의 잉크는 정답 잉크의 1.8~2.1배다(선이 굵다). 판정은 정한 대로 3픽셀로 했다.
- 거르기 전 SVG로 그린 값은 재현율 0.787, 정밀도 0.736이다. 거르기 전후가 다른 장은 `gear_00002` 하나다(재현율 0.697 → 0.630, 정밀도 0.613 → 0.649).

**시간 재기와 세트 크기.** 다른 작업이 없는 상태에서 중 단계 3장으로 쟀다(벡터화를 시작할 때 GPU 사용 26 MiB). OCR은 여섯 번에 85초(엔진 올리기 포함)라 한 번에 14.2초다. 벡터화는 3장에 357초라 장당 119.0초다. 워커가 적은 값은 모델 올리기 47.9~68.0초, 생성 45.4~51.2초이고 나머지는 프로세스 시작, 거르기, 그리기, 벡터본 OCR이다. 규칙 `사진 수 × (2 × OCR + 벡터화)`에 넣으면 유형마다 3장은 117 × 147.3초 = 4.79시간으로 4시간을 넘고, 2장은 78 × 147.3초 = 3.19시간이다. 그래서 26장으로 쟀다.

**본 측정 결과.** 26장 × 3단계다. 값은 장별 평균과 95% 구간이다. 벡터본의 M1과 선 수치는 실패한 장을 0으로 센 값이고, M2는 성공한 장만의 값이다. 기록은 `results/runs`의 `photo`, `clean-gray`, `unlimited-svg` × `__scanbench-{mild,medium,strong}.json` 아홉 개다.

| 단계 | 조건 | M1 | M2 |
|---|---|---|---|
| 약 | 사진 | 0.777 [0.731, 0.820] | 0.215 [0.175, 0.259] |
| 약 | 정리본 | 0.742 [0.704, 0.782] | 0.205 [0.161, 0.250] |
| 약 | 벡터본 | 0.928 [0.848, 0.980] | 0.061 [0.042, 0.082] |
| 중 | 사진 | 0.738 [0.699, 0.777] | 0.191 [0.153, 0.230] |
| 중 | 정리본 | 0.686 [0.662, 0.711] | 0.201 [0.164, 0.236] |
| 중 | 벡터본 | 0.877 [0.789, 0.932] | 0.084 [0.063, 0.105] |
| 강 | 사진 | 0.036 [0.017, 0.057] | 0.421 [0.263, 0.578] |
| 강 | 정리본 | 0.328 [0.277, 0.375] | 0.525 [0.462, 0.593] |
| 강 | 벡터본 | 0.691 [0.576, 0.784] | 0.190 [0.139, 0.246] |

같은 장끼리 뺀 M1 차이(`compare_runs`)는 다음과 같다.

| 단계 | 정리본 − 사진 | 벡터본 − 정리본 |
|---|---|---|
| 약 | −0.035 [−0.066, −0.006] | +0.186 [+0.101, +0.254] |
| 중 | −0.053 [−0.101, −0.002] | +0.192 [+0.094, +0.257] |
| 강 | +0.292 [+0.234, +0.345] | +0.363 [+0.243, +0.466] |

벡터본의 선 수치(정답 틀, 허용 거리 3픽셀):

| 단계 | 실패 | 선 재현율 | 선 정밀도 | 거르기 전 재현율 | 거르기 전 정밀도 |
|---|---|---|---|---|---|
| 약 | 1/26 | 0.799 [0.723, 0.857] | 0.774 [0.702, 0.827] | 0.801 [0.726, 0.858] | 0.769 [0.696, 0.823] |
| 중 | 1/26 | 0.812 [0.732, 0.866] | 0.740 [0.668, 0.790] | 0.812 [0.732, 0.866] | 0.741 [0.668, 0.790] |
| 강 | 3/26 | 0.728 [0.617, 0.819] | 0.686 [0.583, 0.769] | 0.730 [0.618, 0.822] | 0.681 [0.576, 0.763] |

정리본의 선 수치와 사진 품질:

| 단계 | 선 재현율 | 선 정밀도 | 모서리 오차(픽셀, 장마다 네 모서리 가운데 최댓값) | 선명도(라플라시안 분산) | 종이를 찾은 장 |
|---|---|---|---|---|---|
| 약 | 1.000 | 0.949 [0.945, 0.953] | 평균 8.2, 최대 10.2 | 369 | 26/26 |
| 중 | 1.000 | 0.866 [0.857, 0.874] | 평균 8.3, 최대 10.7 | 64 | 26/26 |
| 강 | 0.997 [0.991, 1.000] | 0.168 [0.157, 0.180] | 중앙값 10.7, 평균 89.6, 최대 1,109 | 56 | 24/26 |

- 장 단위로 세면 정리본의 M1이 사진보다 낮은 장은 약 7장(같음 16, 높음 3), 중 16장(같음 5, 높음 5), 강 0장(같음 2, 높음 24)이다. 강에서 사진은 26장 가운데 16장이 토큰을 하나도 못 맞혔다.
- 벡터화가 성공한 장에서 벡터본의 M1이 정리본 이상인 장은 약 25/25, 중 24/25, 강 23/23이다. 글자를 하나도 못 읽은 성공 장은 없다.
- 성공한 장만의 평균(판정에 쓰지 않는다)은 약 M1 0.965, 선 재현율 0.830, 정밀도 0.805이고, 중 0.912, 0.844, 0.770, 강 0.781, 0.823, 0.776이다.
- 지어낸 숫자의 내용이 조건마다 다르다. 정답에 없는 토큰은 사진과 정리본에서 약 82/424와 73/396, 중 67/391과 71/364이고(읽은 토큰을 모두 합쳐 센 값), 그 가운데 20~25개가 `Ø`를 `0`으로 읽은 것이다(`Ø110` → `0110`). OCR의 글자 오독이다. 벡터본은 약 26/419, 중 33/413이고 `Ø`를 틀린 것은 없다. 대신 값이 바뀐다. 도면 번호(`SYN-ADA-00017` → `SYN-A0-00017`), 재질(`SS400` → `S5400`), 날짜(`2024-09-01` → `S2064-09-01`), 치수(`Ø9 x4` → `Ø9.4`)가 그 예다. 같은 글을 두 번 겹쳐 적은 것도 지어낸 것으로 세인다.
- 정리본의 선 정밀도는 얼룩과 잡음이 잉크로 남아 떨어진다(약 0.949, 중 0.866, 강 0.168). 정리는 얼룩을 지우지 않는다. 벡터본에는 이 점들이 없다.
- 강에서 모서리 오차가 50픽셀을 넘는 장이 셋이다. `adapter_00001`(506)과 `housing_00005`(470)는 종이를 못 찾아 사진 전체를 정리본으로 썼다. `valve_body_00007`(1,109)은 종이를 찾았다고 했지만 틀린 사각형을 폈다.
- 거르기 전후의 선 수치가 0.005 넘게 다른 장은 약 2장(`gear_00002` 재현율 0.604 → 0.545, 정밀도 0.585 → 0.640, `gear_00004` 0.855 → 0.851, 0.822 → 0.908), 중 0장, 강 2장(`bracket_mount_00028` 0.882 → 0.849, 0.647 → 0.757, `gear_00004` 0.879 → 0.874, 0.671 → 0.711)이다. 거르기 전 값으로 봐도 V3 판정은 같다.

**실패한 장.** 78장 가운데 5장이다. 다섯 장 모두 다른 작업과 겹치지 않은 구간이다.

- 약 `valve_body_00007`: 모델이 `<g>` 하나를 닫지 않은 SVG를 냈다(여는 태그 14, 닫는 태그 13). XML로 읽히지 않아 거르기가 거절했다. 생성은 정상이었다(1,543 토큰, 53.9초).
- 중 `gear_00002`, 강 `adapter_00001`, `housing_00005`, `valve_00006`: 600초 한도에 걸렸다. 그 10분 동안 GPU는 워커 혼자 썼고(13,823~13,825 MiB, 사용률 21~51%로 정상 생성 때와 같다) 앞뒤 장은 정상 속도였다.
- 점수 파일은 본 측정이 이어서 만들었고(21:02), 그것을 열어 보기 전에 네 장을 같은 입력으로 다시 돌렸다(`derived/scanbench-diag`, 21:30에 끝남, 판정에 넣지 않는다). 강 3장은 600초 한도에서 다시 시간 초과였다. 마지막 장을 다시 돌릴 때는 시작 7분 뒤부터 다른 프로세스가 GPU 0.6~1.3 GB를 썼는데, 그때는 이미 정상 장의 최대 시간(올리기 173초, 생성 72초)을 넘긴 뒤였다. 중 `gear_00002`는 한도를 1,800초로 늘렸더니 생성 1,073초에 출력이 3만 토큰 상한에 닿았고 SVG는 닫히지 않았다. 출력에는 `<use href="#hole" transform="translate(171 264)"/>` 한 줄이 683번 나온다. 26번째 줄에 처음 나오고 28번째부터 709번째 줄까지는 그 줄만 이어진다. 모델 카드의 생성 설정(`no_repeat_ngram_size=0`, `repetition_penalty=1`)에는 반복을 끊는 장치가 없다. 이 장은 한도를 늘려도 닫히지 않는다. 강 3장은 한도를 늘려 보지 않았다.
- 강에서 시간 초과한 세 장 가운데 둘(`adapter_00001`, `housing_00005`)은 종이를 못 찾아 책상까지 든 사진 전체가 모델에 들어간 장이다.
- 같은 도면도 단계에 따라 갈린다. `gear_00002`는 약과 강에서 성공했고 중에서만 실패했다.

**시간.** 본 측정은 17:08부터 21:02까지 3시간 54분이다(세트 만들기 73초, 정리 57초, 벡터화 12,332초, OCR 1,497초, 채점 32초, 그림 37초). 4시간 안이다.

- 벡터화는 시간 초과 4장(2,481초)을 빼면 74장에 9,851초, 장당 133초다. 성공한 73장에서 워커가 적은 값은 모델 올리기 24~173초(중앙값 69), 생성 28~72초(중앙값 43), 출력 1,058~2,167 토큰(중앙값 1,436), GPU 최대 13,500~13,502 MiB다. 올리기 시간이 흔들린 까닭은 확인하지 않았다.
- OCR은 156번에 1,497초, 한 번에 9.6초다. 이 단계가 도는 동안 GPU에서는 위의 다시 돌리기가 같이 돌았다(OCR은 CPU만 쓴다).
- 다른 작업의 Ollama(GPU 약 6.1 GB, 사용률 70~80%)는 도구 점검의 벡터화 13장 가운데 뒤 6장과 겹쳤다. 그 가운데 5장은 올리기 126~180초, 생성 48~254초로 느려졌고 `shaft_00007`은 68초와 42초로 평소와 같았다(앞 7장은 26~77초, 36~53초). 13장 모두 닫힌 SVG로 끝났다. 시간 재기 3장과 본 측정 동안에는 Ollama에 올라온 모델이 없었다. 본 측정은 20초마다 본 표본 682개 가운데 0이고 GPU 최대는 13,825 MiB다.

**판정.** `--step verdict --recipe gray`가 낸 것이다. 괄호는 적기만 하는 값이다.

| 규칙 | 약 | 중 | 강 | 결과 |
|---|---|---|---|---|
| C1 M1(정리본) ≥ M1(사진) | 0.742 < 0.777 | 0.686 < 0.738 | 0.328 ≥ 0.036 | 못 넘음 |
| V1 M2(벡터본) ≤ 0.02 | 0.061 | 0.084 | (0.190) | 못 넘음 |
| V2 M1(벡터본) − M1(정리본) ≥ −0.02 | +0.186 | +0.192 | (+0.363) | 통과 |
| V3 정밀도 ≥ 0.95, 재현율 ≥ 0.90 | 0.774, 0.799 | 0.740, 0.812 | (0.686, 0.728) | 못 넘음 |

벡터본은 대표 그림으로 고를 수 없다. C1은 약과 중에서 못 넘었으므로 규칙대로 그 단계에서는 정리를 기본으로 켜지 않고 묻는다. 강에서는 넘었다.

- 실패한 장을 0으로 세든 빼든 판정은 같다. 빼면 벡터본의 M1이 더 높아져 V2는 그대로 통과이고, 선 수치는 약 0.830 / 0.805, 중 0.844 / 0.770으로 여전히 문턱 아래다. M2는 처음부터 성공한 장만의 값이다.
- C1의 차이는 작다. 약 −0.035, 중 −0.053이고 구간의 위 끝이 −0.006과 −0.002다. 고르는 세트에서도 같은 방향이었다(약 0.761 대 0.785, 중 0.673 대 0.735).
- V1의 문턱 0.02는 이 세트에서 사진과 정리본의 OCR도 못 넘는 값이다(M2 0.19~0.22). 다만 틀리는 모양이 다르다. OCR은 글자를 잘못 읽고, 벡터본은 틀린 값을 또렷한 글자로 적는다.

**본 것.** 판정 뒤에 중 단계 결과 그림 26장(`look/medium`, 왼쪽부터 사진, 정리본, 벡터본, 대조)을 점검 항목 여섯 가지로 한 장씩 보게 했고(서브에이전트), 그 가운데 3장과 강 단계 2장은 직접 봤다. 한 칸이 가로 600픽셀이라 작은 글자는 그림보다 위의 토큰 집계를 믿는다.

- 정리본: 26장 모두 종이가 똑바로 펴졌고 잘린 모서리가 없다. 서브에이전트는 26장 모두 선과 글자가 사진보다 뚜렷하다고 봤다. 수치는 반대쪽이다. 중 단계에서 정리본의 M1이 사진보다 낮은 장이 26장 가운데 16장이고 C1을 못 넘었다. 눈에는 뚜렷한데 OCR이 읽는 숫자는 줄어든 까닭은 재지 않았다. 얼룩은 검은 점으로 남는다.
- 벡터본 25장: 빠진 투상도는 없다. 도면 틀, 투상도, 표제란, 부품표의 자리를 지켰다고 본 장은 19장이고 6장은 "대체로"였다(`bracket_00004`, `cover_plate_00004`, `flange_coupling_00003`, `gear_00004`, `housing_00010`, `shaft_00007`). `shaft_00007`은 도면 틀이 아래로 밀렸고, `flange_coupling_00003`은 육각 볼트와 너트가 겹쳐 일그러졌고, `housing_00010`은 표의 머리 행이 두 번 나왔다. 얼룩은 사라진다. 눈에 띄게 빠진 것이 있는 장은 4장이다(`cover_plate_00004`의 부품표 괘선, `gear_00004`의 품명 칸, `shaft_00007`의 표제란 값, `bracket_00004`의 품명 칸과 날짜). 더해지거나 어긋난 것은 25장 모두에 조금씩 있고 크게 어긋난 장은 8장쯤이다.
- 선: 25장 모두에서 원과 모서리가 몇 픽셀 어긋나 대조 그림에 파랑과 빨강이 겹줄로 보인다. 도구 점검에서 본 모습과 같다. 눈에 띄게 틀어진 예는 육각 볼트(`flange_coupling_00003`)와 기어 이빨(`gear_00004`)이다. 선 수치로 가장 낮은 장은 이 둘이 아니다. 중 단계의 성공한 25장 가운데 선 재현율이 가장 낮은 장은 `cover_plate_00004`(0.668), `shaft_00007`(0.737), `pulley_00012`(0.754)이고, `flange_coupling_00003`은 0.805, `gear_00004`는 0.861이다.
- 글자: 표제란 글이 겹쳐 찍히거나 다른 말로 바뀐 장이 여럿이고(`cover_plate_00004`에 "SERVICE", `flange_00008`에 "SURROUND"), 치수가 바뀐 것도 보인다(`Ø9 x4` → `Ø9.4`, `Ø9 x2` → `Ø9.2`).
- 강 단계에서 본 두 장: `shaft_00007`은 정리본이 잡음으로 덮였고 벡터본은 깨끗하다. `valve_body_00007`은 정리본이 틀린 사각형으로 펴져 도면이 기울고 잘렸는데 벡터본이 그 모양 그대로 옮겼다.

**읽을 때의 한계.**

- 합성 도면을 흉내로 망가뜨린 사진이다. 진짜 바랜 종이, 접힌 자국, 손글씨, 휴대폰 렌즈의 왜곡은 없다. 책상색 하나, A3 한 크기, 도면 양식 하나다.
- 이 PC에서 한 번 잰 값이고 사진은 seed 하나다. 26장이라 구간이 넓다(벡터본 M1의 구간 폭 0.13~0.21). 계획의 39장에서 시간 규칙으로 줄인 것이다.
- OCR은 fast 모드다. 앱 기본 모드에서는 사진과 정리본의 M1과 M2가 달라질 수 있다.
- M2는 OCR의 글자 오독과 모델이 바꾼 값을 가리지 않고 센다. 조건 사이의 M2를 그대로 견주면 안 된다.
- 벡터본의 M1은 SVG의 `<text>`에서, 사진과 정리본의 M1은 OCR에서 뽑는다. V2의 차이에는 OCR의 한계가 들어 있다.
- 선 수치의 허용 거리 3픽셀은 정답 틀 가로의 0.15%다. 몇 픽셀 어긋난 선은 틀린 선으로 세인다. 도구 점검의 허용 거리별 값을 같이 본다. 벡터본의 선 수치에서 모델 입력의 회색 띠 자리는 흰색으로 본다.
- 정리 값(검은 점 0.1 백분위)은 고르는 세트 13장에서 한 번 다듬은 값이다. 다른 값에서 어떻게 달라지는지는 재지 않았다.
- 도구 점검의 13장은 판정 세트 26장의 절반과 같은 도면이다(열화 없는 사진). 점검 뒤에 값이나 문턱을 바꾸지 않았다. 그 점검의 정리본은 다듬기 전 값(0.5 백분위)으로 만든 것이다.
- 등록한 기록은 견본 안에서 다시 `<use>`를 쓰는 참조를 풀지 않고 지우던 거르기로 잰 값이다(브랜치 전체 검토에서 찾은 결함이고 그 뒤 고쳤다). 기어 3장의 거른 그림에서 기어 이가 빠졌다. 고친 거르기로 다시 걸러 잰 값은 아래 "고친 뒤"에 있다. 판정은 같다.
- 거르기는 `marker`와 `pattern`을 받지 않는다. 성공한 73장 가운데 28장(중 7, 강 21)이 치수선 화살촉을 `marker`로 그리고, 그 가운데 1장(강 `bracket_mount_00028`)은 단면 해칭을 `pattern`으로 칠한다. 이 장들의 거른 그림에는 화살촉과 해칭이 없고 고친 뒤에도 같다. 벡터본의 선 수치는 그 그림으로 잰 값이고, 거르기 전 그림으로 잰 값은 표의 "거르기 전" 칸이다.
- 시간 한도 600초와 생성 설정은 재기 전에 굳힌 값이다. 반복을 일찍 끊는 장치는 없다.
- SVG 루트의 좌표계는 기록에 넣지 않았다. 남은 74장의 파일을 열어 보니 모두 1024×1024에 `viewBox="0 0 1024 1024"`였다.
- 워커를 부르는 경로에 한글이 든 경우는 끝까지 돌려 확인하지 않았다. 이번 경로에는 한글이 없다.

**고친 뒤(덧붙임).** 위의 수치와 판정은 등록한 기록 그대로이고, 이 덧붙임은 판정을 바꾸지 않는다. 브랜치 전체 검토의 지적을 고친 뒤(커밋 `6fc2477`, `4717ab7`, `8116e22`) 같은 모델 출력을 고친 거르기로 다시 걸러 쟀다. 모델은 다시 돌리지 않았고 GPU를 쓰지 않았다.

- 한 일: 본 측정 폴더의 사진, 정답, 정리본, 벡터화 폴더(모델이 낸 `vector.raw.svg` 포함)를 `derived/scanbench-refiltered`로 복사했다. 닫힌 SVG 74개를 고친 거르기로 다시 거르고 워커의 `--render`로 다시 그렸다(43초). 고친 코드는 OCR 결과를 읽은 그림에 묶으므로 OCR도 사본에서 다시 돌렸다(`--step ocr --overwrite`, 156번에 1,097초). 그 뒤 `--step score`와 `--step verdict`를 `--out ../datasets/derived/scanbench-refiltered --runs-dir ../datasets/derived/scanbench-refiltered/runs`로 돌렸다. 다시 거르기는 `sanitize_svg`와 `render_svg`를 장마다 부르는 한 번짜리 스크립트로 했고 저장소에 넣지 않았다. `results/runs`의 기록 아홉 개와 본 측정 폴더는 건드리지 않았다.
- 다시 거르기는 `4717ab7`의 거르기로 했다. 그 뒤의 `8116e22`는 걸리는 시간만 고친 것이다. `8116e22`로 74개를 다시 걸러 보니 결과 글이 73개 모두 같았고 1개는 똑같이 거절됐다.
- 사진과 정리본의 기록 여섯 개는 장마다 모든 값이 등록한 것과 같다(차이 0). OCR이 같은 그림에서 같은 글을 냈다.
- 벡터본의 M1, M2, 실패한 장(5장)은 세 단계 모두 등록한 것과 같다. 거른 SVG의 글이 바뀐 장은 4장(약 `gear_00002`, `gear_00004`, 강 `gear_00004`, `bracket_mount_00028`)이고, 그림이 바뀐 장은 기어 3장이다.

| 단계 | 선 재현율(등록 → 고친 뒤) | 선 정밀도(등록 → 고친 뒤) |
|---|---|---|
| 약 | 0.799 → 0.801 [0.726, 0.858] | 0.774 → 0.769 [0.696, 0.823] |
| 중 | 0.812 → 0.812 [0.732, 0.866] | 0.740 → 0.740 [0.668, 0.790] |
| 강 | 0.728 → 0.728 [0.618, 0.819] | 0.686 → 0.685 [0.582, 0.768] |

- 달라진 장은 기어 3장이다. 약 `gear_00002`는 재현율 0.545 → 0.604, 정밀도 0.640 → 0.585이고, 약 `gear_00004`는 0.851 → 0.855, 0.908 → 0.822, 강 `gear_00004`는 0.874 → 0.879, 0.711 → 0.671이다. 셋 모두 거르기 전 값과 같아졌다. 기어 이가 그림에 돌아오면서 재현율은 조금 오르고 정밀도는 내렸다. 모델이 그린 이가 정답의 이와 어긋나기 때문이다. 고치기 전의 거르기는 어긋난 이를 지워서 평균 정밀도가 약에서 0.0055, 강에서 0.0015 높게 나왔다.
- 판정은 같다. `verdict`가 낸 것은 C1 못 넘음(약 0.742 < 0.777, 중 0.686 < 0.738, 강은 넘음), V1 못 넘음(0.061, 0.084), V2 통과(+0.186, +0.192), V3 못 넘음(약 정밀도 0.769와 재현율 0.801, 중 0.740과 0.812)이다. 벡터본은 대표 그림으로 고를 수 없다.
- 그림으로 본 것: 글이 바뀐 4장을 거르기 전, 고치기 전에 거른 것, 고친 뒤에 거른 것 순서로 나란히 놓고 직접 봤다. 기어 3장은 고치기 전에 없던 이가 고친 뒤에 있고 거르기 전 그림과 같다(밝기 차 32를 넘는 화소 0개). 강 `bracket_mount_00028`은 고친 뒤에도 바닥판의 해칭이 없다. 중 `shaft_00007`을 확대해 보니 거르기 전 그림에는 치수선 화살촉이 있고 거른 그림에는 없다. 고친 뒤에 거른 그림이 거르기 전 그림과 같은 장은 73장 가운데 45장이고, 다른 28장은 모두 `marker`를 쓰는 장이다.
- 거르기의 상한은 측정과 따로 확인했다(`8116e22`). 무작위로 만든 참조 그래프 33,000개에서 결과의 요소 수와 깊이가 상한을 넘지 않았고 `use`, `defs`, `id`, `href`가 남지 않았다. 일부러 만든 입력(두 배씩 40겹, 2만 개 사슬, 5천 개 고리, 상한을 넘는 부채꼴)은 0.2초 안에 거절됐다. 무작위 입력 36,000개에서 `4717ab7`과 `8116e22`의 결과 글은 모두 같았다.

**마지막 전체 시험.** 고친 코드(`8116e22`)에 이 절과 기록 아홉 개가 든 상태에서 세 묶음을 돌렸다. 앱은 `01_CAD/app`에서 `python -B -m pytest -q -p no:cacheprovider`로 834개 통과, 측정은 `01_CAD/training`에서 `python -B -m pytest -p no:cacheprovider`로 964개 통과, 워커는 `01_CAD/vectorizer`에서 `python -B -m pytest test_vectorize.py -q -p no:cacheprovider`로 7개 통과다. 실패하거나 건너뛴 시험은 없다. 파이썬은 앱의 가상환경(`01_CAD/.venv`)이다. 관문 1을 보고할 때(`d8faded`)는 815개, 963개, 6개였다.

### 앱 경로에서 복원본 확인 (2026-12-10)

사진 도면 구현 계획 3(복원본)의 마지막 과제다. 위 절의 판정과 문턱은 그대로이고, 이 절은 판정을 다시 내리지 않는다. 앱이 사람이 고를 때만 쓰는 복원본으로 같은 워커를 부를 때 측정과 같은 결과가 나오는지, 화면과 등록이 실제 워커로 도는지를 봤다.

- 한 일: 브랜치 `feat/scan-vector-restore`의 API(8011)와 화면(3000)을 띄우고 `VECTORIZER_CMD`에 실제 워커(WSL Ubuntu-24.04, `vectorizer/README.md`의 명령 목록)를 줬다. 색인과 올린 파일은 저장소 밖 임시 폴더에 뒀다. 측정 사진 세 장(약 `adapter_00001`, 중 `bracket_mount_00009`, 강 `adapter_00017`. 중과 강은 화살촉을 `marker`로 그리는 장)을 등록 화면에서 올려 `사진으로 정리` → `복원본 만들기` → 견줘 보기 → 대표 그림 `복원본` → `등록 시작`("등록 후 AI 분석" 끔) 순서로 돌렸다. 처음 띄울 때 명령 목록의 경로를 잘못 적어(셸이 경로를 바꿨다) 세 장이 몇 초 만에 "복원본을 만들지 못했습니다."로 끝났고, 명령을 고쳐 서버를 다시 띄운 뒤 같은 카드에서 `복원본 다시 만들기`로 돌렸다. 아래 값은 다시 돌린 것이다.
- 선 수치와 숫자 토큰은 앱이 확인 창에 보이는 값이다(정리본을 fast OCR로 읽고 글 상자를 두 그림에서 지운 뒤 잰 선 겹침, 한쪽에만 있는 숫자 토큰의 개수 합). 위 절의 V1~V3와 재는 방법이 달라 견주지 않는다.

| 장 | 걸린 시간(초) | 올리기 / 생성(초) | peak_vram (MiB) | 선 재현율 / 정밀도 | 복원본에만 / 정리본에만 | 대조 동안 API 멈춤(초) | 등록(초) |
|---|---|---|---|---|---|---|---|
| 약 `adapter_00001` | 133.1 | 61.86 / 35.08 | 13,502 | 0.723 / 0.796 | 4 / 3 | 14 | 304 |
| 중 `bracket_mount_00009` | 138.2 | 61.00 / 45.09 | 13,500 | 0.744 / 0.815 | 9 / 0 | 7 | 109 |
| 강 `adapter_00017` | 109.4 | 48.17 / 35.52 | 13,502 | 0.126 / 0.996 | 9 / 6 | 8 | 112 |

- 걸린 시간은 `meta.json`의 `seconds`(Ollama 내리기부터 대조 끝까지)다. 올리기와 생성은 워커의 `result.json`이다. 세 장을 도는 동안 nvidia-smi 최대는 13,824 MiB였다.
- 대조 동안 API 멈춤: 워커가 끝난 뒤 서버가 복원본을 그리고 정리본을 글자 인식해 견주는 동안 1초 간격으로 보낸 상태 요청 하나가 그만큼 늦게 답을 받았다. 정리본의 글자 인식부터 `diff.png`까지는 7.8~8.6초, 처음 한 번은 fast OCR 엔진을 만드는 시간이 더해져 14.8초였다.
- 같은 날 뒤에 바꾼 것: 정리본의 글자 인식을 API 프로세스 밖의 워커 프로세스로 옮겼다. 같은 프로세스의 다른 스레드로 넘기는 것으로는 안 됐다. fast 엔진이 다른 스레드에서 인식하는 동안 주 스레드를 10ms마다 깨웠더니 깨어난 간격이 최대 7.9초와 4.0초였고, 워커 프로세스에서 돌리면 최대 0.018초였다. 옮긴 뒤 약 `adapter_00001`과 중 `bracket_mount_00009`를 차례로 만들며 0.25초 쉬고 상태를 물었다(186번, 158번). 걸린 시간은 111.3초와 94.0초였고, 선 수치와 숫자 토큰 수는 위 표와 같았다(0.723 / 0.796에 4 / 3, 0.744 / 0.815에 9 / 0). 끝나기 전 40초(그리기와 대조)의 가장 늦은 답은 0.026초와 0.025초였다. 작업 전체로는 둘째 장의 24초 지점(워커가 도는 중)에 1.0초 걸린 답이 하나 있었다. 그 시각 서버 기록에는 다른 일이 없었고 까닭은 밝히지 못했다. 글자 인식 워커는 두 장 동안 하나였고(같은 PID) 메모리는 900 MiB였다. API 프로세스만 강제로 끝내자 워커는 2.1초 뒤에 스스로 끝났다. 둘째 장은 그 앞에 등록을 한 번 한 뒤라 nvidia-smi 최대가 16,025 MiB였다(카드 16,376 MiB).
- 등록하는 동안의 API 멈춤(2026-12-10, 더 뒤에 바꾼 것): 등록 처리기 셋(`/drawings/register`, `/drawings/register-batch`, `/scans/{id}/register`)이 등록 전체를 이벤트 루프에서 돌리고 있었다. 바꾸기 전에 `adapter_00001`(약)과 `bracket_mount_00009`(중) 사진을 차례로 등록하며 0.25초 쉬고 목록을 물었더니, 등록 267.5초와 251.6초 동안 요청 하나가 267.5초와 251.3초 뒤에야 답을 받았다. 첫 등록의 서버 기록으로는 전체 그림 글자 인식 220.5초, 영역 네 곳 글자 인식 32.3초, 임베딩 모델 올리기 9.1초, 나머지 1초쯤이었다. 글자 인식(전체 그림과 영역)을 기본 방식 엔진 하나를 가진 워커 프로세스로 옮기고 LLM 설명은 스레드에서 기다리게 했다. 모델, 색인, 기록을 만지는 일은 이벤트 루프 스레드에 그대로 두었고, 색인 쓰기를 LLM 설명 뒤로 옮겨 기다리는 동안에는 색인과 기록에 그 도면이 없게 했다. 바꾼 뒤 같은 방법으로 잰 값은 아래와 같다(가장 늦은 답은 목록 요청 기준).

  | 등록 | 걸린 시간 | 물은 횟수 | 가장 늦은 답 | 그다음 |
  |---|---|---|---|---|
  | 서버를 켠 뒤 첫 등록(약 `adapter_00001`) | 632.0초 | 1,030 | 9.40초 | 0.96초 |
  | 서버를 새로 켠 뒤 첫 등록(같은 사진) | 464.6초 | 732 | 9.39초 | 0.23초 |
  | 두 번째 등록(중 `bracket_mount_00009`) | 270.8초 | 426 | 0.54초 | 0.39초 |
  | AI 설명을 켠 등록(같은 사진, LLM 53초) | 365.5초 | 602 | 0.36초 | 0.27초 |

  첫 등록의 9.4초는 끝에서 이미지 임베딩 모델(3.6~4.1초)과 글 임베딩 모델(5.1~6.3초)을 처음 올리는 구간이고 고치지 않았다. 등록 결과는 바꾸기 전과 같았다(응답의 14개 항목. 한 번은 `dimensions`의 두 값 순서만 달랐는데, 이 목록은 집합에서 만들어 프로세스마다 순서가 다를 수 있다). AI 설명을 켠 다른 등록에서 LLM을 기다리는 68초 동안 통계의 기록 수와 색인 그림 수는 22번 모두 그대로였다. 스캔 등록에서는 10초에 보낸 지우기가 409였고, 30초에 등록 요청의 연결을 끊어도 서버는 82초에 등록을 마치고 스캔을 `registered`로 표시했다(스캔 상태 요청 178번, 가장 늦은 답 0.35초). 워커의 전체 그림 글자 인식은 `adapter_00001`에서 547초, 411초(워커의 첫 인식), 232초(세 번째 인식)였고 `bracket_mount_00009`에서 250초, 288초였다(바꾸기 전 220초, 231초). 워커는 인식하는 동안 메모리를 2,075 MiB(최대 2,834 MiB) 썼고, 처음 뜰 때 프로세스와 엔진을 만드는 데 8~35초가 들었다. 워커가 느린 것인지 보려고 서버 없이, 묻는 요청 없이 같은 그림(`adapter_00001`)을 번갈아 인식시켰다. 워커 311.8초(프로세스와 엔진 만들기 포함), 한 프로세스 안 298.7초(엔진 만들기 포함), 워커 238.2초, 한 프로세스 안 355.4초였다. 어디서 돌리든 같은 그림의 시간이 238~355초로 흔들렸고 까닭은 밝히지 못했다.
- 강 단계의 재현율 0.126은 정리본에 남은 잡티(검은 점)가 잉크로 세여서다. 복원본에는 잡티가 없다. 그림으로 보면 강 단계의 복원본은 선이 또렷했지만 표제란의 글을 바꿔 적었다(정리본 `SYN-ADA-00017` → 복원본 `SYN-ADA-00013`, 날짜 `2023-03-22`, 이름 칸 `SYNITICHI-DIAMING`, `SHEET 1A`).
- 숫자 대조는 틀린 곳을 가리켰다. 약 단계 복원본은 도면 번호를 `SYN-DA-00001`로 적었고, 대조 행에 복원본에만 `SYN-DA-00001`, 정리본에만 `SYN-ADA-00001`이 나왔다. 정리본 쪽 목록에는 OCR의 오독(`0100`, `0∠0`)도 섞인다.
- 측정 때와 같은지: 세 장 모두 앱의 `vector/work-*/vector.raw.svg`가 측정 때의 `vector.raw.svg`와 바이트까지 같았다(4,034, 5,239, 4,095 바이트). 모델 입력(`model_input.png`)도 바이트까지 같았다.
- 색인 기준: 중 단계 사진을 두 번 올려 하나는 `display=clean`, 하나는 복원본을 만들어 `display=vector`로 등록했다. `GET /api/v1/drawings/{id}`의 `ocr_text`, `part_numbers`, `materials`, `dimensions`가 두 도면에서 같았다. 다른 것은 `has_svg`(거짓, 참)다.
- LLM이 올라온 상태: Ollama에 설정 모델(`qwen3.5:9b-q4_K_M`)을 짧은 요청 하나로 올린 뒤 같은 사진의 복원본을 만들었다. 올린 직후 `ollama ps`에 그 모델(5.5 GB, 100% GPU)이 있었고 GPU 사용량 12,753 MiB였다. 요청 3초 뒤 `ollama ps`가 비었고 작업은 `ready`로 끝났다(134.8초). 이때 API 프로세스가 앞의 등록들에서 올린 모델로 GPU 6,328 MiB를 쥐고 있어 여유가 9,721 MiB였고(하한 9,500), 워커가 도는 동안 nvidia-smi가 16,009 MiB까지 올랐다. 워커의 `peak_vram_mib`는 13,500으로 같았고 SVG도 측정 때와 같았지만, 생성이 65.37초로 앞의 같은 사진(45.09초)보다 길었다.
- 화살촉: 강 단계 장의 확인 창 복원본 탭과 검색 뷰어를 키우면 치수선 끝(`Ø70`, `Ø110`)에 화살촉이 보였다. 썸네일의 원본인 `vector.png`에도 화살촉이 있다. 256픽셀 썸네일에서는 한두 픽셀이라 알아보기 어렵다.
- 화면: 세 장 모두 확인 창의 복원본 탭, 대시보드 미리보기, 검색 뷰어에서 어두운 테마에도 흰 종이(미리보기와 검색 뷰어에서는 조금 어둡게 걸러진 밝은 회색)로 보였고 선과 숫자를 읽을 수 있었다. 미리보기 칸에서는 치수 숫자가 작다. 너비 390과 360에서 숫자 대조와 선 겹침 행이 확인 창 밖으로 넘치지 않았다.
- 등록 시간: 복원본과 상관없이 등록 자체가 오래 걸린다. 2026-12-09 밤에 같은 사진 두 장(`main`과 이 브랜치 모두, 기본 OCR 모드)이 82~692초 걸렸고, 이번에 등록한 다섯 장(위 셋, 색인 기준의 두 장 177초와 168초)은 109~304초였다. 처음 한 장의 304초 가운데 글자 인식이 255초다. 까닭은 밝히지 못했다. 이번에는 화면 서버의 600초 한도에 걸린 것이 없다.
- 실제로 바랜 도면과 실제 카메라로는 재지 않았다. 사진은 합성 도면을 흉내로 망가뜨린 측정 사진이고, 장마다 한 번씩 돌렸다.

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
- 구조 채널(계획 6, 합성 데이터만): 그래프는 매니페스트의 라벨 있는 `synth` 행 2,600개의 DXF를 앱 `DXFGraphBuilder`(k-NN 8, 끝점 허용 오차 0.01)로 만들되 SHEET 레이어의 엔티티를 뺀다(`evalkit/structure.py`). 분할은 둘이다. 표준(질의 test 260, 색인 train + val 2,340, 질의 재추출)과 유형 보류(질의 160, 유형 넷씩 뺀 두 벌의 모델, 카테고리 재추출)다. 정의는 "구조 채널 기준" 절에 있다.
- 구조 채널 기록(`<구조>__synth`, `<구조>__synth-lfo`) 하나는 seed 0·1·2의 질의별 값을 평균한 것이고 구간도 그 평균에서 구한다. seed별 요약은 `config.per_seed`에 있다. 유형 보류 기록은 이미지 쪽 유형 제외 기록(예: `openclip-vit-l-14__synth-lfo`)과 질의 160개의 id, 색인 구성, 관련성, 우연 수준(0.083)이 같아서 `python -m evalkit.runs --compare`로 견줄 수 있다. 기록은 `python -m evalkit.structure_runs --root <데이터 루트>/derived/gnn --arch <구조>`가 학습 폴더의 `emb.npz`에서 만든다.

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
- 계획 6 뒤: `training` 테스트는 922개가 통과한다(같은 명령, 경고 없음, 177초, 2026-12-06). 앱 쪽 `tests/test_gnn.py`는 30개가 통과한다(`01_CAD/app`에서 `../.venv/Scripts/python -m pytest tests/test_gnn.py`).
- 계획 6 뒤 `results/runs`의 기록은 36개다(계획 5까지 30개, 계획 6이 구조 채널 6개). 앞의 30개는 바뀌지 않았다(`git diff --stat f207f41 -- 01_CAD/training/results/runs`가 새 파일 6개만 낸다). 매니페스트 sha256은 위의 `6f611761…`와 같다(계획 6은 행을 더하지 않았다).
- 계획 7에 넘길 구조 채널 체크포인트(GIN 표준·seed 0, 합성 데이터로 학습. 규칙대로 고른 후보, 쓸지는 정해지지 않음): `<데이터 루트>/derived/gnn/gin/std-s0/gnn_encoder.pt`, 756,818 B, sha256 `6d9358d7912a1570b262e01f42bd559578564f0f2b890d08bb0b37f81431a48c`.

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
- 계획 6은 패키지를 설치하거나 올리지 않았고, 가중치나 데이터도 내려받지 않았다(구조 인코더는 처음부터 학습했다). 쓴 torch_geometric 2.8.1과 ezdxf 0.18.1은 주 환경에 이미 있던 것이다. 학습과 임베딩은 torch 2.5.1+cu124를 CPU 스레드 1개로 돌렸다. `requirements-eval.txt`에 `torch-geometric>=2.5,<3.0`과 `ezdxf<1.0` 두 줄을 더했다(커밋 `e392985`).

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

### 다음 계획으로 넘기는 것 (계획 6, 2026-12-06)

이 절의 구조 채널 수치는 모두 합성 데이터(`synth` 2,600장)만으로 잰 값이다. 앱의 줄 번호는 2026-12-06에 파일을 열어 확인한 값이다.

- 결정: 구조 채널 인코더는 GIN(앱 `GINEncoder`)을 유지한다. 측정 전에 적어 둔 GINE 채택 규칙의 조건 A와 B가 모두 성립하지 않아 규칙 3("차이를 확인하지 못함")에 해당했다. 사용자에게 물어 정한 것은 없다.
  - 표준 분할에서는 학습하지 않은 GIN, 학습한 GIN, GINE가 모두 P@5 1.000 [1.000, 1.000]이다. 이 분할은 천장이라 구조 인코더를 가르지 못한다.
  - 유형 보류 분할에서 GINE − GIN은 P@5 −0.052 [−0.155, +0.000]이다. 구간이 0을 포함한다.
  - 근거 표와 비교 출력은 "구조 채널 기준"과 "GINEConv 비교" 절에 있다.
- 결정: 넘기는 가중치는 정해지지 않았다. 사용자가 정한다. → 2026-12-06 사용자 결정: 아래 선택지 2. 계획 7이 표준 모델을 카테고리 라벨로 다시 학습하고, 측정 전에 설정과 규칙을 먼저 적는다. 아래 후보 파일(`gin/std-s0`)은 앱에 넣지 않는다. 다시 학습한 가중치가 계획 7의 규칙을 넘기 전에는 앱에 넣을 구조 채널 가중치가 없다.
  - 계획의 규칙대로면 `gin/std-s0/gnn_encoder.pt`였다. 그 규칙("학습한 가중치를 쓸지")은 글자대로는 걸리지 않았다. 사전에 정한 비교(`gin__synth-lfo` − `gin-untrained__synth-lfo`)의 P@5는 +0.072 [−0.099, +0.315]이고 상한이 0 이상이다.
  - 그러나 사후 관찰(아래 "채널 가중치를 정할 때 볼 유형 보류 수치"의 한계)에서 그 파일은 유형 제외 구성의 같은 질의 160개에서 P@5 0.000으로, 무작위 초기값 0.370보다 낮았다(합성 데이터만).
  - 선택지(문서는 고르지 않는다):
    1. 그 파일을 이 단서와 함께 그대로 쓴다.
    2. 계획 7이 표준 모델을 카테고리 라벨로 다시 학습한다. 측정 전에 설정과 규칙을 먼저 정한다. `evalkit/candidates/gnn_train.py`의 라벨(`labels = [rows[i].raw_label ...]`, 264줄)을 바꾸는 작은 수정이 필요하다. 이번 GIN 표준 모델 하나의 로그 `seconds`(학습과 임베딩)는 65.7~89.2초였다(CPU, 스레드 1개).
    3. 학습한 가중치를 넘기지 않는다(무작위 초기값으로 두거나 구조 채널을 끈다).
- 규칙대로 고른 후보 가중치(쓸지는 위 결정에 달렸다): 학습한 GIN의 표준·seed 0.
  - 위치: `<데이터 루트>/derived/gnn/gin/std-s0/gnn_encoder.pt`(이 저장소에서는 `01_CAD/datasets/derived/gnn/gin/std-s0/gnn_encoder.pt`), 756,818 B, sha256 `6d9358d7912a1570b262e01f42bd559578564f0f2b890d08bb0b37f81431a48c`. 같은 폴더 `train_log.json`의 `checkpoint_sha256`과 파일을 직접 해시한 값이 같다(2026-12-06에 다시 확인). git 밖이다.
  - 학습: train 2,080행, 유형 13개 전부, 200에폭, 고정 설정은 "구조 채널 기준" 절. 관문 G2에서 같은 seed로 다시 학습한 임베딩과 체크포인트 sha256이 비트 단위로 같았다.
  - 형식: `torch.save`로 쓴 dict이고 키는 셋이다(`evalkit/candidates/gnn_train.py`의 `run_one`). `model_state_dict`는 앱 `GINEncoder`(in 14, hidden 128, out 256, 4층)의 state_dict다. `config`는 `arch` "gin", `in_channels` 14, `hidden_channels` 128, `out_channels` 256, `num_layers` 4, `k_neighbors` 8, `exclude_layers` ["SHEET"], `layer_hash` "crc32", `seed` 0, `holdout` "none", `epochs` 200이다. `categories`는 학습한 유형 13개의 이름(정렬)이다. 앱은 `model_state_dict`만 읽고 나머지 둘은 읽지 않는다(`core/gnn.py:524`, `scripts/register_gnn_embeddings.py:119`).
  - 두는 법(쓰기로 정하면): 앱의 `gnn_model_path`(`config/settings.py:104`, 기본 `./models/gnn_encoder.pt`, 앱을 띄우는 폴더 기준 상대 경로)에 이 파일을 복사하고 sha256을 대조한다. 지금 `01_CAD/app/models/`에는 `.gitkeep`만 있어서 앱은 구조 채널을 "모델 파일 없음 (비활성)"으로 끈다(`core/pipeline.py:275-289`). 앱에는 GNN 체크포인트의 sha256을 대조하는 설정이 없다(탐지기에는 `yolo_det_sha256`이 있다).
- 해시 버그는 이 계획에서 고쳤다(커밋 `8832020`). 레이어 특징이 프로세스마다 달라지는 Python `hash()`를 쓰던 것을 `zlib.crc32`로 바꿨다(`core/gnn.py:282`). 후보 가중치와 기록 여섯은 고친 코드로 냈다. 고치기 전 코드로 학습한 가중치나 만든 구조 임베딩(벡터 DB의 GNN 컬렉션, 옛 그래프 캐시)이 어딘가 남아 있으면 쓸 수 없다. 버리고 쓰기로 정한 가중치로 다시 만든다.
- 앱에서 고칠 곳과 이유. 이 계획은 앱 코드를 위 해시 한 곳(과 그 시험)만 고쳤다.
  - SHEET 제외 정책: 앱 `DXFGraphBuilder`(`core/gnn.py:60-72`의 `__init__`과 그 아래 `parse_dxf`)는 레이어를 거르지 않는다. 후보 가중치는 SHEET 레이어의 엔티티를 뺀 그래프로 학습했다(`evalkit/structure.py:16, 47-52`). 합성 도면을 색인할 때는 앱도 같은 제외를 해야 측정과 같은 그래프가 들어간다. 제외는 `parse_dxf` 단계, 곧 bbox와 k-NN을 계산하기 전에 해야 한다. 노드 특징 8~10번(0부터 센 중심 x, 중심 y, 크기, `core/gnn.py:269-273`)은 bbox로 정규화되고 엣지는 모두 남긴 엔티티에서 나오므로, `build_graph` 뒤에 SHEET 노드를 지우면 오류 없이 다른 그래프가 된다. 측정 도구의 비교는 레이어 이름의 대소문자를 가린다(`evalkit/structure.py:49`, `e.layer not in EXCLUDE_LAYERS`). DXF의 레이어 이름은 대소문자를 가리지 않으므로 "sheet" 같은 표기는 이 비교로 빠지지 않는다. 앱에서 정책을 정할 때 함께 본다. 실제 DXF에는 "도면 틀은 SHEET 레이어에 있다"는 약속이 없어서, 실제 도면에 무엇을 뺄지는 계획 7이 정한다. 엔티티가 하나도 없을 때 앱은 더미 노드 하나짜리 그래프를 돌려주고(`core/gnn.py:369-376`), 측정 도구는 오류로 멈췄다. 이것도 정책을 정할 때 함께 본다.
  - 읽기 실패를 삼킨다: `GNNEmbedder._init_model`(`core/gnn.py:510-534`)은 체크포인트를 읽다 실패하면 경고만 남기고(`core/gnn.py:527-528`) 무작위 초기값으로 돈다. 파이프라인은 파일이 있기만 하면 임베더를 만든다. 그래서 `gnn_model_path`에 맞지 않는 파일을 두면 검색은 돌지만 구조 점수가 조용히 무작위 초기값의 것이 된다. 실패하면 멈추게 하거나 채널을 끄고, sha256을 대조한다.
  - `gnn_k_neighbors`(`config/settings.py:108`, 지금 8)는 학습 값 8(체크포인트 `config.k_neighbors`)과 같아야 한다. 앱은 이 값을 체크포인트와 대조하지 않는다. `scripts/rebuild_embeddings.py:155-158`은 `--gnn-k-neighbors`(기본 8, 59줄)를 넘기고, `scripts/register_gnn_embeddings.py:114`는 8을 코드에 박아 둔다.
  - `scripts/register_gnn_embeddings.py`의 옛 전제: DXF 폴더 기본값이 `../data/MiSUMi_data`, `../data/Unit_bearing_dxf`다(35-38줄). 옛 학습 스크립트가 만든 그래프 캐시(`--cache-dir` 기본 `/tmp/gnn_cache_ssd`, 40줄)를 옛 경로 형식과 md5로 찾아(124-142줄) `weights_only=False`로 읽는다(170줄). 그 캐시는 해시 버그를 고치기 전에 SHEET 제외 없이 만든 그래프라 쓸 수 없다. 캐시가 없을 때는 앱 빌더로 바로 짓는데(172줄) 여기에도 SHEET 제외가 없다.
  - 옛 GNN 수치가 주석과 문서에 남아 있다: `config/settings.py:107`(`gnn_weight` 0.3 옆 주석), `README.md:82, 95, 360, 395, 547`. 데이터, 분할, 지표가 이 계획과 달라서 이 계획의 수치로 바꿔 적을 수 없다. 지우거나 출처를 밝혀 고친다. `gnn_weight` 0.3의 근거는 코드에 없다. 같은 줄 주석에 옛 수치가 달려 있을 뿐이다.
  - GINE는 채택하지 않았다. 앱의 인코더 클래스는 그대로 쓴다. `gine/` 폴더의 체크포인트는 지금 앱이 읽지 못한다(state_dict에 앱 `GINEncoder`에 없는 `convs.<i>.lin.weight`, `convs.<i>.lin.bias`가 있다). 앱은 읽기에 실패하면 오류 없이 무작위 초기값으로 돌기 때문에, 이 파일을 `gnn_model_path`에 잘못 두면 조용히 틀린 결과가 나온다.
- 채널 가중치를 정할 때 볼 유형 보류 수치. 같은 질의 160개(id가 같다), 같은 색인 구성과 관련성으로 냈다. 구조 쪽 값은 벌 모델(유형 넷을 뺀 학습)의 값이고 후보 파일의 값이 아니다.

  | 기록 | 채널 | n | P@5 | mAP@10 |
  |---|---|---|---|---|
  | `gin__synth-lfo` | 구조 (벌 모델, seed 셋 평균) | 160 | 0.449 [0.000, 0.897] | 0.448 [0.000, 0.896] |
  | `openclip-vit-l-14__synth-lfo` | 이미지 | 160 | 0.480 [0.117, 0.843] | 0.438 [0.093, 0.783] |

  ```
  gin__synth-lfo - openclip-vit-l-14__synth-lfo p_at_5: -0.0312 [-0.1762, +0.1225] (카테고리 단위)
  카테고리별: brackets +0.0000 · flanges -0.0800 · shafts -0.2350 · valves +0.1900
  gin__synth-lfo - openclip-vit-l-14__synth-lfo ap_at_10: +0.0097 [-0.1377, +0.1638] (카테고리 단위)
  카테고리별: brackets +0.0000 · flanges +0.0062 · shafts -0.1857 · valves +0.2184
  ```

  - 구조 − 이미지는 두 지표 모두 구간이 0을 걸쳐 우열을 가리지 못했다. 이 수치를 쓸 때 함께 적을 한계 셋:
    - **조건이 같지 않다.** 이미지 인코더(OpenCLIP)는 합성 도면으로 학습한 적이 없다. 구조 쪽 벌 모델은 합성 유형 9개로 지도 학습했고, 그 가운데 질의와 같은 카테고리의 형제 유형이 들어 있다. 구조 쪽이 유리한 조건이다.
    - **넘기는 가중치의 값이 아니다.** 계획 7에 넘길 후보 가중치(표준·seed 0)는 유형 13개를 모두 봤다. 유형 보류 수치는 벌 안에서 유형과 카테고리가 1:1인 라벨로 학습한 모델의 추정이다. 넘기는 가중치는 형제 유형을 서로 밀어내도록 학습했으므로 이 추정이 그대로 옮겨 가지 않는다.
    - **사후 관찰: 후보 파일은 같은 질의에서 무작위 초기값보다 낮았다.** 계획에 없던 측정이고, 전체 검토에서 나왔고, 기록 파일로 남기지 않았다(→ 계획 7에서 `gin__synth-sib`로 남겼다). 표준 폴더의 임베딩을 위 표와 같은 질의 160개, 같은 색인 구성(질의의 유형을 색인에서 뺀다), 같은 관련성으로 채점한 P@5다(우연 수준 0.083, 합성 데이터만).

      | 모델(표준 폴더), P@5 | seed 0 | seed 1 | seed 2 | seed 평균 |
      |---|---|---|---|---|
      | GIN 학습 (seed 0이 후보 파일) | 0.000 | 0.000 | 0.255 | 0.085 |
      | GIN 무작위 초기값 | 0.370 | 0.280 | 0.480 | 0.377 |
      | GINE 학습 | 0.250 | 0.000 | 0.278 | 0.176 |

      학습한 GIN − 무작위 초기값 GIN(카테고리 재추출 구간): seed 평균 P@5 −0.2917 [−0.5833, +0.0000], mAP@10 −0.2857 [−0.5713, +0.0000], seed 0 하나의 P@5 −0.3700 [−0.7400, +0.0000]. 상한이 정확히 0인 것은 brackets와 shafts가 두 모델 모두 0점이고(나머지 두 카테고리의 차이는 음수), 카테고리 넷을 다시 뽑을 때 이 둘만 뽑히는 확률 1/16이 2.5%보다 크기 때문이다. 학습 라벨이 유형이라 표준 모델은 같은 카테고리의 형제 유형을 SupCon의 음성으로 놓고 학습했고, 벌 모델에는 그런 쌍이 없었다. 이것이 원인이라는 것은 검토에서 나온 설명이고 따로 확인하지 않았다. 계획에 없던 비교이고 카테고리가 4개(그 가운데 둘은 늘 0점)이며 상한이 0에 닿으므로, 학습한 쪽이 낮다고 확인한 것은 아니고 사전에 정한 비교와 같은 무게로 읽지 않는다. 자세한 것과 재현 명령은 "구조 채널 기준" 절의 한계에 있다.
  - 이 표의 0.449로 구조 채널 가중치를 정하면 넘기는 파일이 같은 질의에서 내지 못한 값에 맞추는 것이다.
  - 후보 파일 하나의 표준 분할 값은 `gin__synth` 기록의 `config.per_seed["0"]`이고 P@5 1.000, mAP@10 1.000이다. 무작위 초기값도 같은 값을 내는 천장이라 채널 가중치의 근거로 쓰지 않는다.
  - 텍스트 채널에는 같은 구성의 수치가 없다(텍스트는 HUPD 특허 글로 쟀고, 합성 도면의 글은 매니페스트에 없어 재지 않았다).
  - 이 수치가 말하는 것은 "구조 채널이 본 적 없는 유형에서 이미지 채널보다 낫다는 근거는 없다"까지다. 가중치 값은 계획 7이 정한다.
- 환경: 이 계획의 수치는 ezdxf 0.18.1, torch_geometric 2.8.1, torch 2.5.1+cu124(CPU)에서 냈다. 앱 `requirements.txt:14`는 `ezdxf>=0.19.0,<1.0.0`이라 이 환경과 어긋난다(앱 시험도 같은 `01_CAD/.venv`의 0.18.1로 돌았다). `requirements.txt:13`의 `torch-geometric>=2.5.0,<3.0.0`은 2.8.1을 포함한다. ezdxf 판이 바뀌면 같은 DXF에서 같은 그래프(노드 특징, 엣지)가 나오는지 다시 본다.
  - numpy 1.26.4이고, CPU는 AVX2까지 있고 AVX-512는 없다(`numpy.show_runtime()`의 `simd_extensions`).
  - k-NN 엣지가 `argsort`의 동점 순서에 걸린다. 앱 빌더는 `np.argsort(dist_matrix[i])[1: k + 1]`(`core/gnn.py:315`)로 이웃을 고른다. 기본 정렬은 동점의 순서를 보장하지 않고, 이 줄은 자기 자신이 맨 앞에 온다고 가정한다. 합성 DXF 2,600개 전부에서 중심점이 겹치는 엔티티가 있고, 만든 그래프에 자기 고리가 있다. 기본 정렬과 `kind="stable"`에서 이웃 집합이 다른 그래프는 1,839개(71%)다(pulley와 shaft는 0개). numpy의 기본 정렬 구현은 판과 CPU 명령어 집합에 따라 다를 수 있어, 다른 환경에서는 같은 DXF가 오류 없이 다른 그래프가 될 수 있다. 다른 환경에서 실제로 달라지는지는 재지 못했다. 관문 G2는 같은 PC에서 다시 돌린 것이라 이것을 보지 못한다.
  - 정렬을 `kind="stable"`로 바꾸고 자기 자신을 명시적으로 빼면 그래프가 달라져 모델 18개(GIN·GINE 학습 아홉씩)와 무작위 초기값 셋을 다시 학습·측정해야 한다. 이번 명령의 벽시계 시간은 GIN 572초, GINE 866초, 무작위 초기값 42초로 합계 약 25분이었다. 앱의 그 줄은 이 계획이 고칠 수 있는 범위(해시 한 곳) 밖이었다.
  - 계획 7 구조 단계의 첫 일(수락 검사): 합성 DXF 2,600개를 앱의 `GNNEmbedder`로(SHEET 제외) 임베딩해, 쓰기로 정한 가중치 폴더의 `emb.npz`와 `np.allclose(..., atol=1e-6)`인지 본다. 이 검사 하나로 틀린 파일, 조용한 읽기 실패, SHEET 제외 불일치, ezdxf 판 차이, 동점 순서 차이, k 불일치를 잡는다.
- 재지 못한 것: 실제 DXF, DWG에서 변환한 DXF, 큰 도면(노드 수천 개. 앱 빌더는 5,000개에서 자른다), SPLINE·ELLIPSE·INSERT가 많은 도면, GPU 추론 속도.
- 알고 넘기는 약점과 닫지 못한 것(전부 합성 데이터만):
  - 표준 분할은 학습하지 않은 무작위 초기값도 P@5 1.000 [1.000, 1.000]이라 구조 인코더를 가르지 못한다.
  - 유형 보류에서 학습의 효과(학습 − 무작위 초기값)는 P@5 +0.0721 [−0.0988, +0.3150], mAP@10 +0.0777 [−0.0905, +0.3237]로 구간이 0을 걸쳐 확인하지 못했다.
  - seed 변동이 학습의 효과보다 크다. 유형 보류에서 무작위 초기값의 seed별 P@5는 0.370·0.280·0.480(폭 0.20)이고, 학습의 효과 +0.072는 valves(+0.420)에서 나왔으며 flanges는 −0.132다.
  - 후보 파일(표준·seed 0)은 사후 관찰에서 유형 제외 구성의 같은 질의에 P@5 0.000으로 무작위 초기값 0.370보다 낮았다(위 "채널 가중치를 정할 때 볼 유형 보류 수치"의 한계). 넘기는 가중치가 정해지지 않은 이유다.
  - brackets와 shafts 카테고리(bracket, bracket_mount, shaft, shaft_assembly)는 학습하지 않은 GIN, 학습한 GIN, GINE 어느 모델에서도 유형 보류 P@5가 0점이다.
  - 유형 보류의 카테고리가 4개뿐이라 카테고리 재추출 구간이 거칠다. 두 모델이 모두 0점인 카테고리가 둘이라 차이의 하한이 0 위로 올라가기 어렵다.
  - 구조 − 이미지 비교는 우열을 가리지 못했고(위 표) 조건도 같지 않다.
  - 합성 데이터만이고, 합성 도면은 유형마다 노드 수가 거의 고정이다. 실제 도면보다 쉽게 나올 수 있다.
  - 도구의 작은 약점(과제 검토에서 나왔고 고치지 않았다): 학습 도구가 `emb.npz`를 `train_log.json`보다 먼저 써서, 중간에 끊기면 로그 없는 폴더가 남는다(끊겼으면 그 구조를 `--overwrite`로 다시 돌린다). `--epochs`에 하한이 없다(측정에는 `--epochs`를 주지 않는다). `TrainConfig.k_neighbors`가 그래프 만들기의 k와 코드로 이어져 있지 않다(지금은 둘 다 8). git이 `scripts/train_gnn.py` → `evalkit/candidates/gnn_train.py`를 이름 바꿈으로 보지 않아, 옛 이력은 옛 경로로 찾아야 한다.
- 다시 판정하는 법(다시 잴 필요 없음). `01_CAD/training`에서:

  ```bash
  PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gine__synth gin__synth
  PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gine__synth-lfo gin__synth-lfo
  PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gin__synth-lfo gin-untrained__synth-lfo
  PYTHONUTF8=1 ../.venv/Scripts/python -m evalkit.runs --compare gin__synth-lfo openclip-vit-l-14__synth-lfo
  ```

  각 명령에 `--metric ap_at_10`을 더하면 mAP@10이다. 기록을 학습 폴더에서 다시 만들려면 `python -m evalkit.structure_runs --root ../datasets/derived/gnn --arch <gin|gine|gin-untrained>`이고, 이미 있는 기록을 덮으려면 `--overwrite`를 준다. 사후 관찰(표준 폴더의 임베딩을 유형 제외 구성으로 채점)은 기록이 없어 이 명령들로는 나오지 않는다(→ 계획 7에서 `gin__synth-sib`로 남겼다). "구조 채널 기준" 절 한계의 재현 명령으로 메모리에서 다시 낸다.
- 다른 구조를 재는 법: `evalkit/structure.py`의 `ARCHS`, `make_encoder`, `encode`에 구조를 더한 뒤 `python -m evalkit.candidates.gnn_train --arch <구조> --out ../datasets/derived/gnn`(`--epochs`는 주지 않는다), `python -m evalkit.structure_runs --root ../datasets/derived/gnn --arch <구조>`, 그리고 `--compare <구조>__synth gin__synth`와 `--compare <구조>__synth-lfo gin__synth-lfo`(각각 P@5와 `--metric ap_at_10`)로 같은 채택 규칙을 본다. 채택하면 `--compare <구조>__synth-lfo gin-untrained__synth-lfo`로 "학습한 가중치를 쓸지"도 본다. 앱이 그 가중치를 읽으려면 인코더 클래스를 앱으로 옮겨야 한다.
- git 밖 산출물(`<데이터 루트>/derived/gnn/`, 2026-12-06에 `du -sh`로 잰 값): 모두 81M. `gin/` 35M(폴더 아홉), `gine/` 35M(폴더 아홉), `gin-untrained/` 12M(폴더 셋). 모델 폴더 하나는 3.9M이고 `gnn_encoder.pt`, `emb.npz`, `train_log.json`이 들어 있다.
  - 지워도 되는 것: `gine/` 전부(채택하지 않았다), `gin/hoa-s*`와 `gin/hob-s*`(유형 보류 체크포인트, 여섯 폴더 합계 23M). 기록 여섯은 `results/runs`에 있으므로 판정을 다시 하는 데는 필요 없다. 다만 사후 관찰을 다시 내려면 `gin/std-s*`, `gin-untrained/`, `gine/std-s*`의 `emb.npz`가 있어야 한다. 다만 `structure_runs`는 한 구조의 표준 기록과 유형 보류 기록을 함께 만들기 때문에, `gin/hoa-s*`나 `gin/hob-s*`를 지우면 `--arch gin`의 두 기록을 모두 다시 만들 수 없다(다시 학습해야 한다).
  - 남길 것: `gin/std-s0`(규칙대로 고른 후보 가중치. 쓸지는 정해지지 않았다 → 2026-12-06 쓰지 않기로 정했다. 사후 관찰을 다시 낼 때와 계획 7의 재학습과 견줄 때만 필요하다), 그리고 기록을 다시 만들 일이 있으면 `gin/` 전부와 `gin-untrained/`. 기록을 `--overwrite`로 다시 만들면 기록의 날짜가 그날로 바뀐다.

### v6 완료 기준 대조 (계획 7)

**결론.** 설계서(`2026-12-04_모델교체_설계.md`) 8장의 완료 기준 여섯 줄 가운데 성립하는 것은 둘(색인의 출처, 시험)이다. 넷은 일부만 성립한다(라이선스 표, 결과표, 탐지 보고, Windows 실행). 성립하지 않는 조건 가운데 굵은 것은 라이선스 칸이 "확인하지 못함"인 항목들, 부품표 실평가 AP의 부재, 기본 설정에서 실패하는 LLM 분석이다.

**읽는 법.** 한 줄에 조건이 여럿이면 조건마다 따로 봤다. 근거를 직접 읽어 확인한 것만 "성립"으로 적었고, 근거를 찾지 못한 조건은 "성립하지 않음" 또는 "확인하지 못함"으로 적었다. 설계가 전제한 모델과 실제 채택이 다른 곳이 둘 있다. 탐지는 설계가 DEIM을 적었지만 가중치 라이선스 문구가 없어 빼고 D-FINE S를 채택했다("탐지기 선택 (계획 4, 2026-12-05)" 절). 이미지 인코더는 설계가 DINOv3를 적었지만 OpenCLIP ViT-L-14를 유지했다("이미지 인코더 선택 (계획 3, 2026-12-05)" 절). 이 두 곳의 조건은 지금 채택에 맞춰 읽었다.

| 기준 (설계 8장 원문) | 근거 | 판정 | 성립하지 않는 부분 |
|---|---|---|---|
| 앱 의존성과 사용 모델 전부가 라이선스 표에 있고, AGPL·비상업 항목이 없다. DINOv3는 약관과 함께 표기돼 있다. | `01_CAD/NOTICE.md`, 이 문서 "쓴 패키지와 가중치" 절, `app/tests/test_no_agpl.py`, `app/requirements.txt` | 일부만 성립 | 라이선스 칸이 "확인하지 못함"인 모델 둘(OpenCLIP 가중치, Ollama LLM)과 라이브러리 여덟 줄이 있고, ChromaDB·FastAPI 등 나머지 의존성은 표에 없다. 그래서 비상업 항목이 없다는 것도 확인하지 못했다 |
| 인덱스의 모든 레코드가 매니페스트에 있고 출처와 라이선스가 적혀 있다. | 이 문서 "색인 (계획 7)"과 "E2E와 응답 시간 (계획 7)" 절, `app/scripts/build_index.py`의 `verify` | 성립 | 없음. 단 지금 색인(2,840장)에 대해서다. API로 새로 등록하는 도면에는 출처 메타데이터가 붙지 않는다 |
| 결과표에 채널별·분류·탐지별로 기준선(YOLO 포함)과 새 모델 수치가 같은 test 분할, 같은 지표 정의(6.2), 95% 구간과 함께 있다. 새 모델이 기준선보다 낮은 채널은 그 사실과 채택 여부의 이유가 적혀 있다. | 이 문서 "측정값 (모델 선택용)" 표와 그 아래 계획 3~7의 절, "지표 정의" 절 | 일부만 성립 | 구조 채널은 채택한 가중치(`gin-cat`)와 기준(학습하지 않은 GIN)을 가를 수 있는 같은 분할의 수치가 없다. "측정값" 표 한 곳에는 텍스트 기록과 계획 7의 기록이 없다 |
| 탐지는 합성 test의 mAP50·클래스별 AP, 부품표 실평가 AP, 실도면 육안 확인 결과가 보고돼 있고, 표제란·치수 영역의 실도면 정량 수치가 없다는 점이 명시돼 있다. | 이 문서 "측정값" 표의 `dfine-s-r2__*` 기록, "탐지기 선택" 절, "보류" 절, "탐지기 재학습 안정성 (계획 7, 2026-12-06)" 절 | 일부만 성립 | 부품표 실평가 AP가 없다. 부품표 실데이터 100장의 라벨링이 사용자 작업으로 남아 재지 않았다 |
| 기존 테스트가 통과하고(모델을 모킹하는 테스트는 새 구현에 맞게 수정), 새 임베더·분류 헤드·탐지기·매니페스트 검증·평가 지표 계산에 테스트가 있다. | 이 문서 "E2E와 응답 시간 (계획 7)" 절의 마지막 전체 시험, `app/tests/`, `training/tests/` | 성립 | 없음 |
| Windows에서 이미지 등록, 텍스트·이미지·DXF 검색, LLM 분석이 한 번씩 실제로 돈다. | 이 문서 "E2E와 응답 시간 (계획 7)" 절 | 일부만 성립 | LLM 분석은 기본 설정으로는 실패했다. 환경 변수 `OLLAMA_MODEL`로 받아 둔 모델을 정한 뒤에야 돌았다 |

**1. 라이선스 표.**

- 앱 의존성과 사용 모델 전부가 표에 있다: **성립하지 않음.** NOTICE.md의 "앱이 쓰는 모델" 표에서 OpenCLIP `ViT-L-14` / `datacomp_xl_s13b_b90k`의 개정과 라이선스, Ollama의 Gemma 4 / Qwen3.5의 개정과 라이선스가 "확인하지 못함"이다. "라이브러리" 표에서 open-clip-torch, sentence-transformers, transformers, torch, torch_geometric, ezdxf, onnxruntime, paddlepaddle·paddleocr·paddlex의 여덟 줄이 "확인하지 못함"이다. ChromaDB, FastAPI 등 나머지 의존성은 표에 없다고 NOTICE.md가 스스로 적는다.
- AGPL 항목이 없다: Ultralytics(YOLO)가 없다는 것은 **성립.** NOTICE.md가 YOLO 라이브러리(AGPL-3.0)는 앱과 배포물에 없다고 적고, `app/tests/test_no_agpl.py`가 앱의 `.py`와 `requirements.txt`에서 문자열 `ultralytics` 하나를 찾는다. 이 시험은 마지막 전체 시험에서 통과했다. `app/requirements.txt`에 `ultralytics`와 `yolo`라는 글자가 없는 것을 직접 봤다. 라이선스를 모르는 라이브러리 여덟 줄과 표에 없는 의존성이 있어 그 밖에 AGPL이 없다는 것은 **확인하지 못함**이다.
- 비상업 항목이 없다: **확인하지 못함.** 라이선스를 모르는 항목이 위와 같이 남아 있다. NOTICE.md의 "리랭커의 MS MARCO 단서"는 MS MARCO 약관(비상업 연구용 데이터)이 그것으로 학습한 가중치에 어디까지 미치는지를 닫지 못했다고 적는다.
- DINOv3 약관 표기: **성립.** DINOv3는 채택하지 않아 앱에 없다. 평가에 쓴 것으로 NOTICE.md의 "평가에만 쓰고 배포물에 없는 것" 표와 이 문서 "쓴 패키지와 가중치" 절에 "DINOv3 License (Meta 자체 약관)"로 적혀 있다.

**2. 색인의 출처.**

- 모든 레코드가 매니페스트에 있다: **성립.** `build_index.py`의 `verify`는 이미지 컬렉션의 id 집합과 레코드 저장소의 id 집합이 같은지, 이미지 컬렉션의 각 id가 `manifest_path`로 고른 매니페스트 행에 1:1로 대응하는지, 같은 `manifest_path`가 둘 이상인지를 본다. 색인 직후와 E2E 뒤 두 번 모두 검증 문제 0건이었다.
- 출처와 라이선스가 적혀 있다: **성립.** 같은 `verify`가 각 id에 `license`가 있고 비지 않았는지, `source`와 `license`가 매니페스트 행과 같은지를 본다. E2E 3번 단계도 텍스트 질의 열 개의 상위 5건에서 `source`와 `license`를 확인했다.
- 단서: 색인은 매니페스트 전체가 아니라 `synth` train·val 2,340장과 `archive_tm` train·val 3,801장 가운데 500장 표본이다. API로 새로 등록하는 도면에는 출처 메타데이터가 붙지 않는다(`scripts/e2e_check.py`의 3번 단계 주석). 사용자가 도면을 등록하면 색인에 매니페스트 밖의 레코드가 생기고, 이 기준은 그 레코드에는 걸리지 않는다.

**3. 결과표.**

- 이미지 채널: **성립.** 설계는 DINOv3를 새 모델로 적었고 OpenCLIP을 유지했다. 기준선 OpenCLIP과 후보 DINOv3 네 구성이 같은 유형 제외 분할(질의 160)에서 같은 지표(P@5, mAP@10)와 95% 구간으로 있다. DINOv3가 낮았다는 사실과 채택하지 않은 이유가 "이미지 인코더 선택" 절에 있다.
- 텍스트 채널: **성립.** 기준선 e5-small(과 ms-marco 리랭커)과 새 모델 arctic(과 bge-reranker-v2-m3)이 같은 HUPD 질의 128개에서 nDCG@10, P@5, RR@10과 95% 구간으로 있다("텍스트 벤치마크", "텍스트 임베딩 선택", "리랭커와 질의 확장" 절). arctic이 몇 카테고리에서 e5-small보다 낮은 것도 적혀 있다. 단 이 수치는 특허 글에서 잰 것이고 도면의 OCR 글에서 잰 것이 아니다.
- 구조 채널: **일부만 성립.** 채택한 `gin-cat`의 수치는 표준 분할(P@5 1.000)과 형제 찾기(학습에 든 유형, P@5 1.000)뿐이다. 기준인 학습하지 않은 GIN도 표준 분할에서 1.000이라 이 분할은 둘을 가르지 못한다. 형제 찾기는 `gin-cat`이 질의의 유형을 보고 학습한 구성이라 공정한 비교가 아니다. 본 적 없는 유형에서 채택한 가중치의 값은 없다("채널 가중치 (계획 7)" 절). 그래서 채택한 가중치가 기준보다 낮은지는 **확인하지 못함**이다. 수치는 합성 데이터만이다.
- 분류: **성립.** 기준선 YOLOv8s-cls와 새 선형 헤드가 같은 `synth` test 260장에서 Top-1, Top-5와 95% 구간으로 있다. 셋 다 1.000인 천장값이라 어느 쪽이 나은지는 말할 수 없다고 "이미지 인코더 선택" 절이 적는다.
- 탐지: **성립.** 기준선 YOLOv8s와 채택한 D-FINE S가 `synth_layout` test 240장과 `synth_layout_ood` 400장에서 같은 지표와 95% 구간으로 있다. 분포 밖 세트에서 부품표 AP가 YOLO보다 0.166 낮다는 것과 비열등 규칙으로 채택한 이유가 "탐지기 선택" 절에 있다.
- 결과표 한 곳: **성립하지 않음.** "측정값 (모델 선택용)" 표에는 텍스트(HUPD) 기록과 계획 7의 기록(`gin-cat__synth`, `gin-cat__synth-sib`, `gin__synth-sib`, `dfine-s-r2-s0__*`, `dfine-s-r2-s1__*`)이 없다. 이 수치들은 각 절에만 있다.

**4. 탐지 보고.**

- 합성 test의 mAP50·클래스별 AP: **성립.** `dfine-s-r2__synth_layout`과 `dfine-s-r2__synth_layout_ood` 기록에 `map50`과 클래스별 `ap50_*`, `ap_*`가 구간과 함께 있다.
- 부품표 실평가 AP: **성립하지 않음.** "보류" 절이 부품표 실데이터 100장의 라벨링이 사용자 작업으로 남아 재지 않았다고 적는다.
- 실도면 육안 확인: **성립.** "탐지기 선택" 절의 "실제 그림 육안 확인"이 `archive_tm` 쪽 24장을 본 결과를 적는다. 부품 목록 표가 있는 3장을 하나도 잡지 못했다.
- 표제란·치수 영역의 실도면 정량 수치가 없다는 명시: **성립.** "보류" 절이 "표제란, 치수 영역, 부품표 어느 것도 실제 도면에서 잰 수치가 없다"고 적는다.
- 단서: 앱의 탐지기는 계획 4의 채택본이다. 같은 설정으로 다시 학습했을 때 결과가 유지되지 않았다("탐지기 재학습 안정성 (계획 7, 2026-12-06)" 절).

**5. 시험.**

- 기존 시험 통과: **성립.** 마지막 전체 시험에서 앱 685개, `training` 933개가 통과했고 실패와 오류가 0이다(HEAD `01695ea`). 수정 회차 뒤 HEAD `cebf135`에서는 앱 695개, `training` 933개가 통과했고 실패와 오류가 0이다("브랜치 전체 검토 뒤 고친 것 (계획 7)" 절). 브랜치 시작점 `1b4b900`부터 지운 시험 파일은 없다(`git diff --stat --diff-filter=D 1b4b900..HEAD -- 01_CAD/app/tests 01_CAD/training/tests`가 비어 있다).
- 모델을 모킹하는 시험을 새 구현에 맞게 고쳤다: **성립.** 근거는 넷이다. (1) 이 브랜치에서 고쳐진 시험 파일은 앱 11개(`conftest.py`, `test_api.py`, `test_classifier.py`, `test_detector.py`, `test_embeddings.py`, `test_gnn.py`, `test_ocr.py`, `test_pipeline.py`, `test_reranker.py`, `test_security.py`, `test_vector_store.py`)와 `training` 6개(`test_eval_detr_finetune.py`, `test_eval_gnn_train.py`, `test_eval_no_agpl.py`, `test_eval_structure.py`, `test_eval_structure_runs.py`, `test_manifest.py`)다(`git diff --name-only --diff-filter=M 1b4b900..HEAD -- 01_CAD/app/tests`, `… -- 01_CAD/training/tests`). (2) 지운 시험 파일은 0이다(위 줄). (3) `git diff 1b4b900..HEAD -- 01_CAD/app/tests 01_CAD/training/tests`의 더해진 줄에 `pytest.mark.skip`, `pytest.skip(`, `skipif`, `xfail`, `importorskip`이 없다. (4) 마지막 전체 시험의 실패는 0이다(위 줄). 브랜치 전체 검토가 바뀐 시험을 읽었다. 모킹 시험은 새 계약에 맞게 다시 쓰였고 지워진 시험은 지워진 동작과 대응했다. 파이프라인이 생성자 예외를 다시 올리는지를 보는 시험이 없었고 수정 회차에서 더했다.
- 새 구현의 시험이 있다: **성립.** 파일과 시험 함수 이름으로 확인했다. 시험의 충분함은 판단하지 않았다.
  - 새 임베더: `app/tests/test_embeddings.py`(arctic의 접두어와 개정), `training/tests/test_eval_text_models.py`.
  - 분류 헤드: `app/tests/test_classifier.py`(`classify_embedding`), `training/tests/test_eval_heads.py`.
  - 탐지기: `app/tests/test_detector.py`(D-FINE S, ONNX Runtime), `training/tests/test_eval_onnx_detect.py`, `test_eval_detr_finetune.py`, `test_eval_detr_export.py`.
  - 매니페스트 검증: `training/tests/test_manifest.py`(`validate_manifest`), `test_build_manifest.py`.
  - 평가 지표 계산: `training/tests/test_eval_metrics.py`.
  - 그 밖에 구조 채널 `app/tests/test_gnn.py`, 리랭커 `app/tests/test_reranker.py`, 색인 `app/tests/test_build_index.py`, E2E 판정 `app/tests/test_e2e_check.py`가 있다.

**6. Windows 실행.**

- 이미지 등록: **성립.** E2E 2번 단계.
- 텍스트·이미지·DXF 검색: **성립.** E2E 3~5번 단계. DXF 검색은 벡터 검색이 돌았고, 질의 DXF의 프로파일 재정렬은 빈 프로파일로 돌았다(아래 "남은 한계와 후속").
- LLM 분석: **일부만 성립.** 기본 설정의 자동 선택은 받아 두지 않은 `qwen3.5:4b`를 골라 실패했다. `OLLAMA_MODEL=qwen3.5:9b-q4_K_M`로 정한 재실행에서 200과 답 2,632자를 받았다. 계획이 끝난 뒤 자동 선택을 고쳐(2026-12-07, 아래 "남은 한계와 후속") 기본 설정에서도 `qwen3.5:9b-q4_K_M`이 잡힌다. 실제 서버에서 `POST /api/v1/drawings/{id}/ask`가 200과 답을 줬고, 스트리밍 분석(`/drawings/analyze/stream`)은 처음에 본문이 비어 왔고, 요청에 `think: false`를 넣은 뒤 글이 왔다. E2E는 다시 돌리지 않았으므로 이 항목의 판정은 그대로 둔다.
- 단서: E2E는 `TestClient`로 같은 프로세스 안에서 API를 불렀다. HTTP 서버(`run_api.py`)는 띄워서 상태 확인 하나만 봤다. 이 PC 한 대에서 한 번 돌린 것이다. 그때 서버는 첫 요청에서야 파이프라인을 만들었다. 수정 회차 뒤로 서버는 시작할 때 파이프라인을 만든다. HEAD `cebf135`에서 다시 띄웠을 때 시작부터 약 9.7초 만에 파이프라인이 만들어졌고 `GET /api/v1/health`가 200이었다("브랜치 전체 검토 뒤 고친 것 (계획 7)" 절). LLM 분석의 판정은 바뀌지 않는다.

### 브랜치 전체 검토 뒤 고친 것 (계획 7)

브랜치 전체 검토가 낸 지적 가운데 코드 셋을 한 회차에 고쳤다. 시험을 먼저 더하고 실패를 본 뒤 고쳤다.

- 모델 읽기 실패가 조용히 기능을 끄던 길 셋(`eb7c08d`). `core/pipeline.py`는 분류기·탐지기·구조 임베더의 모델 파일이 있을 때 생성자가 `ValueError`(구조 임베더는 `RuntimeError`도) 아닌 예외를 내면 경고만 남기고 그 기능을 껐다. 잘린 `.npz`의 `BadZipFile`, 라이브러리가 모델을 못 읽는 경우가 여기에 들었고, 구조 임베더가 이렇게 꺼지면 벡터DB의 모델 대조에서도 구조 채널이 빠졌다. 세 곳의 `try/except`를 지웠다. 이제 파일이 있는데 읽지 못하면 그 예외가 그대로 올라가 앱이 뜨지 않는다(계약 불일치뿐 아니라 라이브러리가 없거나 경로가 폴더인 경우도). 파일이 없으면 전처럼 경고를 남기고 그 기능만 끈다. 시험은 `app/tests/test_pipeline.py`의 `test_pipeline_raises_when_existing_model_fails_to_load`(구성 요소 셋 × `ValueError`·`BadZipFile`)와 `test_pipeline_disables_components_when_model_files_missing`이다.
- 서버가 불일치를 첫 요청에서야 드러내던 것(`c666c8f`). API 서버는 파이프라인을 첫 요청에서 만들어, 모델 계약이나 색인이 맞지 않아도 뜨고 상태 확인은 200을 줬다. `app/api/main.py`에 시작 훅(`lifespan`)을 두어 시작할 때 파이프라인을 만든다. 예외는 잡지 않는다. 시험은 `app/tests/test_api.py`의 `test_startup_raises_when_pipeline_creation_fails`, `test_startup_builds_pipeline_once`이다. 불일치가 있을 때 실제 서버가 뜨지 않는 것은 이 시험으로만 봤고 실제 서버로는 해 보지 않았다.
- 금지 표식 하나(`cebf135`). `app/scripts/build_index.py`의 `BANNED_MARKERS`에 `training/cadset/manifest.py`에 있는 `partcommunity`가 없었다. 더해 두 쪽 값을 같게 했다.

**확인 결과.** 모두 HEAD `cebf135`에서 2026-12-07에 돌렸다. 로그는 저장소 밖에 있고 커밋하지 않았다.

- 전체 시험: 앱 695 passed, 9 warnings(실패·오류 0, 경고는 전과 같은 9건). `training` 933 passed(실패·오류 0, 경고 0). 앱이 685에서 10 는 것은 이 회차가 더한 시험이다(파이프라인 7, 서버 시작 2, 금지 표식 1).
- 서버 기동: 실제 색인 저장소로 `run_api.py`를 띄웠다. 시작 때 분류기·탐지기·구조 임베더를 읽고 파이프라인이 시작부터 약 9.7초 만에 만들어진 뒤 서버가 떴다. 색인 불일치나 모델 계약 오류는 없었다. `GET /api/v1/health`가 200 `{"status":"ok","version":"6.0"}`이었다. 등록이나 검색 요청은 이 기동에서 보내지 않았다.
- 색인 재검증: `build_index.py --verify`가 검증 문제 0건이다. 건수는 이미지 2,840, 텍스트 2,837, 구조 2,340, 레코드 2,840, 고른 행 2,840이고, OCR 글이 빈 도면은 `archive_tm` 3, `synth` 0, 실패 0이다.
- 다시 돌리지 않은 것: E2E(`scripts/e2e_check.py`, 서버 시작 훅을 타지 않는다), 수락 검사, 색인 구축. 이 회차는 임베딩 경로와 벡터DB 메타데이터를 건드리지 않았다. Docker 빌드와 `preload_models.py`는 여전히 실행으로 확인하지 못했다.

### 남은 한계와 후속 (계획 7)

이 절은 적기만 한다. 아래 항목은 이 계획에서 고치지 않았다.

**해당 없음으로 닫은 것.**

- 관문 G2는 승인돼 옛 임베딩 재생성 스크립트 넷을 지웠다. 남은 스크립트가 없다.
- 과제 3이 사용자에게 넘긴 앱 시험 실패는 과제 9까지에서 모두 없어졌다. 마지막 전체 시험의 앱 실패는 0이다.

**계획을 쓸 때 확인하지 못한 것 가운데 남은 것.**

- 실제 도면과 실제 DXF. 이 계획의 수치는 합성 도면과 특허 글에서 나왔다. `archive_tm`은 색인에 넣었지만 정답이 없어 수치를 내지 못한다.
- Docker 빌드, 프론트엔드(`web/`), GPU 없는 환경에서의 동작. arctic과 bge-reranker의 CPU 속도. GPU 없는 환경에서 만든 색인과 섞어 쓸 때의 임베딩 차이.
- 과제 11이 지운 스크립트를 저장소 밖에서 누가 쓰는지. 저장소 안의 참조만 봤다.

**결정 23에서 건드리지 않은 것.**

- `web/`의 버전 문자열.
- pydantic `class Config` 경고. 마지막 앱 시험의 경고 9건 가운데 1건이다.
- Docker 파일. `app/docker-compose.yml`이 옛 모델 경로와 옛 가중치를 환경 변수로 정해 v6 기본값을 덮는다. `app/README.md`의 "알려진 한계"에 있는 그대로다. 계획이 끝난 뒤 두 Docker 파일의 모델 경로를 v6 파일로 바꾸고 가중치 변수를 뺐다(2026-12-11, 빌드와 실행은 확인하지 않았다).
- 유사 도면 알림의 점수 정규화. DXF 없이 등록한 도면은 점수가 0.81을 넘지 못해 문턱 0.85에 닿지 않는다("채널 가중치 (계획 7)" 절의 한계, 합성 데이터만으로 정한 가중치에서 나온 값).
- `app/README.md` 맨 아래의 "MIT License" 문구. 저장소 루트의 `LICENSE`(All rights reserved, 열람 목적 공개)와 어긋났다. 계획이 끝난 뒤 저장소 주인이 루트 `LICENSE`에 맞추기로 정해 그 문구를 고쳤다(2026-12-07). 결정 23의 괄호 "LICENSE 파일이 없다"는 `01_CAD` 안만 본 것이고, 파일은 저장소 루트에 있다.

**결정 30의 옛 말뭉치용 스크립트.** `app/scripts/`의 `evaluate_search.py`, `register_new_datasets.py`, `incremental_register.py`, `migrate_to_sqlite.py`는 지금도 있고 고치지 않았다. `app/README.md`의 "후속"에 있다.

**실행하면서 드러난 것.**

- LLM 모델 자동 선택. 계획을 마칠 때 `app/config/settings.py`의 `_auto_select_ollama_model()`은 선호 목록을 설치된 이름과 글자 그대로 견주어 `qwen3.5:9b-q4_K_M`처럼 꼬리표가 붙은 이름을 알아보지 못했다. 맞는 것이 없으면 목록의 맨 끝을 돌려주고, 그 모델이 받아져 있지 않으면 LLM 호출이 200에 `[오류] …` 글을 돌려준다. `OLLAMA_MODEL`로 정하면 돈다. 이 함수는 계획 안에서도 브랜치 전체 검토 뒤에도 고치지 않았고(Ruling 29), 두 README의 "알려진 한계"에 적어 두었다. 계획이 끝난 뒤 고쳤다(2026-12-07). 선호 이름과 정확히 같은 설치 이름이 없으면 `<선호 이름>-`으로 시작하는 설치 이름 가운데 가장 짧은 것을 고른다(길이가 같으면 이름순. 꼬리표의 뜻은 따지지 않는 어림 규칙이다). `qwen3.5:latest`나 `hf.co/…`로 시작하는 이름은 여전히 알아보지 못한다. 시험은 `app/tests/test_settings_ollama_select.py`(5개)이고, 먼저 써서 꼬리표 사례 둘이 실패하는 것을 본 뒤 고쳤다. 앱 전체 시험은 700 passed, 9 warnings다(경고는 전과 같은 9건, `training` 시험은 다시 돌리지 않았다). 이 PC(RAM 31.7GB)에서 기본 설정의 선택이 `qwen3.5:4b`에서 `qwen3.5:9b-q4_K_M`으로 바뀌었고, 실제 서버의 `GET /api/v1/stats`가 그 이름을 보고했다. 선호 목록의 모델이 하나도 설치돼 있지 않을 때 목록의 맨 끝을 돌려주는 것은 그대로다.
- 스트리밍 LLM 호출(2026-12-07, 자동 선택을 고친 뒤 드러났다). `app/core/llm.py`의 `_generate_stream`은 Ollama 응답의 `response` 토큰만 내보내고 `thinking` 토큰은 버린다. `qwen3.5:9b-q4_K_M`(Ollama 0.40.19, 컨텍스트 4096)에 분석 화면의 설명 요청(도면 `828f639f`, `num_predict=2048`)을 그대로 보내니 생각 글 5,169자, 본문 0자, 종료 사유 `length`(`eval_count` 1,322)였고, API는 `data: [DONE]`만 돌려줬다. 같은 요청에 `think: false`를 넣으면 본문 2,851자, 종료 사유 `stop`(`eval_count` 1,010)이었다. 각각 한 번 돌린 것이다. 비스트리밍 `_generate`는 `response`가 비면 `thinking`을 답으로 돌려주므로, E2E 6번 단계의 답 2,632자가 본문인지 생각 글인지는 확인하지 않았다. 같은 날 고쳤다. `_generate_stream`의 요청에 `think: false`를 넣는다. 시험은 `app/tests/test_llm.py`의 `TestGenerateStream::test_stream_asks_ollama_not_to_think`이고, 먼저 써서 실패를 본 뒤 고쳤다. 앱 전체 시험은 701 passed, 9 warnings다. 실제 서버와 대시보드의 분석 화면에서 같은 도면의 설명 요청이 글 4,140자를 보여 줬다(화면 칸의 글자 수이고 위 2,851자와는 다른 실행이다. 한 번 돌린 것이고, 글의 내용이 도면과 맞는지는 보지 않았다). 생각을 끌 수 없는 모델은 가장 낮은 단계로 생각하므로(Ollama 문서) 본문이 다시 빌 수 있다. 비스트리밍 `_generate`는 바꾸지 않았다.
- DXF 검색의 프로파일 재정렬. `app/core/dxf_reranker.py`의 `extract_dxf_profile`(26줄)이 `DXFGraphBuilder.parse_dxf`가 돌려준 `EntityInfo` 객체에 `.get`을 부르고(38·40줄), 넓은 `except`(58~60줄)가 DEBUG 로그만 남기고 빈 프로파일을 돌려준다. 그래서 질의 DXF의 프로파일은 늘 비어 있다. `parse_dxf`는 브랜치 시작점 `1b4b900`에서도 `EntityInfo` 목록을 돌려줬고, 이 파일은 이 브랜치에서 바뀌지 않았다(`git diff --stat 1b4b900..HEAD -- 01_CAD/app/core/dxf_reranker.py`가 비어 있다). 구조 채널의 벡터 검색은 돌고 E2E 5번은 통과했다. 이 파일은 브랜치 전체 검토 뒤에도 고치지 않았다(Ruling 30). 고쳐도 지금 색인의 순위는 달라지지 않는다. 색인을 만드는 코드가 벡터DB에 넣는 메타데이터는 `register_drawing`의 `file_path`·`file_name`·`category`·`ocr_text`·`part_numbers`와 `build_index.py`의 `row_metadata`(`source`·`license`·`source_url`·`source_id`·`split`·`manifest_path`)뿐이고 `entity_count`·`entity_types`가 없다. 그러면 `rerank_dxf_results`는 결과마다 분포·개수·종횡비 항을 모두 1.0으로 두어 점수가 `0.6 × 구조 점수 + 0.4`가 되고, 이 변환은 순서를 바꾸지 않는다. 코드로 확인한 것이고 색인 저장소를 열어 보지는 않았다. 지금 DXF 검색은 구조 임베딩의 코사인 순서 그대로다.
- 색인 범위와 OCR. `archive_tm`은 3,801장 가운데 500장 표본이다. OCR은 CPU에서 돌고(GPU판 paddle은 Windows Smart App Control이 막았다) `enable_mkldnn=False`다. "색인 (계획 7)" 절에 있다.
- 탐지기 재학습은 결과가 유지되지 않았고 앱은 계획 4의 채택본을 그대로 쓴다. "탐지기 재학습 안정성 (계획 7, 2026-12-06)" 절에 있다.
- OCR 빠른 모드는 `lang`이 무엇이든 한국어 인식 모델을 쓴다. 색인은 빠른 모드, API 등록은 기본 모드다(`app/README.md`의 "알려진 한계").
- 설치. `paddlex` 때문에 PyYAML이 6.0.2이고 `pip check`가 `kubernetes … requires PyYAML>=6.0.3` 한 줄을 낸다(`app/README.md`의 "알려진 한계").
- `app/scripts/preload_models.py`는 내려받기 단계마다 예외를 잡아 경고만 출력하고(38~39, 49~50, 60~61, 81~82줄), 끝에서 `sys.exit(0)`으로 끝난다(111줄). 내려받기가 실패해도 종료 코드는 0이다. 이 스크립트와 Docker 빌드는 실행으로 확인하지 못했다.
- `app/scripts/evaluate_ocr_accuracy.py`의 `--det-model` 기본값이 옛 경로 `./models/yolo_det_best.pt`다(305줄, `app/README.md`의 "후속"에 있다).
- E2E는 도면 한 장으로 한 번 돌린 것이다. 기능이 도는지를 본 것이고 품질을 잰 것이 아니다. LLM 답의 내용은 평가하지 않았다.
- 등록 API는 올린 파일의 사본을 `data/sample_drawings/`에 남기고(`core/pipeline.py` 499~501줄) 삭제 API는 그 사본을 지우지 않는다(`delete_drawing`, 1094줄부터).

**브랜치 전체 검토가 남긴 것.** 검토가 찾았고 이 브랜치에서 고치지 않았다. 줄 번호는 수정 회차 뒤 HEAD `cebf135` 기준이다.

- 한 채널의 실패를 로그만 남기고 넘기는 곳. 통합 검색(`core/search_engine.py` 79~80줄)은 한 채널이 예외를 내면 ERROR 로그만 남기고 나머지 채널로 답한다. `VectorStore.search_by_image`·`search_by_text`·`search_by_gnn`은 어떤 예외든 빈 목록을 돌려준다. API 등록(`strict=False`)은 OCR·텍스트 임베딩·구조 임베딩이 실패해도 경고만 남기고 그 채널 없이 등록한다. 응답에 실제로 쓴 채널이 없다. 브랜치 전부터의 동작이다.
- 분류 헤드의 `weight`·`bias`에 유한값 검사가 없다(`core/classifier.py`). sha256을 비운 설정에서만 닿는다. `open_clip.get_model_config`가 모르는 모델 이름에 `None`을 줘 `DrawingPipeline` 생성이 알아보기 힘든 `TypeError`로 죽는다(`core/pipeline.py` 197줄).
- `VectorStore.add_drawing`의 되돌리기는 `delete`가 실패하면 원래 예외를 가리고, 이미 있던 id의 옛 벡터를 복구하지 않는다. 등록은 벡터를 먼저 쓰고 레코드를 뒤에 저장하므로, 그 사이에서 실패하면 레코드 없는 벡터가 남는다. 색인 구축은 다음 실행과 `--verify`가 잡지만 API 등록에서는 남는다.
- 탐지 세션의 입력 이름(`images`, `orig_target_sizes`)을 대조하지 않는다(`core/detector.py`). `DrawingPipeline.__init__`의 기본값(탐지 임계값 0.3, 옛 가중치, `reranker_enabled=False`)이 설정의 기본값과 다르고, `make_pipeline`이 컬렉션 이름을 넘기지 않는다. 앱은 `make_pipeline`만 쓰므로 지금은 영향이 없다. 파인튜닝 체크포인트는 파일 이름만 이미지 개정에 적힌다(기본 설정 `clip_finetuned_path=""`에서는 닿지 않는다).
- 수락 검사의 이미지 최소 코사인 0.99940의 원인을 찾지 못했다. 코드로는 앱과 측정 도구가 같은 모델·전처리를 쓴다. 저장 임베딩을 만든 장치와 라이브러리 판이 기록돼 있지 않다.
