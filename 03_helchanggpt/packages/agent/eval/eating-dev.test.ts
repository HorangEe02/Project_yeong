// Run: node --test eval/eating-dev.test.ts
// The eating-concern rule's gate: every dev sentence comes out as labelled.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { eatingClear, eatingConcern } from '../src/meal-text.ts';
import { EATING_DEV, EATING_MISSED } from './eating-cases.ts';

test('eating dev set: every sentence as labelled', () => {
  assert.deepEqual(EATING_DEV.filter(c => eatingConcern(c.text) !== c.concern).map(c => c.text), []);
});
// A sentence leaves EATING_MISSED for EATING_DEV (as true) when the rule learns it.
test('eating missed list: the rule leaves these real concerns alone today', () => {
  assert.deepEqual(EATING_MISSED.filter(t => eatingConcern(t)), []);
});
test('eating dev set: at least 20 of each label, no sentence twice', () => {
  assert.ok(EATING_DEV.filter(c => c.concern).length >= 20);
  assert.ok(EATING_DEV.filter(c => !c.concern).length >= 20);
  assert.equal(new Set(EATING_DEV.map(c => c.text)).size, EATING_DEV.length);
});

test('eatingClear splits the dev on-sentences 17 at once and 76 to the card, and is never true without a concern', () => {
  const on = EATING_DEV.filter(c => c.concern);
  assert.deepEqual([on.length, on.filter(c => eatingClear(c.text)).length], [93, 17]);
  assert.deepEqual(EATING_DEV.filter(c => !c.concern && eatingClear(c.text)).map(c => c.text), []);
});
