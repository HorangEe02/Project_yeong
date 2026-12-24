// Run: node --test eval/plan-dev.test.ts
// The plan-sheet reader's gate on the dev set: no wrong values. Misses are reported, not failed.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { PLAN_DEV, PLAN_HOLDOUT } from './plan-cases.ts';
import { scorePlan } from './plan-score.ts';

test('plan dev set: no wrong values (misses are only counted)', t => {
  const r = scorePlan(PLAN_DEV);
  t.diagnostic(`missed ${r.missed}/${r.expected}`);
  assert.deepEqual(r.wrong, []);
});
test('plan holdout is empty or 20 sentences', () => assert.ok([0, 20].includes(PLAN_HOLDOUT.length)));
