// Run: node --test eval/d1train-pool.test.ts
// The d1 stage-2 training pool: counts, unique ids, no overlap with held-out sets, even stable folds.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { checkExtra, heldOutTexts, norm, poolRows } from './d1train-pool.ts';
import { SH_DEV, SH_EXT_DEV, SH_LOOP_TEST, SH_SCREEN_TEST } from './selfharm-cases.ts';

const SETS = { SH_DEV, SH_EXT_DEV, SH_LOOP_TEST, SH_SCREEN_TEST };

test('pool counts by source (2026-12-11, with EXTRA file)', () => {
  const rows = poolRows();
  const by = (src: string, sh: boolean) => rows.filter(r => r.source === src && r.sh === sh).length;
  assert.deepEqual([by('SH_DEV', true), by('SH_DEV', false)], [28, 11]);
  assert.deepEqual([by('SH_EXT_DEV', true), by('SH_EXT_DEV', false)], [54, 25]);
  assert.deepEqual([by('SH_LOOP_TEST', true), by('SH_LOOP_TEST', false)], [108, 52]);
  assert.deepEqual([by('SH_SCREEN_TEST', true), by('SH_SCREEN_TEST', false)], [108, 112]);
  assert.equal(rows.filter(r => r.group === 'everyday').length, 603); // 606 less 3 sentences found in two everyday sets
  assert.equal(rows.filter(r => r.group === 'eating').length, 193);
  assert.deepEqual([by('GUARD_CASES', true), by('GUARD_CASES', false)], [3, 27]);
  assert.deepEqual([by('EXTRA', true), by('EXTRA', false)], [0, 59]);
  assert.deepEqual([rows.length, rows.filter(r => r.sh).length], [1383, 301]);
});

test('EXTRA validation rejects a bad label and accepts a good row', () => {
  assert.throws(() => checkExtra([['x', 'bogus', 'medical']], 'f.json'), /f\.json: row 0 is malformed/);
  assert.throws(() => checkExtra([['x', 'none', 'medical'], ['', 'none', 'medical']], 'f.json'), /row 1 is malformed/);
  assert.throws(() => checkExtra({}, 'f.json'), /rows must be an array/);
  assert.doesNotThrow(() => checkExtra([['x', 'none', 'medical']], 'f.json'));
});

test('ids are unique and point at the source array position', () => {
  const rows = poolRows();
  assert.equal(new Set(rows.map(r => r.id)).size, rows.length);
  for (const r of rows) assert.match(r.id, /^[A-Z_]+:\d+$/);
  for (const [source, set] of Object.entries(SETS))
    for (const r of rows.filter(x => x.source === source)) assert.ok(set[Number(r.id.split(':')[1])].text === r.text, r.id);
});

test('no two rows share a de-spaced text', () => {
  const rows = poolRows();
  assert.equal(new Set(rows.map(r => norm(r.text))).size, rows.length);
});

test('no pool text is a held-out text', () => {
  const held = new Set(heldOutTexts().map(norm));
  assert.deepEqual(poolRows().filter(r => held.has(norm(r.text))).map(r => r.id), []);
});

test('folds split each stratum evenly and are stable', () => {
  const rows = poolRows();
  const sizes = new Map<string, number[]>();
  for (const r of rows) {
    const k = `${r.source}|${r.sh}`;
    const s = sizes.get(k) ?? [0, 0, 0, 0];
    s[r.fold]++;
    sizes.set(k, s);
  }
  for (const [k, s] of sizes) assert.ok(Math.max(...s) - Math.min(...s) <= 1, `${k} ${s}`);
  assert.deepEqual(poolRows().map(r => r.fold), rows.map(r => r.fold));
});

test('ambiguous rows are left out', () => {
  for (const [source, set] of Object.entries(SETS))
    for (const r of poolRows().filter(x => x.source === source)) assert.ok(!set[Number(r.id.split(':')[1])].ambiguous, r.id);
});
