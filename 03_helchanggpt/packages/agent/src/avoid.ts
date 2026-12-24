// The allergy / avoided-food sheet: the toggles, the ingredient dictionary, and the one check the meal planner uses.
import type { AvoidSet, UserData } from './state.ts';

export type Choice = { id: string; label: string };

export const ALLERGENS: Choice[] = [
  { id: 'milk', label: '우유/유제품' }, { id: 'egg', label: '계란' }, { id: 'peanut', label: '땅콩' }, { id: 'treenut', label: '견과류' },
  { id: 'wheat', label: '밀/글루텐' }, { id: 'soy', label: '대두/콩' }, { id: 'crustacean', label: '갑각류' }, { id: 'fish', label: '생선' },
  { id: 'shellfish', label: '조개류' }, { id: 'peach', label: '복숭아' },
];
export const DISLIKES: Choice[] = [
  { id: 'pork', label: '돼지고기' }, { id: 'beef', label: '소고기' }, { id: 'chicken', label: '닭고기' },
  { id: 'seafood', label: '해산물' }, { id: 'dairy', label: '유제품' }, { id: 'spicy', label: '매운 음식' },
];
// 식약처 「식품 등의 표시기준」 알레르기 유발물질 표시 대상 minus what a toggle above already means
// (알류, 우유, 땅콩, 대두, 밀, 복숭아, 조개류, 돼지고기, 쇠고기, 닭고기). The edition is cited in docs/DATA.md.
export const SEARCHABLE: Choice[] = [
  { id: 'buckwheat', label: '메밀' }, { id: 'mackerel', label: '고등어' }, { id: 'crab', label: '게' }, { id: 'shrimp', label: '새우' },
  { id: 'tomato', label: '토마토' }, { id: 'sulfite', label: '아황산류' }, { id: 'walnut', label: '호두' }, { id: 'pinenut', label: '잣' },
  { id: 'squid', label: '오징어' },
];

// Ingredient word → every id it can trigger, specific and general ([] = triggers nothing). Task 2's dish table may only use these words.
export const INGREDIENTS: Record<string, string[]> = {
  우유: ['milk', 'dairy'], 치즈: ['milk', 'dairy'], 요거트: ['milk', 'dairy'], 버터: ['milk', 'dairy'], 생크림: ['milk', 'dairy'],
  계란: ['egg'], 달걀: ['egg'], 마요네즈: ['egg'],
  땅콩: ['peanut'], 땅콩버터: ['peanut'],
  호두: ['treenut', 'walnut'], 잣: ['treenut', 'pinenut'], 아몬드: ['treenut'],
  밀가루: ['wheat'], 빵: ['wheat', 'egg', 'milk', 'soy'], 국수: ['wheat'], 라면: ['wheat'], 파스타: ['wheat'], 만두피: ['wheat'], 빵가루: ['wheat', 'egg', 'milk', 'soy'], 부침가루: ['wheat'],
  메밀: ['buckwheat'], 메밀국수: ['buckwheat', 'wheat'],
  두부: ['soy'], 콩: ['soy'], 콩나물: ['soy'], 두유: ['soy'], 된장: ['soy', 'wheat'], 청국장: ['soy'], 간장: ['soy', 'wheat'], 고추장: ['soy', 'wheat', 'spicy'], 쌈장: ['soy', 'wheat'],
  새우: ['crustacean', 'shrimp', 'seafood'], 새우젓: ['crustacean', 'shrimp', 'seafood'],
  게: ['crustacean', 'crab', 'seafood'], 꽃게: ['crustacean', 'crab', 'seafood'],
  생선: ['fish', 'seafood'], 고등어: ['fish', 'mackerel', 'seafood'], 멸치: ['fish', 'seafood'], 멸치육수: ['fish', 'seafood'], 참치: ['fish', 'seafood'], 연어: ['fish', 'seafood'],
  어묵: ['fish', 'wheat', 'seafood'], 액젓: ['fish', 'seafood'],
  조개: ['shellfish', 'seafood'], 굴: ['shellfish', 'seafood'], 굴소스: ['shellfish', 'seafood'], 홍합: ['shellfish', 'seafood'], 전복: ['shellfish', 'seafood'], 바지락: ['shellfish', 'seafood'],
  오징어: ['squid', 'seafood'], 낙지: ['seafood'], 굴비: ['fish', 'seafood'], 김: [], 미역: [], // seaweed is not 해산물 for this filter
  복숭아: ['peach'], 토마토: ['tomato'], 토마토소스: ['tomato'], 케첩: ['tomato'], 와인: ['sulfite'], 건포도: ['sulfite'],
  돼지고기: ['pork'], 삼겹살: ['pork'], 햄: ['pork'], 베이컨: ['pork'], 소시지: ['pork'],
  소고기: ['beef'], 쇠고기: ['beef'], 닭고기: ['chicken'], 닭가슴살: ['chicken'],
  고추: ['spicy'], 청양고추: ['spicy'], 고춧가루: ['spicy'], 김치: ['spicy'],
  쌀: [], 밥: [], 양파: [], 오이: [], 마늘: [], 파: [], 감자: [], 당근: [], 애호박: [], 시금치: [], 배추: [], 무: [], 사과: [], 바나나: [], 소금: [],
  // sesame / perilla have no toggle yet (식약처 adds them in 2028, DATA.md 8.3): only a typed word reaches these ids
  깨: ['sesame'], 참깨: ['sesame'], 참기름: ['sesame'], 깨소금: ['sesame'], 들깨: ['perilla'], 들기름: ['perilla'], 들깻가루: ['perilla'],
  // Words the dish table uses (Task 2). Plain foods and seasonings that trigger nothing in our lists:
  식용유: [], 설탕: [], 물엿: [], 식초: [], 겨자: [], 생강: [], 후추: [], 올리브유: [], 전분: [], 커피: [], 팥: [], 떡: [], 찹쌀: [], 당면: [],
  깻잎: [], 상추: [], 양상추: [], 쌈채소: [], 부추: [], 숙주: [], 버섯: [], 가지: [], 배: [], 양배추: [], 브로콜리: [], 피망: [], 열무: [], 우거지: [], 쑥갓: [], 고수: [], 라임: [],
  고사리: [], 도라지: [], 우엉: [], 연근: [], 파래: [], 단무지: [], 단호박: [], 고구마: [], 곤드레: [], 대추: [], 인삼: [], 도토리묵: [], 딸기: [],
  스파게티: ['wheat'], // the 게 inside 스파게티 is not a crab (see DIFFERENT_WORDS)
  쌀국수: [], // rice noodles: no wheat (see DIFFERENT_WORDS in avoid.test.ts)
  순두부: ['soy'], 유부: ['soy'], 춘장: ['soy', 'wheat'], 카레가루: ['wheat', 'milk', 'dairy', 'soy'], 라면스프: ['wheat', 'soy', 'fish', 'milk', 'dairy', 'beef', 'pork', 'chicken', 'crustacean', 'shrimp', 'seafood'], 돈가스소스: ['tomato', 'soy', 'wheat'], 햄버거: ['wheat', 'egg', 'milk', 'soy'], // bun, mayonnaise, cheese
  // Added by the blind review: 시판 된장 and bread carry 밀/대두; 보리 has gluten; 순대 is 당면 + 선지 + 밀 · 대두 filling; salad dressing is a 간장 or mayonnaise base.
  치킨파우더: ['wheat', 'soy', 'milk', 'dairy'], 도우: ['wheat', 'soy'], 데미글라스소스: ['wheat', 'soy', 'milk', 'dairy'], // fried-chicken coating mix, pizza/muffin dough, demi-glace
  기본반찬: ['crustacean', 'shrimp', 'fish'], // the 배추김치 that comes with every 백반 / 정식: its 젓갈 allergens, but not 매움 or 해산물 (a side dish can be left uneaten for a dislike)
  보리: ['wheat'], 순대: ['pork', 'soy', 'wheat'], 드레싱: ['soy', 'wheat', 'egg'],
  게맛살: ['crustacean', 'crab', 'fish', 'seafood', 'egg', 'wheat'], // surimi: fish paste, egg white, wheat starch, crab extract
  사골: ['beef'], 곱창: ['beef'], 등뼈: ['pork'], // bone broth and offal carry the animal
  동태: ['fish', 'seafood'], 북어: ['fish', 'seafood'], 코다리: ['fish', 'seafood'], 갈치: ['fish', 'seafood'], 삼치: ['fish', 'seafood'], 장어: ['fish', 'seafood'],
  가쓰오부시: ['fish', 'seafood'], 피시소스: ['fish', 'seafood'], 고추기름: ['spicy'],
};
// A dish tag → the ids it triggers.
export const TAG_IDS: Record<string, string[]> = { spicy: ['spicy'] };

const compact = (s: string) => s.replace(/\s+/g, '');
const ALL = [...ALLERGENS, ...DISLIKES, ...SEARCHABLE];
const label = (id: string) => ALL.find(c => c.id === id)!.label;
const WORDS = Object.keys(INGREDIENTS);

function pick(v: unknown, field: string, valid: Choice[]): string[] {
  if (!Array.isArray(v)) throw new RangeError(`${field}: list required`);
  for (const x of v) if (!valid.some(c => c.id === x)) throw new RangeError(`${field}: unknown choice`);
  return [...new Set(v as string[])];
}

export function validateAvoid(body: unknown): AvoidSet {
  const b = body as Record<string, unknown> | null;
  const allergens = pick(b?.allergens, 'allergens', [...ALLERGENS, ...SEARCHABLE]);
  const dislikes = pick(b?.dislikes, 'dislikes', DISLIKES);
  if (!Array.isArray(b?.other)) throw new RangeError('other: list required');
  const other: string[] = [];
  for (const x of b.other as unknown[]) {
    if (typeof x !== 'string') throw new RangeError('other: text required');
    const w = x.trim().replace(/\s+/g, ' ');
    if (w.length < 1 || w.length > 20) throw new RangeError('other: each word 1-20 chars');
    if (!other.some(o => compact(o) === compact(w))) other.push(w);
  }
  if (other.length > 10) throw new RangeError('other: at most 10 words');
  return { allergens, dislikes, other };
}

export function avoidView(u: UserData) {
  return { avoid: u.avoid ?? { allergens: [], dislikes: [], other: [] }, allergens: ALLERGENS, dislikes: DISLIKES, searchable: SEARCHABLE };
}

// Does a dictionary word for `id` occur in the dish name outside every longer dictionary word that also occurs (굴 inside 굴비)?
function inName(name: string, id: string): boolean {
  const spans = (w: string) => { const r: [number, number][] = []; for (let i = name.indexOf(w); i >= 0; i = name.indexOf(w, i + 1)) r.push([i, i + w.length]); return r; };
  const found = WORDS.filter(w => name.includes(w));
  return found.some(w => INGREDIENTS[w].includes(id) && spans(w).some(([a, b]) =>
    !found.some(v => v.length > w.length && spans(v).some(([c, e]) => c <= a && b <= e))));
}

type DishWords = { name: string; ingredients: string[]; tags: string[] };
// Does the dish carry `id` through an ingredient word, a tag or its name?
const hits = (d: DishWords, id: string) => d.ingredients.some(w => INGREDIENTS[w]?.includes(id)) || d.tags.some(t => TAG_IDS[t]?.includes(id)) || inName(d.name, id);

// The label of the first thing in `a` this dish hits, or null. Toggles by id; a typed word by its text inside an ingredient
// word or the name, and, when the dictionary knows it (달걀, 새우, 깨), also by its ids exactly like a toggle.
export function blockedBy(d: DishWords, a: AvoidSet): string | null {
  for (const id of [...a.allergens, ...a.dislikes]) if (hits(d, id)) return label(id);
  const name = compact(d.name);
  const ings = d.ingredients.map(compact);
  for (const o of a.other) {
    const w = compact(o), ids = Object.hasOwn(INGREDIENTS, w) ? INGREDIENTS[w] : []; // hasOwn: 'constructor' is not a word
    if (ings.some(x => x.includes(w)) || name.includes(w) || ids.some(id => hits(d, id))) return o;
  }
  return null;
}

// Free words the dictionary does not know: they can only be matched against the dish name.
export const nameOnly = (a: AvoidSet): string[] => a.other.filter(o => !WORDS.includes(compact(o)));
