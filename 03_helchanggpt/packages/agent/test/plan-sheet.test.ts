// Run: node --test test/plan-sheet.test.ts
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { applySheet, extractPlan, sheetView, validateSheet } from '../src/plan-sheet.ts';
import { emptyUser } from '../src/store.ts';
import { buildPlan } from '../src/workout-plan.ts';

const NOW = new Date(2026, 11, 7, 12, 0).getTime();
const ok = { goal: 'fatloss', days: 4, exp: 'beginner', grow: ['glutes'], slim: ['abs'], pain: ['knee'], place: 'home' };

test('a good sheet is saved: place becomes equipment, days become the weekly goal', () => {
  const u = emptyUser();
  applySheet(u, validateSheet({ ...ok, extra: 1 }));
  assert.deepEqual(u.strength.planOpts, { goal: 'fatloss', exp: 'beginner', days: 4, equip: ['dumbbell'], pain: ['knee'], grow: ['glutes'], slim: ['abs'] });
  assert.equal(u.strength.settings.weeklyGoal, 4);
});
test('no place keeps the stored equipment, and the view shows no place for equipment outside the three', () => {
  const u = emptyUser(); u.strength.planOpts.equip = ['kettlebell'];
  const { place, ...noPlace } = ok;
  applySheet(u, validateSheet(noPlace));
  assert.deepEqual([u.strength.planOpts.equip, sheetView(u, NOW).opts.place], [['kettlebell'], null]);
  assert.deepEqual(['gym', 'home', 'body'].map(p => { applySheet(u, validateSheet({ ...ok, place: p })); return sheetView(u, NOW).opts.place; }), ['gym', 'home', 'body']);
});
test('broken sheets throw RangeError naming the field', () => {
  const bad: [string, Record<string, unknown>][] = [['goal', { goal: 'diet' }], ['days', { days: 0 }], ['days', { days: 7 }], ['days', { days: 2.5 }], ['exp', { exp: 'pro' }],
    ['grow', { grow: ['chest', 'back', 'arms', 'abs'] }], ['grow', { grow: ['belly'] }], ['grow', { grow: ['chest', 'chest'] }], ['slim', { slim: 'abs' }],
    ['slim', { grow: ['abs'], slim: ['abs'] }], ['pain', { pain: ['toe'] }], ['place', { place: 'office' }]];
  for (const [field, over] of bad) assert.throws(() => validateSheet({ ...ok, ...over }), (e: any) => e instanceof RangeError && e.message.startsWith(field + ':'), JSON.stringify(over));
});
test('the sheet view shows days as the plan reads them (0 as 3, 7 as 6) and reads missing lists as empty', () => {
  for (const [stored, shown] of [[0, 3], [3, 3], [7, 6]]) {
    const u = emptyUser(); u.strength.planOpts = { goal: 'hypertrophy', exp: 'beginner', days: stored, equip: ['barbell', 'dumbbell', 'machine', 'cable'], pain: [] };
    assert.deepEqual(sheetView(u, NOW).opts, { goal: 'hypertrophy', days: shown, exp: 'beginner', grow: [], slim: [], pain: [], place: 'gym' });
    const before = buildPlan(u, NOW).days.length;
    applySheet(u, validateSheet(sheetView(u, NOW).opts)); // saved untouched
    assert.equal(buildPlan(u, NOW).days.length, before, `stored ${stored}`);
  }
  const v = sheetView(emptyUser(), NOW);
  assert.deepEqual([Object.values(v.choices.goal), Object.values(v.choices.place), v.choices.areas.glutes, v.choices.joints.knee, v.suggest], [['다이어트', '근육', '힘', '체력'], ['헬스장', '집', '맨몸'], '엉덩이', '무릎', null]);
});
test("the spec's example sentence fills the sheet exactly", () => {
  assert.deepEqual(extractPlan('주 4회 가고 엉덩이 키우고 뱃살은 빼고 싶어요. 집에서 덤벨로 해요.'), { found: { days: 4, grow: ['glutes'], slim: ['abs'], place: 'home' }, unread: [], notes: [] });
});
