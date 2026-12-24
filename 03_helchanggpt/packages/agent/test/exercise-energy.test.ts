import assert from 'node:assert/strict';
import { test } from 'node:test';
import core from '@helchang/core';
import { NOW, demoUser } from '../src/fixtures/demo-user.ts';
import type { UserData } from '../src/state.ts';
import { strengthTools } from '../src/modules/strength.ts';
import { dayBudget } from '../src/day-budget.ts';
import { dailyGoal, entryNet, exerciseOn, goalParts, planShift, recordDates, walkNet, workoutNet } from '../src/exercise-energy.ts';

const demo = (over: Record<string, unknown> = {}): UserData => { const u = structuredClone(demoUser); Object.assign(u.profile, over); return u; };
const bare = (over: Record<string, unknown> = {}): UserData => { const u = demo(over); u.strength.workouts = []; u.walks = []; return u; };
const T = '2026-11-17', DAY = 86400000;

test('one record: sets, a walk, a diary entry', () => {
  assert.equal(workoutNet(demoUser.strength.workouts[0], 72), 80);   // bench 8 min + row 8 min at MET 5
  assert.equal(walkNet({ distM: 3200, activeSec: 2400 }, 72), 141);
  assert.equal(entryNet({ id: 'run', min: 30 }, 72), 246);
  assert.equal(entryNet({ id: 'run', min: 30, intensity: 'hard' }, 72), 308);
  assert.equal(entryNet({ id: 'run', min: 30, intensity: 'light' }, 72), 197);
  assert.equal(entryNet({ id: 'run', min: 30, distKm: 5, intensity: 'hard' }, 72), 359); // 10 km/h → MET 10.5; the intensity word is not used
  assert.equal(entryNet({ id: 'swim', min: 40, distKm: 1 }, 72), 242);                   // a distance only counts for walking and running
});
test('a record the tables no longer know counts as zero', () => {
  assert.equal(workoutNet({ ...demoUser.strength.workouts[0], items: [{ exId: 'gone', sets: [{ done: true }] }] } as never, 72), 0);
  assert.equal(walkNet({ distM: 3200, activeSec: 0 }, 72), 0);
  assert.equal(entryNet({ id: 'gone', min: 30 }, 72), 0);
  const u = bare(); u.days = { [T]: { meals: {}, exercise: [{ at: 1, id: 'gone', min: 30 }] } };
  assert.equal(dailyGoal(u, T, NOW), 2508);
});
test('the day sum: sets + walks + diary, never steps', () => {
  assert.equal(exerciseOn(demo(), T), 151);            // w5 45 + walk 106; steps[T] = 6812 adds nothing
  assert.equal(exerciseOn(demo(), '2026-11-16'), 199);
  assert.equal(exerciseOn(demo(), '2026-11-15'), 0);
  const u = demo(); u.days = { '2026-11-15': { meals: {}, exercise: [{ at: 1, id: 'run', min: 30 }] } };
  assert.equal(exerciseOn(u, '2026-11-15'), 246);
  assert.deepEqual([...recordDates(u)].sort().slice(0, 2), ['2026-11-09', '2026-11-10']);
});
test('shift: zero without plan days, finite for 0 and 7 days a week', () => {
  assert.equal(planShift(demo(), NOW), 71);                              // plan days 158 + 153 + 183 = 494
  assert.equal(planShift(demo({ activity: 1.2 }), NOW), 0);
  assert.equal(planShift(demo({ activity: 1.21 }), NOW), 17);            // the cap (0.01 × 1664 × 7) is smaller than the plan
  assert.equal(planShift(demo(), NOW, { days: [] } as never), 0);
  for (const days of [0, 7]) { const u = demo(); u.strength.planOpts.days = days; assert.ok(Number.isFinite(planShift(u, NOW)) && Number.isFinite(dailyGoal(u, T, NOW))); }
});
test('goal: the share comes out every day and each record goes back in', () => {
  assert.deepEqual(goalParts(demo(), '2026-11-15', NOW), { goal: 2508, base: 2579, minus: 71, exercise: 0, floored: false, fixed: false });
  assert.deepEqual(goalParts(demo(), T, NOW), { goal: 2659, base: 2579, minus: 71, exercise: 151, floored: false, fixed: false });
  assert.equal(dailyGoal(demo(), T, NOW), 2659);
  assert.equal(dailyGoal(demo(), '2026-12-14', NOW), 2508);  // the 17 Nov records are the 28th day back
  assert.equal(dailyGoal(demo(), '2026-12-15', NOW), 2579);  // no record in 28 days: nothing comes out
  assert.equal(dailyGoal(bare(), T, NOW), 2579);             // someone who never logs keeps today's goal
  assert.equal(goalParts({ ...demo(), profile: { weight: 65, height: 170 } }, T, NOW), null);
});
test('a fixed, pregnant or flagged goal never goes down', () => {
  assert.deepEqual(goalParts(demo({ kcalOverride: 1600 }), T, NOW), { goal: 1600, base: 1600, minus: 71, exercise: 151, floored: false, fixed: true });
  const p = demo({ sex: 'f', pregnant: true, pregWeeks: 20 });
  assert.deepEqual([goalParts(p, T, NOW)!.minus, dailyGoal(p, T, NOW)], [0, core.diet.tdee(p.profile) + 340 + exerciseOn(p, T)]);
  const c = { ...demo({ target: 67 }), checkinAt: NOW - DAY };
  assert.deepEqual([goalParts(c, T, NOW)!.minus, dailyGoal(c, T, NOW)], [0, 2579 + 151]);
});
test('the floor is applied before the exercise is added', () => {
  const small = { sex: 'f', age: 40, height: 155, weight: 50, activity: 1.375, target: 45 }; // bmr 1108, goal already at the floor
  assert.deepEqual(goalParts(demo(small), '2026-11-15', NOW), { goal: 1108, base: 1108, minus: 49, exercise: 0, floored: true, fixed: false });
  assert.deepEqual(goalParts(demo(small), T, NOW), { goal: 1213, base: 1108, minus: 49, exercise: 105, floored: true, fixed: false });
});
test('a week done as planned adds up to the base week', () => {
  const u = bare(), plan = strengthTools.plan(u, NOW);
  plan.days.forEach((d, i) => { const start = new Date(2026, 10, 9 + 2 * i, 19).getTime();
    u.strength.workouts.push({ id: `p${i}`, start, end: start + 3600000, name: d.name, prs: [], items: d.items.map(it => ({ exId: it.exId, group: null, target: null,
      sets: Array.from({ length: it.sets }, () => ({ type: 'normal', kg: 20, reps: 10, done: true, ...(it.sec ? { sec: it.sec } : {}) })) })) } as never); });
  const sum = Array.from({ length: 7 }, (_, i) => dailyGoal(u, core.diet.addDays('2026-11-09', i), NOW)!).reduce((a, b) => a + b, 0);
  assert.ok(Math.abs(sum - 7 * 2579) <= 7, String(sum));
});
test('the meal budget follows the goal', () => {
  const u = bare(), before = dayBudget(u, T, 9, NOW)!.budgets[0].target;
  u.days = { [T]: { meals: {}, exercise: [{ at: 1, id: 'run', min: 30 }] } };
  assert.ok(dayBudget(u, T, 9, NOW)!.budgets[0].target > before);
});
