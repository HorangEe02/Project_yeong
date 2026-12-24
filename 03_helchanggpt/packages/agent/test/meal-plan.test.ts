import assert from 'node:assert/strict';
import { test } from 'node:test';
import core from '@helchang/core';
import { demoUser } from '../src/fixtures/demo-user.ts';
import { ALLERGENS, DISLIKES, blockedBy } from '../src/avoid.ts';
import { dayBudget } from '../src/day-budget.ts';
import { DISHES } from '../src/dish-table.ts';
import { findFoods } from '../src/food-search.ts';
import { planDay, rankMeal } from '../src/meal-plan.ts';
import { buildMeal } from '../src/meals.ts';
import type { FoodItem, MealKey, UserData } from '../src/state.ts';

// The same helpers as day-budget.test.ts.
const T = '2026-12-07'; // a Monday: no weekend boost
const NOW = new Date(2026, 11, 7, 12, 0).getTime();
const user = (over: Record<string, unknown> = {}): UserData => ({ ...structuredClone(demoUser), strength: { ...structuredClone(demoUser.strength), workouts: [] }, walks: [], days: {},
  profile: { sex: 'm', age: 30, height: 175, weight: 80, activity: 1.375, target: 75, confirmed: 1, ...over } as UserData['profile'] });
const food = (over: Partial<FoodItem> = {}): FoodItem => ({ src: 'manual', name: 'x', serving: '1회', g: 0, unit: 'g', kcal: 500, carb: 50, protein: 20,
  fat: 10, sugar: 5, sodium: 500, satFat: 2, qty: 1, ...over });
const withMeals = (u: UserData, date: string, meals: Partial<Record<MealKey, FoodItem[]>>): UserData => { u.days![date] = { meals }; return u; };
const db = (name: string): FoodItem => ({ ...findFoods(name)[0], src: 'db', qty: 1 });

const PROFILES = { none: {}, htn: { chronic: ['htn'] }, dm: { chronic: ['dm'] }, lipid: { chronic: ['lipid'] }, liver: { chronic: ['liver'] },
  gout: { chronic: ['gout'] }, gerd: { chronic: ['gerd'] }, preg: { sex: 'f', pregnant: true, pregWeeks: 20, confirmed: NOW }, override: { kcalOverride: 1500 } };
// salty: 1,250mg of sodium by lunch. Under htn only below-floor combos keep the dinner ceiling, while combos at the floor exist.
const DAYS = { empty: [{}, 7], jjamppong: [{ lunch: [db('짬뽕')] }, 13], big: [{ lunch: [food({ kcal: 2200 })] }, 13],
  brand: [{ lunch: [food({ kcal: 700, sodium: null, sugar: null, satFat: null })] }, 13],
  salty: [{ breakfast: [food({ sodium: 625, sugar: 2.5, satFat: 1 })], lunch: [food({ kcal: 700, sodium: 625, sugar: 2.5, satFat: 1 })] }, 13], late: [{}, 21] };
const HARD: Record<string, 'sodium' | 'sugar' | 'satFat'> = { htn: 'sodium', dm: 'sugar', lipid: 'satFat', liver: 'sugar' }; // meal-plan.ts's hard ceilings
const SAID = { sodium: '남은 나트륨이 적어 가장 적은 메뉴로 골랐어요', sugar: '남은 당이 적어 가장 적은 메뉴로 골랐어요', satFat: '남은 포화지방이 적어 가장 적은 메뉴로 골랐어요' };
const AVOIDS = [{ allergens: [], dislikes: [], other: [] }, { allergens: ['crustacean'], dislikes: [], other: [] },
  { allergens: ['soy', 'wheat'], dislikes: [], other: [] }, { allergens: [], dislikes: ['spicy'], other: [] }, { allergens: [], dislikes: [], other: ['키위'] }];

test('invariants hold for every profile, day and avoid set, for the first 10 options of every card', () => {
  let i = 0;
  for (const [pk, p] of Object.entries(PROFILES)) for (const [dk, [meals, hour]] of Object.entries(DAYS)) {
    const avoid = AVOIDS[i++ % AVOIDS.length];
    for (const checkinAt of [undefined, NOW]) {
      const u = { ...withMeals(user(p), T, meals), avoid, ...(checkinAt ? { checkinAt } : {}) };
      const day = dayBudget(u, T, hour, NOW)!;
      for (const b of day.budgets) for (const style of b.meal === 'snack' ? [null] : ['home', 'out'] as const) {
        let reach: boolean | undefined; // does any combo reach the floor once the hard ceilings are lifted?
        const floorReachable = () => reach ??= rankMeal({ ...u, profile: { ...u.profile, chronic: (u.profile.chronic ?? []).filter(c => !HARD[c]) } },
          day, b, style, T).some(x => x.kcal >= b.lo - 0.5);
        for (const o of rankMeal(u, day, b, style, T)) {
          const where = `${pk}/${dk}/${b.meal}/${style}: ${o.dishes.join('+')}`;
          for (const name of o.dishes) assert.equal(blockedBy(DISHES.find(d => d.name === name)!, avoid), null, where);
          const s = core.diet.sumFoods(o.items);
          assert.equal(Math.round(s.kcal), Math.round(o.kcal), where); assert.equal(Math.round(s.sodium), Math.round(o.sodium), where);
          const inWindow = o.kcal >= b.lo - 0.5 && o.kcal <= b.hi + 0.5;
          // above the window: "끼니 몫보다 조금 많아요", except under the check-in flag, where it reads as "eat less"
          assert.ok(inWindow || o.notes.length > 0 || (checkinAt && o.kcal > b.hi), `${where}: kcal ${o.kcal} outside [${b.lo}, ${b.hi}] without a note`);
          if (checkinAt) assert.ok(!o.notes.includes('끼니 몫보다 조금 많아요'), where);
          assert.ok(o.kcal >= b.lo - 0.5 || (o.notes.includes('추천 음식으로는 끼니 몫을 채우기 어려워요') && !floorReachable()),
            `${where}: kcal ${Math.round(o.kcal)} below the floor ${Math.round(b.lo)} while a combo at the floor exists`);
          for (const c of u.profile.chronic ?? []) if (HARD[c]) assert.ok(o[HARD[c]] <= b.ceil[HARD[c]] + 0.5 || o.notes.includes(SAID[HARD[c]]), `${where}: ${HARD[c]} over its ceiling, unsaid`);
          for (const c of u.profile.chronic ?? []) if (HARD[c] && o.notes.includes(SAID[HARD[c]])) assert.ok(o[HARD[c]] > b.ceil[HARD[c]] - 0.5, `${where}: ${HARD[c]} said but not over its ceiling`);
          if (pk === 'gout') assert.ok(o.dishes.every(n => !DISHES.find(d => d.name === n)!.tags.some(t => t === 'purine' || t === 'alcohol')), where);
          if (pk === 'preg') assert.ok(o.dishes.every(n => !DISHES.find(d => d.name === n)!.tags.some(t => t === 'raw' || t === 'alcohol')), where);
        }
      }
    }
  }
});
test('a saved plan logs the same numbers the card showed', () => {
  const v = planDay(user(), T, 7, {}, NOW), o = v.cards[0].option!;
  const m = buildMeal({ today: T, date: T, meal: v.cards[0].meal, items: o.items.map(c => ({ src: 'db', id: c.id, qty: c.qty })) }, NOW);
  assert.equal(Math.round(core.diet.sumFoods(m.items).kcal), Math.round(o.kcal));
});
test('after jjamppong at lunch, a hypertension dinner keeps sodium under what is left', () => {
  const v = planDay(withMeals(user({ chronic: ['htn'] }), T, { lunch: [db('짬뽕')] }), T, 13, {}, NOW);
  assert.ok(v.notes.includes('프로필의 고혈압 기준으로 짰어요'));
  const din = v.cards.find(c => c.meal === 'dinner')!.option!;
  assert.ok(din.sodium <= dayBudget(withMeals(user({ chronic: ['htn'] }), T, { lunch: [db('짬뽕')] }), T, 13, NOW)!.budgets.find(b => b.meal === 'dinner')!.ceil.sodium + 0.5 || din.notes.length > 0);
});
test('an empty condition list is not called "no conditions"', () => {
  const v = planDay(user({ chronic: [] }), T, 7, {}, NOW);
  assert.ok(v.notes.includes('기록된 질환이 없어 일반 기준으로 짰어요'));
  assert.ok(!v.notes.some(n => /질환이 없어요|질환 없음/.test(n)));
});
test('every filter on: cards say nothing matched', () => { // all 16 toggles + 밖에서 empties the meals; snacks (and 집밥) still have options
  const all = { allergens: ALLERGENS.map(c => c.id), dislikes: DISLIKES.map(c => c.id), other: [] };
  const out = { breakfast: { style: 'out' }, lunch: { style: 'out' }, dinner: { style: 'out' } } as const;
  for (const c of planDay({ ...user(), avoid: all }, T, 7, out, NOW).cards) {
    if (c.meal === 'snack') for (const n of c.option!.dishes) assert.equal(blockedBy(DISHES.find(d => d.name === n)!, all), null);
    else { assert.equal(c.option, null, c.meal); assert.deepEqual(c.notes, ['고른 조건에 맞는 메뉴를 찾지 못했어요'], c.meal); } // no question for the restaurant
  }
});
test('eating-out cards ask about allergens, then the typed words; free words outside the dictionary are named', () => {
  const lunch = (avoid: UserData['avoid']) => planDay({ ...user(), avoid }, T, 11, { lunch: { style: 'out' } }, NOW);
  const v = lunch({ allergens: ['crustacean'], dislikes: [], other: ['키위', '귤'] });
  assert.ok(v.cards.find(c => c.meal === 'lunch')!.notes.includes('식당마다 재료가 달라요. 주문할 때 갑각류 · 키위 · 귤이 들어가는지 물어보세요'));
  assert.ok(v.notes.includes('키위는 재료 표로 걸러 낼 수 없어 음식 이름만 봤어요'));
  assert.ok(lunch({ allergens: [], dislikes: ['pork'], other: ['키위'] }).cards.find(c => c.meal === 'lunch')!.notes
    .includes('식당마다 재료가 달라요. 주문할 때 키위가 들어가는지 물어보세요'));
});
test('choosing 아황산류 says the dish table cannot filter it', () => {
  const said = '아황산류는 말리거나 표백한 재료에 들 수 있어 재료 표로 걸러 낼 수 없어요';
  const notes = (allergens: string[]) => planDay({ ...user(), avoid: { allergens, dislikes: [], other: [] } }, T, 21, {}, NOW).notes;
  assert.ok(notes(['sulfite', 'crustacean']).includes(said));
  assert.ok(!notes(['crustacean']).includes(said));
});
test('n past the last option wraps to the first, and options differ in their main dish', () => {
  const v0 = planDay(user(), T, 7, { breakfast: { n: 0 } }, NOW).cards[0];
  const vN = planDay(user(), T, 7, { breakfast: { n: v0.count } }, NOW).cards[0];
  assert.deepEqual(vN.option!.dishes, v0.option!.dishes);
  assert.equal(vN.n, 0); // the answer carries the wrapped n, so the phone's next press never passes 99
  assert.equal(planDay(user(), T, 7, { breakfast: { n: v0.count + 1 } }, NOW).cards[0].n, 1);
  const none = { allergens: ALLERGENS.map(c => c.id), dislikes: DISLIKES.map(c => c.id), other: [] };
  assert.equal(planDay({ ...user(), avoid: none }, T, 7, { breakfast: { style: 'out', n: 5 } }, NOW).cards[0].n, 0); // count 0
  const u = user(), day = dayBudget(u, T, 7, NOW)!;
  const list = rankMeal(u, day, day.budgets[0], 'home', T);
  assert.equal(new Set(list.map(o => o.dishes[1] ?? o.dishes[0])).size, list.length); // dishes[0] is the rice
});
test('the check-in flag hides kcal and never shrinks a meal below its share', () => {
  const u = withMeals({ ...user(), checkinAt: NOW }, T, { lunch: [food({ kcal: 2500 })] }), day = dayBudget(u, T, 13, NOW)!;
  assert.equal(planDay(u, T, 13, {}, NOW).showKcal, false);
  for (const b of day.budgets) for (const style of b.meal === 'snack' ? [null] : ['home', 'out'] as const) {
    const list = rankMeal(u, day, b, style, T);
    assert.ok(list.length > 0, `${b.meal}/${style}`);
    for (const o of list) assert.ok(o.kcal >= b.share - 0.5, `${b.meal}/${style}: ${o.dishes.join('+')} ${Math.round(o.kcal)} < share ${Math.round(b.share)}`);
  }
});
test('when no combo reaches the kcal floor, a hard ceiling still applies and the largest combo under it comes first, without a false note', () => {
  const none = { allergens: [], dislikes: [], other: [] };
  const cases: [string, UserData, MealKey, string][] = [
    ['lipid/breakfast', { ...user({ chronic: ['lipid'] }), avoid: { ...none, allergens: ['soy', 'wheat'] }, checkinAt: NOW }, 'breakfast', 'lipid'],
    ['htn/lunch dislikes', { ...user({ weight: 110, height: 188, activity: 1.725, chronic: ['htn'] }), avoid: { ...none, dislikes: ['chicken', 'pork'] }, checkinAt: NOW }, 'lunch', 'htn'],
    ['htn/lunch allergens', { ...user({ weight: 110, height: 188, activity: 1.725, chronic: ['htn'] }), avoid: { ...none, allergens: ['soy', 'wheat'] } }, 'lunch', 'htn'],
    ['dm/lunch', { ...user({ chronic: ['dm'] }), avoid: { ...none, other: ['두부'] }, checkinAt: NOW }, 'lunch', 'dm'],
  ];
  for (const [name, u, meal, cond] of cases) {
    const day = dayBudget(u, T, 7, NOW)!, b = day.budgets.find(x => x.meal === meal)!, k = HARD[cond];
    const list = rankMeal(u, day, b, 'out', T, 999);
    assert.ok(list.length > 0, name);
    for (const o of list) {
      assert.ok(o.kcal < b.lo - 0.5, `${name}: precondition, ${Math.round(o.kcal)} reaches the floor ${Math.round(b.lo)}`);
      assert.ok(o[k] <= b.ceil[k] + 0.5, `${name}: ${o.dishes.join('+')} ${k} ${Math.round(o[k])} over the ceiling ${Math.round(b.ceil[k])}`);
      assert.ok(!o.notes.includes(SAID[k]), `${name}: false ${k} note`);
    }
    assert.equal(list[0].kcal, Math.max(...list.map(o => o.kcal)), `${name}: first option is not the largest`);
    assert.ok(list[0].notes.includes('추천 음식으로는 끼니 몫을 채우기 어려워요'), `${name}: no floor note`);
  }
});
test('with the check-in flag a meal above its window does not say "끼니 몫보다 조금 많아요" (it reads as "eat less")', () => {
  const u = { ...user({ weight: 110, height: 188, activity: 1.725 }), checkinAt: NOW };
  const b = dayBudget(u, T, 7, NOW)!.budgets.find(x => x.meal === 'lunch')!;
  const o = planDay(u, T, 7, { lunch: { style: 'out' } }, NOW).cards.find(c => c.meal === 'lunch')!.option!;
  assert.ok(o.kcal > b.hi + 0.5, `${o.dishes.join('+')} ${Math.round(o.kcal)} is above the window`); // nothing out fits the window
  assert.ok(!o.notes.includes('끼니 몫보다 조금 많아요'));
});
test('a whole day is planned fast enough for the screen', () => {
  const t0 = performance.now(); planDay(user(), T, 7, {}, NOW); assert.ok(performance.now() - t0 < 1000);
});
test('a hard ceiling nothing can meet is said, keeps the kcal floor, and ranks by that nutrient', () => {
  const u = withMeals(user({ chronic: ['htn'] }), T, { lunch: [food({ kcal: 700, sodium: 3600 })] }); // the 짬뽕 row (1,629mg) stays under the day
  const day = dayBudget(u, T, 13, NOW)!, b = day.budgets[0];
  for (const style of ['home', 'out'] as const) {
    const list = rankMeal(u, day, b, style, T);
    assert.ok(list.length > 0, style);
    for (const o of list) assert.ok(o.notes.includes('남은 나트륨이 적어 가장 적은 메뉴로 골랐어요') && o.kcal >= b.lo - 0.5, `${style}: ${o.dishes.join('+')}`);
    assert.deepEqual(list.map(o => o.sodium), list.map(o => o.sodium).sort((x, y) => x - y), style);
  }
});
test('an eating-out option on a smaller or bigger portion names that portion', () => {
  const same = (a: { id?: string; qty: number }[], b: { id: string; qty: number }[]) => a.length === b.length && a.every((x, i) => x.id === b[i].id && x.qty === b[i].qty);
  let variants = 0;
  for (const u of [user(), { ...user(), checkinAt: NOW }, user({ kcalOverride: 1500 }), user({ sex: 'f', pregnant: true, pregWeeks: 30, confirmed: NOW })]) {
    const day = dayBudget(u, T, 7, NOW)!;
    for (const b of day.budgets.filter(b => b.meal !== 'snack')) for (const o of rankMeal(u, day, b, 'out', T)) {
      const d = DISHES.find(d => d.name === o.dishes[0])!;
      if (same(o.items, d.items)) assert.equal(o.portion, undefined, o.dishes[0]);
      else { variants++; assert.equal(o.portion, d.variants!.find(v => same(o.items, v.items))!.label, o.dishes[0]); }
    }
  }
  assert.ok(variants > 0); // the runs above do pick variants
});
