// Run: node --test test/dish-table.test.ts
// The hand-written dish-to-ingredient table: every DB id is a complete adult dish row, every ingredient word is in the allergy dictionary.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { INGREDIENTS, blockedBy } from '../src/avoid.ts';
import { DISHES } from '../src/dish-table.ts';
import { foodById } from '../src/food-search.ts';

const ROLES = ['rice', 'soup', 'side', 'out', 'snack'], TAGS = ['spicy', 'fried', 'raw', 'alcohol', 'purine', 'caffeine'];
test('every dish opens a complete adult dish row of the DB', () => {
  for (const d of DISHES) for (const p of [...d.items, ...(d.variants ?? []).flatMap(v => v.items)]) {
    const c = foodById(p.id);
    assert.ok(c, `${d.name}: ${p.id}`);
    assert.ok(!c.brand && /^D[1347]/.test(p.id), `${d.name}: ${p.id} is a brand, raw or school row`); // Candidate has no origin; the id prefix is it
    for (const k of ['kcal', 'protein', 'sodium', 'sugar', 'satFat'] as const) assert.notEqual(c[k], null, `${d.name}: ${k}`);
    assert.ok(p.qty > 0 && p.qty <= 2, `${d.name}: qty`);
  }
});
test('dish names are unique, roles and tags are known, tips and variants only on eating-out rows', () => {
  assert.equal(new Set(DISHES.map(d => d.name)).size, DISHES.length);
  for (const d of DISHES) {
    assert.ok(ROLES.includes(d.role), d.name);
    for (const t of d.tags) assert.ok(TAGS.includes(t), `${d.name}: ${t}`);
    if (d.role !== 'out') assert.ok(!d.tips && !d.variants && d.items.length === 1 && d.items[0].qty === 1, d.name);
  }
  const n = (r: string) => DISHES.filter(d => d.role === r).length;
  assert.equal(n('rice'), 3);
  assert.ok(n('soup') >= 20 && n('side') >= 40 && n('out') >= 45 && n('snack') >= 10, 'about 150 dishes');
});
test('every ingredient word is classified in the allergy dictionary', () => {
  for (const d of DISHES) for (const w of d.ingredients) assert.ok(w in INGREDIENTS, `${d.name}: ${w}`);
});
test('hidden ingredients are written down for the usual suspects', () => {
  const ing = (name: string) => DISHES.find(d => d.name === name)!.ingredients;
  assert.ok(ing('김치찌개').some(w => INGREDIENTS[w].includes('crustacean') || INGREDIENTS[w].includes('fish')), '김치: 젓갈'); // 배추김치의 젓갈
  assert.ok(ing('된장찌개').some(w => INGREDIENTS[w].includes('soy')));
});
test('purine: rich bone broth, organ meat and heavy shrimp/shellfish/oily fish dishes carry the tag', () => {
  const words = ['사골', '등뼈', '곱창', '막창', '순대', '새우', '바지락', '홍합', '굴', '꽁치', '정어리', '고등어', '멸치']; // plain 멸치육수 is a background stock and is a different word
  const clams = '바지락 is a few clams for flavour, not a purine-heavy dish';
  const exempt: Record<string, string> = { 된장찌개: clams, '된장찌개 백반': clams, 김치순두부찌개: clams, '순두부찌개 백반': clams }; // dish name → reason
  for (const d of DISHES) {
    const hit = words.find(w => d.ingredients.includes(w) || (['순대', '곱창'].includes(w) && d.name.includes(w)));
    if (hit && !exempt[d.name]) assert.ok(d.tags.includes('purine'), `${d.name}: ${hit} but no purine tag`);
  }
});
test('commercial roux and ramen soup carry their usual allergens', () => {
  const dish = (n: string) => DISHES.find(d => d.name === n)!;
  const a = (allergens: string[], dislikes: string[] = []) => ({ allergens, dislikes, other: [] });
  assert.equal(blockedBy(dish('카레라이스'), a(['milk'])), '우유/유제품');
  assert.equal(blockedBy(dish('카레라이스'), a(['soy'])), '대두/콩');
  assert.equal(blockedBy(dish('라면'), a([], ['pork'])), '돼지고기');
  assert.equal(blockedBy(dish('라면'), a(['crustacean'])), '갑각류');
  assert.equal(blockedBy(dish('라면'), a(['shrimp'])), '새우');
  assert.equal(blockedBy(dish('라면'), a(['egg'])), '계란'); // a restaurant ramen comes with an egg
});
test('every kimbap carries the base fillings\' wheat and soy (간장-braised 우엉), like plain 김밥', () => {
  const a = (allergens: string[]) => ({ allergens, dislikes: [], other: [] });
  for (const n of ['김밥', '참치김밥', '김치김밥']) {
    const d = DISHES.find(x => x.name === n)!;
    assert.equal(blockedBy(d, a(['wheat'])), '밀/글루텐', n);
    assert.equal(blockedBy(d, a(['soy'])), '대두/콩', n);
  }
});
test('a set meal carries the side kimchi\'s 젓갈 allergens but not its spiciness or seafood', () => {
  const d = DISHES.find(x => x.name === '불고기 백반')!; // main dish is neither spicy nor seafood
  const a = (allergens: string[], dislikes: string[] = []) => ({ allergens, dislikes, other: [] });
  assert.equal(blockedBy(d, a(['crustacean'])), '갑각류');
  assert.equal(blockedBy(d, a(['fish'])), '생선');
  assert.equal(blockedBy(d, a([], ['spicy'])), null);
  assert.equal(blockedBy(d, a([], ['seafood'])), null);
});
