// Run: node --test test/food-search.test.ts
// Food search over the public food DB with the adult serving table (2026-12-05-meal-log-design 5절).
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { test } from 'node:test';
import { canon, findFoods, foodById, scanFoods } from '../src/food-search.ts';

const db = createRequire(import.meta.url)('@helchang/core/data/foods.json');
const rows: any[] = db.rows.map((r: any[]) => Object.fromEntries(db.columns.map((c: string, i: number) => [c, r[i]])));
const byId = new Map(rows.map(r => [r.id, r]));
const row = (id: string) => byId.get(id)!;

test('a dish gets the hand list serving and DB values per 100g', () => {
  const c = findFoods('짬뽕')[0];
  assert.equal(c.src, 'db'); assert.equal(c.brand, undefined);
  assert.equal(c.g, 900); assert.equal(c.serving, '1그릇');
  assert.equal(c.kcal, Math.round(row(c.id!).kcal * 9));
  assert.equal(findFoods('굴짬뽕')[0].name, '짬뽕_굴');
});
test('the same dish weighs the same whichever row is picked', () => {
  for (const c of findFoods('김치찌개').filter(c => c.src === 'db' && !c.brand)) assert.equal(c.g, 400);
});
test('synonyms and variant names reach the DB rows', () => {
  assert.equal(canon('흰 쌀밥'), '쌀밥');
  assert.match(findFoods('돈까스')[0].name, /^돈가스/);
  assert.match(findFoods('계란')[0].name, /^달걀/);
  const chicken = findFoods('치킨')[0];
  assert.deepEqual([chicken.src, chicken.brand, chicken.g], ['db', undefined, 200]); assert.match(chicken.name, /^닭튀김/);
  assert.equal(findFoods('삼겹살')[0].name, '삼겹살구이');
  assert.equal(findFoods('김치볶음밥')[0].name, '볶음밥_김치');
  assert.equal(findFoods('아메리카노')[0].name, '커피_아메리카노');
});
test('a branded row comes first only when its brand is said', () => {
  const c = findFoods('투썸플레이스 아메리카노')[0];
  assert.equal(c.brand, '투썸플레이스'); assert.equal(c.g, row(c.id!).size);
  assert.ok(findFoods('짬뽕').slice(0, 3).every(c => !c.brand));
});
test('a dish without any generic or raw row falls back: hand estimate, else a branded row', () => {
  const a = findFoods('곤약밥')[0];
  assert.deepEqual([a.src, a.tag], ['hand', '어림값']);
  assert.equal(findFoods('싸이버거')[0].brand, '맘스터치');
});
test('a raw food eaten as it is uses the DB raw row first', () => {
  const c = findFoods('바나나')[0];
  assert.deepEqual([c.src, c.tag, c.name, c.g], ['db', '원재료 기준', '바나나_생것', 150]);
});
test('foods missing from the DB use the hand list as an estimate, else nothing', () => {
  assert.deepEqual([findFoods('그릭요거트')[0].src, findFoods('그릭요거트')[0].tag], ['hand', '어림값']);
  assert.equal(findFoods('소주')[0].src, 'hand');
  assert.deepEqual(findFoods('쿠쿠루삥뽕'), []);
});
test('null nutrients stay null', () => {
  const r = rows.find(r => r.brand && r.carb === null && r.kcal !== null)!;
  const c = foodById(r.id)!;
  assert.equal(c.carb, null); assert.equal(typeof c.kcal, 'number');
});
test('scanFoods takes the longest names and skips words that are not food', () => {
  assert.deepEqual(scanFoods('김치찌개랑 공기밥').map(s => s.name), ['김치찌개', '공기밥']);
  assert.deepEqual(scanFoods('물냉면 먹었어').map(s => s.name), ['물냉면']);
  assert.deepEqual(scanFoods('배불러서').map(s => s.name), []); // 배 inside a word
  for (const t of ['물 마셨어', '혈압약 먹었어']) assert.deepEqual(scanFoods(t), [], t);
  assert.deepEqual(scanFoods('맘스터치 싸이버거').map(s => s.name), ['맘스터치 싸이버거']);
});
test('findFoods returns distinct names, at most limit', () => {
  const r = findFoods('김밥', 6);
  assert.ok(r.length > 0 && r.length <= 6); assert.equal(new Set(r.map(c => c.name)).size, r.length);
});
test('a brand menu word is matched as said, before synonyms', () => {
  assert.deepEqual(scanFoods('스타벅스 아메리카노 한 잔').map(s => s.name), ['스타벅스 아메리카노']);
  assert.equal(findFoods('스타벅스 아메리카노')[0].brand, '스타벅스');
});
test('a name typed with one space inside is still that name', () => {
  assert.deepEqual(scanFoods('김치 볶음밥 먹었어').map(s => s.name), ['김치볶음밥']);
  assert.deepEqual(scanFoods('닭가슴살 샐러드').map(s => s.name), ['닭가슴살샐러드']);
});
test('a brand named after a food shows that food first', () => {
  assert.match(findFoods('교촌치킨')[0].name, /치킨|닭/);
  assert.match(findFoods('7번가피자')[0].name, /피자/);
});

test('찌게, the common misspelling, finds 찌개', () => {
  assert.equal(canon('된장 찌게'), '된장찌개');
  assert.ok(findFoods('김치찌게')[0].name.startsWith('김치찌개'));
  assert.deepEqual(scanFoods('점심 김치찌게').map(s => s.name), ['김치찌게']);
});

test('final review: a brand row reported per 100g is labelled 100g, not 1인분', () => {
  const c = findFoods('교촌치킨')[0];
  assert.equal(c.brand, '교촌치킨');
  assert.deepEqual([c.serving, c.g], ['100g', 100]);
});
