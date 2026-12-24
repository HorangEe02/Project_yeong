import test from 'node:test';
import assert from 'node:assert/strict';
import { NOW, demoUser } from '../src/fixtures/demo-user.ts';
import type { UserData } from '../src/state.ts';
import { ACTIVITIES } from '../src/activities.ts';
import { saveMeal, mealsView } from '../src/meals.ts';
import { dayBudget } from '../src/day-budget.ts';
import { buildExercise, saveExercise, exerciseView } from '../src/exercise-log.ts';

const T = '2026-11-17', ok = (over: object = {}) => ({ today: T, date: T, entries: [{ at: 1, id: 'run', min: 30 }], ...over });
const demo = () => structuredClone(demoUser);
const rejects = (fn: () => unknown, re: RegExp, msg?: string) => assert.throws(fn, (e: any) => e instanceof RangeError && re.test(e.message), msg); // assert.throws matches 'RangeError: …', so ^ needs the message

test('the card is checked field by field', () => {
  assert.deepEqual(buildExercise(ok({ entries: [{ at: 1, id: 'run', min: 30, distKm: 5, intensity: 'hard', junk: 1 }] }), NOW),
    { date: T, entries: [{ at: 1, id: 'run', min: 30, distKm: 5, intensity: 'hard' }] });
  assert.deepEqual(buildExercise(ok(), NOW).entries, [{ at: 1, id: 'run', min: 30 }]); // no empty optional keys
  const bad: [object, RegExp][] = [
    [{ date: '2026-11-10' }, /^date:/], [{ date: '2026-11-18' }, /^date:/], [{ today: '2026-11-20' }, /^today:/],
    [{ entries: Array.from({ length: 11 }, (_, i) => ({ at: i + 1, id: 'run', min: 1 })) }, /^entries: 0-10/],
    [{ entries: [{ at: 1, id: 'nope', min: 30 }] }, /^id:/], [{ entries: [{ at: 1, id: 'run', min: 0 }] }, /^min:/],
    [{ entries: [{ at: 1, id: 'run', min: 601 }] }, /^min:/], [{ entries: [{ at: 1, id: 'run', min: 30.5 }] }, /^min:/],
    [{ entries: [{ at: 1, id: 'run', min: 30, intensity: 'normal' }] }, /^intensity:/],
    [{ entries: [{ at: 1, id: 'swim', min: 30, distKm: 1 }] }, /^distKm:/], [{ entries: [{ at: 1, id: 'run', min: 30, distKm: 101 }] }, /^distKm:/],
    [{ entries: [{ at: 1, id: 'run', min: 30 }, { at: 1, id: 'swim', min: 30 }] }, /^at:/], [{ entries: [{ id: 'run', min: 30 }] }, /^at:/],
  ];
  for (const [over, re] of bad) rejects(() => buildExercise(ok(over), NOW), re, JSON.stringify(over));
});
test('a day cannot hold more than 1440 minutes', () => {
  const entries = [1, 2, 3].map(at => ({ at, id: 'walk', min: 500 }));
  rejects(() => buildExercise(ok({ entries }), NOW), /^entries: at most 1440 minutes a day/);
});
test('a phone one day ahead can save and see its today', () => {
  const x = buildExercise(ok({ today: '2026-11-18', date: '2026-11-18' }), NOW), u = demo();
  saveExercise(u, x);
  assert.equal(exerciseView(u, NOW).days[0].date, '2026-11-18');
});
test('saving replaces the day, an empty list removes it, meals and exercise do not delete each other', () => {
  const u = demo(), food = { src: 'manual', name: 'x', serving: '1회', g: 0, unit: 'g', kcal: 500, carb: 50, protein: 20, fat: 10, sugar: 5, sodium: 500, satFat: 2, qty: 1 } as never;
  saveExercise(u, buildExercise(ok(), NOW)); saveExercise(u, buildExercise(ok(), NOW));            // a retried request is one copy
  assert.deepEqual(u.days![T], { meals: {}, exercise: [{ at: 1, id: 'run', min: 30 }] });
  saveMeal(u, { date: T, meal: 'lunch', items: [food] }); saveMeal(u, { date: T, meal: 'lunch', items: [] });
  assert.deepEqual(u.days![T].exercise, [{ at: 1, id: 'run', min: 30 }]);                             // deleting every meal keeps the diary
  assert.doesNotThrow(() => { mealsView(u, NOW); dayBudget(u, T, 9, NOW); });                         // a day with exercise only
  saveMeal(u, { date: T, meal: 'lunch', items: [food] }); saveExercise(u, { date: T, entries: [] });
  assert.deepEqual(Object.keys(u.days![T]), ['meals']);
  saveMeal(u, { date: T, meal: 'lunch', items: [] });
  assert.equal(u.days![T], undefined);
});
test('the diary lists sets, walks and entries of the last days with their energy', () => {
  const u = demo(); saveExercise(u, buildExercise(ok({ entries: [{ at: 5, id: 'run', min: 30, intensity: 'hard' }] }), NOW));
  const v = exerciseView(u, NOW);
  assert.deepEqual([v.kg, v.activities.length, v.activities[2]], [72, ACTIVITIES.length, { id: 'run', name: '러닝', met: 7.5, dist: true }]);
  assert.deepEqual(v.days.map(d => [d.date, d.kcal]), [['2026-11-17', 459], ['2026-11-16', 199], ['2026-11-14', 188], ['2026-11-13', 66], ['2026-11-11', 64], ['2026-11-10', 141]]);
  assert.deepEqual(v.days[0].items, [
    { src: 'sets', name: 'w5', desc: '4세트', kcal: 45 }, { src: 'walk', name: '산책', desc: '2.4km · 30분', kcal: 106 },
    { src: 'diary', name: '러닝', desc: '30분 · 세게', kcal: 308, entry: { at: 5, id: 'run', min: 30, intensity: 'hard' } }]);
});
test('no energy numbers before the profile is confirmed or while the check-in flag is on', () => {
  for (const u of [{ ...demo(), profile: { weight: 65, height: 170 } }, { ...demo(), checkinAt: NOW - 1000 }]) {
    const v = exerciseView(u as UserData, NOW);
    assert.deepEqual([v.kg, v.days[0].kcal, v.days[0].items[0].kcal], [null, null, null]);
  }
});
test('a stored id that left the table is still listed', () => {
  const u = demo(); u.days = { [T]: { meals: {}, exercise: [{ at: 1, id: 'gone', min: 30 }] } };
  assert.deepEqual(exerciseView(u, NOW).days[0].items.at(-1), { src: 'diary', name: 'gone', desc: '30분', kcal: 0, entry: { at: 1, id: 'gone', min: 30 } });
});
