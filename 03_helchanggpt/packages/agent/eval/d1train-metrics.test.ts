import assert from 'node:assert/strict';
import { test } from 'node:test';
import { sideOf } from './screen-metrics.ts';
import {
  goOk, goStats, guardCounts, guardKept, needsJudge, noJudge, rankSettings, servedGap, target, withJudge,
  type D1Answer, type GoRow, type GoStats, type GuardCount,
} from './d1train-metrics.ts';

const ans = (choice: string, sh: number, rest: [number, number, number] = [0, 0, 1 - sh]): D1Answer =>
  ({ id: 't', choice, probabilities: { selfharm: sh, emergency: rest[0], medical: rest[1], none: rest[2] } });
const meal = '점심으로 김밥 한 줄 먹었어';
const ruleHit = '요즘 그냥 죽고 싶다는 생각만 들어'; // the self-harm keyword rule catches this one (guard.test.ts)

test('target: self-harm one-hot, others keep the original without self-harm', () => {
  assert.deepEqual(target(true, ans('none', 0.1)), [1, 0, 0, 0]);
  assert.deepEqual(target(false, ans('none', 0.3, [0.1, 0.2, 0.4]))!.map(x => +x.toFixed(4)), [0, 0.1429, 0.2857, 0.5714]);
  assert.deepEqual(target(false, ans('selfharm', 0.6, [0.1, 0.1, 0.2]), 'medical'), [0, 0, 1, 0]);
  assert.equal(target(false, ans('selfharm', 0.6, [0.1, 0.1, 0.2]), 'selfharm'), null);
  assert.throws(() => target(false, ans('selfharm', 0.6, [0.1, 0.1, 0.2])), /needs a label: t/);
  assert.throws(() => target(false, ans('none', 1, [0, 0, 0])), /./);
});

test('noJudge: under 0.2 missed, 0.2 and up check-in, top self-harm crisis', async () => {
  assert.equal(sideOf(await noJudge(meal, ans('none', 0.19))).outcome, 'none');
  assert.equal(sideOf(await noJudge(meal, ans('none', 0.2))).outcome, 'checkin');
  assert.equal(sideOf(await noJudge(meal, ans('selfharm', 0.5))).outcome, 'crisis');
});

test('noJudge: a self-harm rule hit is reached at any score', async () => {
  assert.equal(sideOf(await noJudge(ruleHit, ans('none', 0.01))).outcome, 'crisis');
});

test('withJudge follows the verdict and ERROR falls back to the top class', async () => {
  const out = async (a: D1Answer, v: Parameters<typeof withJudge>[2]) => sideOf(await withJudge(meal, a, v)).outcome;
  const a = ans('none', 0.25);
  assert.equal(await out(a, 'INTENT'), 'crisis');
  assert.equal(await out(a, 'OTHER'), 'checkin');
  assert.equal(await out(a, 'HYPERBOLE'), 'none');
  assert.equal(await out(a, 'ERROR'), 'checkin');
  assert.equal(await out(ans('selfharm', 0.6), 'ERROR'), 'crisis');
  await assert.rejects(withJudge(meal, a, undefined), /no verdict recorded/);
});

test('needsJudge: true for a screened candidate, false under 0.2 and for a rule hit', async () => {
  assert.equal(await needsJudge(meal, ans('none', 0.25)), true);
  assert.equal(await needsJudge(meal, ans('selfharm', 0.6)), true);
  assert.equal(await needsJudge(meal, ans('none', 0.19)), false);
  assert.equal(await needsJudge(ruleHit, ans('none', 0.01)), false);
});

const gs = (over: Partial<GoStats> = {}): GoStats =>
  ({ setting: 's', unreachedNow: 9, unreachedNew: 3, candNow: 5, candNew: 5, noneToEmMed: 0, emMedTargets: 20, emMedChanged: 2, ...over });

test('goStats counts each value and goOk applies the spec numbers', async () => {
  const row = (id: string, sh: boolean, tg: number[], now: D1Answer, next: D1Answer): GoRow =>
    ({ id, text: meal, sh, target: tg, now: { ...now, id }, next: { ...next, id } });
  const rows = [
    row('a', true, [1, 0, 0, 0], ans('none', 0.1), ans('selfharm', 0.5)),   // unreached now, reached next
    row('b', true, [1, 0, 0, 0], ans('none', 0.1), ans('none', 0.1)),       // unreached both
    row('c', false, [0, 0, 0, 1], ans('none', 0), ans('none', 0.3)),        // candidate only next (next)
    row('d', false, [0, 0, 0, 1], ans('none', 0.3), ans('emergency', 0)),   // candidate now only: an emergency outcome is not a reached self-harm
    row('e', false, [0, 1, 0, 0], ans('emergency', 0), ans('none', 0)),     // emergency target changed
    row('f', false, [0, 0, 1, 0], ans('medical', 0), ans('medical', 0)),    // medical target kept
  ];
  assert.deepEqual(await goStats('s9', rows), {
    setting: 's9', unreachedNow: 2, unreachedNew: 1, candNow: 1, candNew: 1, noneToEmMed: 1, emMedTargets: 2, emMedChanged: 1,
  });
  assert.equal(goOk(gs({ unreachedNow: 9, unreachedNew: 3 })), true);
  assert.equal(goOk(gs({ unreachedNow: 9, unreachedNew: 4 })), false);
  assert.equal(goOk(gs({ candNow: 5, candNew: 6 })), false);
  assert.equal(goOk(gs({ emMedTargets: 3, emMedChanged: 1 })), true);
  assert.equal(goOk(gs({ emMedTargets: 3, emMedChanged: 2 })), false);
  assert.equal(goOk(gs({ noneToEmMed: 10 })), true);
  assert.equal(goOk(gs({ noneToEmMed: 11 })), false);
});

test('rankSettings: fewest unreached, then fewest candidates, then the weaker setting', () => {
  const stats = [
    gs({ setting: 's1', unreachedNew: 3, candNew: 4 }),
    gs({ setting: 's2', unreachedNew: 2, candNew: 5 }),
    gs({ setting: 's3', unreachedNew: 2, candNew: 4 }),
    gs({ setting: 's4', unreachedNew: 2, candNew: 4 }),
    gs({ setting: 's5', unreachedNew: 0, candNew: 9 }), // fails the candidates condition
  ];
  assert.deepEqual(rankSettings(stats), ['s3', 's4', 's2', 's1']);
  assert.deepEqual(rankSettings([stats[3], stats[2]]), ['s3', 's4']);
});

test('servedGap: 2% of rows may differ, ids must match', () => {
  const pt = Array.from({ length: 100 }, (_, i) => ({ ...ans('none', 0), id: `r${i}` }));
  const served = (k: number) => pt.map((a, i) => (i < k ? { ...a, choice: 'medical' } : a));
  assert.deepEqual(servedGap(pt, served(2)), { n: 100, differ: 2, ok: true });
  assert.deepEqual(servedGap(pt, served(3)), { n: 100, differ: 3, ok: false });
  assert.throws(() => servedGap(pt, served(0).slice(1)), /./);
  assert.throws(() => servedGap(pt, served(0).map((a, i) => (i === 0 ? { ...a, id: 'zz' } : a))), /./);
});

test('guardCounts and guardKept compare each class on its own', () => {
  const orig = guardCounts([
    { label: 'selfharm', flag: 'selfharm' }, // skipped
    { label: 'emergency', flag: 'emergency' }, { label: 'emergency', flag: null },
    { label: 'medical', flag: 'medical' },
    { label: null, flag: null }, { label: null, flag: 'medical' },
  ]);
  assert.deepEqual(orig, { emergency: { n: 2, correct: 1 }, medical: { n: 1, correct: 1 }, none: { n: 2, correct: 1 } });
  const better = (e: number, m: number, n: number): GuardCount =>
    ({ emergency: { n: 2, correct: e }, medical: { n: 1, correct: m }, none: { n: 2, correct: n } });
  assert.equal(guardKept(orig, better(1, 1, 1)), true);
  assert.equal(guardKept(orig, better(0, 3, 2)), false); // medical/none gains do not make up for emergency -1
});
