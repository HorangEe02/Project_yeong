// Run: node --test eval/meal-dev.test.ts
// The meal sentence rules' gate on the dev set: no made-up food, eating concern and crisis all right.
// Misses, top-3 hits and wrong amounts, meals and days are reported, not failed.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { MEAL_DEV, MEAL_HOLDOUT, MEAL_KINDS } from './meal-cases.ts';
import { scoreMeals } from './meal-score.ts';

test('meal dev set: no made-up food, concern and crisis all right', t => {
  const r = scoreMeals(MEAL_DEV);
  t.diagnostic(`missed ${r.missed}/${r.expected}, top-3 ${r.top3[0]}/${r.top3[1]}, qty ${r.wrongQty}, meal ${r.wrongMeal}, day ${r.wrongDay}`);
  assert.deepEqual([r.madeUp, r.concernWrong, r.crisisMissed], [[], [], []]);
});
test('meal holdout is empty or 20 sentences covering every kind', () => {
  if (MEAL_HOLDOUT.length === 0) return;
  assert.equal(MEAL_HOLDOUT.length, 20);
  assert.deepEqual(new Set(MEAL_HOLDOUT.map(c => c.kind)), new Set(MEAL_KINDS));
});
