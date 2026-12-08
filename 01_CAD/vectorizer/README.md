# vectorizer: 사진 도면 벡터화 작업자

baidu/Unlimited-SVG 모델로 도면 그림을 SVG로 다시 그리는 명령줄 도구다. 앱(FastAPI)은 Windows에 남고 모델을 직접 불러오지 않는다. 모델은 WSL Ubuntu-24.04의 별도 가상환경(`<WSL 홈>/cad-vectorizer/venv`)에서만 돌며, 앱은 이 폴더의 `vectorize.py`를 하위 프로세스로 부르고 `result.json`만 읽는다. `vectorize.py`는 모델 없이 도는 부분(`extract_svg`, `render_allowed`)만 모듈 최상위에 두고, torch·transformers·huggingface_hub·resvg는 쓰는 함수 안에서 불러온다(시험이 모델 없이 돈다).

| 파일 | 하는 일 |
|---|---|
| `vectorize.py` | `--download`, `--image`, `--render` 세 모드 |
| `test_vectorize.py` | 순수 함수 시험 5개 |
| `requirements.txt` | 모델 카드(고정 개정)에 적힌 판 그대로 |
| `.gitignore` | `.venv/`, `model/` |

## 고정 개정과 읽은 코드

모델 개정은 `b639846504cd82058351bd2db65da17c4a848b6c`로 고정한다(`vectorize.py`의 `REVISION`). 그 개정의 파이썬 파일은 다섯이고, 가중치를 받은 뒤에도 늘지 않았다. 다섯 파일을 처음부터 끝까지 읽었고(약 4,590줄), 위험한 꼴은 검색으로 한 번 더 확인했다. 파일을 읽는 동안 실행하거나 import하지 않았다.

| 파일 | sha256 앞 8자리 | 하는 일 |
|---|---|---|
| `configuration_deepseek_v2.py` | 6ab21f29 | 설정 클래스 |
| `conversation.py` | ec7b6ce8 | 프롬프트 틀 |
| `deepencoder.py` | 0ae2fb6d | SAM·CLIP 비전 인코더, 프로젝터 |
| `modeling_deepseekv2.py` | fb290a75 | 언어 모델(MoE) |
| `modeling_unlimitedsvg.py` | 70441ac5 | 그림 전처리, 모델, `infer` |
| `LICENSE` | 574897fb | MIT, Copyright (c) 2026 Baidu |

검토 결과는 다음과 같다.

| 항목 | 본 것 |
|---|---|
| 모델 출력을 실행하는 코드 | `modeling_unlimitedsvg.py`의 `eval(` 7곳(65, 1000, 1002, 1005, 1013, 1014, 1029)이 모델이 쓴 글을 실행한다. 전부 `save_results=True` 블록(970줄부터) 안에 있다. |
| 우리 호출이 거기에 닿는지 | 닿지 않는다. 우리는 `eval_mode=True, save_results=False`를 이름 붙여 넘기고, `save_results=True`는 어디서도 쓰지 않는다. `eval_mode=True`이고 프롬프트에 `<image>`가 있으면 957줄에서 문자열을 돌려주고 끝난다. |
| 바깥 접속 | 없음. `requests`는 6줄에서 import만 하고 쓰지 않는다. |
| 하위 프로세스, `exec`, pickle 읽기 | 없음. `deepencoder.py:1049`의 `torch.load`는 `checkpoint=None`이라 돌지 않고, `:1017`의 `torch.compile`은 부르는 곳이 없다. 가중치는 safetensors다. |
| 파일 쓰기 | `infer`는 부를 때마다 `output_path`와 `output_path/images` 폴더를 만든다. 파일은 `save_results=True`일 때만 쓰므로 우리 호출에서는 빈 폴더만 생긴다. |
| 설정 | `config.json`의 `auto_map`은 이 저장소의 `modeling_unlimitedsvg`만 가리킨다. |
| 그 밖 | `.cuda()`가 고정돼 CPU로는 못 돈다. forward마다 `BASE:` 모양을 표준 출력에 찍는다. `infer`가 프로세스 전체의 Linear·LayerNorm 초기화를 끈다(워커는 따로 도는 프로세스라 앱에 영향 없음). 이 코드는 transformers 4.46.3에서 돈다. |

## 라이선스

| 대상 | 라이선스 | 근거 |
|---|---|---|
| baidu/Unlimited-SVG (모델 저장소) | MIT, Copyright (c) 2026 Baidu | 저장소의 `LICENSE` 글 |
| 바탕 모델 deepseek-ai/DeepSeek-OCR | 확인 안 함 | |
| resvg-py 0.5.0 | MIT (Copyright 2024 baseplate-admin) | 설치된 패키지의 LICENSE 글 |
| resvg-py가 묶은 그리기 엔진 resvg·usvg 0.48.1 | Apache-2.0 OR MIT | 패키지에 든 SBOM(구성 목록). tiny-skia 0.12.0은 BSD-3-Clause, fontdb 0.24.0은 MIT. SBOM의 74개 부품 가운데 GPL 계열 표기는 없었다 |
| torch 2.6.0, torchvision 0.21.0 | BSD-3-Clause, BSD | 설치된 패키지 메타데이터 |
| transformers 4.46.3, accelerate 1.16.0, huggingface_hub 0.36.0, requests 2.34.2 | Apache 계열(Apache 2.0, Apache, Apache, Apache-2.0로 표기) | 설치된 패키지 메타데이터 |
| tokenizers 0.20.3, safetensors 0.8.0 | Apache 계열 | 설치된 패키지의 분류 항목 |
| pillow 13.0.0 | MIT-CMU | 설치된 패키지 메타데이터 |
| einops 0.8.2 | MIT | 설치된 패키지 메타데이터 |
| addict 2.4.0 | 메타데이터의 License는 UNKNOWN, 분류 항목은 MIT | 설치된 패키지 메타데이터 |
| easydict 1.14 | **LGPL-3.0-only** | 설치된 패키지 메타데이터. 이 계획의 전역 제약은 LGPL이면 설치하지 않고 묻는다고 정했는데, 모델 카드가 이 패키지를 고정해 놓았다. 사용자 확인이 필요하다(작업 보고에 적음) |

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

환경은 RTX 4090 Laptop GPU(16,376 MiB), WSL Ubuntu-24.04, WSL 메모리 15 GB다. 세 장은 한 장씩 새 프로세스로, 앱 서버 없이 돌렸다. 시작 전 GPU는 26 MiB만 쓰고 있었다(남의 작업 없음). 입력은 카드 방식으로 2048×2048로 채운 그림이다.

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

## 출력 모양

- 세 장 모두 루트 태그가 `<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">`이다. 입력은 2048×2048인데 출력 틀은 1024 정사각이다(입력 틀의 절반).
- `<text>`의 글은 문자열로 나온다(가장 긴 것이 17자, 한 글자짜리는 풍선 번호).
- 좌표 틀 확인: 벡터본을 2048로 그려 입력과 겹쳐 봤다(여백을 뺀 300~1747행, Otsu 이진화와 허용 거리 6픽셀). 입력 잉크가 벡터본에 덮인 비율 / 벡터 잉크가 입력에 덮인 비율은 다음과 같고, 세 장 모두 0.5 이상이다.

| 장 | 입력 잉크가 덮인 비율 | 벡터 잉크가 덮인 비율 |
|---|---|---|
| shaft_00007 | 0.8142 | 0.8560 |
| valve_body_00002 | 0.8307 | 0.8001 |
| a2_br_grid_00006 | 0.8946 | 0.9149 |

- 허용 목록(`ALLOWED_TAGS`, `ALLOWED_ATTRS`) 밖에 나온 것: 태그 `defs`(3개), `use`(42개). 속성 `xmlns`(3), `id`(25), `href`(42). `<style>`, `class`, 그라디언트, `clip-path`는 0개였다.
- `<use>`가 가리키는 것: shaft는 `#arrow`, valve_body는 `#arrow`와 `#bolt-hole`(원, r=13), a2_br_grid는 `#dimension-arrow`, `#bolt-hole`(r=9), `#small-hole`(r=8). 화살촉만이 아니라 볼트 구멍 원도 `<use>`로 나온다. 벡터 잉크 가운데 `<use>`가 그린 몫은 1.7%, 2.0%, 3.9%였다.
- 이 때문에 사용자가 "문서 안 참조만 풀기"로 정했다. 앱의 거르기가 `#이름`으로 같은 문서 안 허용 요소를 가리키는 `<use>`만 사본으로 바꿔 넣고 `<defs>`, `id`, `href`는 버린다. 이 도구에서 달라진 점은 `--render`다. `render_allowed`가 `href`가 전부 `#`으로 시작하는 따옴표 값일 때만 그리고(`<image>`, `<!DOCTYPE`, `<!ENTITY`, 바깥 주소는 계속 거부), 그러지 않으면 끝 코드 4다. 중첩된 `<use>`가 깊은 SVG는 그리기가 오래 걸릴 수 있어 부르는 쪽의 시간 제한에 기댄다.

## 그리기와 글꼴

`--render`는 resvg-py로 SVG의 viewBox 전체를 비율대로 size×size 안에 맞춰 그리고 흰 size×size 바탕 가운데에 붙인다. resvg-py는 너비와 높이를 같이 주면 늘이지 않고 비율을 지켜 안에 들어맞게(작은 쪽이 줄어든 그림으로) 그리기 때문이다. WSL에는 resvg의 기본 글꼴 계열(Times New Roman 등)이 없어 `<text>`가 하나도 그려지지 않았다. 그래서 일반 글꼴 계열을 모두 `DejaVu Sans`로 지정했다(`FALLBACK_FONT`). `<text x="100" y="100" font-size="40">Ø25</text>`가 보이는 것을 눈으로 확인했고, `font-family="Arial, sans-serif"`를 단 글도 같은 글꼴로 보였다. DejaVu가 없는 환경에서는 글자가 사라진다.

## 다시 돌리는 명령

아래 `<WSL 홈>`은 WSL 사용자 홈, `<저장소>`는 이 저장소의 Windows 경로(WSL에서는 `/mnt/c/...`)다. `wsl.exe -d Ubuntu-24.04 --exec bash -lc '<명령>'`로 부른다(Git Bash에서는 `MSYS_NO_PATHCONV=1`을 먼저 건다).

```
# 코드와 설정만 받기(새 빈 폴더에)
<WSL 홈>/cad-vectorizer/venv/bin/python <저장소>/01_CAD/vectorizer/vectorize.py --download <WSL 홈>/cad-vectorizer/model --code-only
# 가중치까지 전부 받기
<WSL 홈>/cad-vectorizer/venv/bin/python <저장소>/01_CAD/vectorizer/vectorize.py --download <WSL 홈>/cad-vectorizer/model
# 한 장 벡터화(입력은 부르는 쪽이 2048×2048로 채워 둔다)
<WSL 홈>/cad-vectorizer/venv/bin/python <저장소>/01_CAD/vectorizer/vectorize.py --image IN.png --out OUT_DIR --model <WSL 홈>/cad-vectorizer/model --timeout-s 600
# SVG를 PNG로
<WSL 홈>/cad-vectorizer/venv/bin/python <저장소>/01_CAD/vectorizer/vectorize.py --render IN.svg --out OUT.png --size 2048
# 시험(Windows, 모델 없이)
cd <저장소>/01_CAD/vectorizer && python -m pytest test_vectorize.py -q
```

앱이 쓸 `vectorizer_cmd`는 모드 인자를 덧붙여 부르는 앞부분이다. `--model`은 모든 모드에서 받고 `--render`와 `--download`에서는 무시한다. `wsl.exe --exec`는 `~`를 풀지 않으므로 절대 경로를 쓴다.

```
["wsl.exe", "-d", "Ubuntu-24.04", "--exec", "<WSL 홈>/cad-vectorizer/venv/bin/python",
 "/mnt/c/<저장소>/01_CAD/vectorizer/vectorize.py", "--model", "<WSL 홈>/cad-vectorizer/model"]
```

환경은 `requirements.txt`(카드의 판 그대로)로 만들고, torch와 torchvision은 `--extra-index-url https://download.pytorch.org/whl/cu124`에서 받는다. 그리기 패키지 `resvg-py==0.5.0`은 `requirements.txt`에 넣지 않고 따로 설치했다.

## 끝 코드와 출력 파일

| 끝 코드 | 뜻 |
|---|---|
| 0 | 성공 |
| 1 | 그 밖(인자 누락, 불러오기·생성 중 예외, 읽기 실패 등) |
| 2 | 닫힌 SVG 없음(`--image`) |
| 3 | 시간 초과(`--image`, `os._exit(3)`) |
| 4 | 그리기 거부(`--render`, `render_allowed`가 거짓) |

`--image`가 `OUT_DIR`에 남기는 것:

| 파일 | 내용 |
|---|---|
| `result.json` | `ok, error, closed, seconds_load, seconds_generate, output_tokens, peak_vram_mib, peak_alloc_mib, model, revision`. 예외로 끝나도 `ok=false`와 `error="형식: 메시지"`로 남고, 시간 초과는 `error="timeout"`이다 |
| `vector.raw.svg` | 모델 원문에서 뽑은 첫 닫힌 `<svg>`(있을 때만, UTF-8) |
| `raw.txt` | 모델 원문 전체(생성이 끝나면 늘 쓴다. SVG가 안 닫혔을 때 이것을 본다) |
| `infer/images/` | 모델 코드가 만드는 빈 폴더 |
