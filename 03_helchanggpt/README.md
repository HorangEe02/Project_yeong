# 헬창지피티 v2 (HelChangGPT)

식단 · 근력 운동 · 걷기를 기록하고, 그 기록을 보고 답하는 개인 AI 코치입니다.
v1은 KDT 12기 자연어처리 팀 과제로 만든 [헬창지피티](https://github.com/HorangEe02/KNU_KDT_12th/tree/main/Phase11)(Python · FastAPI · React)입니다.
v2는 혼자 다시 설계했습니다. 개인 앱 세 개(식단 코치, 근력 코치, 걷기 코치)의 계산 로직을 하나로 합치고 [LangGraph.js](https://langchain-ai.github.io/langgraphjs/)로 연결했습니다. v1 기능 중 한 문장 프로필(규칙으로 뽑기 + 확인 카드)을 TypeScript로 새로 만들었고, 식사 기록과 식단 짜기 · 알레르기, 운동 추천, 운동일지까지 옮겼습니다.
모델은 모두 PC 안에서 돌리고(외부 AI API 없음), 안드로이드 앱은 WebView 껍데기로 PC의 서버에 붙습니다.

> 개인 학습 · 연구용 프로젝트입니다. 의료 기기가 아니며 진단이나 처방을 하지 않습니다.
> 힘든 마음이 들 때는 자살예방 상담전화 **109**(24시간, 문자 가능)나 카카오톡 「마들랜」, 응급 상황에서는 **119**에 연락하세요.

## 상태

| 영역 | 상태 |
|---|---|
| 계산 로직 (`packages/core`) | 세 앱의 순수 함수 이전, 테스트 통과 |
| 에이전트 (`packages/agent`) | 안전 판정(자해 · 응급 · 의료) → 의도 분류 → 근력 · 걷기 도구 → 답변. 식사는 글 · 말로 적은 문장을 확인 카드로 만들어 기록(규칙 + 공공 음식 DB, 대화에서는 "식사 기록하기" 버튼까지). 오늘 남은 끼니를 기록에 맞춰 코드로 짜고(집밥/밖에서), 알레르기 · 안 먹는 음식은 손으로 쓴 재료 표로 미리 거름(설명하는 LLM은 다음 단계). 운동 추천은 근력 화면에서 고르거나 한 문장으로 적으면 프로필을 반영한 주간 계획과 이유 줄(건강 안내 줄마다 출처가 붙고, 미확인 · 채우지 못한 부위 · 종목이 적은 날 · 빠진 날 · 종목이 없는 부위 같은 계획 사실 줄에는 출처가 없음)을 코드가 만듦(이유 줄을 풀어 쓰는 LLM은 다음 단계). 운동일지는 한 문장으로 적으면 확인 카드를 거쳐 그날 목표 칼로리와 식단, 계산상 몸무게 변화가 코드로 다시 계산됨. 사진 기록 · 영양제는 아직 전 |
| 서버 | Node `node:http` + SQLite(`node:sqlite`), 기기별 기록 저장 |
| 안드로이드 (`apps/android`) | WebView 껍데기, GPS 산책 기록, 걸음 센서, 기기 안 음성 인식 · 읽기 |
| 음식 DB (`packages/core/data/foods.json`) | 식약처 · 농진청 공공데이터 23,435건 |

자세한 설계와 진행 상황은 [docs/DESIGN.md](docs/DESIGN.md), 데이터는 [docs/DATA.md](docs/DATA.md), 모델은 [docs/MODELS.md](docs/MODELS.md)에 있습니다.
문서와 주석에 나오는 `2026-12-05-meal-log-design` 같은 날짜 붙은 이름은 작업 중에 쓴 설계 메모이며 이 공개본에는 넣지 않았습니다.
서버 없이 화면만 보려면 `docs/mockups/floating-coach.html`을 브라우저로 열면 됩니다(데모 데이터로 동작).

## 기능 시연

PC 브라우저에서 앱 화면을 폰 크기(430×932)로 띄우고 기능마다 한 번씩 써 본 녹화입니다(2026-12-13). 서버와 판정 모델(d1-2B, 자해 후보를 다시 읽는 LFM3)은 실제로 돌렸고, 음성 입력만 폰의 기기 안 음성 인식 대신 받아쓴 문장을 넣어 흉내 냈습니다. 화면 속 문장과 숫자는 녹화용으로 지은 것입니다. 그림을 누르면 mp4 파일로 갑니다(GitHub에서는 내려받아 재생).

| 프로필 | 식사 기록 · 글 | 식사 기록 · 음성 (흉내) |
|---|---|---|
| [<img src="docs/media/profile.webp" width="200" alt="프로필: 한 문장이 확인 카드로 정리되고 저장됨">](docs/media/profile.mp4) | [<img src="docs/media/meal-text.webp" width="200" alt="식사 기록 글: 문장이 공공 음식 DB의 음식 카드가 됨">](docs/media/meal-text.mp4) | [<img src="docs/media/meal-voice.webp" width="200" alt="식사 기록 음성: 말로 한 문장이 음식 카드가 됨">](docs/media/meal-voice.mp4) |
| 한 문장 → 확인 카드 → 저장 | 문장 → 음식 카드 → 기록 | 받아쓴 문장 → 음식 카드 → 기록 |
| **식단 짜기 · 못 먹는 음식** | **운동 추천** | **운동일지** |
| [<img src="docs/media/meal-plan.webp" width="200" alt="식단 짜기: 메뉴 바꾸기, 못 먹는 음식 빼기, 먹은 것으로 기록">](docs/media/meal-plan.mp4) | [<img src="docs/media/workout-plan.webp" width="200" alt="운동 추천: 계획 문장으로 오늘 할 운동을 받고 세트를 체크함">](docs/media/workout-plan.mp4) | [<img src="docs/media/diary.webp" width="200" alt="운동일지: 한 문장이 확인 카드를 거쳐 소모 열량으로 기록됨">](docs/media/diary.mp4) |
| 다른 메뉴 → 알레르기 · 안 먹는 음식 빼기 → 먹은 것으로 기록 | 계획 문장 → 오늘 할 운동 → 세트 체크 | 문장 → 확인 카드 → 소모 kcal |
| **위기 응답** | **먹는 일 걱정 · 숫자 숨기기** | **AI 코치** |
| [<img src="docs/media/crisis.webp" width="200" alt="위기 응답: 위험한 문장에 정해진 안내와 109 연결만 보여 줌">](docs/media/crisis.mp4) | [<img src="docs/media/eating.webp" width="200" alt="먹는 일 걱정: 숫자를 숨길지 묻는 카드, 숨기기, 다시 보기">](docs/media/eating.mp4) | [<img src="docs/media/coach.webp" width="200" alt="AI 코치: 이번 주 운동을 묻자 기록에서 계산한 숫자로 답함">](docs/media/coach.mp4) |
| 위험한 문장(녹화용으로 새로 지음)에는 정해진 답과 109 연결만 | 걱정 문장 → 숨길지 묻는 카드 → 숨기기 → 다시 보기 | 기록에서 계산한 숫자로 답함 (문장은 아직 템플릿) |

## 구조

```
packages/core     세 앱의 계산 로직 (CommonJS, 브라우저에서도 동작)
packages/agent    LangGraph 그래프, 안전 판정, 서버 (src/server.ts)
apps/android      안드로이드 WebView 껍데기 (Java, 의존성 없음)
docs/mockups      화면 시안 · 앱 화면 (floating-coach.html, app.js)
infra             로컬 모델 서버 설정 (Docker의 llama.cpp, Ollama)
tools             공공데이터 받기 · 변환, 시안 빌드, WSL 서버 실행
```

## 실행

Node 23.6 이상이 필요합니다(`.ts`를 빌드 없이 실행). 아래 명령은 이 폴더(`03_helchanggpt`)에서 실행합니다.

```sh
npm install
npm test                                   # 전체 테스트
npm run demo -- "이번 주 운동 어땠어?"      # 데모 사용자로 한 번 묻기 (규칙만 사용)
node packages/agent/src/server.ts          # 서버: http://127.0.0.1:8787 (앱과 짝 맞춘 봉인 API)
```

로컬 모델(d1-2B, LFM3)을 쓰는 방법은 [docs/MODELS.md](docs/MODELS.md),
WSL에서 서버를 띄우고 안드로이드 앱을 붙이는 방법은 [docs/DESIGN.md](docs/DESIGN.md)의 6단계를 보세요.

안드로이드 앱은 PC 서버와 **짝을 맞춘 뒤에만** 데이터를 주고받습니다(AES-256-GCM 봉인). 앱을 설치하고 폰을 연결한 뒤 `npm run pair`를 한 번 실행하세요. 데스크톱 브라우저로 화면만 시험할 때는 `INSECURE_DEV=1 node packages/agent/src/server.ts`로 켭니다.

공공데이터를 다시 받으려면 공공데이터포털 · 식품안전나라 인증키를 직접 발급받아야 합니다. 키는 git에서 제외된 로컬 파일에 두며 저장소에 넣지 않습니다.

## 라이선스와 출처

- 코드: [MIT](LICENSE)
- 음식 DB(`packages/core/data/foods.json`)는 MIT가 아니라 원천의 이용 조건을 따릅니다: **공공누리 제1유형(출처 표시)**.
  - 식품의약품안전처, 「전국통합식품영양성분정보(음식) 표준데이터」 (공공데이터포털 15100070)
  - 농촌진흥청, 「전국통합식품영양성분정보(원재료성식품) 표준데이터」 (공공데이터포털 15100065)
- 시안 이미지(`docs/mockups/img`)는 이 프로젝트를 위해 이미지 생성 모델로 새로 만든 것입니다.
