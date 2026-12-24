**한국어** | [English](./README.en.md)

# 박준영 · AI Engineering Project Portfolio

> **경진대회 · 자기주도로 설계·구현한 실무급 AI 프로젝트 모음**
>
> 통계학 기반 데이터 사이언티스트로서, KDT 교육 과정([KNU_KDT_12th](https://github.com/HorangEe02/KNU_KDT_12th))과 별개로
> **멀티모달 AI 검색 엔진 · 병원 동선 안내 웹앱 · 로컬 LLM 건강 코치 · 제조 도메인 AI 어시스턴트**를
> 기획부터 모델링·백엔드·프론트엔드·배포까지 단독/협업으로 구축했습니다.
> 모델을 만드는 데 그치지 않고 **실제 동작하는 제품**으로 완성하는 것을 목표로 합니다.

| | |
|------|------|
| **작성자** | 박준영 (Junyeong Park) · 계명대학교 통계학과 졸업 |
| **GitHub** | [github.com/HorangEe02](https://github.com/HorangEe02) |
| **연관 포트폴리오** | [KDT 12기 프로젝트 (13선)](https://github.com/HorangEe02/KNU_KDT_12th) · [Notion 포트폴리오](https://www.notion.so/31879104c6f38039a53cfaa4b64ef712) |
| **AJIN 정적 화면** | [Vercel 화면 열람](https://dist-two-omega-62.vercel.app/) — 운영 백엔드 없이 포트폴리오 화면만 확인 |

---

## 📦 프로젝트 한눈에

| # | 프로젝트 | 한 줄 소개 | 성격 | 핵심 기술 |
|---|---------|----------|------|----------|
| **[01](#-01_cad--cad-vision--ai-산업-도면-검색분류-엔진)** | **CAD Vision** | AI로 산업용 CAD 도면을 분류·검색·분석하는 멀티모달 RAG 풀스택 엔진 | 자기주도 심화 | OpenCLIP · D-FINE · GNN · ChromaDB · Ollama · FastAPI · Next.js |
| **[02](#-02_mediway--병원-동선-안내--고령자-접근성-웹앱)** | **MediWay** | 병원 내 환자 동선 안내 + 멀티테넌트 SaaS + 고령자 접근성 웹앱 | 자기주도 심화 | React · TypeScript · Firebase · Dijkstra · WAI-ARIA |
| **[03](#-03_helchanggpt--헬창지피티-v2--로컬-ai-건강-코치)** | **헬창지피티 v2** | 식단 · 근력 운동 · 걷기를 기록하고 그 기록을 보고 답하는 개인 AI 코치 | 개인 프로젝트 | TypeScript · LangGraph.js · 로컬 LLM(llama.cpp · Ollama) · SQLite · Android |
| **[04](#-04_ajin--ajin-compliance--제조-도메인-ai-통합-어시스턴트)** | **AJIN Compliance** | 제조 대기업 650명의 6개 업무 도메인을 한 화면에서 처리하는 AI 통합 콘솔 · [정적 화면 보기](https://dist-two-omega-62.vercel.app/) | 경진대회 (수상) | FastAPI · React · Ollama/Vertex Gemini · ChromaDB RAG · Redis |

---

## 🔍 01_CAD · CAD Vision — AI 산업 도면 검색/분류 엔진

> **"필요한 도면을 찾는 데 30분~2시간"이 걸리는 제조업 도면 검색을, 이미지·텍스트·구조 3채널 멀티모달 AI로 풀려는 검색 엔진.**
> *(DrawingLLM — Engineering Drawing Retrieval & Classification powered by Open-Source LLM, v6.0)*

[![CAD Vision v6 시연 미리보기: 대시보드, 검색, 뷰어, 분석 화면](./01_CAD/demo/cad-vision-v6-demo.webp)](./01_CAD/README.md#시연-영상)

*v6.0 시연 영상의 미리보기입니다(92초, 소리 없음). 영상과 v6.0 모델 구성은 [상세 README](./01_CAD/README.md#시연-영상)에 있습니다.*

| 항목 | 내용 |
|------|------|
| **문제** | 제조업 도면 검색 비효율(평균 30분~2시간), 비표준 분류 체계, 숙련자 퇴직 시 지식 단절 |
| **데이터** | 직접 만든 합성 도면 + Archive.org 미 육군 기술 매뉴얼(퍼블릭 도메인) · 색인 **2,840장**(합성 2,340 + 매뉴얼 500) |
| **접근** | 멀티모달 RAG + 다중 VLM 파이프라인 — 이미지/텍스트/구조 3채널 하이브리드 검색(가중치 0.21 / 0.60 / 0.19) |
| **분류 모델** | OpenCLIP 임베딩 위 선형 헤드 — 합성 도면 9개 카테고리(그 밖의 도면도 9개 중 하나로 답함) |
| **구조 검색** | GNN(GIN) — DXF를 그래프(k-NN 8)로 임베딩 · 256차원 · 카테고리 라벨로 학습 |
| **이미지 검색** | OpenCLIP ViT-L/14(`datacomp_xl_s13b_b90k`) · 768차원 |
| **영역 탐지** | D-FINE S(ONNX) — 표제란·치수 영역·부품표 |
| **벡터 검색** | ChromaDB 3채널(image 2,840 · text 2,837 · gnn 2,340) · 텍스트 임베딩 `snowflake-arctic-embed-l-v2.0` + `bge-reranker-v2-m3` 재정렬 |
| **LLM 분석** | Ollama Gemma 4 / Qwen3.5 (RAM 기반 자동·수동 선택) · 컨텍스트 주입 + HallucinationDetector 환각 검증 |
| **백엔드/프론트** | FastAPI(9개 라우터 · 42 EP · SSE 스트리밍) · Next.js 16 + React 19 + Tailwind v4(6개 화면 · 980px 아래 폰 배치) + Three.js 3D 뷰어 / Streamlit(Legacy) |
| **Multi-CAD** | DWG(ODA) · STEP(CadQuery) · IGES(OCP) · STL 포맷 지원 |
| **사진 도면 · 폰 화면** | 종이 도면 사진을 펴고 조명을 고른 정리본을 만들어 확인 창을 거쳐 등록(PNG·JPG, 대표 그림의 기본값은 원본) · 폰은 PC 주소로 접속. 확인 창에서 고르면 Unlimited-SVG가 다시 그린 복원본(SVG)을 대표 그림으로 등록할 수 있음(WSL과 GPU의 워커를 설정했을 때만, 색인과 글자 인식은 정리본으로 함. 측정에서 문턱을 못 넘은 판정은 그대로라 기본값이 아님). 실제 폰·카메라로는 확인하지 않음 — [상세](./01_CAD/README.md#사진-도면-등록과-폰-화면) |
| **측정 (v6.0)** | 특허 글 검색 nDCG@10 **0.704**(HUPD 3,930건 · 질의 128개. 텍스트 임베딩 + 리랭커를 글 채널만으로 잰 값이고 앱의 혼합 점수식으로 잰 것은 아님. 한국어 질의 확장을 켠 구성은 0.700) · 리랭커 켠 글 검색 응답 중앙값 **0.13초**(색인 2,840장, 예열 뒤 질의 9개, 이 PC의 GPU) · 합성 데이터와 특허 글로 잰 값이고 실제 도면으로 잰 것은 없음 — [알려진 한계](./01_CAD/README.md#알려진-한계) |
| **배포 · 품질** | Docker Compose 2-서비스(app·ollama, ChromaDB 임베디드. 모델 경로를 v6 파일로 바꾸고 옛 채널 가중치를 뺐음. 빌드와 실행은 확인하지 않음, 알려진 한계 참조) · pytest 앱 **1,050개** + `training` **964개** |

*v5.6까지의 모델 성능 수치(분류 정확도, GNN 재현율, 탐지 mAP 등)는 이 표에서 지웠습니다. 그때의 데이터와 가중치가 없어 다시 낼 수 없고 v6 수치와 견줄 수 없습니다. v6의 측정값과 근거는 [`01_CAD/training/RESULTS.md`](./01_CAD/training/RESULTS.md)에 있습니다.*

**포트폴리오 포인트** — 역할별 모델 조합(OpenCLIP · arctic-embed · bge-reranker · D-FINE S · GIN · PaddleOCR) · v6에서 **기준선을 먼저 재고 라이선스를 따져 모델을 다시 고름**(앱에서 YOLO(AGPL)를 뺌) · DXF를 **그래프(GNN)로 구조 유사도 검색** · LLM **환각 검증** 설계 · 모델링→FastAPI→Next.js→Docker **풀스택 + MLOps 완주**

📂 [01_CAD](./01_CAD) · 📄 [상세 README](./01_CAD/README.md) · 📄 [기획·문제정의 Spec](./01_CAD/app/PROJECT_SPEC.md)

---

## 🏥 02_MediWay — 병원 동선 안내 + 고령자 접근성 웹앱

> **병원에서 길을 잃는 환자·고령자를 위한 동선 안내 서비스 — 단일 병원 데모에서 멀티테넌트 SaaS로 진화 중.**

| 항목 | 내용 |
|------|------|
| **문제 / 대상** | 대형 병원 길찾기 어려움 · 방문 동선 관리 부재 / 환자·보호자(고령자) · 의료진 · 관리자 |
| **v1.0 핵심** | QR 익명 세션(24h TTL) · **Dijkstra 길찾기**(4개 층·30+ POI) · 방문 계획 공유 · 스태프 코드 초대 · 관리자 콘솔 |
| **인증·보안** | 이메일 + Kakao·Naver·Google OAuth(Cloud Functions) · RBAC · RTDB Security Rules 데이터 격리 |
| **기술 스택** | React 18 · TypeScript · Vite · Tailwind · Zustand · Leaflet · react-hook-form+zod · Firebase(RTDB·Auth·Functions `asia-northeast3`) · Vitest |

**현재까지 작업 현황 (PlusUltra v2.0 — ⚠️ main 미병합 개발 브랜치 작업으로 이 공개본에는 포함되지 않음 · 35 pages·91 components)**

| Phase | 작업 내용 |
|-------|----------|
| **P1 · Multi-Tenant** | 멀티테넌트 SaaS 전환 — `/h/:slug` 테넌트 라우팅 · 런타임 화이트라벨 테마(CSS custom props) · Custom Claims Functions · hospitalId 기반 보안 규칙 · 플랫폼 관리자 콘솔 |
| **P2 · 접근성** | **고령자 모드 full-scale** · WAI-ARIA 탭 키보드 내비게이션 |
| **P3 · 동선 확장** | 주차 어댑터 · 입원/검진 실내 동선 |
| **P4 · Polish** | 고령자 모드·**TTS 음성 안내**·**응급 버튼** polish · 방문계획 데이터 정규화 |
| **P4.U · 시니어 UX** | SeniorHome 4-타일 런처 · 가족 연락 · 데스크톱 2컬럼 홈 · 시안 톤 컬러 마이그레이션 |

**포트폴리오 포인트** — 헬스케어 + **접근성(a11y) 엔지니어링**(고령자 모드·TTS·응급버튼·WAI-ARIA) · 단일 데모 → **멀티테넌트 SaaS + 화이트라벨** 확장 · Firebase Custom Claims로 **테넌트 데이터 격리**

📂 [02_MediWay](./02_MediWay) · 📄 [상세 README](./02_MediWay/README.md) · 📄 [Phase 스펙(A~G)](./02_MediWay/mediway/docs)

---

## 💪 03_helchanggpt — 헬창지피티 v2 · 로컬 AI 건강 코치

> **식단 · 근력 운동 · 걷기를 한 문장으로 기록하고, 그 기록으로 계산한 숫자로 답하는 개인 AI 코치.**
> *v1은 KDT 12기 팀 과제([헬창지피티](https://github.com/HorangEe02/KNU_KDT_12th/tree/main/Phase11))이고, v2는 그 흐름을 이어받아 혼자 다시 설계했습니다.*

[![헬창지피티 v2 식사 기록 미리보기: 문장이 음식 카드가 됨](./03_helchanggpt/docs/media/meal-text.webp)](./03_helchanggpt/README.md#기능-시연)

| 항목 | 내용 |
|------|------|
| **기록** | 한 문장 → 규칙으로 읽기 → 확인 카드 → 저장 (프로필 · 식사(글/음성) · 운동일지) |
| **추천** | 남은 끼니 식단 짜기(알레르기 · 안 먹는 음식 제외) · 프로필을 반영한 주간 운동 계획과 출처가 붙은 이유 줄 |
| **안전** | 답하기 전에 자해 · 응급 · 의료를 먼저 판정하고, 위기 문장에는 정해진 안내와 109 연결만 표시 |
| **모델** | 모두 PC 안에서 실행(외부 AI API 없음) — d1-2B가 안전 판정, LFM3가 자해 후보를 다시 확인. 답변 문장은 아직 템플릿이며 LLM 답변은 다음 단계 |
| **구조** | LangGraph.js 그래프 · Node `node:http` + SQLite 서버 · 안드로이드 WebView 앱(GPS 산책 · 걸음 센서 · 음성 인식), PC와 짝을 맞춘 뒤 AES-256-GCM으로 통신 |
| **데이터** | 식약처 · 농진청 공공데이터 음식 23,435건 |
| **품질** | 테스트 **415개** 통과 · 평가 문장과 실패한 실험 결과까지 [모델 문서](./03_helchanggpt/docs/MODELS.md)에 기록 |

*개인 학습 · 연구용이며 의료 기기가 아닙니다. 진단이나 처방을 하지 않습니다.*

📂 [03_helchanggpt](./03_helchanggpt) · 📄 [상세 README](./03_helchanggpt/README.md) · 📄 [설계](./03_helchanggpt/docs/DESIGN.md) · 📄 [데이터](./03_helchanggpt/docs/DATA.md)

---

## 🏭 04_AJIN — AJIN Compliance · 제조 도메인 AI 통합 어시스턴트

> **"650명 직원의 모든 업무 흐름 — 직원 검색 / 문서 작성 / 온보딩 / 법규 모니터링 / 인사 관리 / 설비 SPC — 을 한 화면에서 처리하는 AI 통합 콘솔."**
> *아진산업(KOSDAQ 013310) 사내 어시스턴트 · 2026 KNU × 아진산업 SILLI 경진대회(DX 부문) 제출작 — 🏆 인기상 수상*

| 항목 | 내용 |
|------|------|
| **도메인** | 자동차 부품 제조(현대·기아 협력사) — 27 부서 × 6 사업장 × 6 해외법인 |
| **6개 기능** | A.검색 · B.문서작성 · C.챗봇 · D.법규 모니터링 · E.인사관리 · F.설비 SPC |
| **API 규모** | FastAPI OpenAPI **215 paths / 229 endpoints** · JWT + RBAC + 감사 로깅 |
| **LLM 라우터** | Ollama(qwen3.5 · exaone-deep · gemma4) ↔ Vertex AI Gemini(`asia-northeast3`, 학습 미사용 보장) 런타임 전환 |
| **법규 자동화** | 산안법·관세·MSDS·ISO·OEM 품질·EU CBAM 등 한국 법규 변경 자동 모니터링 |
| **데이터** | SQLite 15+ DB(도메인별) · **ChromaDB RAG**(규제 본문·매뉴얼·판례·계약 인덱싱) · Redis(LLM 응답 캐시) |
| **프론트엔드** | React + Vite + TypeScript + Zustand + Plotly (6 Feature 라우트) |
| **인프라** | Cloud Run · Firebase Hosting · Supabase · Docker (Celery/Postgres/Supabase compose 구성) |
| **상태** | 포트폴리오 아카이브 — 비용이 발생하는 운영 백엔드(Cloud Run/Firebase rewrite/DB/Storage/LLM)는 정리, 화면은 [정적 Vercel 배포](https://dist-two-omega-62.vercel.app/)와 [`uiux/`](./04_AJIN/uiux) 스크린샷·디자인 시스템으로 확인 |

**포트폴리오 포인트** — **6개 도메인 215 엔드포인트** 대규모 API surface 설계 · **로컬 LLM ↔ 클라우드 Gemini 하이브리드 라우터** · 법규 RAG 자동 모니터링 · 실제 제조 대기업 도메인 기반 경진대회 **수상작**

📂 [04_AJIN](./04_AJIN) · 🌐 [정적 화면 보기](https://dist-two-omega-62.vercel.app/) · 📄 [상세 README](./04_AJIN/README.md) · 🎬 [데모 스크립트](./04_AJIN/DEMO_SCRIPT.md)

---

## 🧰 종합 기술 스택

| 영역 | 기술 |
|------|------|
| **언어** | Python 3.11 · TypeScript 5~6 |
| **딥러닝 · CV** | PyTorch · OpenCLIP ViT-L/14 · D-FINE S(ONNX) · PaddleOCR |
| **GNN** | PyTorch Geometric · GIN (Graph Isomorphism Network) |
| **검색 · RAG** | ChromaDB(다채널 벡터DB) · snowflake-arctic-embed · Cross-encoder Reranker · 멀티모달 RAG |
| **LLM** | Ollama(qwen3.5 · exaone · gemma4) · llama.cpp · LangGraph.js · Vertex AI Gemini · 하이브리드 라우터 · 환각 검증 · 추론모델 JSON 강제 |
| **백엔드** | FastAPI(REST·SSE·OpenAPI) · Firebase(RTDB·Auth·Functions) · PostgreSQL · Redis · SQLite · Supabase(Postgres·RLS) |
| **프론트엔드 · 모바일** | Next.js 16 · React 18/19 · Tailwind · Three.js · Vite · Zustand · Leaflet |
| **인프라 · 품질** | Docker Compose · Cloud Run · Firebase Hosting · Supabase · pytest(CAD Vision 앱 1,050 · training 964) · Vitest · RBAC · Security Rules |

---

## 🗂 저장소 구조 규약

| 폴더 | 하위 구조 |
|------|----------|
| `01_CAD` · `03_helchanggpt` · `04_AJIN` | 프로젝트 콘텐츠를 번호 폴더 바로 아래 배치 |
| `02_MediWay` | 소개 README + 앱 본체 `mediway/` |

**라이선스** — 저장소 전체는 열람용 저작권 고지([LICENSE](./LICENSE)) 적용, `03_helchanggpt`([MIT](./03_helchanggpt/LICENSE), 음식 DB는 공공누리 제1유형)와 `04_AJIN`([MIT](./04_AJIN/LICENSE))은 자체 라이선스.

---

## 🔗 링크

| | |
|------|------|
| **이 레포** | 경진대회·자기주도 심화 프로젝트 (CAD Vision · MediWay · 헬창지피티 v2 · AJIN) |
| **KDT 12기 포트폴리오** | [HorangEe02/KNU_KDT_12th](https://github.com/HorangEe02/KNU_KDT_12th) — 13개 과정 프로젝트 |
| **Notion 포트폴리오** | [바로가기](https://www.notion.so/31879104c6f38039a53cfaa4b64ef712) |

---

> 📌 데이터·모델 가중치(`.pt`)·벡터DB·3D 스캔·운영 시크릿 등 대용량/민감 자산은 저장소에 포함되지 않습니다.
> 각 프로젝트 폴더의 상세 README에 실행 방법과 아키텍처가 정리되어 있습니다.
