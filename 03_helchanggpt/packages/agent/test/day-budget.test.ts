import assert from 'node:assert/strict';
import { test } from 'node:test';
import core from '@helchang/core';
import { demoUser } from '../src/fixtures/demo-user.ts';
import { checkinActive, dailyGoal, dayBudget, josa, pregExtra, pregWeeksNow } from '../src/day-budget.ts';
import type { FoodItem, MealKey, UserData } from '../src/state.ts';

const T = '2026-12-07'; // a Monday: no weekend boost
const NOW = new Date(2026, 11, 7, 12, 0).getTime();
const DAY = 86400000;
const user = (over: Record<string, unknown> = {}): UserData => ({ ...structuredClone(demoUser), strength: { ...structuredClone(demoUser.strength), workouts: [] }, walks: [], days: {},
  profile: { sex: 'm', age: 30, height: 175, weight: 80, activity: 1.375, target: 75, confirmed: 1, ...over } as UserData['profile'] });
const food = (over: Partial<FoodItem> = {}): FoodItem => ({ src: 'manual', name: 'x', serving: '1회', g: 0, unit: 'g', kcal: 500, carb: 50, protein: 20,
  fat: 10, sugar: 5, sodium: 500, satFat: 2, qty: 1, ...over });
const withMeals = (u: UserData, date: string, meals: Partial<Record<MealKey, FoodItem[]>>): UserData => { u.days![date] = { meals }; return u; };

test('goal: unconfirmed null, override first, pregnancy and the check-in flag use maintenance', () => {
  assert.equal(dailyGoal({ ...user(), profile: { weight: 65, height: 170 } }, T, NOW), null);
  assert.equal(dailyGoal(user({ kcalOverride: 1600, pregnant: true }), T, NOW), 1600);
  const m = core.diet.tdee(user().profile);
  assert.ok(core.diet.goalKcalOn(user().profile, T) < m); // lose: the test can tell the two goals apart
  assert.equal(dailyGoal(user(), T, NOW), core.diet.goalKcalOn(user().profile, T));
  assert.equal(dailyGoal(user({ sex: 'f', pregnant: true, pregWeeks: 20, confirmed: NOW }), T, NOW), core.diet.tdee(user({ sex: 'f' }).profile) + 340);
  assert.equal(dailyGoal({ ...user(), checkinAt: NOW - 29 * DAY }, T, NOW), m);
  assert.equal(dailyGoal({ ...user(), checkinAt: NOW - 31 * DAY }, T, NOW), core.diet.goalKcalOn(user().profile, T));
  assert.equal(checkinActive({ ...user(), checkinAt: NOW - 29 * DAY }, NOW), true);
  assert.equal(checkinActive(user(), NOW), false);
});
test('pregnancy extra by weeks', () => {
  assert.deepEqual([undefined, 13, 14, 27, 28].map(pregExtra), [0, 0, 340, 340, 450]);
});
test('josa picks by final consonant', () => {
  assert.equal('나트륨' + josa('나트륨', '은는'), '나트륨은');
  assert.equal('당' + josa('당', '은는'), '당은');
  assert.equal('포화지방' + josa('포화지방', '은는'), '포화지방은');
  assert.equal('나' + josa('나', '이가'), '나가');
});
test('a big lunch shrinks dinner to 80% of its share, never lower; 110% is the top', () => {
  const b = dayBudget(withMeals(user(), T, { lunch: [food({ kcal: 2500 })] }), T, 13, NOW)!;
  const din = b.budgets.find(x => x.meal === 'dinner')!;
  assert.ok(Math.abs(din.target - din.lo) < 1e-6 && Math.abs(din.lo - 0.8 * din.share) < 1e-6);
  const empty = dayBudget(withMeals(user(), T, { breakfast: [food({ kcal: 10 })] }), T, 13, NOW)!;
  for (const x of empty.budgets) assert.ok(x.target <= 1.1 * x.share + 1e-9);
});
test('with the check-in flag the floor is 100%', () => {
  const b = dayBudget(withMeals({ ...user(), checkinAt: NOW }, T, { lunch: [food({ kcal: 2500 })] }), T, 13, NOW)!;
  for (const x of b.budgets) assert.ok(Math.abs(x.lo - x.share) < 1e-6);
});
test('meals past their end hour are not planned and their share is not moved', () => {
  const b = dayBudget(user(), T, 16, NOW)!;
  assert.deepEqual(b.past, ['breakfast', 'lunch']);
  assert.deepEqual(b.budgets.map(x => x.meal), ['dinner', 'snack']);
  assert.ok(b.budgets.every(x => x.target <= 1.1 * x.share + 1e-9));
  assert.deepEqual(dayBudget(user(), T, 21, NOW)!.budgets.map(x => x.meal), ['dinner', 'snack']);
  assert.deepEqual(dayBudget(user(), T, 22, NOW)!.budgets.map(x => x.meal), ['snack']);
});
test('no meals left: empty budgets, no division by zero', () => {
  const b = dayBudget(user(), T, 23.5 as number, NOW)!;
  assert.deepEqual(b.budgets, []);
  assert.deepEqual(b.past, ['breakfast', 'lunch', 'dinner', 'snack']);
});
test('a logged item with no sodium counts as its meal\'s whole sodium share', () => {
  const b = dayBudget(withMeals(user(), T, { lunch: [food({ kcal: 600, sodium: null })] }), T, 13, NOW)!;
  const lim = core.diet.nutrientTargets(b.goal, b.ratio).limit.sodium;
  const left = lim - lim * 0.35, S = 0.3 + 0.1;
  assert.ok(Math.abs(b.budgets.find(x => x.meal === 'dinner')!.ceil.sodium - left * 0.3 / S) < 1);
  assert.ok(b.notes.includes('점심 나트륨 일부를 알 수 없어요'));
});
test('an old record with no sodium field counts as unknown, the same as null', () => {
  const { sodium, ...old } = food({ kcal: 600 }); // saved before the field existed
  const missing = dayBudget(withMeals(user(), T, { lunch: [old as FoodItem] }), T, 13, NOW)!;
  const unknown = dayBudget(withMeals(user(), T, { lunch: [food({ kcal: 600, sodium: null })] }), T, 13, NOW)!;
  assert.deepEqual([missing.budgets, missing.notes], [unknown.budgets, unknown.notes]);
});
test('sodium already over the limit is said, and ceilings are 0', () => {
  const b = dayBudget(withMeals(user(), T, { lunch: [food({ kcal: 700, sodium: 3600 })] }), T, 13, NOW)!;
  assert.ok(b.over.includes('sodium'));
  assert.ok(b.notes.includes('오늘 나트륨은 이미 기준을 넘었어요'));
  assert.ok(b.budgets.every(x => x.ceil.sodium === 0));
});
test('diabetes uses the glucose ratio', () => {
  assert.deepEqual(dayBudget(user({ chronic: ['dm'] }), T, 7, NOW)!.ratio, core.diet.DIET_TYPES.glucose[1]);
  assert.deepEqual(dayBudget(user({ chronic: [] }), T, 7, NOW)!.ratio, core.diet.DIET_TYPES.balanced[1]);
});

test('pregnancy weeks move on from the day the profile was confirmed, up to 42', () => {
  const p = (pregWeeks: number | undefined, weeksAgo: number) => user({ sex: 'f', pregnant: true, pregWeeks, confirmed: NOW - weeksAgo * 7 * DAY }).profile;
  assert.deepEqual([p(8, 0), p(8, 6), p(8, 5.9), p(40, 10), p(undefined, 6), p(8, -1)].map(x => pregWeeksNow(x, NOW)), [8, 14, 13, 42, undefined, 8]);
});
test('the pregnancy extra follows the weeks today, not the weeks written', () => {
  const u = user({ sex: 'f', pregnant: true, pregWeeks: 8, confirmed: NOW - 6 * 7 * DAY });
  assert.equal(dailyGoal(u, T, NOW), core.diet.tdee(u.profile) + 340);
});
