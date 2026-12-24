import test from 'node:test';
import assert from 'node:assert/strict';
import core from '@helchang/core';
import { NOW, demoUser } from '../src/fixtures/demo-user.ts';
import type { UserData } from '../src/state.ts';
import { outlook } from '../src/weight-outlook.ts';
import { mealsView } from '../src/meals.ts';

const T = '2026-11-17';
const demo = (over: Record<string, unknown> = {}): UserData => { const u = structuredClone(demoUser); Object.assign(u.profile, over); return u; };
const food = (kcal: number) => ({ src: 'manual', name: 'x', serving: '1회', g: 0, unit: 'g', kcal, carb: 0, protein: 0, fat: 0, sugar: 0, sodium: 0, satFat: 0, qty: 1 }) as never;
const full = (u: UserData, kcal: number, dates: string[]) => { u.days = Object.fromEntries(dates.map(d => [d, { meals: { breakfast: [food(kcal / 3)], lunch: [food(kcal / 3)], dinner: [food(kcal / 3)] } }])); return u; };
const FOUR = ['2026-11-13', '2026-11-14', '2026-11-15', '2026-11-16'], PLAN = '목표대로 먹을 때';

test('eating to the goal', () => {
  assert.deepEqual(outlook(demo(), T, NOW), { line: '계산상 몸무게 변화 없음', basis: PLAN });
  assert.deepEqual(outlook(demo({ target: 67 }), T, NOW), { line: '계산상 주 −0.45kg · 목표 67kg까지 약 11주', basis: PLAN });
  assert.deepEqual(outlook(demo({ target: 75 }), T, NOW), { line: '계산상 주 +0.27kg · 목표 75kg까지 약 11주', basis: PLAN });
});
test('four fully logged days switch to the record', () => {
  assert.deepEqual(outlook(full(demo({ target: 67 }), 1800, FOUR), T, NOW), { line: '계산상 주 −0.75kg · 목표 67kg까지 약 7주', basis: '지난 7일 중 다 적은 4일 기준' });
  assert.equal(outlook(full(demo({ target: 67 }), 1800, FOUR.slice(1)), T, NOW)!.basis, PLAN);          // three days
  assert.equal(outlook(full(demo({ target: 67 }), 1800, [...FOUR.slice(1), T]), T, NOW)!.basis, PLAN);  // today is not counted
  const u = full(demo({ target: 67 }), 1800, FOUR); delete u.days!['2026-11-13'].meals.dinner;
  assert.equal(outlook(u, T, NOW)!.basis, PLAN);                                                         // a day without dinner is not full
});
test('a record far below the goal shows no number', () => {
  assert.deepEqual(outlook(full(demo({ target: 67 }), 1200, FOUR), T, NOW),
    { line: '기록된 식사가 목표보다 많이 적어요. 빠뜨린 끼니가 없는지 봐 주세요', basis: '지난 7일 중 다 적은 4일 기준' });
});
test('weeks are shown from 1 to 104, near the target says so', () => {
  assert.equal(outlook(demo({ kcalOverride: 2500, target: 40 }), T, NOW)!.line, '계산상 주 −0.14kg');            // 222 weeks
  assert.equal(outlook(demo({ kcalOverride: 2500, target: 71.8 }), T, NOW)!.line, '계산상 주 −0.14kg · 목표 체중 근처예요');
  assert.equal(outlook(demo({ kcalOverride: 2500, target: undefined }), T, NOW)!.line, '계산상 주 −0.14kg');
});
test('hidden for pregnancy, the check-in flag and an unconfirmed profile', () => {
  assert.equal(outlook(demo({ sex: 'f', pregnant: true, pregWeeks: 20 }), T, NOW), null);
  assert.equal(outlook({ ...demo(), checkinAt: NOW - 1000 }, T, NOW), null);
  assert.equal(outlook({ ...demo(), profile: { weight: 65, height: 170 } } as UserData, T, NOW), null);
});
test('goals cover every day of the window', () => {
  const v = mealsView(demo(), NOW);
  assert.deepEqual(Object.keys(v.goals), Array.from({ length: 10 }, (_, i) => core.diet.addDays(T, i - 8)));
  assert.deepEqual(v.goals[T], { goal: 2659, base: 2579, minus: 71, exercise: 151, floored: false, fixed: false, carb: 19, protein: 8 });
  assert.deepEqual([v.goal, v.goals['2026-11-18'].goal, v.bmr, v.planDays, v.days[T]], [2659, 2508, 1664, 3, undefined]);
  assert.deepEqual(v.outlook, { line: '계산상 몸무게 변화 없음', basis: PLAN });
  const n = mealsView({ ...demo(), profile: { weight: 65, height: 170 } } as UserData, NOW);
  assert.deepEqual([n.goal, n.goals, n.bmr, n.outlook], [null, {}, null, null]);
});
