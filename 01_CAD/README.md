# CAD Vision v6.0 — AI Drawing Search Engine

산업용 CAD 도면을 AI로 분류 · 검색 · 분석하는 풀스택 시스템

> **v6.0에서 모델 구성이 바뀌었다.** 아래 "v5.5~v5.6 New Features"는 v5.6까지의 기록이고, 거기와 `app/CHANGELOG.md`의 옛 수치는 그때의 데이터와 가중치가 없어 다시 낼 수 없고 v6 수치와 견줄 수 없다.

## 시연 영상

[![CAD Vision v6 시연: 대시보드, 검색, 뷰어, 분석 화면을 차례로 조작하는 모습](demo/cad-vision-v6-demo.webp)](demo/cad-vision-v6-demo.mp4)

위 그림은 영상 전체를 줄인 미리보기다(960×600, 초당 최대 8장, 소리 없음, 되풀이). 원본은 [`demo/cad-vision-v6-demo.mp4`](demo/cad-vision-v6-demo.mp4)(92초, 1440×900, 4 MB)이고, GitHub는 저장소의 mp4를 화면에서 틀어 주지 않으므로 내려받아서 본다.

로컬에서 띄운 실제 앱(웹 3000, API 8000)을 Playwright 스크립트로 조작하면서 녹화했다. 순서는 대시보드와 도면 탐색기, 글 검색, 이미지 검색, 뷰어(DXF 레이어, STL 3D), 분석(분류와 로컬 LLM의 도면 설명), 도면 도우미, 다크·라이트 테마다.

- AI 설명과 도우미 답변 구간은 빨리 감았고, 실제로 걸린 시간을 자막에 적었다.
- 화면의 도면은 직접 만든 합성 도면과 퍼블릭 도메인 기술 매뉴얼이다.
- 자막, 제목·맺음 카드, 마우스 표시는 녹화할 때 화면에 얹은 것이고 앱에는 없다.

## 사진 도면 등록과 폰 화면

2026-12-09에 들어온 두 가지다. 위 시연 영상은 그 전에 찍어서 영상에는 없다. 화면 쪽의 자세한 동작과 한계는 [`web/README.md`](web/README.md)에 있다.

### 사진 도면 등록

종이 도면을 찍은 사진을 등록하는 길이다. 등록 화면의 `사진 찍기`로 찍거나, 파일로 고른 PNG·JPG 카드에서 `사진으로 정리`를 누른다. PNG와 JPG만 받고 HEIC는 받지 않는다.

1. 서버가 사진에서 종이를 찾아 펴고, 조명을 고르게 하고, 대비를 늘린 회색 그림(정리본)을 만든다(`app/core/scan_cleanup.py`). 원본은 방향을 바로 세워 JPEG(품질 95, 메타데이터 없음)로 다시 저장해 따로 둔다.
2. 확인 창에서 원본과 정리본을 번갈아 본다. 종이 모서리 네 점이 틀렸으면 끌어서 옮기고 `모서리 적용`을 누르면 서버가 정리본을 다시 만든다. 대표 그림을 원본과 정리본 가운데 고른다(복원본을 설정했으면 복원본도, 아래 "복원본").
3. `등록 대기에 넣기`를 누르면 다른 도면과 같은 대기열로 가고, `등록 시작`을 눌러야 서버에 등록된다. 분류, OCR, 검색 색인에는 대표 그림으로 고른 쪽이 들어간다(복원본을 고르면 정리본이 들어간다).

대표 그림의 기본값은 원본이다. 합성 도면 26장을 세 단계로 바랜 사진처럼 망가뜨려 쟀을 때(사진 78장, 빠른 OCR 모드), 정답의 숫자 토큰 가운데 OCR이 읽어 낸 비율은 약한 단계에서 사진 0.777과 정리본 0.742, 중간 단계에서 0.738과 0.686이었다. 강한 단계에서만 0.036 대 0.328로 정리본이 높았다. 재기 전에 정한 규칙은 정리본이 사진보다 못 읽힌 단계에서는 정리를 기본으로 켜지 않고 묻는 것이었다. 앱은 사진이 어느 단계인지 가리지 않고 모든 사진의 기본값을 원본으로 두고 확인 창에서 고르게 했다(이 부분은 측정이 아니라 설계 선택이다). 어느 쪽을 대표 그림으로 골라도 원본 사진은 서버에 남는다.

API는 `/api/v1/scans`다(올리기, 조회, 모서리 고치기, 등록, 버리기. `app/app/api/routers/scans.py`).

### 벡터본은 앱에 넣지 않았다

정리본을 `baidu/Unlimited-SVG` 모델로 SVG로 바꾼 그림(벡터본)을 대표 그림으로 고를 수 있게 할지도 같은 측정으로 갈랐다. 재기 전에 정한 규칙 셋 가운데 둘을 넘지 못해서 2026-12-08에는 앱의 등록 경로에 넣지 않았다. 아래 표와 판정은 그때의 것 그대로다. 2026-12-09에 사람이 직접 고를 때만 쓰는 "복원본"으로 다시 들어왔다(아래 "복원본").

| 규칙(약·중 단계) | 문턱 | 잰 값(약, 중) | 결과 |
|---|---|---|---|
| 읽힌 숫자 토큰 가운데 정답에 없는 비율 | 0.02 이하 | 0.061, 0.084 | 못 넘음 |
| 정답의 숫자 토큰 가운데 읽힌 비율 | 정리본보다 0.02 넘게 낮지 않을 것 | 0.928, 0.877 (정리본 0.742, 0.686) | 통과 |
| 선 정밀도와 재현율 | 0.95 이상, 0.90 이상 | 정밀도 0.774, 0.740 / 재현율 0.799, 0.812 | 못 넘음 |

78장 가운데 5장은 벡터화가 실패했고(4장은 600초 한도, 1장은 닫히지 않은 태그) 읽힌 비율과 선 수치를 0으로 셌다. 읽힌 비율은 벡터본에서는 SVG에 적힌 글에서, 정리본에서는 OCR에서 뽑았다. 벡터본 쪽이 높았지만 틀린 값을 또렷한 글자로 적는 경우가 있었다(`SS400` → `S5400`, `Ø9 x4` → `Ø9.4`). 선 수치는 등록한 기록의 값이고, SVG 거르기의 결함을 고친 뒤 다시 잰 약 단계 값은 정밀도 0.769, 재현율 0.801이며 판정은 같다. 합성 도면을 흉내로 망가뜨린 사진으로 이 PC에서 한 번 잰 값이다. 전체 수치와 재는 규칙은 [`training/RESULTS.md`](training/RESULTS.md)의 "사진 도면 정리와 벡터화" 절에 있다.

모델을 돌리는 워커([`vectorizer/`](vectorizer/README.md))와 측정 코드(`training/evalkit/scan_runs.py`)는 저장소에 있다.

**복원본.** 워커를 설정하면 사진 도면 확인 창에 `복원본 만들기`가 나온다. 누르면 서버가 정리본을 워커에 넘겨 다시 그린 SVG(복원본)를 받고, 거르기(`app/core/svg_sanitize.py`)를 거쳐 정리본 자리로 자른 뒤, 정리본과 견준 값(한쪽에만 있는 숫자 토큰, 선 겹침의 재현율과 정밀도)을 함께 보인다(`app/core/scan_vectorize.py`). 사람이 대표 그림으로 `복원본`을 고를 때만 미리보기와 검색 뷰어에 복원본이 나온다. 그때도 분류, 글자 인식, 검색 색인, 기록은 정리본으로 만들고, 복원본의 글자와 숫자는 어디에도 들어가지 않는다. 대표 그림의 기본값은 여전히 원본이고, 복원본이 다 돼도 서버나 화면이 스스로 바꾸지 않는다. 등록 화면의 올리기 상자에는 이 길을 알리는 안내 글이 한 줄 있고, 복원 도구를 설정한 서버에서만 복원본을 말한다(`/api/v1/stats`의 `vectorizer_available`).

켜는 법: API를 띄울 때 환경 변수 `VECTORIZER_CMD`에 워커 명령 목록을 JSON 배열 글로 준다. 워커 환경은 [`vectorizer/README.md`](vectorizer/README.md)의 "다시 돌리는 명령"대로 WSL Ubuntu-24.04에 만든다. 끄려면 변수를 주지 않거나, 빈 글(`VECTORIZER_CMD=""`)이나 `[]`를 준다. 그러면 화면에 관련 버튼이 나오지 않는다. JSON 배열 글이 아닌 값을 주면 설정을 읽지 못해 서버가 뜨지 않는다.

```bash
# Git Bash
VECTORIZER_CMD='["wsl.exe", "-d", "Ubuntu-24.04", "--exec", "<WSL 홈>/cad-vectorizer/venv/bin/python", "<WSL 저장소>/01_CAD/vectorizer/vectorize.py", "--model", "<WSL 홈>/cad-vectorizer/model"]'
```

```powershell
# PowerShell
$env:VECTORIZER_CMD = '["wsl.exe", "-d", "Ubuntu-24.04", "--exec", "<WSL 홈>/cad-vectorizer/venv/bin/python", "<WSL 저장소>/01_CAD/vectorizer/vectorize.py", "--model", "<WSL 홈>/cad-vectorizer/model"]'
```

`<WSL 홈>`은 `wsl.exe -d Ubuntu-24.04 --exec sh -c 'echo $HOME'`로 읽는다. `<WSL 저장소>`는 이 저장소를 WSL에서 본 `/mnt/c/...` 경로다. Git Bash에서 API를 띄울 때는 `MSYS_NO_PATHCONV=1`을 함께 건다. 걸지 않으면 Git Bash가 환경 변수 `VECTORIZER_CMD`의 값 안에서 `<WSL 홈>`으로 시작하는 경로를 Windows 경로로 바꿔 워커가 몇 초 만에 실패한다([`vectorizer/README.md`](vectorizer/README.md)의 "다시 돌리는 명령").

서버는 한 번에 한 장씩 돌리고, 돌리기 전에 Ollama에 올라간 모델을 내리고 GPU 여유가 9,500 MiB보다 적으면 돌리지 않는다. 워커 한도는 600초다(`VECTORIZER_TIMEOUT_S`, `VECTORIZER_MIN_FREE_MIB`). 2026-12-10에 측정 사진 세 장(약·중·강)을 앱으로 돌린 결과는 [`training/RESULTS.md`](training/RESULTS.md)의 "앱 경로에서 복원본 확인" 절에 있다. 세 장 모두 측정 때와 같은 SVG를 냈고 장당 109~138초 걸렸다.

알려진 것:

- 만드는 중에는 멈출 수 없다(`취소`는 기다리는 동안에만 있다). 설계상 서버를 내려도 워커가 끝날 때까지 프로세스가 남는다(확인하지 않았다).
- 등록하지 않은 사진 카드는 그 브라우저에서만 되살아난다. 다른 기기로는 카드가 이어지지 않는다.
- 해칭(`pattern`)은 빠진다. 치수선 화살촉(`marker`)은 남는다.
- 복원본과 정리본을 견줄 때의 글자 인식은 API가 따로 띄운 워커 프로세스에서 돈다. 엔진이 GIL을 쥐고 돌아서, API 안에서 돌리면(다른 스레드로 넘겨도) 그동안 API가 답하지 못한다. 워커는 복원본을 처음 만들 때 뜨고 API가 끝나면 같이 끝나며 메모리를 900 MiB쯤 쓴다. 2026-12-10에 두 장을 만들며 잰 값으로, 견주는 구간에서 가장 늦은 답은 0.03초였다(옮기기 전에는 한 장마다 7~14초 답하지 않았다). 워커에는 한도 시간이 없어서 워커가 멈추면 뒤의 복원본도 기다린다.
- 복원본은 흰 바탕의 SVG라 어두운 테마에서도 흰 종이로 보인다. 미리보기와 검색 뷰어에서는 다른 그림처럼 조금 어둡게(밝은 회색으로) 보인다.
- 등록의 글자 인식(전체 그림과 영역)도 API가 따로 띄운 워커 프로세스에서 돈다. 기본 방식 엔진 하나를 가진 프로세스이고, 복원본을 견줄 때 쓰는 fast 엔진 워커와는 다른 프로세스다. LLM 설명은 스레드에서 기다린다. 임베딩, 색인 쓰기, 기록 저장은 전처럼 API 안에서 하고, 색인은 LLM 설명 뒤에 쓴다(기다리는 동안 색인과 기록에 그 도면이 없게). 2026-12-10에 사진을 등록하며 0.25초 쉬고 목록을 물었다. 옮기기 전에는 등록 두 번(267초, 252초) 동안 요청 하나가 등록이 끝날 때까지 답을 받지 못했다. 옮긴 뒤에는 모델이 이미 올라온 등록 둘(271초, AI 설명을 켠 366초)에서 가장 늦은 답이 0.54초와 0.36초였다. 남은 멈춤: 서버를 켠 뒤 첫 등록은 끝에서 이미지·글 임베딩 모델을 처음 올리는 동안 9.4초 답하지 못했다(두 번 재서 두 번 다. 이 모델을 처음 쓰는 검색도 같다). 워커는 처음 등록할 때 뜨고(프로세스와 엔진을 만드는 데 8~35초) API가 끝나면 같이 끝나며, 인식하는 동안 메모리를 2.1~2.8 GB 쓴다. 워커에는 한도 시간이 없다. 등록 요청의 연결이 끊겨도 서버는 등록을 끝까지 한다(30초에 끊어 확인했다). 등록 중인 스캔은 지울 수 없다(409).
- 등록이 오래 걸릴 수 있다. 복원본과 상관없이 같은 사진 두 장을 등록하는 데 82~692초가 걸린 날이 있고, 2026-12-10에 사진 다섯 장을 등록한 시간은 109~304초였다. 같은 날 단계별로 보니 시간의 대부분이 글자 인식이었다(등록 267초 가운데 253초). 같은 사진의 글자 인식이 220~547초로 흔들린 까닭은 밝히지 못했다. 워커에서 돌려서 느려진다는 근거는 없었다. 서버 없이 같은 그림을 번갈아 인식시키니 워커에서 312초와 238초, 한 프로세스 안에서 299초와 355초였다. 설계상 화면 서버는 600초가 지나면 기다리기를 그만두므로, 그보다 길면 서버에서는 등록이 끝나도 카드에 실패가 뜬다(2026-12-10에 API에 바로 보낸 등록 하나가 632초 걸렸다. 화면을 거치지 않아 카드는 확인하지 않았다).
- GPU 여유 하한(9,500 MiB)에는 API 자신이 쥔 GPU 메모리도 들어간다. API는 등록할 때 올린 모델의 메모리(2026-12-10에 잰 값은 약 6.3 GB)를 내려놓지 않는다. 그날 16,376 MiB 카드에서 잰 여유는 9,721 MiB로 하한에 가까웠다. 복원본이 "GPU 메모리가 부족합니다."로 끝나면 GPU를 쓰는 다른 프로그램을 닫거나 API를 다시 띄운다. 서버 기록에 그때의 여유와 하한이 남는다.
- 실제 카메라, 실제로 바랜 종이 도면으로는 확인하지 않았다.

### 폰 화면

화면 너비가 980px보다 좁으면 폰 배치가 된다. 화면 전환이 아래 탭 줄로 가고, 목록에서 줄을 누르면 상세 화면이 열리고, 도면 도우미가 화면을 덮는다. 980px 이상의 모양은 그대로다.

폰은 PC의 주소로 들어온다. `01_CAD/web`에서 `npm run build`와 `npm start`로 화면 서버를 띄우고 폰에서 `http://<PC의 IP>:3000`을 연다. 화면 서버가 API 요청을 백엔드(8000번)로 넘기므로 방화벽에서는 3000번만 연다. 로그인이 없어서 같은 와이파이의 누구나 도면을 등록하고 지울 수 있으니 믿을 수 있는 와이파이에서만 연다.

폰에서 `사진 찍기`를 누르면 폰의 카메라 앱이 열리고, 찍은 사진은 위와 같은 정리와 확인 창을 거친다. 화면 안에서 바로 찍는 카메라 창은 브라우저가 카메라를 내주는 주소(`localhost`나 HTTPS)에서만 뜬다. 폰은 PC 주소에 HTTP로 들어오므로 카메라 창 대신 카메라 앱이 열린다.

이 절의 폰 쪽 동작은 코드와, PC 브라우저를 폰 너비로 줄인 화면으로 확인한 것이다. 실제 폰으로는 확인하지 않았다.

## v6.0 모델 구성

| 용도 | 모델 | 비고 |
|---|---|---|
| 이미지 임베딩 | OpenCLIP ViT-L/14 (`datacomp_xl_s13b_b90k`) | 768차원. 가중치는 v5.6과 같다 |
| 텍스트 임베딩 | `Snowflake/snowflake-arctic-embed-l-v2.0` | 1024차원, 개정 고정, 질의에만 `query: `를 붙이고 512 토큰에서 자른다 |
| 리랭커 | `BAAI/bge-reranker-v2-m3` | 개정 고정. 후보 `top_k × 3`을 다시 정렬하고 `0.7 × 리랭커 + 0.3 × 하이브리드`로 섞는다 |
| 분류 | 이미지 임베딩 위 선형 헤드(`models/cls_head.npz`) | 합성 도면 9개 카테고리. 신뢰도 문턱 0.5 |
| 영역 탐지 | D-FINE S ONNX(`models/detector.onnx`, 곁 파일 `detector.json`) | 클래스 셋: `title_block`, `dimension_area`, `parts_table`. 탐지 임계값 0.889 |
| 구조 | GIN 인코더(`models/gnn_encoder.pt`) | 256차원, DXF 그래프(k-NN 8). 카테고리 라벨로 학습 |
| OCR | PaddleOCR 3.x | 기본 모드와 빠른 모드. 둘 다 CPU(`enable_mkldnn=False`) |
| 도면 분석 LLM | Ollama (Gemma 4 / Qwen3.5) | v5.6과 같다 |

채널 가중치는 이미지 0.21, 텍스트 0.60, 구조 0.19다(합성 데이터만으로 정한 대략의 규칙이다. 근거는 RESULTS.md "채널 가중치 (계획 7)"). 분류 헤드·탐지기·구조 인코더는 파일의 sha256을 읽을 때 대조하고, 어긋나면 멈춘다. 텍스트 임베딩과 리랭커는 개정을 고정해 받는다. 벡터DB는 컬렉션마다 모델 이름·개정·차원을 적어 두고, 다른 모델로 연 저장소는 `IndexModelMismatch`로 멈춘다.

앱은 YOLO 라이브러리(AGPL)를 쓰지 않는다. 설정 키와 필드 이름에 `yolo`가 남은 것은 아래 "알려진 한계"에 목록이 있다.

앱 시험은 1,050개, `training` 시험은 964개다(각각 `01_CAD/app`, `01_CAD/training`에서 `../.venv/Scripts/python -m pytest`. 2026-12-10에 돌려 모두 통과한 수다).

## 모델 두기

직접 학습한 세 모델은 저장소에 없다(`01_CAD/app/models/`의 파일은 git이 무시한다). `01_CAD/datasets/`도 git에 없고, 이 파일들은 `01_CAD/training`의 학습 절차가 `datasets/derived/` 아래에 만든 것이다. 저장소 루트에서 복사한다.

```bash
cp 01_CAD/datasets/derived/detr/dfine-s__synth_layout-r2/onnx/detector.onnx 01_CAD/datasets/derived/detr/dfine-s__synth_layout-r2/onnx/detector.json 01_CAD/app/models/
cp 01_CAD/datasets/models/cls_head/openclip-vit-l-14__synth9.npz 01_CAD/app/models/cls_head.npz
cp 01_CAD/datasets/derived/gnn/gin-cat/std-s0/gnn_encoder.pt 01_CAD/app/models/
```

복사한 뒤 `sha256sum 01_CAD/app/models/*`로 확인한다. 이 값은 `config/settings.py`의 기대값과 같고, 다르면 앱이 해당 모델을 읽지 않고 멈춘다. 파일이 있는데 읽지 못해도(라이브러리가 없거나 경로가 폴더인 경우 등) 그 예외로 멈추고, 파일이 없으면 그 기능만 끈다. API 서버는 시작할 때 파이프라인을 만들고, 모델 계약이나 색인이 맞지 않으면 그 메시지와 함께 뜨지 않는다(맞지 않는 경우는 시험으로만 봤다).

| 파일 | sha256 |
|---|---|
| `detector.onnx` | `240a53e7971ad55769f899a9e90bb236220393563abc82a6130db92e77395e9d` |
| `cls_head.npz` | `4a53a39e4698fb1f8708966e8c6bbfc6569dbea7a9f968a174a39bfcb193d4da` |
| `gnn_encoder.pt` | `351fb3d238763e18ec9597d55e99415e41b124b271e82e2afa410d7c4712dfa7` |

`detector.json`은 `detector.onnx`와 같이 두어야 한다. 앱은 이 곁 파일로 클래스 순서와 입력 계약을 대조한다. OpenCLIP, 텍스트 임베딩, 리랭커, OCR 모델은 처음 쓸 때 Hugging Face에서 받는다(`scripts/preload_models.py`가 미리 받는다).

## 색인 만들기

`01_CAD/app`으로 이동해서(`cd 01_CAD/app`) 돌린다(설정의 경로가 `./models/…`, `./data/vector_store`라서다). 지금 색인은 `synth` 2,340장 전부(train·val)와 `archive_tm` 500장이다. `archive_tm`은 train·val 3,801장 가운데 `--source-limit`이 seed 0으로 뽑은 것이다. 전부(6,141장)는 약 28시간으로 예상돼 줄였다. 실제 건수와 걸린 시간은 RESULTS.md의 "색인 (계획 7)" 절을 본다.

```bash
python scripts/build_index.py --data-root ../datasets --sources synth archive_tm --splits train val --source-limit archive_tm=500 --reset
python scripts/build_index.py --data-root ../datasets --sources synth archive_tm --splits train val --source-limit archive_tm=500 --verify
```

- `--reset`은 `records.db`와 곁 파일(`-wal`, `-shm`), `records.json`을 지우고 세 컬렉션을 비운다. `--reset` 없이 다시 돌리면 이미 넣은 행을 건너뛰고 이어서 한다. `--reset`은 매니페스트 행만 다시 넣으므로, v5.6 색인에 API로 등록해 둔 도면은 옮겨지지 않고 다시 등록해야 한다.
- `--verify`는 색인을 고치지 않고 검증만 한다. 색인을 만들 때와 같은 인자로 돌려야 같은 행과 대조한다.
- 모델을 바꾸면 저장소를 열 때 `IndexModelMismatch`가 나고, `--reset`으로 다시 만든다.
- 그 밖의 인자: `--limit N`(앞에서 N행만), `--time-only N`(출처마다 N장을 임시 저장소에서 재기만 한다), `--no-gnn`(구조 채널을 끈다).
- 색인은 빠른 OCR 모드로 만든다. API로 등록하는 도면은 기본 OCR 모드를 거친다.

## 모델과 데이터의 라이선스

쓰는 모델, 데이터, 주요 라이브러리의 라이선스와 출처는 [`NOTICE.md`](NOTICE.md)에 표로 있다. 거기 적히지 않은 것은 확인하지 못한 것이다.

| 구분 | 내용 | 라이선스 |
|---|---|---|
| 텍스트 임베딩, 리랭커, 탐지기 시작 가중치, OCR 모델 | arctic-embed-l-v2.0, bge-reranker-v2-m3, dfine-small-coco, PaddleOCR 모델 | Apache-2.0 |
| 이미지 임베딩, LLM | OpenCLIP ViT-L/14, Ollama 모델 | 확인하지 못함 |
| 분류 헤드, 구조 인코더 | 직접 학습 | 직접 만든 것 |
| 데이터 | 합성 도면(직접 생성), Archive.org 미 육군 기술 매뉴얼(퍼블릭 도메인) | `own`, `PD` |

MiSUMi, GrabCAD, NSK 자료는 쓰지 않는다. 특허 말뭉치(HUPD)는 평가에만 썼고 배포물에 없다. 리랭커의 MS MARCO 약관 문제는 닫지 못했다(NOTICE.md).

## 알려진 한계

**측정의 범위**

- 수치는 합성 데이터와 특허 글에서 나온 것이다. 실제 도면으로 잰 것이 없다.
- 분류기는 합성 9개 카테고리만 안다. 그 밖의 도면도 9개 중 하나로 답한다.
- 탐지 임계값은 실제 도면의 검증 세트 없이 정했다.
- 탐지기는 처음 보는 배치의 부품표가 약하다.
- 앱의 탐지기는 계획 4에서 채택한 가중치다. 같은 설정으로 다시 학습했을 때 결과가 유지되지 않았다(학습이 seed에 민감하다). 값은 RESULTS.md의 "탐지기 재학습 안정성 (계획 7, 2026-12-06)" 절에 있다.
- 구조 채널이 본 적 없는 유형에서 무작위 초기값보다 낫다는 것을 확인하지 못했다. 구조 채널의 수치는 합성 데이터만으로 잰 것이다.
- 합성 도면은 파일 이름과 표제란에 유형 이름이 있다. 그래서 합성 도면을 텍스트로 찾은 결과의 카테고리는 성능 근거가 아니다.

**채널 가중치와 점수**

- 채널 가중치(이미지 0.21, 구조 0.19, 텍스트 0.60)는 측정으로 맞춘 것이 아니라 한 번 정한 대략의 규칙이다. 이미지와 구조의 채널 단독 P@5 구간이 크게 겹친다([0.117, 0.843], [0.000, 0.897]). 합성 데이터만으로 잰 값이다.
- `image_weight`는 텍스트 질의 경로(`search_by_text`의 텍스트→이미지 점수)에도 쓰여서 그 경로의 이미지 비중이 0.10에서 0.21로 올랐는데, 그 경로는 다시 재지 않았다.
- 점수를 채널 수로 나누지 않는다. DXF를 질의로 줄 때 DXF가 없는 도면(`archive_tm` 전부)에는 구조 점수가 붙지 않아, 혼합 점수가 DXF 있는 도면보다 낮게 나온다.
- 유사 도면 알림은 점수를 채널 수로 나누지 않으므로 DXF 없이 등록한 도면은 점수가 0.81을 넘지 못해 문턱 0.85에 닿지 않는다(고치지 않고 후속으로 적는다).
- k-NN 동점 순서는 환경에 따라 달라질 수 있다.
- 색인 범위: `synth` 2,340장 전부와 `archive_tm` 500장이다(train·val 3,801장 가운데 `--source-limit archive_tm=500`이 seed 0으로 뽑은 것). 전부(6,141장)는 약 28시간으로 예상돼 줄였다. 실제 건수와 걸린 시간은 RESULTS.md의 "색인 (계획 7)" 절에 있다.
- 색인은 빠른 OCR 모드로 만들고, API로 등록하는 도면은 기본 OCR 모드를 거친다. 두 경로의 OCR 결과가 다를 수 있다.

**등록과 검색의 동작**

- 통합 검색과 API 등록은 한 채널이 실패해도 로그만 남기고 진행한다. 응답에는 실제로 쓴 채널이 없다.
- DXF 검색의 프로파일 재정렬(`core/dxf_reranker.py`)은 지금 아무 일도 하지 않는다. 결과는 구조 임베딩의 코사인 순서 그대로다.
- API로 등록한 도면에는 `source`·`license`가 붙지 않는다.

**사진 도면과 폰 화면**

- 실제 폰, 실제 카메라, 실제로 바랜 종이 도면 사진으로는 확인하지 않았다. 폰 배치는 PC 브라우저를 폰 너비로 줄여서 봤고, 정리본의 수치는 합성 도면을 사진처럼 망가뜨려 잰 것이다.
- 정리는 얼룩을 지우지 않는다. 얼룩은 정리본에 검은 점으로 남는다.
- 약하게, 중간으로 바랜 단계에서는 정리본에서 읽힌 숫자 비율이 사진보다 낮았다(위 "사진 도면 등록"). 까닭은 재지 않았다.
- 사진 도면도 다른 API 등록처럼 기본 OCR 모드를 거쳐서 등록이 오래 걸릴 수 있다. CPU에서 합성 도면 한 장을 읽는 데 빠른 모드 34.6초, 기본 모드 89.9초가 걸린 기록이 있다(둘 다 엔진을 만들고 모델을 올리는 시간 포함. RESULTS.md "계획 7: OCR 설치"). 사진 등록 한 건은 2026-12-10에 109~304초(다섯 번, 위 "복원본"), 그 전날 같은 사진 두 장으로 82~692초가 걸렸다. 까닭은 밝히지 못했다.
- HEIC 사진, 등록한 뒤에 대표 그림 바꾸기, 사진 여러 장을 도면 하나로 묶기는 지원하지 않는다.
- 폰으로 열 때는 로그인이 없고, 화면 서버를 거치는 기기는 요청 한도를 함께 쓴다(`web/README.md`의 "폰에서 열기").

**속도와 환경**

- 리랭커와 텍스트 임베딩 모델은 GPU 없이는 느릴 수 있다(재지 않았다).
- LLM 모델 자동 선택은 RAM에 맞춘 선호 목록(Gemma 4 · Qwen3.5)에서 Ollama에 설치된 것을 고른다. 꼬리표가 붙은 설치 이름(예 `qwen3.5:9b-q4_K_M`)도 알아보고, 여럿이면 이름이 가장 짧은 것(길이가 같으면 이름순)을 쓴다. 꼬리표의 뜻은 따지지 않는 어림 규칙이고, `qwen3.5:latest`나 `hf.co/…`로 시작하는 이름은 알아보지 못한다. 선호 목록의 모델이 하나도 설치돼 있지 않거나 Ollama에 닿지 못하면 선호 목록의 맨 끝 이름을 돌려주고, 그 모델이 받아져 있지 않으면 LLM 분석이 실패한다. 그때는 그 모델을 받거나 환경 변수 `OLLAMA_MODEL=<설치된 이름>`으로 정한다.
- 스트리밍 LLM 호출(`POST /drawings/analyze/stream`)은 Ollama의 `response` 토큰만 내보내고 `thinking` 토큰은 버린다. 그래서 요청에 `think: false`를 넣어 생각을 끈다. 끄기 전에는 이 PC의 `qwen3.5:9b-q4_K_M`(컨텍스트 4096)이 도면 설명 요청 하나에서 생각 글 5,169자, 본문 0자, 종료 사유 `length`를 냈다. 생각을 끌 수 없는 모델은 가장 낮은 단계로 생각하므로(Ollama 문서) 본문이 다시 빌 수 있다. 비스트리밍 호출(등록할 때의 AI 설명, 분류, 질문 답, 메타데이터)도 2026-12-10부터 생각을 끄고, 본문 없이 생각 글만 온 응답은 `[오류]`로 시작하는 글로 바꿔 돌려준다. 그 전에는 본문이 비면 생각 글을 답으로 돌려줬다. 등록의 설명 요청 하나(글만 보내는 방식)를 다섯 번 보내니 다섯 번 모두 컨텍스트 한도(`length`)에서 멈췄고, 두 번은 본문이 0자라 생각 글(14,116자, 15,049자)이 설명이 됐으며 세 번은 본문이 687~2,303자에서 끊겼다. 생각을 끄고 같은 요청을 다섯 번 보내니 모두 `stop`으로 끝났고 본문은 5,828~7,971자였다.
- OCR은 CPU에서 돈다. 이 PC의 실측으로 빠른 모드가 장당 약 11~18초였다. `enable_mkldnn=False`라 oneDNN을 쓸 때보다 느릴 수 있다. 이 PC의 paddlepaddle 3.3.1 CPU 빌드가 oneDNN 실행기에서 `predict`를 낼 때 `NotImplementedError`로 죽어서 껐다.
- GPU판 paddle은 설치해 봤으나 Windows Smart App Control이 그 빌드의 `libpaddle.pyd`를 막아 쓰지 못했다. 우회하지 않고 CPU판으로 되돌렸다.
- 빠른 OCR 모드는 `lang`이 무엇이든 한국어 인식 모델(`korean_PP-OCRv5_mobile_rec`)과 `PP-OCRv5_mobile_det`를 쓴다.
- 설치: `paddlex`가 `PyYAML==6.0.2`를 요구해 PyYAML이 6.0.2다. `pip check`가 `kubernetes … requires PyYAML>=6.0.3` 한 줄을 낸다(chromadb의 전이 의존성이고 앱은 영향받지 않는다).
- Docker: `docker-compose.yml`은 옛 모델 경로(`yolo_cls_v2_best.pt`, `yolo_det_best.pt`)와 옛 채널 가중치(`GNN_WEIGHT=0.3`, `IMAGE_WEIGHT=0.1`, `TEXT_WEIGHT=0.6`)를, `Dockerfile`은 같은 두 경로를 환경 변수로 정해 v6 기본값을 덮었다. 2026-12-11에 고쳤다. 두 경로 변수는 v6 파일(`/app/models/cls_head.npz`, `/app/models/detector.onnx`)을 가리키고, 채널 가중치는 컴포즈에서 빼 `config/settings.py`의 기본값을 쓴다. 파일을 읽어 설정의 기본값과 대조하고 `docker compose config`로 문법을 본 것이다. 이미지를 빌드하거나 컨테이너를 띄워 확인하지는 않았다.
- Docker로 띄울 때 알아 둘 것(코드를 읽은 것이고 실행으로 확인하지 않았다). 직접 학습한 세 모델과 `detector.json`은 빌드 전에 `01_CAD/app/models/`에 두어야 이미지에 들어간다(위 "모델 두기"). 컴포즈가 띄우는 것은 API와 Streamlit(Legacy), Ollama이고, React 프론트(`web/`)와 복원본 워커는 들어 있지 않다. 컴포즈는 GPU를 컨테이너에 넘기지 않는다. Ollama 컨테이너는 새 볼륨에서 모델 없이 뜨므로 `docker compose exec ollama ollama pull qwen3.5:9b`로 받아야 LLM 분석이 된다. 빌드 때 `scripts/preload_models.py`가 받는 모델은 root의 캐시에 들어가는데 앱은 `appuser`로 돌아서, 컨테이너가 처음 쓸 때 다시 받는다. 옛 이미지로 쓰던 `cad-vision-data` 볼륨에 도면이 남아 있으면 색인의 모델이 설정과 달라 API가 `IndexModelMismatch`로 뜨지 않는다. `./docker-start.sh --reset`이 그 볼륨을 지우고, 그 안의 도면과 기록도 같이 지워진다. `01_CAD/app/`에는 `.dockerignore`가 없어 `COPY . .`가 그 아래의 파일을 모두 이미지에 넣는다(`data/`와, 있다면 `.env`도). 이미지에 들어간 `.env`는 컨테이너에서도 설정으로 읽힌다.

**이름에 `yolo`가 남은 것** (v6에는 YOLO 모델이 없다. 이름은 바꾸지 않았다)

- 설정 키: `yolo_cls_model_path`, `yolo_cls_confidence_threshold`, `yolo_cls_enabled`, `yolo_cls_device`, `yolo_cls_sha256`, `yolo_det_model_path`, `yolo_det_confidence_threshold`, `yolo_det_enabled`, `yolo_det_device`, `yolo_det_iou_threshold`, `yolo_det_sha256`.
- 도면 기록 필드: `DrawingRecord.yolo_confidence`, `yolo_needs_review`, `yolo_top_k` 등 `yolo_`로 시작하는 필드.
- 통계 응답의 `yolo_classifier`, `yolo_detector`.

스크립트별 후속 목록(옛 말뭉치 경로나 옛 모델 파일을 가리키는 스크립트)은 [`app/README.md`](app/README.md)의 "후속"에 있다.

## Overview

| 항목 | 내용 |
|------|------|
| **데이터** | 합성 도면(직접 생성)과 Archive.org 미 육군 기술 매뉴얼(퍼블릭 도메인). 매니페스트 9,595행 (RESULTS.md) |
| **분류** | OpenCLIP 임베딩 위 선형 헤드 — 합성 9개 카테고리 |
| **검색** | 3채널 하이브리드: OpenCLIP(0.21) + arctic-embed(0.60) + GNN(0.19), bge-reranker-v2-m3 재정렬 |
| **GNN** | GIN 구조 검색 — DXF 그래프 임베딩 256차원 |
| **벡터DB** | ChromaDB 3채널 (image / text / gnn), 모델 메타데이터 검사 |
| **탐지** | D-FINE S ONNX — 표제란, 치수 영역, 부품표 |
| **분석** | Ollama Gemma 4 / Qwen3.5 (RAM+설치 모델 자동 선택. 꼬리표가 붙은 설치 이름은 어림 규칙으로 알아본다, "알려진 한계" 참조. 수동 전환 가능) |
| **Backend** | FastAPI REST API (9개 라우터, 42개 엔드포인트, 버전 6.0) |
| **사진 도면** | 사진을 펴고 조명을 고른 정리본을 만들어 확인 창을 거쳐 등록(PNG·JPG). 대표 그림의 기본값은 원본. 워커를 설정하면 Unlimited-SVG가 다시 그린 복원본을 사람이 골라 대표 그림으로 쓸 수 있음(색인은 정리본, 측정 문턱은 못 넘음) |
| **Frontend** | React (Next.js 16 + Tailwind v4, 980px 아래 폰 배치) + Streamlit (Legacy) |
| **배포** | Docker Compose (app + ollama, ChromaDB 임베디드). 모델 경로를 v6 파일로 바꾸고 옛 채널 가중치를 뺐음. 빌드와 실행은 확인하지 않음("알려진 한계" 참조) |
| **테스트** | 앱 1,050개, `training` 964개 |

## Architecture

```
                        ┌─────────────────────────────────┐
                        │         CAD Vision v6.0          │
                        └─────────────┬───────────────────┘
                                      │
        ┌─────────────┬───────────────┼───────────────┬─────────────┐
        ▼             ▼               ▼               ▼             ▼
  선형 헤드      OpenCLIP        PaddleOCR       GNN (GIN)    D-FINE S
  (9 cat)     ViT-L/14 768d    텍스트 추출    DXF→Graph→256d   영역 탐지
        │             │               │               │             │
        └─────────────┴───────┬───────┴───────────────┘             │
                              ▼                                     │
                    ChromaDB 3채널 벡터 DB                           │
                  (image + text + gnn)                              │
                              │                                     │
                              ▼                                     │
                   Reranker (Cross-Encoder)                         │
                              │                                     │
                              ▼                                     ▼
              Ollama Gemma4/Qwen3.5 LLM  ◄──────── 컨텍스트 주입
              (스트리밍 응답, 언어 선택)     (분류/OCR/탐지 결과)
                              │
              ┌───────────────┼───────────────┐
              ▼               ▼               ▼
        React (Next.js)  Streamlit UI    FastAPI REST
        :3000            :8501           :8000/docs
```

## v5.5~v5.6 New Features

> v5.6까지의 기록이다. 모델 구성은 위 "v6.0 모델 구성"이 기준이다.

### v5.6: AI Language + IGES
- **AI 응답 언어 선택**: Settings에서 English / 한국어 / Both 전환
- **IGES 2D 와이어프레임 감지**: 3D 변환 불가 시 명확한 안내 메시지
- **IGES → STL 변환 개선**: BRepMesh + CadQuery exportStl fallback

### v5.5: React Frontend + Dark/Light Mode
- **React 프론트엔드**: Next.js 16 + React 19 + Tailwind v4 (7페이지)
- **다크/라이트 모드**: next-themes + CSS 변수, Settings에서 전환
- **3D 뷰어**: react-three-fiber (STL/STEP/IGES), 줌 +/- 버튼
- **LLM 모델 수동 선택**: Settings에서 Gemma 4 / Qwen3.5 전환
- **카테고리 드롭다운**: Tools에서 카테고리→도면 캐스케이딩 선택
- **DXF Diff 상세 결과**: 일치율 %, 해석 가이드, 레이어/요약 표시

### v5.4: Core Architecture Integration
- **6개 통합 엔진**: CAD Router, Unified Search, VLM Orchestrator, Comparison Engine, Universal Renderer, Models
- **Multi-CAD 포맷**: DWG(ODA), STEP(CadQuery), IGES(OCP), STL(numpy-stl)
- **UI/UX 리디자인**: Engineering Terminal 다크 테마

### v5.0~v5.3: REST API + Docker
- **FastAPI**: 25+ REST 엔드포인트, SSE 스트리밍, Rate Limiting
- **Docker Compose**: 2-서비스 배포 (app·ollama)
- **DXF Reranker**: 구조 검색 후처리 리랭킹
- **한/영 동의어 사전**: 140+ 기계부품 동의어

## Project Structure

```
01_CAD/
├── app/                        # 메인 애플리케이션
│   ├── app/                    # Streamlit UI + FastAPI
│   │   ├── streamlit_app.py    # Streamlit 풀스택 UI (Legacy)
│   │   └── api/                # FastAPI REST API
│   │       ├── routers/        # 9개 라우터
│   │       └── schemas.py      # Pydantic 스키마
│   ├── config/settings.py      # 전역 설정 (Gemma4/Qwen3.5 자동선택)
│   ├── core/                   # 핵심 엔진 (20+ 모듈)
│   ├── scripts/                # 유틸리티 스크립트
│   ├── tests/                  # 앱 테스트 1,050개
│   ├── docs/                   # 가이드 문서
│   ├── CHANGELOG.md            # v4.0 → v6.0 전체 변경 이력
│   └── README.md               # 상세 README
├── web/                        # React 프론트엔드 (v5.5+)
│   ├── src/app/                # Next.js 16 App Router (6페이지)
│   ├── src/components/         # UI 컴포넌트 (20+)
│   └── src/lib/                # API 클라이언트, 타입
├── training/                   # 학습·평가 파이프라인 (RESULTS.md, evalkit, baseline)
├── vectorizer/                 # 사진 도면 복원본(SVG) 워커 (측정 코드와, VECTORIZER_CMD를 준 API가 부름)
├── NOTICE.md                   # 모델·데이터·라이브러리 라이선스와 출처
└── data/                       # 카테고리 매핑 메타데이터
```

## Key Results

v5.6의 모델 성능 수치(분류 정확도, GNN 재현율, 탐지 mAP 등)는 지웠다. 그때의 데이터와 가중치가 없어 다시 낼 수 없고 v6 수치와 견줄 수 없다. v6의 측정값과 근거는 [`training/RESULTS.md`](training/RESULTS.md)에 있다(합성 데이터와 특허 글로 잰 값이다. 위 "알려진 한계" 참조).

## Tech Stack

| 영역 | 기술 |
|------|------|
| Language | Python 3.11 + TypeScript 5 |
| Deep Learning | PyTorch, OpenCLIP ViT-L/14, snowflake-arctic-embed-l-v2.0, D-FINE S (ONNX Runtime) |
| GNN | PyTorch Geometric, GIN (Graph Isomorphism Network) |
| Vector DB | ChromaDB (3-channel: image/text/gnn) |
| OCR | PaddleOCR 3.x |
| LLM | Ollama + Gemma 4 / Qwen3.5 (auto/manual selection) |
| Reranker | Cross-encoder (BAAI/bge-reranker-v2-m3) |
| Backend | FastAPI (9 routers, 42 endpoints) |
| Frontend (New) | Next.js 16 + React 19 + Tailwind v4 + Three.js |
| Frontend (Legacy) | Streamlit (Engineering Terminal theme) |
| Deploy | Docker Compose (2 services: app, ollama) |
| Testing | pytest (앱 1,050개, training 964개) |

## Quick Start

```bash
# 1. 백엔드 (FastAPI)
cd app
pip install -r requirements.txt
python run_api.py --port 8000

# 2. React 프론트엔드 (v5.5+)
cd web
npm install
npm run dev    # → http://localhost:3000

# 3. Streamlit (Legacy)
cd app
streamlit run app/streamlit_app.py --server.port 8501

# Docker
cd app
./docker-start.sh            # 빌드 + 시작
./docker-start.sh --down     # 종료
```

## Documentation

- [`app/README.md`](app/README.md) — 메인 앱 상세 README (v6.0)
- [`NOTICE.md`](NOTICE.md) — 모델·데이터·라이브러리 라이선스와 출처
- [`training/RESULTS.md`](training/RESULTS.md) — 측정값과 결정 근거
- [`app/CHANGELOG.md`](app/CHANGELOG.md) — 전체 변경 이력 (v4.0 → v6.0)
- [`app/docs/GUIDE_DEVELOPER.md`](app/docs/GUIDE_DEVELOPER.md) — 개발자 가이드
- [`app/docs/GUIDE_USER.md`](app/docs/GUIDE_USER.md) — 사용자 가이드
- [`web/README.md`](web/README.md) — React 프론트엔드 가이드 (폰 배치, 폰에서 열기, 사진 도면 화면의 한계)
- [`vectorizer/README.md`](vectorizer/README.md) — 사진 도면 벡터화 워커 (읽은 모델 코드, 라이선스, 측정에서 본 것)
- [`training/PROJECT_GUIDE.md`](training/PROJECT_GUIDE.md) — 학습 파이프라인 가이드

## Note

> 이미지 데이터, 모델 가중치(`.onnx`, `.npz`, `.pt`), 벡터DB는 저작권 및 용량 문제로 포함되지 않습니다.
> 모델과 데이터는 별도 준비가 필요합니다.

---

**v6.0** | 2026-12-06
