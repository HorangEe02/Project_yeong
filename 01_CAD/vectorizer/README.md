# vectorizer: 사진 도면 벡터화 작업자

baidu/Unlimited-SVG 모델로 도면 그림을 SVG로 다시 그리는 명령줄 도구다. 부르는 쪽은 둘이다. 측정 코드(`01_CAD/training/evalkit/scan_runs.py`)와, 설정 `VECTORIZER_CMD`를 준 앱(FastAPI)이다. 앱은 사진 도면 확인 창의 `복원본 만들기`를 누를 때만 이 워커를 한 장씩 부른다(`01_CAD/app/core/scan_vectorize.py`). 다시 그린 그림(복원본)은 사람이 고를 때만 대표 그림이 되고, 색인과 기록은 정리본으로 만든다. 측정에서 벡터본이 문턱을 넘지 못한 판정(`01_CAD/training/RESULTS.md`의 "사진 도면 정리와 벡터화" 절)은 그대로이고, 앱에서 확인한 결과는 같은 파일의 "앱 경로에서 복원본 확인" 절에 있다. 두 쪽 모두 앱 폴더의 호출 모듈(`01_CAD/app/core/vectorizer_client.py`)을 거쳐 이 폴더의 `vectorize.py`를 하위 프로세스로 부르고 `result.json`만 읽는다. 모델은 WSL Ubuntu-24.04의 별도 가상환경(`<WSL 홈>/cad-vectorizer/venv`)에서만 돈다. 아래의 "호출 모듈"은 그 파일을, "거르기"는 `01_CAD/app/core/svg_sanitize.py`를 뜻한다. `vectorize.py`는 모델 없이 도는 부분(`extract_svg`, `render_allowed`)만 모듈 최상위에 두고, torch·transformers·huggingface_hub·resvg는 쓰는 함수 안에서 불러온다(시험이 모델 없이 돈다).

| 파일 | 하는 일 |
|---|---|
| `vectorize.py` | `--download`, `--image`, `--render` 세 모드 |
| `easydict.py` | 모델 코드가 부르는 `EasyDict`를 대신하는 작은 모듈(아래 라이선스 절) |
| `test_vectorize.py` | 시험 7개(순수 함수 5개, `--size` 범위 1개, `easydict.py` 1개) |
| `requirements.txt` | 모델 카드(고정 개정)에 적힌 목록에서 easydict를 빼고 그리기용 resvg-py를 더한 것 |
| `.gitignore` | `.venv/`, `model/` |

## 고정 개정과 읽은 코드

모델 개정은 `b639846504cd82058351bd2db65da17c4a848b6c`로 고정한다(`vectorize.py`의 `REVISION`). 그 개정의 파이썬 파일은 다섯이고, 가중치를 받은 뒤에도 늘지 않았다. 다섯 파일을 처음부터 끝까지 읽었고(약 4,590줄), 위험한 꼴은 검색으로 한 번 더 확인했다. 파일을 읽는 동안 실행하거나 import하지 않았다. 줄 수는 받은 사본의 줄을 센 값이다.

| 파일 | 줄 수 | 하는 일 | 바깥 접속 | 파일 쓰기 | 하위 프로세스·`eval`·`exec` | 메모 |
|---|---|---|---|---|---|---|
| `configuration_deepseek_v2.py` | 210 | `DeepseekV2Config` 설정 클래스 | 없음 | 없음 | 없음 | sha256 앞 8자리 6ab21f29. 최상위에서는 logger 생성과 빈 dict 하나만 만든다 |
| `conversation.py` | 280 | 프롬프트 틀(FastChat 기반) | 없음 | 없음 | 없음 | sha256 앞 8자리 ec7b6ce8. import 때 전역 dict에 틀 4개를 등록한다 |
| `deepencoder.py` | 1057 | SAM ViT-B와 CLIP-L 비전 인코더, 프로젝터 | 없음 | 없음 | `torch.load`(1049)와 `torch.compile`(1017)이 있으나 둘 다 불리지 않는다. `eval`·`exec` 없음 | sha256 앞 8자리 0ae2fb6d. 12줄에서 `from easydict import EasyDict`를 부른다. import 때 `@torch.jit.script`로 `quick_gelu`를 컴파일한다(로컬) |
| `modeling_deepseekv2.py` | 2006 | DeepSeek-V2 MoE 언어 모델 | 없음 | 없음(`torch.save`는 주석) | 없음 | sha256 앞 8자리 fb290a75. import 때 transformers의 전역 목록에 하나를 덧붙인다. `flash_attn`은 깔려 있을 때만 import한다 |
| `modeling_unlimitedsvg.py` | 1037 | 그림 전처리, 모델, `infer` | 없음(`requests`는 import만 하고 쓰지 않는다) | `output_path` 아래만 | **`eval(` 7곳**, 모두 `save_results=True`일 때만. 하위 프로세스·`exec` 없음 | sha256 앞 8자리 70441ac5. `.cuda()` 고정. `infer`가 프로세스 전체의 torch 초기화를 끈다 |
| `config.json` | 120 | 모델 설정 | 다른 저장소를 가리키는 값 없음 | — | — | `auto_map`은 이 저장소의 `modeling_unlimitedsvg`만 가리킨다 |
| `configuration.json` | 1 | ModelScope용 메타데이터 | `"allow_remote": true`가 적혀 있다. transformers가 이 파일을 읽는지는 확인 못 함. 다른 저장소 주소는 없다 | — | — | |
| `processor_config.json` | 28 | 전처리 값 | 없음 | — | — | 저장소에 없는 `DeepseekVLV2Processor`를 가리킨다 |
| `LICENSE` | 20 | MIT, Copyright (c) 2026 Baidu | — | — | — | sha256 앞 8자리 574897fb |

요약은 다음과 같다.

| 항목 | 본 것 |
|---|---|
| 모델 출력을 실행하는 코드 | `modeling_unlimitedsvg.py`의 `eval(` 7곳(65, 1000, 1002, 1005, 1013, 1014, 1029)이 모델이 쓴 글을 실행한다. 전부 `save_results=True` 블록(970줄부터) 안에 있다. |
| 우리 호출이 거기에 닿는지 | 닿지 않는다. 우리는 `eval_mode=True, save_results=False`를 이름 붙여 넘기고, `save_results=True`는 어디서도 쓰지 않는다. `eval_mode=True`이고 프롬프트에 `<image>`가 있으면 957줄에서 문자열을 돌려주고 끝난다. |
| 바깥 접속 | 없음. `requests`는 6줄에서 import만 하고 쓰지 않는다. |
| 하위 프로세스, `exec`, pickle 읽기 | 없음. 가중치는 safetensors다. |
| 파일 쓰기 | `infer`는 부를 때마다 `output_path`와 `output_path/images` 폴더를 만든다. 파일은 `save_results=True`일 때만 쓰므로 우리 호출에서는 빈 폴더만 생긴다. |
| 그 밖 | `.cuda()`가 고정돼 CPU로는 못 돈다. forward마다 `BASE:` 모양을 표준 출력에 찍는다. `infer`가 프로세스 전체의 Linear·LayerNorm 초기화를 끈다(워커는 따로 도는 프로세스라 부른 쪽에 영향 없음). 이 코드는 transformers 4.46.3에서 돈다. |

## 라이선스

| 대상 | 라이선스 | 근거 |
|---|---|---|
| baidu/Unlimited-SVG (모델 저장소) | MIT, Copyright (c) 2026 Baidu | 저장소의 `LICENSE` 글 |
| 바탕 모델 deepseek-ai/DeepSeek-OCR | MIT | 2026-12-08에 공개 모델 페이지의 카드 메타데이터(`License: mit`)만 읽었다. 카드 글에는 그 밖의 설명이 없고, LICENSE 파일은 페이지에서 확인하지 못했다. Unlimited-SVG 카드도 메타데이터는 `License: mit`이고 개요에 "Built on DeepSeek-OCR."라고 적혀 있다 |
| resvg-py 0.5.0 | MIT (Copyright 2024 baseplate-admin) | 설치된 패키지의 LICENSE 글 |
| resvg-py가 묶은 그리기 엔진 resvg·usvg 0.48.1 | Apache-2.0 OR MIT | 패키지에 든 SBOM(구성 목록). tiny-skia 0.12.0은 BSD-3-Clause, fontdb 0.24.0은 MIT. SBOM의 부품은 74개(이름으로는 72개)이고 GPL 계열 표기는 없다. HTTP·TLS·소켓 클라이언트 이름(`reqwest`, `ureq`, `hyper`, `curl`, `isahc`, `attohttpc`, `rustls`, `native-tls`, `openssl`, `socket2`, `tokio`, `mio`)도 없다 |
| torch 2.6.0, torchvision 0.21.0 | BSD-3-Clause, BSD | 설치된 패키지 메타데이터 |
| transformers 4.46.3, accelerate 1.16.0, huggingface_hub 0.36.0, requests 2.34.2 | Apache 계열(Apache 2.0, Apache, Apache, Apache-2.0로 표기) | 설치된 패키지 메타데이터 |
| tokenizers 0.20.3, safetensors 0.8.0 | Apache 계열 | 설치된 패키지의 분류 항목 |
| pillow 13.0.0 | MIT-CMU | 설치된 패키지 메타데이터 |
| einops 0.8.2 | MIT | 설치된 패키지 메타데이터 |
| addict 2.4.0 | 메타데이터의 License는 UNKNOWN, 분류 항목은 MIT | 설치된 패키지 메타데이터 |
| easydict | 설치하지 않음 | 모델 카드가 1.14를 고정하는데 그 패키지 메타데이터의 라이선스는 LGPL-3.0-only다. 이 계획의 전역 제약(LGPL이면 설치하지 않고 묻는다)에 따라 사용자에게 물었고, 2026-12-08에 "대체 모듈로 바꾸기"로 정했다. 이 폴더의 `easydict.py`(처음부터 새로 쓴 `EasyDict(dict)`, `deepencoder.py`가 쓰는 만큼만)를 쓴다. 워커 환경에서 PyPI easydict 1.14를 지운 뒤 `importlib.util.find_spec("easydict")`는 다른 폴더에서 `None`이었고 이 폴더에서는 로컬 파일로 풀렸다 |

## 생성 설정(쓴 그대로)

| 항목 | 값 |
|---|---|
| 프롬프트 | `<image> SVG:` |
| `base_size`, `image_size` | 2048, 2048 |
| `crop_mode`, `eval_mode`, `save_results` | False, True, False |
| 입력 그림 | 이 도구는 받은 그대로 넘긴다. 채우는 일은 부르는 쪽이 한다: `ImageOps.pad(그림, (2048, 2048), method=Image.Resampling.BICUBIC, color=(127, 127, 127))`, 맞춤은 기본값인 가운데(0.5, 0.5). 카드는 그 앞에 `exif_transpose`와 투명 바탕을 흰색으로 펴는 단계를 둔다. |
| 불러오기 | `AutoModel.from_pretrained(..., trust_remote_code=True, use_safetensors=True, torch_dtype=torch.bfloat16, attn_implementation="eager", local_files_only=True).eval().cuda()`. 가중치 파일이 하나이고 safetensors 메타데이터가 `None`이면 카드대로 `low_cpu_mem_usage=False`와 `state_dict=load_file(...)`을 준다(이번 가중치가 그 경우). |
| 온도 0, 최대 3만 토큰 | `infer`는 안에서 `self.generate(temperature=0.0, max_new_tokens=8192, no_repeat_ngram_size=35, ...)`를 부르고 인자로 바꿀 수 없다. 카드대로 `model.generate`를 감싼 함수를 인스턴스에 대입해 `temperature`를 빼고 `max_new_tokens=30000, no_repeat_ngram_size=0, do_sample=False, repetition_penalty=1`로 덮어쓴다. 모델 파일은 고치지 않았다. |
| `infer`가 돌려주는 것 | 위 조건에서는 문자열(모델의 원문). `output_path`에는 폴더만 만든다. |
| 출력 토큰 수 | `infer`가 주지 않아 토크나이저로 원문을 다시 센다(`add_special_tokens=False`). |
| 오프라인 | `--image` 모드는 `transformers`를 부르기 전에 `HF_HUB_OFFLINE=1`을 걸고 `local_files_only=True`를 준다. `snapshot_download`에는 `token=False`를 준다. |

## 관문 0: 숫자

환경은 RTX 4090 Laptop GPU(16,376 MiB), WSL Ubuntu-24.04, WSL 메모리 15 GB다. 세 장은 한 장씩 새 프로세스로, 앱 서버 없이 돌렸다. 시작 전 GPU는 26 MiB만 쓰고 있었다(남의 작업 없음). 입력은 카드 방식으로 2048×2048로 채운 그림이다. 아래 숫자는 PyPI easydict 1.14가 아직 설치돼 있을 때 잰 것이다. 로컬 `easydict.py`로 바꾸고 PyPI 패키지를 지운 뒤 같은 입력의 `valve_body_00002`를 앱 서버 없이 다시 돌리니 끝 코드 0, 닫힘, 전체 153 s, 올리는 시간 90.33 s, 생성 시간 51.51 s, 출력 토큰 1557, peak_vram 13502 / peak_alloc 12972 MiB, nvidia-smi 최대 13,825 MiB였고, `vector.raw.svg`(sha256 앞 8자리 `b0e51921`)와 `raw.txt`가 처음 실행의 파일과 바이트까지 같았다.

| 장 | 끝 코드 | 닫힘 | 올리는 시간(s) | 생성 시간(s) | 출력 토큰 | peak_vram / peak_alloc(MiB) | nvidia-smi 최대(MiB) | SVG(B) | `<text>` 수 |
|---|---|---|---|---|---|---|---|---|---|
| shaft_00007 | 0 | 예 | 75.23 | 49.0 | 1272 | 13500 / 12972 | 13823 | 4139 | 27 |
| valve_body_00002 | 0 | 예 | 65.21 | 58.68 | 1557 | 13502 / 12972 | 13825 | 5095 | 34 |
| a2_br_grid_00006 | 0 | 예 | 99.12 | 64.46 | 1326 | 13500 / 12972 | 13823 | 4345 | 24 |

통과 조건 측정(승인 F)은 `valve_body_00002` 한 장(A3)을 10분 안에 닫힌 SVG로 끝내는 것이다. Ollama에 올라온 모델은 없었다. 두 번 쟀고 둘 다 끝 코드 0, 닫힘이고, SVG 바이트는 서버 없는 실행과 같았다.

| 상태 | 전체 시간(s) | 올리는 시간(s) | 생성 시간(s) | 출력 토큰 | nvidia-smi 최대(MiB) |
|---|---|---|---|---|---|
| (가) 앱 서버를 막 띄운 직후(서버의 GPU 사용 없음, 26 MiB) | 133 | 69.77 | 54.78 | 1557 | 13,825 |
| (나) 서버가 GPU 모델을 올린 상태(검색 한 번 뒤 6,585 MiB) | 160 | 82.3 | 66.89 | 1557 | 15,946 / 16,376 |

판정은 통과다. 기록한 한계는 둘이다.
- (나)에서 워커 자체 최대(13,502 MiB)와 서버 몫(6,585 MiB)의 합은 전용 메모리보다 크다. 전용 메모리는 15.9 GB에서 멈췄고 실행은 끝났다. 일부가 공유 메모리로 넘어간 것으로 보이며, 확인한 것은 숫자뿐이고 드라이버 동작은 추정이다. 생성 시간은 54.8~58.7초에서 66.9초로 늘었다.
- 검색 한 번으로 올라온 모델(텍스트 임베더, CLIP, 재순위기)만 쟀다. 등록 경로나 LLM이 올라온 상태는 재지 않았다.

## 관문 1: 본 측정에서 본 것

2026-12-08에 합성 도면 26장을 세 단계로 망가뜨린 사진 78장을 이 워커로 한 장씩 돌렸다. 부른 쪽은 `01_CAD/training`의 `python -m evalkit.scan_runs --step vectorize --out ../datasets/derived/scanbench --levels mild,medium,strong --per-family 2 --recipe gray --worker-cmd '[...]'`이고 워커 명령은 아래 "다시 돌리는 명령"의 목록이다. 수치와 판정은 `01_CAD/training/RESULTS.md`의 "사진 도면 정리와 벡터화" 절에 있다.

- 78장 가운데 73장이 닫힌 SVG로 끝났다. 올리는 시간 24~173초(중앙값 69), 생성 28~72초(중앙값 43), 출력 1,058~2,167 토큰(중앙값 1,436), peak_vram 13,500~13,502 MiB, nvidia-smi 최대 13,825 MiB다. 시간 초과를 빼면 장당 133초다(거르기, 그리기, 벡터본 OCR 포함).
- 1장은 모델이 `<g>` 하나를 닫지 않은 SVG를 내서 거르기가 거절했다. 워커는 끝 코드 0으로 끝난다. 닫는 `</svg>`가 있으면 `closed`가 참이고 XML이 맞는지는 워커가 보지 않는다.
- 4장은 600초 한도에 걸렸다(끝 코드 3, `error`가 `timeout`). 그 구간에 GPU의 다른 작업은 없었다. 네 장을 같은 입력으로 다시 돌려 봤다(판정에 넣지 않는다). 강 단계 3장은 600초 한도에서 다시 시간 초과였다. 그 가운데 마지막 장(`valve_00006`)을 돌릴 때는 시작 7분 뒤부터 다른 프로세스가 GPU 0.6~1.3 GB를 썼고, 그때는 정상 장의 최대 시간(올리기 173초, 생성 72초)을 이미 넘긴 뒤였다. 중 단계 1장(`gear_00002`)은 600초로는 다시 돌리지 않고 한도를 1,800초로 늘려서만 돌렸다. 생성 1,073초에 3만 토큰 상한에 닿았고 닫히지 않았다(`no closed svg`, 끝 코드 2). 출력은 같은 `<use .../>` 한 줄을 683번 되풀이한다. 카드의 생성 설정(`no_repeat_ngram_size=0`, `repetition_penalty=1`)에는 반복을 끊는 장치가 없다. 설정은 바꾸지 않았다.
- 남은 74장의 루트 태그는 모두 1024×1024에 `viewBox="0 0 1024 1024"`다. 속성 순서는 두 가지로 나온다(`width height viewBox` 60장, `viewBox width height` 14장).
- 본 측정 때의 거르기는 견본 안에서 다시 `<use>`를 쓰는 참조를 풀지 않고 지웠다. 기어 3장(약 `gear_00002`, `gear_00004`, 강 `gear_00004`)의 거른 그림에서 기어 이가 빠졌다. 브랜치 전체 검토에서 찾아 고쳤다. 남겨 둔 `vector.raw.svg`를 고친 거르기로 다시 걸러 그리면 세 장 모두 거르기 전 그림과 같아진다. `RESULTS.md`의 등록한 수치는 고치기 전 거르기로 잰 값이고, 다시 걸러 잰 값은 그 절의 "고친 뒤" 덧붙임에 있다.
- 측정 때의 거르기는 `marker`와 `pattern`을 받지 않았다. 성공한 73장 가운데 28장(중 7, 강 21)이 치수선 화살촉을 `marker-start`·`marker-end`로 그리고, 그 가운데 1장(강 `bracket_mount_00028`)은 단면 해칭을 `pattern`으로 칠한다. 그때 거른 그림에는 화살촉과 해칭이 없었다. 거르기 전 그림과 다른 화소는 화살촉만 빠진 27장에서 장마다 84~366개, 해칭까지 빠진 1장에서 13,843개다(2048 정사각 그림, 밝기 차 32 초과로 셈). 약 단계에는 `marker`를 쓰는 장이 없다. 지금의 거르기는 `marker`와 그 참조(`marker-start`·`marker-mid`·`marker-end`)를 받아 화살촉이 남고, `pattern`은 여전히 받지 않아 해칭은 빠진다. 측정 수치는 받기 전 거르기로 잰 값 그대로다.

## 출력 모양

- 세 장 모두 루트 태그가 `<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">`이다. 입력은 2048×2048인데 출력 틀은 1024 정사각이다(입력 틀의 절반).
- `<text>`의 글은 문자열로 나온다(가장 긴 것이 17자, 한 글자짜리는 풍선 번호).
- 좌표 틀 확인: 벡터본을 2048로 그려 입력과 겹쳐 봤다(여백을 뺀 300~1747행). 판정의 근거는 계획 Step 9가 정한 값이다: 문턱 128 고정, 허용 거리 6픽셀. 입력 잉크가 벡터본에 덮인 비율 / 벡터 잉크가 입력에 덮인 비율은 다음과 같고, 세 장 모두 0.5 이상이라 통과다.

| 장 | 입력 잉크가 덮인 비율 | 벡터 잉크가 덮인 비율 |
|---|---|---|
| shaft_00007 | 0.8122 | 0.8549 |
| valve_body_00002 | 0.8269 | 0.7978 |
| a2_br_grid_00006 | 0.6578 | 0.7356 |

- 두 번째 읽기로 Otsu 이진화와 같은 허용 거리 6픽셀을 쓴 값도 잰다. a2_br_grid는 선이 회색이라 128 고정으로는 그 장의 잉크가 3천 픽셀 남짓뿐이기 때문이다. 이 읽기에서도 세 장 모두 0.5 이상이다.

| 장 | 입력 잉크가 덮인 비율 | 벡터 잉크가 덮인 비율 |
|---|---|---|
| shaft_00007 | 0.8142 | 0.8560 |
| valve_body_00002 | 0.8307 | 0.8001 |
| a2_br_grid_00006 | 0.8946 | 0.9149 |

- 허용 목록(`ALLOWED_TAGS`, `ALLOWED_ATTRS`) 밖에 나온 것: 태그 `defs`(3개), `use`(42개). 속성 `xmlns`(3), `id`(25), `href`(42). `<style>`, `class`, 그라디언트, `clip-path`는 0개였다.
- `<use>`가 가리키는 것: shaft는 `#arrow`, valve_body는 `#arrow`와 `#bolt-hole`(원, r=13), a2_br_grid는 `#dimension-arrow`, `#bolt-hole`(r=9), `#small-hole`(r=8). 화살촉만이 아니라 볼트 구멍 원도 `<use>`로 나온다. 벡터 잉크 가운데 `<use>`가 그린 몫은 1.7%, 2.0%, 3.9%였다.
- 이 때문에 사용자가 "문서 안 참조만 풀기"로 정했다. 거르기가 `#이름`으로 같은 문서 안 허용 요소를 가리키는 `<use>`만 사본으로 바꿔 넣고 `<defs>`, `id`, `href`는 버린다. 견본 안의 `<use>`도 같은 규칙으로 푼다(기어의 이처럼 두 겹으로 부르는 경우). 푸는 중인 요소나 그 조상으로 돌아오는 `<use>`(순환)는 그 하나만 버리고 나머지는 푼다. 다 푼 요소 수·크기·깊이(깊이는 `2 × MAX_DEPTH`)의 상한은 사본을 뜨기 전에 셈으로 보고, 거른 결과의 크기도 다시 잰다. 이 도구에서 달라진 점은 `--render`다. `render_allowed`는 소문자로 바꾼 글에 `<image`, `<!doctype`, `<!entity`가 있으면 거부하고, `href`가 나오는 곳이 모두 따옴표로 싼 `#` 시작 값일 때만 통과시키며, 거부하면 끝 코드 4다. `<style>` 안의 `url(...)`·`@import`나 `fill="url(...)"` 같은 속성은 검사하지 않는다. resvg가 그런 참조를 가져오는지 돌려서 확인하지는 않았고, 가져올 수단이 될 부품이 SBOM에 없다. 중첩된 `<use>`가 깊은 SVG는 그리기가 오래 걸릴 수 있는데, `--render`는 깊이를 보지 않는 대신 자체 알람(110초)과 `--size` 상한(4096)으로 끝을 낸다.

## 그리기와 글꼴

`--render`는 resvg-py로 SVG의 viewBox 전체를 비율대로 size×size 안에 맞춰 그리고 흰 size×size 바탕 가운데에 붙인다. resvg-py는 너비와 높이를 같이 주면 늘이지 않고 비율을 지켜 안에 들어맞게(작은 쪽이 줄어든 그림으로) 그리기 때문이다. WSL에는 resvg의 기본 글꼴 계열(Times New Roman 등)이 없어 `<text>`가 하나도 그려지지 않았다. 그래서 일반 글꼴 계열을 모두 `DejaVu Sans`로 지정했다(`FALLBACK_FONT`). `<text x="100" y="100" font-size="40">Ø25</text>`가 보이는 것을 눈으로 확인했고, `font-family="Arial, sans-serif"`를 단 글도 같은 글꼴로 보였다. DejaVu가 없는 환경에서는 글자가 사라진다.

## 다시 돌리는 명령

자리 표시자는 셋이다. `<WSL 홈>`은 WSL 사용자 홈, `<WSL 저장소>`는 이 저장소를 WSL에서 본 경로(`/mnt/c/...`), `<Windows 저장소>`는 같은 저장소의 Windows 경로다. WSL 안의 명령은 `wsl.exe -d Ubuntu-24.04 --exec bash -lc '<명령>'`로 부른다(Git Bash에서는 `MSYS_NO_PATHCONV=1`을 먼저 건다).

```
# 코드와 설정만 받기(새 빈 폴더에)
<WSL 홈>/cad-vectorizer/venv/bin/python <WSL 저장소>/01_CAD/vectorizer/vectorize.py --download <WSL 홈>/cad-vectorizer/model --code-only
# 가중치까지 전부 받기
<WSL 홈>/cad-vectorizer/venv/bin/python <WSL 저장소>/01_CAD/vectorizer/vectorize.py --download <WSL 홈>/cad-vectorizer/model
# 한 장 벡터화(입력은 부르는 쪽이 2048×2048로 채워 둔다)
<WSL 홈>/cad-vectorizer/venv/bin/python <WSL 저장소>/01_CAD/vectorizer/vectorize.py --image IN.png --out OUT_DIR --model <WSL 홈>/cad-vectorizer/model --timeout-s 600
# SVG를 PNG로
<WSL 홈>/cad-vectorizer/venv/bin/python <WSL 저장소>/01_CAD/vectorizer/vectorize.py --render IN.svg --out OUT.png --size 2048
```

시험은 Windows에서 모델 없이 돈다: `cd <Windows 저장소>/01_CAD/vectorizer && python -m pytest test_vectorize.py -q`

호출 모듈에 넘기는 명령 목록(`cmd` 인자, 측정 코드에서는 `--worker-cmd`)은 모드 인자를 덧붙여 부르는 앞부분이다. `--model`은 모든 모드에서 받고 `--render`와 `--download`에서는 무시한다. `wsl.exe --exec`는 `~`를 풀지 않으므로 절대 경로를 쓴다.

```
["wsl.exe", "-d", "Ubuntu-24.04", "--exec", "<WSL 홈>/cad-vectorizer/venv/bin/python",
 "<WSL 저장소>/01_CAD/vectorizer/vectorize.py", "--model", "<WSL 홈>/cad-vectorizer/model"]
```

호출 모듈은 명령 목록의 첫 인자가 `wsl`/`wsl.exe`인데 `--exec`(또는 `-e`)가 없으면 부르지 않고 `ValueError`로 거부한다. 없으면 `wsl.exe`가 인자를 기본 셸에 넘겨 빈칸이나 셸 문자가 든 경로가 다시 풀리기 때문이다.

환경은 `requirements.txt`로 만든다. 모델 카드의 목록에서 easydict를 뺐고(LGPL-3.0-only라서, 대신 이 폴더의 `easydict.py`를 쓴다), 카드 목록에 없는 그리기 패키지 `resvg-py==0.5.0`을 더했다. torch와 torchvision은 `--extra-index-url https://download.pytorch.org/whl/cu124`에서 받는다. 스크립트를 `python <경로>/vectorize.py`로 부르면 이 폴더가 `sys.path` 맨 앞이라 `import easydict`가 로컬 파일로 풀린다.

## 끝 코드와 출력 파일

| 끝 코드 | 뜻 |
|---|---|
| 0 | 성공 |
| 1 | `--image`에 `--model`·`--out`이 없음, `--render`에 `--out`이 없음, `--size`가 1~4096 밖, `--code-only`를 `--download` 없이 씀, 불러오기·생성·그리기·내려받기 중 예외 |
| 2 | 닫힌 SVG 없음(`--image`). argparse 자체의 오류(모드가 없거나 둘, `--timeout-s`를 읽지 못함 등)도 2로 끝난다 |
| 3 | 시간 초과(`--image`, `os._exit(3)`) |
| 4 | 그리기 거부(`--render`, `render_allowed`가 거짓) |

2가 두 뜻을 가지므로 호출 모듈은 끝 코드가 아니라 `result.json`으로 결과를 판단한다.

Linux에서는 두 모드에 `SIGALRM` 알람을 기본 동작(프로세스 종료)으로 건다. `--image`는 `--timeout-s` + 15초(타이머 스레드가 못 돌 때의 뒷받침이고, 호출 모듈의 여유 30초보다 짧다), `--render`는 110초(호출 모듈의 그리기 제한 120초보다 짧다)다. 알람으로 끝나면 끝 코드 표에 없는 신호 종료다(WSL 안 bash에서는 142, Windows에서 본 `wsl.exe`의 끝 코드는 14). 알람이 끊은 `--image`는 `result.json`을 남기지 못할 수 있고, 호출 모듈은 그것을 "result.json이 없다"로 받는다.

`--image`가 `OUT_DIR`에 남기는 것:

| 파일 | 내용 |
|---|---|
| `result.json` | `ok, error, closed, seconds_load, seconds_generate, output_tokens, peak_vram_mib, peak_alloc_mib, model, revision`. 예외로 끝나도 `ok=false`와 `error="형식: 메시지"`로 남고, 시간 초과는 `error="timeout"`이다 |
| `vector.raw.svg` | 모델 원문에서 뽑은 첫 닫힌 `<svg>`(있을 때만, UTF-8) |
| `raw.txt` | 모델 원문 전체(생성이 끝나면 늘 쓴다. SVG가 안 닫혔을 때 이것을 본다) |
| `infer/images/` | 모델 코드가 만드는 빈 폴더 |
