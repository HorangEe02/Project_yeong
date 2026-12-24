// Run: node --test test/avoid.test.ts
// The allergy / avoided-food sheet: toggle lists, ingredient dictionary, save rules, blockedBy.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ALLERGENS, DISLIKES, SEARCHABLE, INGREDIENTS, TAG_IDS, blockedBy, nameOnly, validateAvoid } from '../src/avoid.ts';
import { DISHES } from '../src/dish-table.ts';

test('the toggles are v1\'s 10 allergens and 6 avoided foods, in order', () => {
  assert.deepEqual(ALLERGENS.map(c => c.label), ['우유/유제품', '계란', '땅콩', '견과류', '밀/글루텐', '대두/콩', '갑각류', '생선', '조개류', '복숭아']);
  assert.deepEqual(DISLIKES.map(c => c.label), ['돼지고기', '소고기', '닭고기', '해산물', '유제품', '매운 음식']);
  for (const c of SEARCHABLE) assert.ok(![...ALLERGENS, ...DISLIKES].some(t => t.label === c.label), c.label);
});
test('ids are unique, and every id the dictionary names exists', () => {
  const ids = [...ALLERGENS, ...DISLIKES, ...SEARCHABLE].map(c => c.id);
  assert.equal(new Set(ids).size, ids.length);
  const typedOnly = ['sesame', 'perilla']; // no toggle: only a typed word (깨, 들깨 ...) reaches these
  for (const [w, list] of Object.entries({ ...INGREDIENTS, ...TAG_IDS })) for (const id of list) assert.ok([...ids, ...typedOnly].includes(id), `${w}: ${id}`);
});
test('hidden ingredients carry their allergens', () => {
  const d = (ingredients: string[]) => ({ name: '테스트', ingredients, tags: [] });
  const a = (allergens: string[]) => ({ allergens, dislikes: [], other: [] });
  assert.equal(blockedBy(d(['두부', '새우젓']), a(['crustacean'])), '갑각류');
  assert.equal(blockedBy(d(['간장']), a(['wheat'])), '밀/글루텐');
  assert.equal(blockedBy(d(['굴소스']), a(['shellfish'])), '조개류');
  assert.equal(blockedBy(d(['멸치육수']), { allergens: [], dislikes: ['seafood'], other: [] }), '해산물');
  assert.equal(blockedBy(d(['양파', '두부']), a(['crustacean'])), null);
});
test('the spicy tag is the 매운 음식 dislike, and a dish name alone can block', () => {
  assert.equal(blockedBy({ name: '제육볶음', ingredients: ['돼지고기'], tags: ['spicy'] }, { allergens: [], dislikes: ['spicy'], other: [] }), '매운 음식');
  assert.equal(blockedBy({ name: '새우볶음밥', ingredients: ['쌀'], tags: [] }, { allergens: ['crustacean'], dislikes: [], other: [] }), '갑각류');
});
test('a free word not in the dictionary is matched by name only, and is listed as such', () => {
  const a = { allergens: [], dislikes: [], other: ['키위', '오이'] }; // 오이 is in INGREDIENTS, 키위 is not
  assert.deepEqual(nameOnly(a), ['키위']);
  assert.equal(blockedBy({ name: '키위요거트', ingredients: ['요거트'], tags: [] }, a), '키위');
  assert.equal(blockedBy({ name: '오이무침', ingredients: ['오이'], tags: [] }, a), '오이');
});
test('a typed word the dictionary knows blocks by its ids, like a toggle', () => {
  const dish = (n: string) => DISHES.find(d => d.name === n)!;
  const typed = (w: string) => ({ allergens: [], dislikes: [], other: [w] });
  assert.equal(blockedBy(dish('계란말이'), typed('달걀')), '달걀'); // the table spells it 계란
  assert.equal(blockedBy(dish('불고기 백반'), typed('새우')), '새우'); // 기본반찬 → 새우젓
  assert.equal(blockedBy(dish('라면'), typed('새우')), '새우'); // 라면스프
  assert.equal(blockedBy(dish('도라지나물'), typed('깨')), '깨'); // 참기름 is sesame oil
  assert.equal(blockedBy(dish('도라지나물'), typed('들깨')), null); // perilla is not sesame
  assert.equal(blockedBy(dish('고사리나물'), typed('들깨')), '들깨'); // 들기름
});
test('prototype words are harmless: no throw, nothing blocked', () => {
  for (const w of ['constructor', '__proto__', 'toString', 'hasOwnProperty', 'valueOf']) {
    const a = validateAvoid({ allergens: [], dislikes: [], other: [w] });
    assert.deepEqual(DISHES.filter(d => blockedBy(d, a) !== null).map(d => d.name), [], w);
    assert.deepEqual(nameOnly(a), [w]);
  }
});
test('other words are trimmed, compared without spaces, unique, at most 10', () => {
  assert.deepEqual(validateAvoid({ allergens: ['egg', 'egg'], dislikes: [], other: ['  키  위 ', '키위'] }), { allergens: ['egg'], dislikes: [], other: ['키 위'] });
  assert.throws(() => validateAvoid({ allergens: ['nope'], dislikes: [], other: [] }), /allergens/);
  assert.throws(() => validateAvoid({ allergens: [], dislikes: ['egg'], other: [] }), /dislikes/);
  assert.throws(() => validateAvoid({ allergens: [], dislikes: [], other: Array.from({ length: 11 }, (_, i) => `말${i}`) }), /other/);
  assert.throws(() => validateAvoid({ allergens: [], dislikes: [], other: ['가'.repeat(21)] }), /other/);
});
test('a short dictionary word inside a longer one does not fire (longest match), and seaweed is not 해산물', () => {
  const none = (dislikes: string[], allergens: string[] = []) => ({ allergens, dislikes, other: [] });
  assert.equal(blockedBy({ name: '굴비구이', ingredients: ['굴비'], tags: [] }, none([], ['shellfish'])), null);
  assert.equal(blockedBy({ name: '굴비구이', ingredients: ['굴비'], tags: [] }, none([], ['fish'])), '생선');
  assert.equal(blockedBy({ name: '김치볶음밥', ingredients: ['쌀'], tags: [] }, none(['seafood'])), null);
  assert.equal(blockedBy({ name: '미역국', ingredients: ['미역'], tags: [] }, none(['seafood'])), null);
});
test('a word that contains a shorter dictionary word carries all of its ids', () => {
  const DIFFERENT_WORDS: [string, string][] = [
    ['굴비', '굴'], // 굴비 is a dried croaker, not an oyster
    ['땅콩', '콩'], // a peanut is not a soybean
    ['땅콩버터', '콩'], // same
    ['땅콩버터', '버터'], // peanut butter has no dairy
    ['쌀국수', '국수'], // rice noodles have no wheat
    ['햄버거', '햄'], // a hamburger is not ham
    ['스파게티', '게'], // spaghetti is not a crab
    ['들깨', '깨'], // perilla seed is not sesame
  ];
  const bad: string[] = [];
  for (const [a, ia] of Object.entries(INGREDIENTS)) for (const [b, ib] of Object.entries(INGREDIENTS)) {
    if (a === b || !a.includes(b) || DIFFERENT_WORDS.some(([x, y]) => x === a && y === b)) continue;
    const miss = ib.filter(id => !ia.includes(id));
    if (miss.length) bad.push(`${a} lacks ${miss} from ${b}`);
  }
  assert.deepEqual(bad, []);
});
test('longest match never hides an id the shorter word carries', () => {
  const a = (allergens: string[], dislikes: string[] = []) => ({ allergens, dislikes, other: [] });
  assert.equal(blockedBy({ name: '빵가루튀김', ingredients: ['빵가루'], tags: [] }, a(['egg'])), '계란');
  assert.equal(blockedBy({ name: '고추장찌개', ingredients: ['고추장'], tags: [] }, a([], ['spicy'])), '매운 음식');
});
