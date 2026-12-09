# CAD Vision — React Frontend (v6.0)

Next.js 16 + React 19 + Tailwind CSS v4 기반 CAD Vision 웹 프론트엔드.

## 기술 스택

| 기술 | 버전 | 용도 |
|------|------|------|
| Next.js | 16.2.1 | App Router, Turbopack |
| React | 19.2.4 | UI 프레임워크 |
| Tailwind CSS | v4 | `@theme inline` CSS 변수 기반 테마 |
| TanStack Query | v5.96 | 서버 상태 관리 + 캐싱 |
| next-themes | - | 다크/라이트 모드 (SSR-safe) |
| react-three-fiber | - | 3D 뷰어 (STL/STEP/IGES) |
| lucide-react | - | 아이콘 |
| TypeScript | 5 | 타입 안전성 |

## 페이지 구성

| 경로 | 화면 | 설명 |
|------|------|------|
| `/` | 대시보드 | 현황(등록된 도면·분류·이미지/텍스트/구조 벡터 수), 시스템 상태(Ollama 연결, LLM 모델, 분류 모델·영역 검출·구조 임베딩), 도면 탐색기(파일 이름·부품 번호 검색, 분류·재질 필터), 분류 분포, 고른 도면 미리보기 |
| `/register` | 등록 | 파일·폴더 올리기(PNG·JPG·DXF·DWG·STEP·IGES·STL), 등록 후 AI 분석 켬·끔, 대기열, 이번 등록 요약 |
| `/search` | 검색 | 글·이미지·DXF로 검색, 분류·형식 필터, 결과 목록(종합 유사도), 도면 뷰어, 도면 정보와 채널 점수(이미지·텍스트·구조), 고른 도면을 분석 화면으로 넘기기 |
| `/analysis` | 분석 | 도면을 올리거나 검색에서 넘겨받아(`?id=`) 뷰어로 보고, 분류 실행, AI 도면 설명, 파일 정보 확인 |
| `/viewer` | 뷰어 | 2D 도면(DXF: 레이어, 확대·축소·화면에 맞춤)과 3D 모델(STL·STEP·IGES: 와이어프레임, 시점 초기화)을 한 화면에서 전환 |
| `/tools` | 도구 | BOM 추출, 치수 비교, DXF 비교, 버전 이력, 피드백 통계 |

모든 화면에 상단 막대(화면 전환, Ollama 상태, 테마 바꾸기, 설정, 사용자)와 오른쪽 아래의 도면 도우미(챗봇)가 붙습니다.

## 주요 기능

- **다크/라이트 모드**: 상단 막대의 테마 버튼으로 전환(기본은 다크). `next-themes`가 `html[data-theme]`을 바꾸고 색은 CSS 변수로 정함
- **설정 창**: LLM 모델(Ollama에 설치된 모델 가운데 도면을 읽을 수 있는 VLM만 고름)과 AI 답변 언어(한국어·영어·둘 다). 답변 언어와 사용자 창의 표시 이름은 이 브라우저(localStorage)에만 저장
- **도면 도우미(챗봇)**: 모든 화면 오른쪽 아래. 등록된 도면은 `POST /drawings/{id}/ask`, 분석 화면에서 올린 파일은 `POST /drawings/analyze/stream`(SSE)으로 물음. 질문마다 따로 답해 앞 질문을 잇지 못함
- **검색의 채널 점수**: 검색 결과에 채널이 둘 이상 나오면 종합 유사도와 채널별 점수(이미지·텍스트·구조)를 함께 표시
- **3D 뷰어**: STL은 브라우저에서 `STLLoader`로 읽고, STEP·IGES는 백엔드(`POST /viewer/stl`)가 준 정점으로 `BufferGeometry`를 만듦. 와이어프레임, 확대·축소, 시점 초기화
- **DXF 뷰어**: 백엔드(`POST /viewer/dxf`)가 만든 SVG를 허용한 요소·속성만 남겨(`cleanSvg`) 넣음. 선 색은 테마의 `--stroke`를 따르고 레이어를 켜고 끌 수 있음
- **도구의 도면 고르기**: 분류 → 도면 순으로 고르거나 도면 ID를 직접 입력

## 그림 자산

`public/art`와 `public/icons`의 그림(도면 도우미 마스코트, 뷰어의 등각 부품, 앱 아이콘)은 사람이 그린 것이 아니라 ChatGPT 이미지 생성으로 만든 것입니다. 화면의 작은 아이콘은 lucide-react입니다.

## 실행

```bash
npm install
npm run dev       # http://localhost:3000
```

백엔드 API가 `http://localhost:8000`에서 실행 중이어야 합니다. 화면은 자기 주소의 `/api/v1`을 부르고, 화면 서버(`next.config.ts`의 `rewrites`)가 백엔드로 넘깁니다.

### 폰에서 열기

```bash
npm run build
npm start
```

폰에서 `http://<PC의 IP>:3000`을 엽니다. PC 방화벽에서 3000번을 여는 일은 쓰는 사람이 합니다. 주의: 같은 와이파이의 누구나 로그인 없이 도면 등록과 삭제까지 할 수 있으니 믿을 수 있는 와이파이에서만 여세요. 백엔드는 요청 한도를 주소별로 세는데, 화면 서버를 거쳐 오는 기기는 모두 한 주소로 함께 셉니다.

`npm run dev`로 폰에서 열려면 `CAD_DEV_ORIGINS=192.168.*.*`를 줍니다.

## 환경 변수

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `NEXT_PUBLIC_API_BASE_URL` | `/api/v1` | 화면이 API를 부르는 주소. 기본값이면 화면 서버가 백엔드로 넘긴다 |
| `CAD_API_ORIGIN` | `http://localhost:8000` | 화면 서버가 `/api/v1`을 넘길 백엔드 주소. **빌드할 때** 준다(`next start`는 빌드 때 적은 값을 쓴다) |
| `CAD_DEV_ORIGINS` | 없음 | 개발 서버에 들어와도 되는 주소. 쉼표로 나눈다. 예 `192.168.*.*` |
