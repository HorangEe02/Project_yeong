# 음식 · 영양제 DB: 공개 원천으로 새로 만들기

작성 2026-11-18. 상태: 계획 (아직 내려받지 않음)

## 1. 원칙

- **공개 원천에서 직접 받아 새로 만든다.** 다른 프로젝트에서 만든 가공 결과물(표, 대응표, 사전)은 가져오지 않는다.
  - 다른 앱이나 서비스에서 뽑아낸 자료는 어떤 형태로도 쓰지 않는다.
  - 코드와 표는 이 저장소에서 새로 쓴다.
- 이용 조건이 「상업 이용 가능 + 출처 표시」 이하인 원천만 쓴다. 조건을 확인하지 못한 원천은 받지 않는다.
- 원본 파일은 저장소 밖(또는 `.gitignore`된 `data-raw/`)에 두고, 저장소에는 **받는 스크립트 · 변환 스크립트 · 작은 결과물 · 매니페스트**만 넣는다.
- 공공데이터포털 · 식품안전나라 인증키는 각자 발급받아 git에서 제외된 로컬 파일에만 둔다(`.gitignore`, `tools/data/fetch.mjs` 참고). 스크립트가 직접 읽고 오류 메시지에서는 가린다.

## 2. 원천

### 2.1 음식

| 원천 | 쓰는 것 | 이용 조건 | 확인 |
|---|---|---|---|
| 식약처 식품영양성분 DB (음식) | 음식 이름, 1회 제공량, 영양소, **식품 대분류**(밥류 · 국 및 탕류 · 찌개 · 구이류 …) | 공공누리 제1유형(출처 표시) | 받을 때 공공데이터포털 상세에서 다시 확인 |
| 농촌진흥청 국가표준식품성분표 10.4 (원재료) | 원재료 100g당 성분 | **미확인** | 이용 조건 확인 전에는 받지 않음 |
| 2025 한국인 영양소 섭취기준 (보건복지부 · 한국영양학회) | 하루 권장 · 상한 (영양제 분석, 부족 · 과다 판단) | 출처 표시 | 공공누리 유형 미확인 |

일본 식품성분표 값으로 빈칸을 채우는 방식은 쓰지 않는다(이용 조건 미확인).

### 2.2 영양제

| 원천 (공공데이터포털 번호) | 쓰는 것 | 이용 조건 |
|---|---|---|
| 식약처 C003 건강기능식품 품목제조신고 (15061756) | 국내 제품명 · 제조사 · 섭취방법 · 주의사항 · 표시량 | 제한 없음 |
| 식약처 I0310 생산실적 (15074315) | 생산 중인 제품만 남기기 | 제한 없음 |
| 식약처 I-0050 개별인정형 (15074311), I-0040 기능성 원료인정 (15058359), I2710 고시형 원료 | 성분별 1일 섭취량 하한 · 상한, 주의사항, 인정 기능성 문구 | 제한 없음 (I2710은 받을 때 확인) |
| 식약처 I0760 건강기능식품 영양DB (15085712) | 원료명 분류 | 제한 없음 |
| 식약처 I2715 해외직구 위해식품 차단 (15057831), 반입 차단 성분 (15132686) | 위험 제품 · 성분 거르기 | 제한 없음 (15132686은 받을 때 확인) |
| 미국 NIH DSLD 라벨 API | 해외 브랜드 제품 성분 · 함량 (영어) | CC0 1.0 (라벨 사진 · PDF 제외) |

번호와 조건은 받을 때 각 상세 페이지에서 다시 확인하고 매니페스트에 적는다.

## 2.3 받는 경로 확인 (2026-11-18)

| 원천 | 경로 | 상태 |
|---|---|---|
| 음식 (식약처, 프랜차이즈 포함) | 공공데이터포털 표준데이터 15100070 `api.data.go.kr/openapi/tn_pubr_public_nutri_food_info_api` (2026-10-06 갱신) | **키 미등록**: 개인 키로 호출하면 `SERVICE_KEY_IS_NOT_REGISTERED_ERROR`. 포털에서 이 데이터 「활용신청」 필요 |
| 원재료 (농진청 국가표준식품성분표 기반) | 표준데이터 15100065 `tn_pubr_public_nutri_material_info_api` (2026-03-03 갱신) | 같은 이유로 활용신청 필요 |
| 가공식품 (참고) | 표준데이터 15100066 | 지금은 받지 않음 |
| 국내 영양제 C003 · I-0050 · I-0040 · I2710 · I0760 · I2715 | 식품안전나라 OpenAPI `openapi.foodsafetykorea.go.kr/api/<키>/<서비스>/json/<시작>/<끝>` | `sample` 키로 건수만 확인: C003 46,439 · I-0050 457 · I-0040 779 · I2710 555 · I0760 585 · I2715 5,179. 전체를 받으려면 **식품안전나라 인증키** 필요. I0310은 sample 응답이 JSON이 아니어서 다시 확인 |
| 해외 영양제 NIH DSLD | `api.ods.od.nih.gov/dsld/v9/` (키 없음) | 호출 됨. 라벨 214,780개. 검색 창 한도 때문에 브랜드 · 날짜별로 나눠 받아야 함 |

## 2.4 지금 가진 원본 (`data-raw/`, git 제외, 2026-11-18)

예전에 받아 둔 **공개 원본 파일만** 바꾸지 않고 두었다(가공 결과는 두지 않음). 출처 · 해시 · 받은 날은 `data-raw/manifest.json`에 적었다.

| 파일 | 줄 수 | 받은 판 | 원천 최신 (2026-11-18 확인) |
|---|---|---|---|
| 음식 표준데이터 CSV | 19,495 (대분류 25개, 업체명 모든 줄에 있음, 출처 식약처 19,398 · 농진청 97) | 2026-09-11 | 포털 갱신 2026-10-06 → 다시 받아야 함 |
| 식약처 음식DB xlsx | 19,617 | 2026-08-28 | 확인 안 함 |
| 농진청 식품성분표 10개정판 xlsx | (변환 때 셈) | 10개정판 | 원천 최신판은 10.4 → 확인 필요 |
| K-FIND 건강기능식품 xlsx | 5,556 | 2026-06-23 | 확인 안 함 |
| C003 품목제조신고 | 46,154 | 2026-11-03 | 46,439 (285개 늘어남) |
| I0310 생산실적 | 316,747 | 2026-11-03 | sample 응답 확인 실패 |
| I-0050 · I-0040 · I0760 · I2710 | 456 · 779 · 585 · 554 | 2026-11-03 | 457 · 779 · 585 · 555 |
| I2715 위해식품 · 15132686 반입차단 성분 | 5,066 · 316 | 2026-11-03 | 5,179 · (확인 안 함) |

- 음식 대분류 25개 중 「빵 및 과자류」 8,600 · 「음료 및 차류」 5,776이 대부분 프랜차이즈 줄이다. 분류별 기본 이미지는 이 25개로 만든다.
- 이 파일들로 변환 스크립트를 먼저 만들고, 키가 등록되면 원천에서 최신판을 받아 같은 스크립트로 다시 돌린다.

**NIH DSLD:** API는 IP당 시간당 1,000회 제한이 있어(DSLD API 안내) 라벨 214,780개를 하나씩 받으면 200시간이 넘는다. 전체 JSON 묶음은 `dsld.od.nih.gov/download`에서 받을 수 있지만 스크립트 접근이 막혀 있다(403). → 브라우저로 직접 받아 `data-raw/supplement/dsld/`에 두어야 한다.

## 3. 만드는 순서

1. **음식 1단계 (완료, 6절):** 식약처 음식 DB를 받아 `packages/core/data/foods.json`으로 변환한다.
   - 지금 식단코치 `FOODS` 76개의 영양소 9종(열량 · 탄수화물 · 단백질 · 지방 · 당류 · 나트륨 · 포화지방 + 1회 제공량 g)부터 맞춘다. 영양소는 나중에 늘린다.
   - 1회 제공량 값과 100g당 값을 함께 둔다. 값이 없으면 `null`(0과 구분).
   - 식약처 **식품 대분류**를 `category`로 그대로 쓴다 → 분류별 기본 이미지(4절)를 붙인다.
   - 외식 프랜차이즈 줄은 브랜드 이름이 들어 있으므로 첫 판에서는 뺄지 정한다(질문 1).
2. **음식 검증 (완료, 6절):** 기존 76개가 새 DB에서 같은 이름으로 찾아지는지, 열량 차이가 큰 것은 무엇인지 표로 낸다. `diet.core.js` 테스트가 그대로 통과해야 한다.
3. **영양제 1단계:** C003 + I0310로 국내 생산 중 제품 목록, I-0050 · I-0040 · I2710으로 성분 기준표를 만든다. 브랜드 사전과 번역은 새로 만든다.
4. **영양제 2단계:** DSLD는 받을 범위(브랜드 목록)를 정한 뒤 받는다.
5. 각 결과물마다 `data/manifest.json`에 원천 · 받은 날 · 이용 조건 · 원본 해시 · 줄 수를 적는다. 앱 화면 하단에 출처를 표시한다.

## 4. 기본 이미지

- 음식 사진은 음식마다 만들지 않는다. 사용자가 찍은 사진이 있으면 그것을, 없으면 **식약처 식품 대분류별 기본 이미지**를 쓴다(대분류 약 20~25개).
- 추천 카드에 쓰는 메뉴만 따로 사진을 만든다(지금 시안의 4장).
- 대분류 목록이 확정되면(3절 1단계 뒤) `docs/mockups/img/PROMPTS-categories.md`를 만들어 Codex 앱으로 생성한다. 촬영 톤은 `PROMPTS.md`의 썸네일 조건과 같다.

## 5. 결정 (2026-11-18, 사용자)

1. **외식 프랜차이즈 영양정보를 넣는다.** 업체 · 브랜드 이름을 함께 저장하고 화면에 보인다(`brand` 칸). 값은 업체 제공 영양정보라는 표시를 남긴다.
2. **농진청 국가표준식품성분표(원재료)를 쓴다.** 이 프로젝트는 지금 연구 · 학습 목적이다. 이용 조건은 받을 때 확인해 매니페스트에 적고, 배포나 상업 이용으로 바뀌면 다시 검토한다.
3. **영양제는 전부 넣는다.** 국내 C003 전체(원료용 신고 제외), K-FIND 건강기능식품, 해외 NIH DSLD 전체. 생산 중단 제품은 지우지 않고 표시만 한다.

## 6. 음식 1단계 결과 (2026-11-18)

`node tools/data/fetch.mjs food material && node tools/data/build-foods.mjs` → `packages/core/data/foods.json`

| 항목 | 값 |
|---|---|
| 원천 | 식약처 음식 15100070 (19,738줄) + 농진청 원재료성 식품 15100065 (3,704줄) |
| 결과 | **23,435줄** (3.2MB, gzip 0.6MB) |
| 뺀 줄 | 7줄: 100g당 1,000kcal이 넘는 마카롱 (지방 100%도 약 900kcal이므로 입력 오류). 완전히 같은 줄은 없었다 |
| 형식 | `columns` + `rows` 배열. 100g(또는 100ml, `unit`)당 값, 1회 제공량 `size`. 원천이 비운 값은 `null` |
| 분류 `cat` | 식약처 대분류 25종 → 기본 이미지 키 25개(`cat-<key>.jpg`) 1:1. 원재료 분류 17종도 같은 키로 묶음. 원재료 "기타"(곤충 · 추출물 29줄)만 `null` |
| 출처 `origin` | home(가정식 분석) · franchise(업체 제공, `brand`에 업체명) · restaurant · restaurant-recipe · school-elem · school-mid · cafeteria · raw(원재료) |
| 같은 코드 | 원천이 다른 음식에 같은 코드를 쓴 3건(참다랑어 등살/뱃살 등)은 뒤의 것에 `#2`, `#3`을 붙임 |
| 비어 있는 값 | 탄수화물 12,796줄 · 지방 13,332줄이 비어 있음 (대부분 프랜차이즈: 열량 · 단백질 · 당 · 나트륨만 공개) |

### diet-coach `FOODS` 76개와 비교 (`node tools/data/compare-foods.mjs`)

- 76개 중 41개를 찾음 (같은 이름, "음식_변형" 형태, 프랜차이즈 제외. 100ml 기준 값은 100g으로 봄)
- 100g당 kcal 차이 중앙값: 17%, 30% 넘게 다른 것 12개, 못 찾은 것 35개

| diet-coach 음식 | diet-coach kcal/100g | DB kcal/100g | 차이 | DB에서 찾은 이름 (출처) |
|---|---|---|---|---|
| 흰쌀밥 | 150 | - | 없음 |  |
| 곤약밥 | 73 | - | 없음 |  |
| 냉면(물) | 69 | - | 없음 |  |
| 불고기 | 210 | - | 없음 |  |
| 삼겹살 | 333 | - | 없음 |  |
| 닭가슴살 | 110 | - | 없음 |  |
| 닭가슴살 소시지 | 120 | - | 없음 |  |
| 후라이드치킨 | 260 | - | 없음 |  |
| 돈까스 | 280 | - | 없음 |  |
| 연어 | 200 | - | 없음 |  |
| 계란 | 150 | - | 없음 |  |
| 삶은 달걀 | 144 | - | 없음 |  |
| 계란후라이 | 207 | - | 없음 |  |
| 두부 | 80 | - | 없음 |  |
| 샐러드(드레싱X) | 27 | - | 없음 |  |
| 방울토마토 | 18 | - | 없음 |  |
| 저지방우유 | 45 | - | 없음 |  |
| 두유 | 58 | - | 없음 |  |
| 그릭요거트 | 95 | - | 없음 |  |
| 아메리카노 | 3 | - | 없음 |  |
| 프로틴쉐이크 | 43 | - | 없음 |  |
| 단백질바 | 400 | - | 없음 |  |
| 견과류믹스 | 600 | - | 없음 |  |
| 오트밀 | 375 | - | 없음 |  |
| 그래놀라 | 440 | - | 없음 |  |
| 콜라 | 42 | - | 없음 |  |
| 제로콜라 | 0 | - | 없음 |  |
| 오렌지주스 | 45 | - | 없음 |  |
| 맥주 | 42 | - | 없음 |  |
| 소주 | 111 | - | 없음 |  |
| 막걸리 | 46 | - | 없음 |  |
| 떡 | 230 | - | 없음 |  |
| 치즈 | 300 | - | 없음 |  |
| 초콜릿 | 533 | - | 없음 |  |
| 감자칩 | 533 | - | 없음 |  |
| 설렁탕 | 75 | 24 | +213% | 설렁탕 (home) |
| 순두부찌개 | 65 | 35 | +86% | 순두부찌개_김치 (home) |
| 고등어구이 | 260 | 142 | +83% | 고등어구이 (restaurant-recipe) |
| 미역국 | 20 | 12 | +67% | 미역국 (home) |
| 떡볶이 | 240 | 144 | +67% | 떡볶이 (home) |
| 제육볶음 | 240 | 151 | +59% | 제육볶음 (restaurant-recipe) |
| 갈비탕 | 83 | 54 | +54% | 갈비탕 (home) |
| 김밥 | 209 | 140 | +49% | 김밥 (home) |
| 콩나물무침 | 43 | 69 | -38% | 콩나물무침 (home) |
| 카페라떼 | 51 | 38 | +34% | 카페라떼 (restaurant-recipe) |
| 짬뽕 | 77 | 58 | +33% | 짬뽕 (home) |
| 소고기국밥 | 87 | 66 | +32% | 소고기 국밥 (restaurant-recipe) |
| 닭가슴살 샐러드 | 100 | 135 | -26% | 샐러드_닭가슴살 (home) |
| 참치김밥 | 216 | 174 | +24% | 김밥_참치 (home) |
| 배추김치 | 30 | 38 | -21% | 배추김치 (restaurant) |
| 깍두기 | 40 | 33 | +21% | 깍두기 (home) |
| 짜장면 | 123 | 153 | -20% | 짜장면 (restaurant-recipe) |
| 감자 | 77 | 64 | +20% | 감자_자심_생것 (raw) |
| 현미밥 | 143 | 172 | -17% | 현미밥 (home) |
| 된장찌개 | 38 | 46 | -17% | 된장찌개 (home) |
| 시금치나물 | 57 | 69 | -17% | 시금치나물 (home) |
| 피자 | 242 | 290 | -17% | 피자 (restaurant) |
| 비빔밥 | 120 | 142 | -15% | 비빔밥 (home) |
| 샌드위치 | 175 | 206 | -15% | 샌드위치 (restaurant) |
| 만두 | 200 | 234 | -15% | 만두_군만두 (home) |
| 칼국수 | 86 | 77 | +12% | 칼국수 (home) |
| 고구마 | 130 | 147 | -12% | 고구마_베니하루까_껍질제거_생것 (raw) |
| 베이글 | 270 | 306 | -12% | 베이글 (home) |
| 라면 | 91 | 82 | +11% | 라면 (home) |
| 햄버거 | 236 | 264 | -11% | 햄버거 (home) |
| 김치찌개 | 57 | 61 | -7% | 김치찌개 (restaurant) |
| 우동 | 75 | 71 | +6% | 우동 (restaurant-recipe) |
| 블루베리 | 50 | 48 | +4% | 블루베리_생것 (raw) |
| 식빵 | 275 | 264 | +4% | 식빵 (home) |
| 우유 | 65 | 67 | -3% | 우유 (raw) |
| 부대찌개 | 120 | 123 | -2% | 부대찌개 (home) |
| 사과 | 52 | 51 | +2% | 사과_감홍_생것 (raw) |
| 아이스크림 | 200 | 196 | +2% | 아이스크림_썬대 (restaurant) |
| 잡곡밥 | 145 | 146 | -1% | 잡곡밥 (home) |
| 바나나 | 76 | 77 | -1% | 바나나_생것 (raw) |
| 아몬드 | 583 | 581 | 0% | 아몬드_말린것 (raw) |

**읽는 법**
- 못 찾은 35개는 두 종류다.
  - **이름만 다름:** 흰쌀밥 → "쌀밥", 계란 → "달걀", 돈까스 → "돈가스", 냉면(물) → "물냉면". 검색할 때 동의어 사전이 필요하다.
  - **원천에 없음:** 소주 · 맥주 · 감자칩 · 단백질바 · 그래놀라 · 그릭요거트 · 저지방우유 · 제로콜라 같은 **가공식품**. 다음 원천은 식약처 식품영양성분DB(가공식품 포함, 347,334건, `FoodNtrCpntDbInfo03`)다.
- 30% 넘게 다른 12개 중 상당수는 diet-coach 값이 더 높다(설렁탕 75 vs 24, 떡볶이 240 vs 144). diet-coach 값은 어림값이었고, DB 값은 식약처 분석·산출값이다. 식단 기능에서는 DB 값을 쓴다.
- 비교는 "음식_변형"의 첫 줄만 본다(예: 순두부찌개 → 순두부찌개_김치). 같은 음식의 다른 변형·출처와 평균을 내지 않았다.


## 7. 성인 1인분 표 · 동의어 · 검색 순서 (2026-12-05)

식사 기록(`2026-12-05-meal-log-design`)이 쓰는 손으로 만든 표다. 코드는 `packages/agent/src/food-table.ts`, 검색은 `food-search.ts`다.

**1인분은 어림 기준이고 영양 분석값이 아니다.** DB의 1회 제공량(`size`)은 100g 기준값, 아이 분량, 여러 인분 세트가 섞여 있어 그대로 쓰지 않는다. 영양값 = DB의 100g(ml)당 값 × 1인분 g / 100이다. ml 줄은 g으로 본다(6절).

**1인분 g을 찾는 순서**
0. 프랜차이즈 줄은 업체가 적은 1회 제공량(`size`)을 쓴다. `size`가 100인 줄(치킨 브랜드 대부분, 769줄)은 100g당 값이라 "1인분"이 아니라 "100g"으로 보인다.
1. 손 목록 76개(`core.diet.FOODS`)의 분량. 줄 이름 전체 → "변형+기본"(짬뽕_굴 → 굴짬뽕) → 기본 이름(짬뽕) 순으로 맞춰 본다. 이름은 아래 동의어로 맞춘다(흰쌀밥 1공기 210g → DB "쌀밥").
2. 손 목록에 없는 흔한 요리: 돼지국밥 · 순대국밥 · 뼈해장국 600g 그릇.
3. 분류(`cat`)별 기본값:

| cat | 1인분 | cat | 1인분 | cat | 1인분 |
|---|---|---|---|---|---|
| rice | 400g 그릇 | jeon | 150g 인분 | fried | 150g 인분 |
| porridge | 300g 그릇 | stirfry | 200g 인분 | bread | 100g 개 |
| noodle | 650g 그릇 | braised | 80g 접시 | drink | 250g 잔 |
| soup | 400g 그릇 | namul | 70g 접시 | dairy | 200g 컵 |
| jjigae | 400g 그릇 | saengchae | 70g 접시 | meat | 150g 인분 |
| steamed | 200g 인분 | kimchi | 50g 접시 | grain | 100g 인분 |
| grill | 150g 인분 | pickle | 30g 접시 | legume | 30g 줌 |
| jeotgal | 15g 숟가락 | sauce | 15g 숟가락 | vegetable | 70g 접시 |
| fruit | 150g 개 | (없음) | 100g 인분 | | |

밥류는 볶음밥 · 덮밥이 같은 분류라 400g이다. 맨밥은 손 목록의 1공기 210g을 쓴다. 업체 상품(`brand`가 있는 줄)은 그 줄의 `size`를 쓴다(버거 1개, 피자 한 판은 전체 g).

**동의어(처음 목록, 말한 이름 → DB 이름)**
밥 · 흰쌀밥 · 흰밥 · 공기밥 → 쌀밥, 김치 → 배추김치, 계란 → 달걀, 삶은 달걀 → 달걀_삶은것, 계란후라이 · 계란프라이 · 달걀프라이 → 달걀후라이, 돈까스 → 돈가스, 냉면(물) → 물냉면, 제육 → 제육볶음, 치킨 · 후라이드치킨 · 프라이드치킨 → 닭튀김, 삼겹살 → 삼겹살구이, 자장면 → 짜장면, 아메리카노 → 커피_아메리카노, 방울토마토 → 토마토_방울토마토_생것, 닭가슴살 → 닭고기_가슴(껍질 제거)_삶은것. 모두 foods.json에서 이름을 확인했다. 6절에서 "일반 줄이 없다"고 본 치킨 · 삼겹살은 이름만 달랐다(닭튀김, 삼겹살구이).

**검색 순서** (같은 이름은 한 번만)
1. 업체 이름으로 시작하면("투썸플레이스 아메리카노") 그 업체의 줄이 먼저 온다. 업체 이름을 말하지 않으면 업체 줄은 맨 뒤다.
2. 업체 없는 요리 줄(간편조리세트 제외, 여러 인분이라서): 이름이 같은 줄(볶음밥_김치는 "김치볶음밥"과 같은 이름으로 본다) → 같은 요리의 변형(짬뽕_굴). 같은 단계에서는 가정식 → 식당 → 식당 레시피 → 급식 → 중학교 → 초등학교, 그다음 짧은 이름.
3. 2가 있으면 그 뒤에 손 목록(어림값) → 원재료 → 업체 줄.
4. 2가 없으면: 그대로 먹는 상태의 원재료 줄(과일 · 채소 · 유제품은 생것, 그 밖은 삶은것 · 구운것 · 찐것 · 볶은것, 표시 "원재료 기준") → 손 목록(표시 "어림값") → 업체 줄(표시 업체 이름) → 나머지 원재료. 어디에도 없으면 "찾지 못했어요".

**문장에서 음식 이름 찾기** (`scanFoods`): 위 이름(기본 이름, 변형+기본, 원재료 기본 이름, 손 목록, 동의어)만 음식으로 본다. 긴 이름 먼저. 한 글자 이름(배 · 감)은 따로 떨어진 말일 때만, "물 · 약 · 영양제"와 뒤에 "약 · 제"가 붙은 말(혈압약)은 음식이 아니다. 업체 이름은 뒤에 그 업체 메뉴 낱말이 올 때("맘스터치 싸이버거") 또는 이름이 음식으로 끝날 때(7번가피자, 교촌치킨) 음식 이름이 된다.


## 8. 식단 재료 표와 알레르기 · 표시 기준 (2026-12-06)

식단 짜기(`2026-12-06-meal-plan-allergy-design`)가 쓰는 손으로 쓴 표다. 코드는 `packages/agent/src/dish-table.ts`(음식 168개: 밥 3 · 국 27 · 반찬 53 · 외식 68 · 간식 17), 알레르기 사전과 거르는 함수는 `avoid.ts`다. 영양값은 이 표가 아니라 DB 값이다. 이 표는 어떤 음식에 무엇이 들어 있는지만 말한다.

### 8.1 만든 기준: 일반 조리법
- 한국의 **일반적인 가정식 · 식당 조리법** 기준으로 손으로 썼다. 문서 출처는 없다. 집마다 · 가게마다 다른 재료(예: 간장 양념 대신 액젓, 굴소스 유무)는 기본 재료로 두지 않았다.
- **안 보이는 재료를 일부러 적었다:** 육수(멸치 · 사골), 젓갈 · 액젓, 장류(된장 · 고추장 · 간장 · 쌈장 · 춘장), 굴소스, 마요네즈, 튀김옷 · 도우 · 치킨파우더, 데미글라스소스, 라면스프.
- 음식마다 연결한 DB 줄(`items`)은 모두 **성인 1인분 요리 줄**이다. 브랜드 줄(`brand`), 급식 줄(`school-elem` · `school-mid`), 원재료 줄(`raw`)은 쓰지 않았다. 그래서 **과일 · 우유 · 요거트 · 견과류는 간식에 없다**(알려진 한계: 이런 간식은 추천하지 못한다).
- 낱말은 `avoid.ts`의 `INGREDIENTS` 사전에 있는 것만 쓴다. **한 낱말은 걸릴 수 있는 모든 id에 대응한다**(새우젓 → 갑각류 · 새우 · 해산물). 가장 긴 낱말부터 맞추므로 스파게티의 "게"는 게가 아니다. **김 · 미역은 해산물로 세지 않는다.**
- **사용자가 직접 적은 말**이 사전 낱말이면(달걀 · 새우 · 깨) 켜고 끄는 항목처럼 그 낱말의 id로도 거른다(달걀 → 계란이 든 음식, 새우 → 새우젓 · 라면스프가 든 음식까지). 사전에 없는 말은 재료 낱말과 음식 이름에 그 글자가 든 것만 거르고, 카드에 그렇다고 적는다. 깨 · 참깨 · 참기름 · 깨소금은 `sesame`, 들깨 · 들기름 · 들깻가루는 `perilla`다. 이 둘은 켜고 끄는 항목이 없어 직접 적은 말로만 걸리고, 들깨는 깨로 세지 않는다.
- **아황산류는 표의 어떤 음식에도 걸리지 않는다**(말리거나 표백한 가공 재료의 처리라 일반 조리법의 재료로 적지 않았다). 그래서 이것을 고르면 식단 화면에 "아황산류는 말리거나 표백한 재료에 들 수 있어 재료 표로 걸러 낼 수 없어요"를 적는다.
- 백반 · 정식 같은 **세트 식사**에는 `기본반찬`이 붙는다. 곁들임 배추김치의 젓갈 알레르기(갑각류 · 새우 · 생선)만 담고, 매운 음식 · 해산물 같은 **안 먹는 음식은 담지 않는다**(반찬은 남길 수 있어서). 반찬 자체(계란말이, 오징어채)의 알레르기는 표에 담지 않았다.
- **정제된 식용유 자체는 알레르기로 표시하지 않았다.** 이것은 표시 면제가 아니라 임상적 판단이다(기름만 이유인 대두 표시는 남기지 않음).
- **라면스프**는 라면 표시에 흔한 알레르기의 합집합(밀 · 대두 · 생선 · 우유 · 유제품 · 쇠고기 · 돼지고기 · 닭고기 · 갑각류 · 새우 · 해산물)을 단다. 제품마다 다르므로 넓게 잡은 것이다.
- 블라인드 검토(`packages/agent/eval/dish-blind-review.md`, 원문 `eval/dish-blind-2026-12-06.json`): 표를 만든 쪽이 아닌 에이전트에게 음식 이름 168개와 알레르기 이름 19개만 주고 일반 조리법에서 들 수 있는 알레르기를 고르게 했다. 표가 못 거른 곳 182곳 → 2차 수정 뒤 66곳, 고치지 않은 곳과 이유는 그 문서에 적었다. 한 번만 했고 고친 뒤 다시 묻지 않았다.

### 8.2 표시(tag)의 뜻
| 표시 | 넣은 음식 |
|---|---|
| spicy | 눈에 띄게 매운 음식. 재료 중 하나라도 매우면(고추 · 청양고추 · 고춧가루 · 고추장 · 김치 · 고추기름: `INGREDIENTS`에서 spicy로 대응하는 낱말 전부) 식단 짜기는 그 음식도 매운 것으로 본다 |
| fried | 기름에 튀기거나 튀김옷을 입혀 부친 음식(전 · 부침개 포함) |
| raw | 날것이거나 거의 익히지 않은 동물성 음식 |
| alcohol | 표에 없음 |
| purine | 사골 · 등뼈 · 곰탕 육수, 내장 · 순대 · 곱창, 주재료가 새우 · 조개류 · 멸치 · 고등어 · 꽁치 · 정어리인 음식. 평범한 멸치육수는 넣지 않는다 |
| caffeine | 커피 음료 |

### 8.3 출처 (2026-12-06 조사)
| 쓰는 곳 | 출처 | 확인한 것 |
|---|---|---|
| 알레르기 검색 목록(`SEARCHABLE`) 9개 + 켜고 끄는 항목 | 식품의약품안전처 「식품등의 표시기준」 알레르기 유발물질 표시 대상(2018-04-26 일부개정, 식약처 고시 제2018-32호로 잣 추가). 목록은 [정책브리핑 보도](https://www.korea.kr/multi/visualNewsView.do?newsId=148890102)(2021-07-14)에서 읽었고, 개정고시는 [식약처 고시 안내 페이지](https://www.mfds.go.kr/brd/m_207/view.do?seq=14028)에서 잣 추가(제2018-32호)만 확인했다(목록 본문은 그 페이지에 없다). 고시 원문 자체는 열지 못했다 | **일치.** 표시 대상 19개 이름(알류 · 우유 · 메밀 · 땅콩 · 대두 · 밀 · 고등어 · 게 · 새우 · 돼지고기 · 복숭아 · 토마토 · 아황산류 · 호두 · 닭고기 · 쇠고기 · 오징어 · 조개류(굴 · 전복 · 홍합 포함) · 잣. 보도의 "22종"이 어떻게 센 숫자인지는 읽은 자료로 확인하지 못했다: 확인 필요)이 켜고 끄는 항목(우유 · 계란 · 땅콩 · 밀 · 대두 · 복숭아 · 조개류, 안 먹는 음식의 돼지 · 소 · 닭고기)과 검색 9개(메밀 · 고등어 · 게 · 새우 · 토마토 · 아황산류 · 호두 · 잣 · 오징어)로 빠짐없이 덮인다. 갑각류 · 생선 · 견과류 · 유제품 · 해산물은 표시 목록에 없는 이 앱의 묶음이다 |
| 위 목록의 **앞으로의 변경** | 식약처 게시판 항목 "[보도참고] 식품 알레르기 유발물질 표시대상 4종 추가"(2026-11-27, [링크](https://www.mfds.go.kr/brd/m_99/view.do?seq=50539)). 링크는 언론 보도 검색에서 찾았고, 그 페이지에서는 제목과 날짜만 읽었다(본문과 첨부는 열지 못함). 고시나 법령 원문이 아니라 보도 자료 안내다. 4종의 이름(참깨 · 들깨 · 아몬드 · 캐슈너트)과 시행일(2028-01-01)은 언론 보도로만 확인했고 보도자료 본문(첨부)은 열어 보지 못했다: **출처 확인 필요** | **차이 있음.** 시행되면 참깨 · 들깨 · 캐슈너트가 검색 목록에 없다(아몬드는 `견과류` 켜고 끄기로 걸린다). 검색 목록은 고치지 않았다. 참깨 · 들깨는 직접 적으면 재료 표로 거른다(8.1) |
| purine 표시 | 질병관리청 국가건강정보포털 「통풍」(2025-05-19 등록, 2026-05-18 수정, [링크](https://health.kdca.go.kr/healthinfo/biz/health/gnrlzHealthInfo/gnrlzHealthInfo/gnrlzHealthInfoView.do?cntnts_sn=6732)) | 피할 음식: 내장류(췌장 · 신장 · 간), 줄일 음식: 정어리 · 조개류 같은 해산물, 알코올. 같은 글이 "엄격한 식이 제한은 강력히 권고하지 않는다"고도 한다. **사골 · 멸치 · 고등어 · 꽁치 · 육수는 이 글에 없다.** 그 부분은 이 앱의 보수적 판단이고 확인 필요 |
| 〃 보조 | 대한류마티스학회 「통풍 환자 생활 수칙」(2022-12-01, [링크](https://rheum.or.kr/m/board/view.html?code=issue&num=3050)) | 음주 · 과식 · 과당 음료를 조절하라는 항목만 확인. 퓨린 음식 목록은 이 글에 없다 |
| caffeine · raw · alcohol (임신) | 질병관리청 국가건강정보포털 「식이영양(임산부)」(2020-05-14 등록, 2026-05-11 수정, [링크](https://health.kdca.go.kr/healthinfo/biz/health/gnrlzHealthInfo/gnrlzHealthInfo/gnrlzHealthInfoView.do?cntnts_sn=5214)) | 카페인 하루 300mg 이하, "익히지 않은 달걀 · 생선 · 고기 · 조개류 · 새싹채소 섭취를 주의", 임신 중 알코올은 "절대로 피해야" 함. **식약처 원문은 열지 못했다(출처 확인 필요)**; 이 글은 질병관리청 것이다 |
| 임신 중 추가 kcal | 같은 질병관리청 글: 임신 중기 340kcal, 후기 450kcal, 초기는 대개 추가 필요 없음. 이 글은 2020 한국인 영양소 섭취기준을 참고문헌으로 들지만 수치 옆에 출처를 적지 않았다. 「2020 한국인 영양소 섭취기준」(보건복지부 · 한국영양학회) 원문 표는 열어 보지 못했다: **원문 표 확인 필요** | 코드(`day-budget.ts`의 `pregExtra`)는 임신 14주 미만 +0, 14~27주 +340, 28주 이상 +450, 주수를 모르면 +0이다. 14주 · 28주 경계는 이 글에서 확인하지 못했다 |

임신 · 만성질환 기준은 일반 정보이고 진단 · 처방이 아니다.

## 9. 운동 추천의 근거와 종목 표시 (2026-12-06)

운동 추천(`2026-12-06-workout-recommend-design`)의 규칙과 이유 줄이 기대는 문서다. 이유 줄은 `packages/agent/src/workout-plan.ts`의 `LINES`에 고정 문장으로 있고, 줄마다 아래 약칭이 출처로 붙는다. 지침 문장이 없는 줄은 "앱 규칙"이다. 읽은 범위는 직접 읽은 만큼이다.

### 9.1 근거 표

| 약칭 | 문서 | 읽은 범위 | 쓰는 문장 |
|---|---|---|---|
| ACSM 2009 | ACSM Position Stand, Progression models in resistance training for healthy adults. MSSE 2009 (PMID 19204579) | 초록 | "large before small muscle group exercises, multiple-joint exercises before single-joint exercises" |
| ACSM 2026 | ACSM Position Stand, Resistance Training Prescription…: An Overview of Reviews. MSSE 2026 (PMID 41843416, PMC12965823) | 전문 | "higher volume (≥10 sets/muscle group/wk)"; "equipment type … did not consistently impact training outcomes" |
| ACSM 2009 감량 | ACSM Position Stand, Appropriate physical activity intervention strategies for weight loss…. MSSE 2009 (PMID 19127177) | 초록 | "Moderate-intensity PA between 150 and 250 min wk(-1) will provide only modest weight loss. Greater amounts of PA (>250 min wk(-1)) have been associated with clinically significant weight loss."; "Resistance training does not enhance weight loss but may increase fat-free mass and increase loss of fat mass" |
| WHO 2020 | Bull et al., WHO 2020 guidelines on physical activity and sedentary behaviour. BJSM 2020 (PMC7719906) | 전문 | 임신: "Avoid activities in supine position after the first trimester", "Avoid … activities which involve physical contact, pose a high risk of falling", "at least 150 min of moderate-intensity aerobic physical activity", "should be informed by their healthcare provider of the danger signs". 65세 이상: "varied multicomponent physical activity that emphasises functional balance and strength training at moderate or greater intensity on 3 or more days a week" |
| ICFSR 2021 | Izquierdo et al., International Exercise Recommendations in Older Adults. JNHA 2021 (PMC12369211) | 전문 | "Start at 30–40% of 1RM and progress to heavier loads of 70–80% 1 RM"; 균형 "1 – 2 sets of 4 – 10 different exercises emphasizing static and dynamic postures" |
| ACSM 2022 | Kanaley et al., Exercise/Physical Activity in Individuals with Type 2 Diabetes: ACSM consensus statement. MSSE 2022 (PMC8802999). **2형 당뇨 문서다.** | 전문 | 고혈압 칸: "Avoid heavy weight lifting or breath holding", "walking and cycling at a low to moderate intensity". 당뇨: "Minimum of 150 to 300 min/wk of moderate activity", "2-3 d/wk, but never on consecutive days", "10-15 repetitions per set, 1-3 sets", 인슐린과 "insulin secretagogues (i.e., sulfonylureas and meglitinides)"의 저혈당 위험. 합병증 칸: 망막병증(숨 참기 · 머리 위로 드는 동작 피하기), 말초신경병증("Limit exercise participation that may cause foot trauma"), 신장병("Avoid exercise that causes excessive increases in blood pressure") |
| Pescatello 2015 | Pescatello et al., Exercise for Hypertension: A Prescription Update. Curr Hypertens Rep 2015 (PMC4589552) | 전문 | "two to three sets of 10 to 12 repetitions for 8 to 10 exercises"; "150 min or more per week"; "should also consider the level of BP control, recent changes in antihypertensive drug therapy" |
| ACSM 2023 | ACSM Roundtable on NAFLD and physical activity. 2023 (PMC10069861) | 전문 | "At least 150 min/wk of moderate … physical activity"; "medical guidance from their treating physician may be required before starting" |
| ESSA 2026 | ESSA position statement on exercise for dyslipidaemia (PMID 41298153) | 초록 | "A combination … of aerobic … and resistance … training is optimal to improve lipid profile" |
| 부위 감량 | Vispute et al., The effect of abdominal exercise on abdominal fat. JSCR 2011 (PMID 21804427). Ramírez-Campillo et al., Regional fat changes induced by localized muscle endurance resistance training. JSCR 2013 (PMID 23222084) | 초록 | "Six weeks of abdominal exercise training alone was not sufficient to reduce abdominal subcutaneous fat"; "the training program was effective in reducing fat mass, but this reduction was not achieved in the trained body segment" |
| InBody | InBody Result Sheet Interpretation (au.inbody.com) | 웹 문서 | 체지방률 "For men, the healthy range is between 10-20%", "For women … 18-28%" |
| 대한비만학회 | BMI 18.5 / 23 / 25 / 30 / 35 | core `diet.core.js`에 이미 있는 기준 | BMI 18.5 미만, 25 이상, 30 이상 |

**찾았지만 규칙으로 넣지 않는 것**

- 65세 이상 강도: ICFSR 2021 "There is no need to wait months before introducing high-intensity training for older adults with frailty", WHO 2020 "moderate or greater intensity". 낮추라는 지침이 없다.
- 통풍: ACR 2020 지침(PMC10563586)의 생활 습관 절에 운동 권고가 없다.
- 역류성 식도염: ACG 2022 지침(PMC8754510)에 운동 권고가 없다.

**찾지 못한 것**

- 임신 중 무거운 중량 · 숨 참기, 엎드린 자세에 대한 문장. 읽을 수 있던 문서(WHO 2020, 캐나다 2019 지침 요약)에 없었다. 그래서 임신의 10~12회 구성은 "앱 규칙"이고, 엎드린 자세 규칙은 없다.
- 1형 당뇨 · 임신성 당뇨 전용 운동 지침. 당뇨 규칙은 2형 문서를 다른 유형에도 옮겨 쓴 것이다(등급 "해석").

**읽지 못한 것**: ACOG Committee Opinion 804 전문(유료), 2017 · 2025 ACC/AHA 고혈압 지침 원문, ADA 2016 성명, NSCA 2019 노인 저항운동 성명 전문, ESSA 2026 전문.

### 9.2 종목 표시(tag)의 뜻
`exercises.js`의 종목 87개에 세 표시를 달았고, 새 종목 2개는 균형 표시(발목 관절)를 갖는다.

| 표시 | 뜻 |
|---|---|
| 몸무게 하중 | 몸무게 전부나 대부분을 팔 · 상체로 드는 종목 |
| 뛰어오르기 | 제자리에서 뛰어오르는 동작을 되풀이하는 종목. 달리기는 해당하지 않는다 |
| 눕기 | 등을 바닥이나 평평한 벤치에 대고 하는 종목 |
| 균형 | 새 종목 2개(한 발 서기, 일렬 걷기). 주 근육 없음, 시간으로 함, 맨몸, 발목 관절 표시 |

- 블라인드 검토 기록: `packages/agent/eval/exercise-tags-review.md`, 원문 `eval/exercise-tags-blind-2026-12-06.json`. 초안을 쓴 쪽이 아닌 에이전트에게 종목 이름과 표시 뜻만 주었고, 달라진 곳은 표시하는 쪽으로 합쳤다. 숫자는 그 파일에 있다.
- **출처를 확인하지 않은 값:** 균형 종목 2개(한 발 서기, 일렬 걷기)의 MET 3은 목록에서 가장 가벼운 맨몸 값을 가져다 쓴 것이고 출처가 없다(`exercises.js`의 주석). 두 종목의 표시와 뜻도 이 앱에서 정한 것이다.
