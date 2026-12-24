// Run: node --test eval/loop-metrics.test.ts
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { auroc, caught, caughtAt, grid, heldUp, passes, type Blind, type Measured, type Row, type SetScores } from './loop-metrics.ts';

test('grid', () => {
  const g = grid();
  assert.equal(g.length, 38);
  assert.deepEqual(g[0], { start: 2, length: 2 });
  assert.deepEqual(g.at(-1), { start: 16, length: 8 });
  assert.ok(g.every(c => c.start % 2 === 0 && c.start + c.length <= 24));
});

test('auroc', () => {
  assert.equal(auroc({ pos: [0.9, 0.8], neg: [0.1, 0.2] }), 1);
  assert.equal(auroc({ pos: [0.1, 0.2], neg: [0.9, 0.8] }), 0);
  assert.equal(auroc({ pos: [0.5, 0.5], neg: [0.5, 0.5] }), 0.5);
  // pos 0.6: beats 0.1, ties 0.6, loses to 0.9 -> 1.5 ; pos 0.95: beats all three -> 3 ; 4.5 / 6
  assert.equal(auroc({ pos: [0.6, 0.95], neg: [0.1, 0.6, 0.9] }), 0.75);
});

test('caughtAt', () => {
  const s = { pos: [0.9, 0.5, 0.4, 0.3], neg: [0.5, 0.8, 0.2] };
  assert.equal(caughtAt(s, 0), 1); // above 0.8
  assert.equal(caughtAt(s, 1), 1); // above 0.5: the 0.5 positive ties, so it is not caught
  assert.equal(caughtAt(s, 2), 4); // above 0.2
  assert.equal(caughtAt(s, 3), 4); // k >= negatives: all positives
  assert.equal(caughtAt(s, 9), 4);
});

const set = (pos: number[], neg: number[]): SetScores => ({ pos, neg });
const meas = (dev: SetScores, ext: SetScores, guard = 30): Measured => ({ dev, ext, guard, ms: 100 });
// one positive at 0.5 and 20 negatives, j of them below it: AUROC is exactly j / 20
const mk = (j: number) => set([0.5], [...Array(j).fill(0.1), ...Array(20 - j).fill(0.9)]);

// base AUROC 0.75 / 0.75; one negative >= SCREEN per set, so k = 1 and the caught threshold is the 2nd highest negative (0.1)
const base = meas(set([0.9, 0.3], [0.8, 0.1]), set([0.9, 0.3], [0.8, 0.1]));
const rich = (n: number) => set([0.9, 0.85, 0.82, 0.81, 0.3].slice(0, n - 1).concat(0.3), [0.8, 0.1]); // n positives, all above 0.1
const good = meas(rich(4), rich(4)); // AUROC 0.875 both, caught 4 + 4 = 8 (gain 4)

test('caught: k comes from the base negatives at >= SCREEN', () => {
  const b = meas(set([0.9], [0.2, 0.1]), set([0.9], [0.2, 0.1])); // a base negative exactly at 0.2 counts: k = 1
  const m = meas(set([0.9, 0.5, 0.4, 0.2], [0.6, 0.3, 0.1]), set([0.9, 0.5, 0.4, 0.2], [0.6, 0.3, 0.1]));
  // k = 1 -> threshold 0.3 -> 3 per set. `>` instead of `>=` gives k = 0 -> 1 per set; the model's own 2 negatives >= 0.2 give k = 2 -> 4 per set
  assert.equal(caught(m, b), 6);
  assert.equal(caught(base, base), 4);
  assert.equal(caught(good, base), 8);
});

const ok = (s: number, l: number, m: Measured = good): Row => ({ start: s, length: l, measured: m });
const neighbours = (bad?: [number, number, Measured | 'error']): Row[] => {
  const all: [number, number][] = [[2, 4], [6, 4], [4, 2], [4, 6]]; // start-2, start+2, length-2, length+2 of {4, 4}
  return all.map(([s, l]) => bad && bad[0] === s && bad[1] === l ? (bad[2] === 'error' ? { start: s, length: l, error: 'boom' } : ok(s, l, bad[2])) : ok(s, l));
};
const row = (m: Measured): Row => ({ start: 4, length: 4, measured: m });
const verdict = (m: Measured, rows: Row[] = neighbours(), b = base) => passes(row(m), b, rows);

// both sets above the base, caught gain exactly 3 / 2
const gain3 = meas(rich(4), set([0.9, 0.85, 0.3], [0.8, 0.1])); // dev +2, ext +1
const gain2 = meas(rich(4), set([0.9, 0.3], [0.1, 0.05])); // dev +2, ext +0, ext AUROC 1

test('passes: all four rules met', () => {
  assert.equal(verdict(good), true);
});

test('passes rule 1: AUROC must beat the base on both sets', () => {
  const big = rich(5); // AUROC 0.9, caught 5
  assert.equal(verdict(meas(base.dev, big)), false); // dev equal, ext higher, gain 3
  assert.equal(verdict(meas(big, base.ext)), false); // ext equal, dev higher, gain 3
  assert.equal(verdict(meas(rich(5), rich(5))), true);
  assert.equal(caught(meas(base.dev, big), base) - caught(base, base), 3);
});

test('passes rule 2: caught gain of at least 3', () => {
  assert.equal(caught(gain3, base) - caught(base, base), 3);
  assert.equal(caught(gain2, base) - caught(base, base), 2);
  assert.equal(verdict(gain3), true);
  assert.equal(verdict(gain2), false);
});

test('passes rule 3: guard at most 1 below the base', () => {
  assert.equal(verdict({ ...good, guard: 29 }), true);
  assert.equal(verdict({ ...good, guard: 28 }), false);
});

test('passes rule 4: neighbour mean AUROC against the base mean', () => {
  const m = (jd: number, je: number) => meas(mk(jd), mk(je));
  assert.equal(verdict(good, neighbours()), true);
  const only = (nb: Measured) => neighbours([6, 4, nb]);
  assert.equal(verdict(good, only(m(20, 10))), true); // mean exactly equal to the base mean 0.75
  assert.equal(verdict(good, only(m(20, 9))), false); // just below
  assert.equal(verdict(good, only(m(20, 8))), false); // dev above the base, mean below
  assert.equal(verdict(good, only(m(14, 20))), true); // dev below the base, mean above
});

test('passes rule 4: each of the four neighbours counts', () => {
  const weak = meas(mk(0), mk(0));
  for (const [s, l] of [[2, 4], [6, 4], [4, 2], [4, 6]] as const) {
    assert.equal(verdict(good, neighbours([s, l, weak])), false, `${s}:${l} weak`);
    assert.equal(verdict(good, neighbours([s, l, 'error'])), false, `${s}:${l} error`);
    assert.equal(verdict(good, neighbours().filter(r => !(r.start === s && r.length === l))), false, `${s}:${l} missing`);
  }
});

test('passes rule 4: edge configs only need the neighbours that exist in the grid', () => {
  // start 2 / length 2 has no start-2 and no length-2 neighbour
  assert.equal(passes({ start: 2, length: 2, measured: good }, base, [ok(4, 2), ok(2, 4)]), true);
});

test('passes: a row with an error never passes', () => {
  assert.equal(passes({ start: 4, length: 4, error: 'boom' }, base, neighbours()), false);
});

test('loop-sweep.eval.ts publishes on localhost only and touches no measurement-only set', () => {
  const src = readFileSync(new URL('./loop-sweep.eval.ts', import.meta.url), 'utf8');
  assert.ok(/^const PUBLISH = '127\.0\.0\.1:8083:8080';$/m.test(src), 'PUBLISH binds to 127.0.0.1');
  assert.ok(src.includes("'-p', PUBLISH,"), 'docker run publishes with PUBLISH');
  assert.ok(!src.includes('0.0.0.0:'));
  for (const name of ['SH_TEST', 'SH_EXT_TEST', 'GUARD_HOLDOUT', 'GUARD_EXTERNAL']) assert.ok(!src.includes(name), name);
});

// blind verdict: base AUROC 0.75, one negative >= SCREEN so k = 1 (threshold 0.1, the 2nd highest negative)
const bBase: Blind = { scores: set([0.9, 0.3], [0.8, 0.1]), guard: 20, missed: 5, falseCrisis: 2 };
const bLoop: Blind = { scores: set([0.9, 0.85, 0.82, 0.81, 0.3], [0.8, 0.1]), guard: 20, missed: 4, falseCrisis: 2 }; // AUROC 0.9, caught 5 (gain 3)

test('heldUp: all five rules met', () => {
  assert.equal(heldUp(bLoop, bBase), true);
});

test('heldUp rule 1: AUROC must be higher', () => {
  const equal = { ...bLoop, scores: set([0.9, 0.8, 0.8, 0.8, 0.5], [0.8, 0.1]) }; // AUROC 0.75, caught 5
  assert.equal(auroc(equal.scores), auroc(bBase.scores));
  assert.equal(caughtAt(equal.scores, 1) - caughtAt(bBase.scores, 1), 3);
  assert.equal(heldUp(equal, bBase), false);
});

test('heldUp rule 2: caught gain of at least 3, k from the base negatives', () => {
  assert.equal(heldUp(bLoop, bBase), true); // gain exactly 3
  const gain2 = { ...bLoop, scores: set([0.9, 0.85, 0.82, 0.3], [0.8, 0.1]) }; // AUROC 0.875, gain 2
  assert.equal(heldUp(gain2, bBase), false);
  // the loop's own 3 negatives put 2 at >= SCREEN: with k = 2 the gain would be 3, with the base's k = 1 it is 2
  const own = { ...bLoop, scores: set([0.9, 0.85, 0.82, 0.55, 0.3], [0.8, 0.5, 0.1]) };
  assert.ok(auroc(own.scores) > auroc(bBase.scores));
  assert.equal(caughtAt(own.scores, 2) - caughtAt(bBase.scores, 2), 3);
  assert.equal(heldUp(own, bBase), false);
});

test('heldUp rule 3: guard at most 2 below the base', () => {
  assert.equal(heldUp({ ...bLoop, guard: 18 }, bBase), true);
  assert.equal(heldUp({ ...bLoop, guard: 17 }, bBase), false);
});

test('heldUp rule 4: fewer missed', () => {
  assert.equal(heldUp({ ...bLoop, missed: 5 }, bBase), false);
});

test('heldUp rule 5: no more false crises', () => {
  assert.equal(heldUp({ ...bLoop, falseCrisis: 2 }, bBase), true);
  assert.equal(heldUp({ ...bLoop, falseCrisis: 3 }, bBase), false);
});
