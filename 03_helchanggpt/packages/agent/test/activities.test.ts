// Run: node --test test/activities.test.ts
// The exercise table: ids are stored in diary entries, MET values and codes come from the 2024 Compendium.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ACTIVITIES, activityById } from '../src/activities.ts';

test('every row has a source code and a sane MET', () => {
  assert.ok(ACTIVITIES.length >= 25);
  for (const a of ACTIVITIES) {
    assert.match(a.id, /^[a-z_]+$/); assert.match(a.code, /^\d{5}$/);
    assert.ok(a.met >= 1.5 && a.met <= 15, a.id); assert.ok(a.words.length && a.words.every(w => w.length >= 2), a.id);
    assert.equal(activityById[a.id], a);
  }
  assert.equal(new Set(ACTIVITIES.map(a => a.id)).size, ACTIVITIES.length);
});
test('no word belongs to two rows', () => {
  const words = ACTIVITIES.flatMap(a => a.words);
  assert.equal(new Set(words).size, words.length);
});
test('pinned rows', () => {
  assert.deepEqual([activityById.run.met, activityById.run.code], [7.5, '12020']);
  assert.deepEqual(ACTIVITIES.filter(a => a.dist).map(a => a.id), ['walk', 'walk_brisk', 'run']);
});
