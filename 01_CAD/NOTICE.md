# NOTICE — CAD Vision v6.0

이 문서는 앱이 실제로 쓰는 모델, 데이터, 주요 라이브러리와 그 라이선스·출처를 적는다. 라이선스 칸은 `training/RESULTS.md`의 "쓴 패키지와 가중치" 절 등에 적힌 것만 옮겼다. 거기 없는 것은 "확인하지 못함"이라고 적었고, 기억으로 채우지 않았다. 사용하거나 배포하기 전에 각 저장소의 라이선스 원문을 직접 확인한다.

## 앱이 쓰는 모델

| 용도 | 모델 | 출처 | 개정 | 라이선스 |
|---|---|---|---|---|
| 이미지 임베딩 | OpenCLIP `ViT-L-14` / `datacomp_xl_s13b_b90k` | Hugging Face | 확인하지 못함 | 확인하지 못함 |
| 텍스트 임베딩 | `Snowflake/snowflake-arctic-embed-l-v2.0` | Hugging Face | `ac6544c8a46e00af67e330e85a9028c66b8cfd9a` | Apache-2.0 |
| 리랭커 | `BAAI/bge-reranker-v2-m3` | Hugging Face | `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e` | Apache-2.0 (아래 MS MARCO 단서 참조) |
| 탐지기 | D-FINE S, 시작 가중치 `ustc-community/dfine-small-coco`를 합성 도면으로 다시 학습 | Hugging Face | `f79e65b5fbb33ceb9d3ebba042955d7410c608f8` (시작 가중치) | 코드와 시작 가중치 모두 Apache-2.0. COCO로 학습한 체크포인트에서 출발했다 |
| 분류 헤드 | 이미지 임베딩 위 선형 헤드(`cls_head.npz`) | 직접 학습 (합성 도면 9개 카테고리) | 해당 없음 | 직접 만든 것 |
| 구조 인코더 | GIN(`gnn_encoder.pt`) | 직접 학습 (합성 도면의 DXF) | 해당 없음 | 직접 만든 것 |
| OCR | PaddleOCR 모델 `PP-OCRv5_server_det`, `korean_PP-OCRv5_mobile_rec`, `PP-LCNet_x1_0_doc_ori`, `UVDoc`, `PP-LCNet_x1_0_textline_ori`, `PP-OCRv5_mobile_det` | Hugging Face `PaddlePaddle/<이름>` | 저장소 sha는 RESULTS.md "OCR 설치" 절 | Apache-2.0 |
| 도면 분석 LLM | Ollama의 Gemma 4 / Qwen3.5 | Ollama 라이브러리 | 확인하지 못함 | 확인하지 못함 |

### 직접 학습한 가중치의 sha256

| 파일 | sha256 |
|---|---|
| `detector.onnx` | `240a53e7971ad55769f899a9e90bb236220393563abc82a6130db92e77395e9d` |
| `cls_head.npz` | `4a53a39e4698fb1f8708966e8c6bbfc6569dbea7a9f968a174a39bfcb193d4da` |
| `gnn_encoder.pt` | `351fb3d238763e18ec9597d55e99415e41b124b271e82e2afa410d7c4712dfa7` |

이 세 파일은 저장소에 없다(`app/models/`는 git이 무시한다). 두는 법은 `app/README.md`의 "모델 두기"에 있다. 각 파일을 만든 근거와 선택 과정은 `training/RESULTS.md`의 "이미지 인코더 선택", "탐지기 선택", "구조 채널 카테고리 라벨 재학습" 절에 있다.

### 리랭커의 MS MARCO 단서 (닫지 못한 것)

MS MARCO 약관(비상업 연구용 데이터)이 그것으로 학습한 가중치에 어디까지 미치는가. 법률 판단이라 닫지 못했다. 고른 리랭커 bge-reranker-v2-m3는 BGE-M3에서 출발했고 BGE-M3의 학습 자료 목록에 MS MARCO가 있으므로 여기에 해당한다. 고른 임베딩 arctic은 모델 카드가 학습 데이터를 밝히지 않아 해당하는지 모른다("없다"가 확인된 것이 아니다). 바꾸기 전의 두 모델(e5-small, ms-marco 리랭커)도 해당하므로 이 결정으로 새로 생긴 문제는 아니다. 확인한 것은 배포자가 가중치에 Apache-2.0을 명시했다는 데까지다.

## 데이터

| 데이터 | 출처 | 라이선스 | 쓴 곳 |
|---|---|---|---|
| `synth` (합성 도면 2,600장과 DXF) | 이 저장소의 생성기 | 직접 만든 것 (`own`) | 학습, 평가, 색인 |
| `synth_layout`, `synth_layout_ood` (배치를 흔든 합성 도면) | 이 저장소의 생성기 | 직접 만든 것 (`own`) | 탐지기 학습과 평가 |
| `archive_tm` (Archive.org 미 육군 기술 매뉴얼) | Archive.org | 퍼블릭 도메인 (`PD`) | 색인 |
| HUPD (`HUPD/hupd`, 개정 `f570a84b03663180b6034c1f7f4c15864f94385e`) | Hugging Face | CC BY-SA 4.0 | **평가에만** 썼다. 배포물에 없다 |

MiSUMi, GrabCAD, NSK 자료는 쓰지 않는다. USPTO와 Kaggle 출처는 보류했고 쓰지 않았다.

## 라이브러리

| 라이브러리 | 버전 | 라이선스 |
|---|---|---|
| open-clip-torch | 2.32.0 | 확인하지 못함 |
| sentence-transformers | 2.7.0 | 확인하지 못함 |
| transformers | 4.57.6 | 확인하지 못함 |
| torch | 2.5.1 | 확인하지 못함 |
| torch_geometric | 2.8.1 | 확인하지 못함 |
| ezdxf | 0.18.1 | 확인하지 못함 |
| onnxruntime (CPU 실행기) | 1.32.0 | 확인하지 못함 |
| paddlepaddle (CPU 빌드) / paddleocr / paddlex | 3.3.1 / 3.8.0 / 3.8.0 | 확인하지 못함 |
| onnx, ml-dtypes (탐지기를 내보낼 때만) | 1.23.2, 0.5.4 | Apache-2.0 |

ChromaDB, FastAPI 등 나머지 의존성의 라이선스도 RESULTS.md에 적힌 것이 없어 확인하지 못했다. 전체 목록은 `app/requirements.txt`다.

YOLO 라이브러리(Ultralytics, AGPL-3.0)는 앱과 배포물에 없다. 학습 쪽에서도 기준선 한 번을 재려고 별도 환경(`01_CAD/.venv-yolo`)에서만 썼고, 그 코드는 `training/baseline/`에만 있다. 앱의 `requirements.txt`와 앱의 `.py`에는 그 이름이 없고, `app/tests/test_no_agpl.py`가 이를 검사한다.

## 평가에만 쓰고 배포물에 없는 것

| 이름 | 용도 | 라이선스 |
|---|---|---|
| DINOv3 B/16, L/16 (접근 승인제 저장소) | 이미지 인코더 후보 비교 | DINOv3 License (Meta 자체 약관) |
| `intfloat/multilingual-e5-small` | 옛 텍스트 모델, 비교 기준선 | MIT |
| `cross-encoder/ms-marco-MiniLM-L6-v2` | 옛 리랭커, 비교 기준선 | Apache-2.0 |
| `Qwen/Qwen3-Embedding-0.6B` | 텍스트 임베딩 후보 | Apache-2.0 |
| `BAAI/bge-m3` | 텍스트 임베딩 후보 | MIT |
| YOLOv8s-cls, YOLOv8s (Ultralytics) | 기준선 | AGPL-3.0. `training/baseline/`에서 별도 환경으로만 쓴다 |
| `baidu/Unlimited-SVG` (Hugging Face, 개정 `b639846504cd82058351bd2db65da17c4a848b6c`) | 사진 도면을 SVG로 바꾸는 측정과, 앱의 복원본(`VECTORIZER_CMD`를 줬을 때만) | MIT (모델 저장소의 `LICENSE` 글, Copyright (c) 2026 Baidu). 바탕 모델 `deepseek-ai/DeepSeek-OCR`은 카드 메타데이터에 MIT로 적혀 있고 LICENSE 파일은 확인하지 못함 |

앱의 `core/embeddings.py` 등록부에는 `intfloat/multilingual-e5-small`도 남아 있다. 기본값은 아니다.

`baidu/Unlimited-SVG`의 가중치와 모델 코드는 저장소에 없다. 워커(`vectorizer/vectorize.py`)가 위 개정으로 Hugging Face에서 내려받아 쓰고, 앱의 API는 `VECTORIZER_CMD`를 줬을 때만 그 워커를 부른다. 이 줄의 라이선스 근거는 `vectorizer/README.md`의 "라이선스" 절이다.
