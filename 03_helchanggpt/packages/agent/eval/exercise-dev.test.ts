// Run: node --test eval/exercise-dev.test.ts
// The exercise-sentence reader's gate on the dev set: no wrong values. Misses are reported, not failed.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { EXERCISE_DEV, EXERCISE_HOLDOUT } from './exercise-cases.ts';
import { scoreExercise } from './exercise-score.ts';

test('exercise sentences: no wrong value on the dev set', t => {
  const s = scoreExercise(EXERCISE_DEV);
  assert.deepEqual(s.wrong, []);
  t.diagnostic(`missed ${s.missed}/${s.expected}`);
});
test('the dev set is big enough and the holdout is empty or one round', () => {
  assert.ok(EXERCISE_DEV.length >= 80 && EXERCISE_DEV.filter(c => c.kind === 'trap').length >= 25);
  assert.equal(new Set(EXERCISE_DEV.map(c => c.text)).size, EXERCISE_DEV.length);
  assert.ok([0, 20].includes(EXERCISE_HOLDOUT.length));
});
