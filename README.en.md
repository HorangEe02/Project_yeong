[한국어](./README.md) | **English**

# Junyeong Park · AI Engineering Project Portfolio

> **Production-grade AI projects — competition and self-directed**
>
> As a statistics-trained data scientist, alongside my KDT coursework ([KNU_KDT_12th](https://github.com/HorangEe02/KNU_KDT_12th)) I built
> a **multimodal AI search engine, a hospital wayfinding web app, a local-LLM health coach, and a manufacturing-domain AI assistant** —
> end to end from planning through modeling, backend, frontend, and deployment (solo or in collaboration).
> The goal is never just a model, but a **real, working product**.

| | |
|------|------|
| **Author** | Junyeong Park (박준영) · B.S. in Statistics, Keimyung University |
| **GitHub** | [github.com/HorangEe02](https://github.com/HorangEe02) |
| **Related portfolios** | [KDT Cohort 12 projects (13)](https://github.com/HorangEe02/KNU_KDT_12th) · [Notion Portfolio](https://www.notion.so/31879104c6f38039a53cfaa4b64ef712) |
| **AJIN static view** | [Vercel screen preview](https://dist-two-omega-62.vercel.app/) — frontend-only portfolio view without the production backend |

---

## 📦 Projects at a Glance

| # | Project | One-liner | Type | Core Tech |
|---|---------|----------|------|----------|
| **[01](#-01_cad--cad-vision--ai-industrial-drawing-searchclassification-engine)** | **CAD Vision** | A multimodal-RAG full-stack engine that classifies, searches, and analyzes industrial CAD drawings with AI | Self-directed | OpenCLIP · D-FINE · GNN · ChromaDB · Ollama · FastAPI · Next.js |
| **[02](#-02_mediway--hospital-wayfinding--senior-accessibility-web-app)** | **MediWay** | In-hospital patient wayfinding + multi-tenant SaaS + senior-accessibility web app | Self-directed | React · TypeScript · Firebase · Dijkstra · WAI-ARIA |
| **[03](#-03_helchanggpt--helchanggpt-v2--local-ai-health-coach)** | **HelChangGPT v2** | A personal AI coach that logs meals, strength training, and walks, and answers from those records | Personal project | TypeScript · LangGraph.js · local LLMs (llama.cpp · Ollama) · SQLite · Android |
| **[04](#-04_ajin--ajin-compliance--manufacturing-domain-ai-assistant)** | **AJIN Compliance** | An AI console that handles 6 business domains for 650 employees of a manufacturer in one screen · [static view](https://dist-two-omega-62.vercel.app/) | Competition (awarded) | FastAPI · React · Ollama/Vertex Gemini · ChromaDB RAG · Redis |

---

## 🔍 01_CAD · CAD Vision — AI Industrial Drawing Search/Classification Engine

> **A search engine that tackles manufacturing drawing search — "30 min – 2 hrs to find the drawing you need" — with 3-channel multimodal AI (image / text / structure).**
> *(DrawingLLM — Engineering Drawing Retrieval & Classification powered by Open-Source LLM, v6.0)*

[![Preview of the CAD Vision v6 demo: the dashboard, search, viewer and analysis screens](./01_CAD/demo/cad-vision-v6-demo.webp)](./01_CAD/README.md#시연-영상)

*A preview of the v6.0 demo video (92 seconds, no sound). The video and the v6.0 model configuration are in the [detailed README](./01_CAD/README.md#시연-영상) (Korean).*

| Item | Detail |
|------|------|
| **Problem** | Inefficient drawing search (avg. 30 min – 2 hrs), non-standard taxonomies, tacit-knowledge loss when veterans retire |
| **Data** | Synthetic drawings generated in-house + U.S. Army technical manuals from Archive.org (public domain) · **2,840** drawings indexed (2,340 synthetic + 500 manual pages) |
| **Approach** | Multimodal RAG + multi-VLM pipeline — 3-channel hybrid search (image / text / structure, weights 0.21 / 0.60 / 0.19) |
| **Classification** | Linear head on OpenCLIP embeddings — 9 synthetic-drawing categories (any other drawing is still answered as one of the 9) |
| **Structure search** | GNN (GIN) — embeds DXF as a graph (k-NN 8) · 256-dim · trained with category labels |
| **Image search** | OpenCLIP ViT-L/14 (`datacomp_xl_s13b_b90k`) · 768-dim |
| **Region detection** | D-FINE S (ONNX) — title block / dimension area / parts table |
| **Vector search** | ChromaDB 3-channel (image 2,840 · text 2,837 · gnn 2,340) · text embedding `snowflake-arctic-embed-l-v2.0` + `bge-reranker-v2-m3` reranking |
| **LLM analysis** | Ollama Gemma 4 / Qwen3.5 (RAM-based auto/manual selection) · context injection + HallucinationDetector |
| **Backend/Frontend** | FastAPI (9 routers · 42 endpoints · SSE streaming) · Next.js 16 + React 19 + Tailwind v4 (6 screens · phone layout below 980px) + Three.js 3D viewer / Streamlit (legacy) |
| **Multi-CAD** | DWG (ODA) · STEP (CadQuery) · IGES (OCP) · STL |
| **Photo drawings · Phone layout** | Registers a photo of a paper drawing: the server flattens it and evens out the lighting into a cleaned copy, which goes through a confirmation dialog before registration (PNG·JPG; the original photo is the default display image) · phones connect through the PC's address. When a worker (WSL and GPU) is configured, the dialog can also make a redraw by Unlimited-SVG ("복원본", SVG) and register it as the display image if the person picks it; indexing and text recognition still use the cleaned copy. The redraw did not clear the measured thresholds, so it is never the default. Not verified on a real phone or camera — [details](./01_CAD/README.md#사진-도면-등록과-폰-화면) (Korean) |
| **Measurements (v6.0)** | Patent-text search nDCG@10 **0.704** (HUPD, 3,930 documents · 128 queries; text embedding + reranker measured on the text channel alone, not with the app's blended scoring formula; 0.700 with Korean query expansion on) · median text-search response with the reranker on **0.13 s** (2,840-drawing index, 9 queries after one warm-up, this PC's GPU) · measured on synthetic data and patent text; nothing was measured on real drawings — [known limitations](./01_CAD/README.md#알려진-한계) (Korean) |
| **Deploy · Quality** | Docker Compose 2-service (app·ollama, embedded ChromaDB; its model paths now point at the v6 files and the old channel weights were removed; the image has not been built or run with these changes, see known limitations) · pytest: app **1,050** + `training` **964** |

*The v5.6 model-performance figures (classification accuracy, GNN recall, detection mAP, etc.) were removed from this table. The data and weights from that time no longer exist, so they cannot be reproduced or compared with v6 figures. v6 measurements and their basis are in [`01_CAD/training/RESULTS.md`](./01_CAD/training/RESULTS.md) (Korean).*

**Highlights** — models combined by role (OpenCLIP · arctic-embed · bge-reranker · D-FINE S · GIN · PaddleOCR) · in v6, **measured baselines first, checked licenses, then re-selected the models** (YOLO (AGPL) removed from the app) · **graph-based (GNN) structural similarity search** of DXF · LLM **hallucination verification** · full-stack + MLOps end to end (modeling → FastAPI → Next.js → Docker)

📂 [01_CAD](./01_CAD) · 📄 [Detailed README](./01_CAD/README.md) · 📄 [Problem-definition spec](./01_CAD/app/PROJECT_SPEC.md)

---

## 🏥 02_MediWay — Hospital Wayfinding + Senior-Accessibility Web App

> **A wayfinding service for patients and seniors who get lost in hospitals — evolving from a single-hospital demo into a multi-tenant SaaS.**

| Item | Detail |
|------|------|
| **Problem / Users** | Hard to navigate large hospitals · no visit-route management / patients & guardians (seniors) · staff · admins |
| **v1.0 core** | QR anonymous session (24h TTL) · **Dijkstra wayfinding** (4 floors · 30+ POI) · shared visit plans · staff-code invites · admin console |
| **Auth · Security** | Email + Kakao·Naver·Google OAuth (Cloud Functions) · RBAC · RTDB Security Rules data isolation |
| **Stack** | React 18 · TypeScript · Vite · Tailwind · Zustand · Leaflet · react-hook-form+zod · Firebase (RTDB·Auth·Functions `asia-northeast3`) · Vitest |

**Progress so far (PlusUltra v2.0 — ⚠️ unmerged development-branch work, not included in this public copy · 35 pages · 91 components)**

| Phase | Work |
|-------|----------|
| **P1 · Multi-Tenant** | SaaS conversion — `/h/:slug` tenant routing · runtime white-label theme (CSS custom properties) · Custom Claims Functions · hospitalId-based security rules · platform-admin console |
| **P2 · Accessibility** | **Full-scale senior mode** · WAI-ARIA tab keyboard navigation |
| **P3 · Route expansion** | Parking adapter · inpatient/checkup indoor routes |
| **P4 · Polish** | Senior mode · **TTS voice guidance** · **emergency button** polish · visit-plan data normalization |
| **P4.U · Senior UX** | SeniorHome 4-tile launcher · family contacts · desktop 2-column home · cyan color-system migration |

**Highlights** — healthcare + **accessibility (a11y) engineering** (senior mode · TTS · emergency button · WAI-ARIA) · single demo → **multi-tenant SaaS + white-label** · **tenant data isolation** via Firebase Custom Claims

📂 [02_MediWay](./02_MediWay) · 📄 [Detailed README](./02_MediWay/README.md) · 📄 [Phase specs (A–G)](./02_MediWay/mediway/docs)

---

## 💪 03_helchanggpt — HelChangGPT v2 · Local AI Health Coach

> **Log meals, strength training, and walks in one sentence; the coach answers with numbers computed from those records.**
> *v1 was a KDT Cohort 12 team project ([HelChangGPT](https://github.com/HorangEe02/KNU_KDT_12th/tree/main/Phase11)); v2 picks up its flow and was redesigned solo.*

[![Preview of HelChangGPT v2 meal logging: a sentence becomes food cards](./03_helchanggpt/docs/media/meal-text.webp)](./03_helchanggpt/README.md#기능-시연)

| Item | Detail |
|------|------|
| **Logging** | One sentence → rule-based parsing → confirmation card → save (profile · meals by text or voice · workout diary) |
| **Recommendations** | Plans the remaining meals (excluding allergens and avoided foods) · weekly workout plan built from the profile, with sourced reasons |
| **Safety** | Screens for self-harm, emergencies, and medical questions before answering; crisis messages get only fixed guidance and the 109 hotline |
| **Models** | All run on the PC (no external AI API) — d1-2B does the safety screening, LFM3 re-checks self-harm candidates. Replies are still templates; LLM-written replies are the next step |
| **Architecture** | LangGraph.js graph · Node `node:http` + SQLite server · Android WebView app (GPS walks · step sensor · speech recognition) paired with the PC over AES-256-GCM |
| **Data** | 23,435 foods from Korean public data (MFDS · RDA) |
| **Quality** | **415** tests passing · evaluation sentences and failed experiments are recorded in the [model notes](./03_helchanggpt/docs/MODELS.md) (Korean) |

*For personal study and research. Not a medical device; it does not diagnose or prescribe.*

📂 [03_helchanggpt](./03_helchanggpt) · 📄 [Detailed README](./03_helchanggpt/README.md) · 📄 [Design](./03_helchanggpt/docs/DESIGN.md) · 📄 [Data](./03_helchanggpt/docs/DATA.md) (Korean)

---

## 🏭 04_AJIN — AJIN Compliance · Manufacturing-Domain AI Assistant

> **"An AI console that handles every workflow for 650 employees — staff search / document drafting / onboarding / regulatory monitoring / HR / equipment SPC — on one screen."**
> *In-house assistant for AJIN Industries (KOSDAQ 013310) · 2026 KNU × AJIN SILLI competition (DX track) submission — 🏆 Popularity Award*

| Item | Detail |
|------|------|
| **Domain** | Auto-parts manufacturing (Hyundai·Kia supplier) — 27 depts × 6 sites × 6 overseas subsidiaries |
| **6 features** | A. search · B. drafting · C. chatbot · D. regulatory monitoring · E. HR · F. equipment SPC |
| **API scale** | FastAPI OpenAPI **215 paths / 229 endpoints** · JWT + RBAC + audit logging |
| **LLM router** | Ollama (qwen3.5 · exaone-deep · gemma4) ↔ Vertex AI Gemini (`asia-northeast3`, no-training guarantee) runtime switch |
| **Regulatory automation** | Auto-monitoring of Korean regulations — OSHA·customs·MSDS·ISO·OEM quality·EU CBAM, etc. |
| **Data** | 15+ SQLite DBs (per domain) · **ChromaDB RAG** (regulations·manuals·precedents·contracts) · Redis (LLM cache) |
| **Frontend** | React + Vite + TypeScript + Zustand + Plotly (6 feature routes) |
| **Infra** | Cloud Run · Firebase Hosting · Supabase · Docker (Celery/Postgres/Supabase compose) |
| **Status** | Portfolio archive — cost-incurring production backend resources (Cloud Run/Firebase rewrites/DB/Storage/LLM) are decommissioned; UI is previewable through the [static Vercel deployment](https://dist-two-omega-62.vercel.app/) and [`uiux/`](./04_AJIN/uiux) screenshots/design system |

**Highlights** — large **215-endpoint API surface** across 6 domains · **local-LLM ↔ cloud-Gemini hybrid router** · regulatory RAG auto-monitoring · **award-winning** entry grounded in a real manufacturing enterprise

📂 [04_AJIN](./04_AJIN) · 🌐 [Static view](https://dist-two-omega-62.vercel.app/) · 📄 [Detailed README](./04_AJIN/README.md) · 🎬 [Demo script](./04_AJIN/DEMO_SCRIPT.md)

---

## 🧰 Combined Tech Stack

| Area | Technologies |
|------|------|
| **Languages** | Python 3.11 · TypeScript 5~6 |
| **Deep learning · CV** | PyTorch · OpenCLIP ViT-L/14 · D-FINE S (ONNX) · PaddleOCR |
| **GNN** | PyTorch Geometric · GIN (Graph Isomorphism Network) |
| **Search · RAG** | ChromaDB (multi-channel vector DB) · snowflake-arctic-embed · Cross-encoder Reranker · multimodal RAG |
| **LLM** | Ollama (qwen3.5 · exaone · gemma4) · llama.cpp · LangGraph.js · Vertex AI Gemini · hybrid router · hallucination verification · JSON-constrained reasoning models |
| **Backend** | FastAPI (REST·SSE·OpenAPI) · Firebase (RTDB·Auth·Functions) · PostgreSQL · Redis · SQLite · Supabase (Postgres·RLS) |
| **Frontend · Mobile** | Next.js 16 · React 18/19 · Tailwind · Three.js · Vite · Zustand · Leaflet |
| **Infra · Quality** | Docker Compose · Cloud Run · Firebase Hosting · Supabase · pytest (CAD Vision app 1,050 · training 964) · Vitest · RBAC · Security Rules |

---

## 🗂 Repository Layout Convention

| Folder | Structure |
|--------|-----------|
| `01_CAD` · `03_helchanggpt` · `04_AJIN` | project content directly under the numbered folder |
| `02_MediWay` | intro README + app root `mediway/` |

**License** — repository-wide viewing-purpose copyright notice ([LICENSE](./LICENSE)); `03_helchanggpt` ([MIT](./03_helchanggpt/LICENSE); its food DB is under KOGL Type 1) and `04_AJIN` ([MIT](./04_AJIN/LICENSE)) carry their own.

---

## 🔗 Links

| | |
|------|------|
| **This repo** | Competition and self-directed projects (CAD Vision · MediWay · HelChangGPT v2 · AJIN) |
| **KDT Cohort 12 portfolio** | [HorangEe02/KNU_KDT_12th](https://github.com/HorangEe02/KNU_KDT_12th) — 13 course projects |
| **Notion portfolio** | [Open](https://www.notion.so/31879104c6f38039a53cfaa4b64ef712) |

---

> 📌 Large/sensitive assets — data, model weights (`.pt`), vector DBs, 3D scans, production secrets — are not included in the repository.
> Each project folder contains its own detailed README with setup and architecture.
