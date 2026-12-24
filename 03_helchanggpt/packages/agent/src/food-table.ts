// Hand-made tables for meal logging (docs/DATA.md 7절). Serving sizes are rough adult portions, not nutrition analysis.

// One adult serving per DB category: grams and the counter word shown on the card ('1그릇').
export const CAT_SERVING: Record<string, { g: number; unit: string }> = {
  rice: { g: 400, unit: '그릇' }, porridge: { g: 300, unit: '그릇' }, noodle: { g: 650, unit: '그릇' },
  soup: { g: 400, unit: '그릇' }, jjigae: { g: 400, unit: '그릇' }, steamed: { g: 200, unit: '인분' },
  grill: { g: 150, unit: '인분' }, jeon: { g: 150, unit: '인분' }, stirfry: { g: 200, unit: '인분' },
  braised: { g: 80, unit: '접시' }, namul: { g: 70, unit: '접시' }, saengchae: { g: 70, unit: '접시' },
  kimchi: { g: 50, unit: '접시' }, pickle: { g: 30, unit: '접시' }, jeotgal: { g: 15, unit: '숟가락' },
  sauce: { g: 15, unit: '숟가락' }, fried: { g: 150, unit: '인분' }, bread: { g: 100, unit: '개' },
  drink: { g: 250, unit: '잔' }, dairy: { g: 200, unit: '컵' }, meat: { g: 150, unit: '인분' },
  grain: { g: 100, unit: '인분' }, legume: { g: 30, unit: '줌' }, vegetable: { g: 70, unit: '접시' },
  fruit: { g: 150, unit: '개' }, null: { g: 100, unit: '인분' },
};

// Common dishes the hand list (core.diet.FOODS) has no portion for.
export const EXTRA_SERVING: Record<string, { g: number; unit: string }> = {
  돼지국밥: { g: 600, unit: '그릇' }, 순대국밥: { g: 600, unit: '그릇' }, 뼈해장국: { g: 600, unit: '그릇' },
};

// What people say (spaces removed) → the DB's name for it; the hand list's name when the DB has no row.
export const SYNONYMS: Record<string, string> = {
  밥: '쌀밥', 흰쌀밥: '쌀밥', 흰밥: '쌀밥', 공기밥: '쌀밥', 김치: '배추김치', 계란: '달걀', 삶은달걀: '달걀_삶은것', 계란후라이: '달걀후라이',
  계란프라이: '달걀후라이', 달걀프라이: '달걀후라이', 돈까스: '돈가스', '냉면(물)': '물냉면', 제육: '제육볶음',
  치킨: '닭튀김', 후라이드치킨: '닭튀김', 프라이드치킨: '닭튀김', 삼겹살: '삼겹살구이', 자장면: '짜장면',
  죽: '흰죽', 빵: '빵', 계란말이: '달걀말이', 계란찜: '달걀찜', /* 빵: a word of its own, searched as said */ 아메리카노: '커피_아메리카노', 방울토마토: '토마토_방울토마토_생것', 닭가슴살: '닭고기_가슴(껍질제거)_삶은것',
};

// Non-franchise sources, home cooking first (DB `origin`).
export const ORIGIN_ORDER = ['home', 'restaurant', 'restaurant-recipe', 'cafeteria', 'school-mid', 'school-elem'];

// Never read as food in a sentence.
export const NOT_FOOD = ['물', '약', '영양제', '식사', '음식', '끼니'];
