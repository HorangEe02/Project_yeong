// Run: node --test eval/profile-dev.test.ts
// The rule extractor's gate on the dev set: no wrong values. Misses are reported, not failed.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { PROFILE_DEV } from './profile-cases.ts';
import { scoreProfile } from './profile-score.ts';

test('profile dev set: no wrong values (misses are only counted)', t => {
  const r = scoreProfile(PROFILE_DEV);
  t.diagnostic(`missed ${r.missed}/${r.expected}`);
  assert.deepEqual(r.wrong, []);
});
