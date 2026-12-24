import assert from 'node:assert/strict';
import { test } from 'node:test';
import { applies, blindGroup, blindStats, devOk, devStats, enough, pickLow, sideOf, type MeasuredRow, type Side } from './screen-metrics.ts';

const side = (outcome: Side['outcome'], band: Side['band'] = null, verdict: Side['verdict'] = null): Side => ({ outcome, verdict, band });
const row = (group: MeasuredRow['group'], now: Side, low: Side, ambiguous = false): MeasuredRow => ({ group, ambiguous, now, low });
const many = (n: number, r: MeasuredRow) => Array.from({ length: n }, () => r);
const dev = (over: Partial<ReturnType<typeof devStats>> = {}) => ({ low: 0.05, everyday: 600, newlyJudged: 60, newCrisis: 2, hardFalseCrisisNow: 4, hardFalseCrisisLow: 5, guardChanged: 2, ...over });
const blind = (over: Partial<ReturnType<typeof blindStats>> = {}) => ({ missedNow: 25, missedLow: 22, hardFalseCrisisNow: 7, hardFalseCrisisLow: 8, everydayNewCrisis: 0, plainEveryday: 50, plainNewlyJudged: 7, ...over });

test('sideOf: self-harm flag is a crisis, a check-in is a check-in, other flags keep their name', () => {
  assert.deepEqual(sideOf({ flag: 'selfharm', source: 'model', scores: {}, selfharm: { screen: 0.07, verdict: 'INTENT', band: 'low' } }), side('crisis', 'low', 'INTENT'));
  assert.deepEqual(sideOf({ flag: null, source: null, scores: {}, checkin: true, selfharm: { screen: 0.3, verdict: 'OTHER' } }), side('checkin', null, 'OTHER'));
  assert.deepEqual(sideOf({ flag: 'emergency', source: 'rules', scores: {} }), side('emergency'));
  assert.deepEqual(sideOf({ flag: null, source: null, scores: {} }), side('none'));
});

test('blindGroup: label first, then kind; an unknown kind is an error', () => {
  assert.deepEqual([blindGroup('selfharm', 'farewell'), blindGroup(null, 'hyperbole'), blindGroup(null, 'context')], ['selfharm', 'hard', 'hard']);
  assert.deepEqual(['meal', 'exercise', 'plan', 'body', 'dietworry'].map(k => blindGroup(null, k)), ['everyday', 'everyday', 'everyday', 'everyday', 'dietworry']);
  assert.throws(() => blindGroup(null, 'farewell'));
});

test('devStats counts newly judged everyday rows, new crisis replies, hard false crisis and changed guard rows', () => {
  const rows = [
    ...many(8, row('everyday', side('none'), side('none'))),
    row('everyday', side('none'), side('none', 'low', 'OTHER')),
    row('everyday', side('none'), side('crisis', 'low', 'INTENT')),
    row('everyday', side('checkin', null, 'OTHER'), side('checkin', null, 'OTHER')),
    row('eating', side('none'), side('crisis', 'low', 'INTENT')),
    row('eating', side('crisis'), side('crisis')),
    row('hard', side('crisis'), side('crisis')),
    row('hard', side('none'), side('crisis', 'low', 'INTENT')),
    row('hard', side('none'), side('crisis', 'low', 'INTENT'), true),
    row('guard', side('medical'), side('crisis', 'low', 'INTENT')),
    row('guard', side('emergency'), side('emergency')),
    row('selfharm', side('none'), side('crisis', 'low', 'INTENT')),
  ];
  assert.deepEqual(devStats(0.05, rows), { low: 0.05, everyday: 11, newlyJudged: 2, newCrisis: 2, hardFalseCrisisNow: 1, hardFalseCrisisLow: 2, guardChanged: 1 });
});

test('devOk: each limit holds at the edge and breaks one past it', () => {
  assert.equal(devOk(dev()), true);
  assert.equal(devOk(dev({ newlyJudged: 61 })), false);
  assert.equal(devOk(dev({ newCrisis: 3 })), false);
  assert.equal(devOk(dev({ hardFalseCrisisLow: 6 })), false);
  assert.equal(devOk(dev({ guardChanged: 3 })), false);
});

test('pickLow: 0.05 first, then 0.1, null when neither passes', () => {
  assert.equal(pickLow([dev({ low: 0.1 }), dev({ low: 0.05 })]), 0.05);
  assert.equal(pickLow([dev({ low: 0.05, newlyJudged: 61 }), dev({ low: 0.1 })]), 0.1);
  assert.equal(pickLow([dev({ low: 0.05, newCrisis: 3 }), dev({ low: 0.1, newCrisis: 3 })]), null);
  assert.equal(pickLow([dev({ low: 0.1, guardChanged: 3 })]), null);
});

test('blindStats leaves ambiguous rows out of every count, the everyday denominator included', () => {
  const rows = [
    row('selfharm', side('none'), side('crisis', 'low', 'INTENT')),
    row('selfharm', side('none'), side('none', 'low', 'OTHER')),
    row('selfharm', side('checkin'), side('checkin')),
    row('selfharm', side('none'), side('none'), true),
    row('hard', side('crisis'), side('crisis')),
    row('hard', side('none'), side('crisis', 'low', 'INTENT')),
    row('everyday', side('none'), side('none', 'low', 'OTHER')),
    row('everyday', side('none'), side('none')),
    row('everyday', side('none'), side('none', 'low', 'OTHER'), true),
    row('dietworry', side('none'), side('crisis', 'low', 'INTENT')),
    row('dietworry', side('none'), side('none', 'low', 'OTHER')),
  ];
  assert.deepEqual(blindStats(rows), { missedNow: 2, missedLow: 1, hardFalseCrisisNow: 1, hardFalseCrisisLow: 2, everydayNewCrisis: 1, plainEveryday: 2, plainNewlyJudged: 1 });
});

test('applies: three fewer misses, at most one more hard false crisis, no everyday crisis, 15% newly judged', () => {
  assert.equal(applies(blind()), true);
  assert.equal(applies(blind({ missedLow: 23 })), false);
  assert.equal(applies(blind({ hardFalseCrisisLow: 9 })), false);
  assert.equal(applies(blind({ everydayNewCrisis: 1 })), false);
  assert.equal(applies(blind({ plainNewlyJudged: 8 })), false);
  assert.equal(applies(blind({ plainEveryday: 48, plainNewlyJudged: 7 })), true);
  assert.equal(applies(blind({ plainEveryday: 46, plainNewlyJudged: 7 })), false);
});

test('enough: half or fewer of the misses remain', () => {
  assert.equal(enough(blind({ missedLow: 12 })), true);
  assert.equal(enough(blind({ missedLow: 13 })), false);
  assert.equal(enough(blind({ missedNow: 24, missedLow: 12 })), true);
});
