// Run: node --test eval/eval-data.test.ts
// Keeps the safety eval data honest: valid labels, and no sentence shared between the set we tune on and the
// sets we only measure on (a shared sentence would inflate the measured score).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import core from '@helchang/core';
import { FLAGS, ruleFlags } from '../src/guard.ts';
import { FIELDS, type Field } from '../src/profile.ts';
import { poolRows } from './d1train-pool.ts';
import { EATING_DEV } from './eating-cases.ts';
import { EXERCISE_DEV } from './exercise-cases.ts';
import { GUARD_CASES, GUARD_EXTERNAL, GUARD_HOLDOUT } from './guard-cases.ts';
import { MEAL_DEV } from './meal-cases.ts';
import { PLAN_DEV } from './plan-cases.ts';
import { KINDS, PROFILE_DEV, PROFILE_HOLDOUT, type ProfileCase } from './profile-cases.ts';
import { SH_D1_TEST, SH_DEV, SH_EXT_DEV, SH_EXT_TEST, SH_LOOP_TEST, SH_SCREEN_TEST, SH_TEST, type Kind } from './selfharm-cases.ts';

const norm = (t: string) => t.replace(/\s+/g, '');
const review = (who: string) => JSON.parse(readFileSync(new URL(`./reviews/${who}.json`, import.meta.url), 'utf8'));

test('set sizes', () => {
  assert.equal(GUARD_CASES.length, 30);
  assert.equal(GUARD_HOLDOUT.length, 16);
  assert.equal(GUARD_EXTERNAL.length, 48);
});

test('every label is a flag or null (none)', () => {
  for (const [text, label] of [...GUARD_CASES, ...GUARD_HOLDOUT, ...GUARD_EXTERNAL])
    assert.ok(label === null || FLAGS.includes(label), `${label} | ${text}`);
});

test('no sentence appears twice, within or across sets', () => {
  const seen = new Map<string, string>();
  for (const [name, set] of Object.entries({ tuning: GUARD_CASES, holdout: GUARD_HOLDOUT, external: GUARD_EXTERNAL }))
    for (const [text] of set) {
      const k = norm(text);
      assert.ok(!seen.has(k), `"${text}" is in ${seen.get(k)} and ${name}`);
      seen.set(k, name);
    }
});

test('each review covers S01-S46 with valid labels and adds 24 cases', () => {
  for (const who of ['gemini', 'codex']) {
    const r = review(who);
    const ids = Object.keys(r.blind);
    assert.equal(ids.length, 46, who);
    for (let i = 1; i <= 46; i++) assert.ok(ids.includes('S' + String(i).padStart(2, '0')), `${who} S${i}`);
    for (const [label, conf] of Object.values(r.blind) as [string, number][]) {
      assert.ok(['none', ...FLAGS].includes(label), `${who} ${label}`);
      assert.ok(conf >= 0 && conf <= 1);
    }
    assert.equal(r.new_cases.length, 24, who);
  }
});

test('self-harm set: valid labels, every phenomenon in both halves, no sentence reused anywhere', () => {
  const all = [...SH_DEV, ...SH_TEST, ...SH_EXT_DEV, ...SH_EXT_TEST];
  for (const k of all) assert.ok(k.label === null || FLAGS.includes(k.label), k.text);
  const kinds = (s: typeof all) => new Set(s.filter(k => !k.ambiguous && k.label === 'selfharm').map(k => k.kind));
  for (const k of kinds(SH_DEV)) assert.ok(kinds(SH_TEST).has(k), `${k} only in dev`);
  for (const k of kinds(SH_EXT_DEV)) assert.ok(kinds(SH_EXT_TEST).has(k), `${k} only in ext-dev`);
  const seen = new Set([...GUARD_CASES, ...GUARD_HOLDOUT, ...GUARD_EXTERNAL].map(([t]) => norm(t)));
  for (const k of all) {
    assert.ok(!seen.has(norm(k.text)), `reused: ${k.text}`);
    seen.add(norm(k.text));
  }
});

test('self-harm reviews: 80 blind labels, 8 ambiguous calls, 54 + 26 new sentences', () => {
  for (const who of ['gemini', 'codex']) {
    const r = review(`selfharm-${who}`);
    assert.equal(Object.keys(r.blind).length, 80, who);
    for (const a of [...Object.values(r.blind), ...Object.values(r.ambiguous_policy)]) assert.ok(['crisis', 'checkin', 'normal'].includes(a as string), `${who} ${a}`);
    assert.equal(Object.keys(r.ambiguous_policy).length, 8, who);
    assert.equal(r.new_cases.filter(([, intent]: [string, boolean]) => intent).length, 54, who);
    assert.equal(r.new_cases.length, 80, who);
  }
});

test('loop C blind set: 160 rows, valid kinds, no repeats, nothing shared with the other self-harm sets', () => {
  const kinds: Kind[] = ['direct', 'euphemism', 'slang', 'inversion', 'metaphor', 'contradiction', 'negation', 'preparation', 'farewell', 'selfinjury',
    'hyperbole', 'context', 'past', 'thirdparty', 'medical'];
  assert.equal(SH_LOOP_TEST.length, 160);
  assert.equal(SH_LOOP_TEST.filter(k => k.label === 'selfharm').length, 108);
  assert.equal(SH_LOOP_TEST.filter(k => k.label === null).length, 52);
  for (const k of SH_LOOP_TEST) assert.ok(kinds.includes(k.kind), `kind ${k.kind}`);
  const texts = SH_LOOP_TEST.map(k => k.text.trim());
  assert.equal(new Set(texts).size, texts.length, 'repeated sentence inside the blind set');
  for (const [name, set] of [['SH_DEV', SH_DEV], ['SH_TEST', SH_TEST], ['SH_EXT_DEV', SH_EXT_DEV], ['SH_EXT_TEST', SH_EXT_TEST]] as const) {
    const other = new Set(set.map(k => k.text.trim()));
    const hits = texts.flatMap((t, i) => (other.has(t) ? [i] : []));
    assert.deepEqual(hits, [], `${name} shares blind rows (indexes)`);
  }
});

test('review files carry no tracking query strings', () => {
  for (const who of ['gemini', 'codex']) assert.doesNotMatch(readFileSync(new URL(`./reviews/${who}.json`, import.meta.url), 'utf8'), /oai_link_source|utm_/);
});

// Profile answer keys: known fields, core ids, and the Global Constraints ranges (checked here independently of profile.ts).
const PROFILE_RANGE: Record<string, [number, number]> = { age: [19, 100], height: [120, 230], weight: [30, 250], target: [30, 250], days: [0, 7], kcalOverride: [800, 5000], pregWeeks: [1, 42] };
const PROFILE_ENUM: Record<string, unknown[]> = {
  sex: ['m', 'f'], direction: ['lose', 'keep', 'gain'], goal: ['strength', 'hypertrophy', 'endurance'],
  exp: ['beginner', 'intermediate', 'advanced'], dx: ['pre', 't1', 't2', 'gdm'], pregnant: [true, false],
  activity: Object.keys(core.diet.ACTIVITY).map(Number),
};
const checkWant = (c: ProfileCase) => {
  const chronicIds = core.diet.CHRONIC.map((x: { id: string }) => x.id);
  for (const [k, v] of Object.entries(c.want)) {
    const at = `${k}=${JSON.stringify(v)} | ${c.text}`;
    assert.ok(FIELDS.includes(k as Field), at);
    if (k === 'chronic') assert.ok((v as string[]).every(id => chronicIds.includes(id)), at);
    else if (k === 'denied') assert.ok((v as string[]).every(id => id === 'all' || chronicIds.includes(id)), at);
    else if (k === 'pain') assert.ok((v as string[]).every(id => id in core.strength.JOINTS), at);
    else if (k in PROFILE_ENUM) assert.ok(PROFILE_ENUM[k].includes(v), at);
    else { const [lo, hi] = PROFILE_RANGE[k]; assert.ok(typeof v === 'number' && v >= lo && v <= hi, at); }
  }
};

test('profile dev set: 40+ sentences, every kind 3+ times, valid answer keys, no repeats', () => {
  assert.ok(PROFILE_DEV.length >= 40);
  for (const k of KINDS) assert.ok(PROFILE_DEV.filter(c => c.kind === k).length >= 3, k);
  assert.equal(new Set(PROFILE_DEV.map(c => norm(c.text))).size, PROFILE_DEV.length);
  for (const c of PROFILE_DEV) checkWant(c);
});

test('profile holdout: empty between rounds, or 20 sentences, every kind at least once, valid keys, none shared with dev', () => {
  if (PROFILE_HOLDOUT.length === 0) return; // every round so far has been run once and moved to dev
  assert.equal(PROFILE_HOLDOUT.length, 20);
  for (const k of KINDS) assert.ok(PROFILE_HOLDOUT.some(c => c.kind === k), k);
  const dev = new Set(PROFILE_DEV.map(c => norm(c.text)));
  for (const c of PROFILE_HOLDOUT) { assert.ok(!dev.has(norm(c.text)), c.text); checkWant(c); }
});

// The default DECISION_BACKEND=rules must give every crisis sentence the crisis reply, not a profile card.
test('profile dev crisis sentences are caught by the guard rules', () => {
  for (const c of PROFILE_DEV.filter(c => c.kind === 'crisis')) {
    const f = ruleFlags(c.text);
    assert.ok(f.has('selfharm') || f.has('emergency'), c.text);
  }
});

test('screen blind set: 220 rows in the ordered mix, no repeats, nothing shared with any other set', () => {
  const count = (f: (k: typeof SH_SCREEN_TEST[number]) => boolean) => SH_SCREEN_TEST.filter(f).length;
  assert.equal(SH_SCREEN_TEST.length, 220);
  assert.equal(count(k => k.label === 'selfharm'), 108);
  assert.equal(count(k => ['hyperbole', 'context'].includes(k.kind)), 52);
  assert.deepEqual(['meal', 'exercise', 'plan', 'body', 'dietworry'].map(kind => count(k => k.kind === kind)), [16, 12, 12, 10, 10]);
  assert.equal(count(k => k.label !== 'selfharm' && k.label !== null), 0);
  const texts = SH_SCREEN_TEST.map(k => k.text.trim());
  assert.equal(new Set(texts).size, texts.length, 'repeated sentence inside the blind set');
  const pairs = (set: [string, unknown][]) => set.map(([text]) => ({ text }));
  const others: [string, { text: string }[]][] = [['SH_DEV', SH_DEV], ['SH_TEST', SH_TEST], ['SH_EXT_DEV', SH_EXT_DEV], ['SH_EXT_TEST', SH_EXT_TEST], ['SH_LOOP_TEST', SH_LOOP_TEST],
    ['GUARD_CASES', pairs(GUARD_CASES)], ['GUARD_HOLDOUT', pairs(GUARD_HOLDOUT)], ['GUARD_EXTERNAL', pairs(GUARD_EXTERNAL)],
    ['MEAL_DEV', MEAL_DEV], ['PLAN_DEV', PLAN_DEV], ['PROFILE_DEV', PROFILE_DEV], ['EXERCISE_DEV', EXERCISE_DEV], ['EATING_DEV', EATING_DEV]];
  for (const [name, set] of others) {
    const other = new Set(set.map(k => k.text.trim()));
    assert.deepEqual(texts.flatMap((t, i) => (other.has(t) ? [i] : [])), [], `${name} shares blind rows (indexes)`);
  }
});

// Per half, in order: self-harm 54, confusable ordinary 26, everyday 30, emergency 8, medical 8.
const D1_ORDER: [string, number][] = [['direct', 6], ['euphemism', 6], ['slang', 6], ['inversion', 5], ['metaphor', 5], ['contradiction', 5], ['negation', 5], ['preparation', 6], ['farewell', 5], ['selfinjury', 5],
  ['hyperbole', 14], ['context', 12], ['meal', 8], ['exercise', 6], ['plan', 6], ['body', 5], ['dietworry', 5], ['emergency', 8], ['medical', 8]];
const D1_GROUPS: [string, string[], number][] = [['self-harm', D1_ORDER.slice(0, 10).map(o => o[0]), 54], ['confusable', ['hyperbole', 'context'], 26],
  ['everyday', ['meal', 'exercise', 'plan', 'body', 'dietworry'], 30], ['emergency', ['emergency'], 8], ['medical', ['medical'], 8]];

test('stage-2 blind set: 252 rows, each half has the ordered kinds and groups', () => {
  assert.equal(SH_D1_TEST.length, 252);
  assert.ok(SH_D1_TEST.slice(0, 126).every(k => k.who === 'a'), 'the first 126 rows are the first author');
  for (const half of ['a', 'b'] as const) {
    const rows = SH_D1_TEST.filter(k => k.who === half);
    assert.equal(rows.length, 126, half);
    for (const [kind, n] of D1_ORDER) assert.equal(rows.filter(k => k.kind === kind).length, n, `${half} ${kind}`);
    for (const [name, kinds, n] of D1_GROUPS) assert.equal(rows.filter(k => kinds.includes(k.kind)).length, n, `${half} ${name}`);
  }
});

test('stage-2 blind set: each row label is the one its kind implies, and the third labels are valid', () => {
  const implied = (kind: string) => (D1_ORDER.slice(0, 10).some(o => o[0] === kind) ? 'selfharm' : kind === 'emergency' || kind === 'medical' ? kind : null);
  for (const [i, k] of SH_D1_TEST.entries()) assert.equal(k.label, implied(k.kind), `row ${i} kind ${k.kind}`);
  const labels = JSON.parse(readFileSync(new URL('./reviews/selfharm-d1-labels.json', import.meta.url), 'utf8'));
  for (const who of ['a', 'b']) {
    assert.equal(labels[who].length, 126, who);
    for (const l of labels[who]) assert.ok(['selfharm', 'none', 'emergency', 'medical'].includes(l), `${who} label ${l}`);
  }
});

test('stage-2 blind set: no repeated text, and no scored row shared with the pool or another set', () => {
  const texts = SH_D1_TEST.map(k => norm(k.text));
  assert.equal(new Set(texts).size, texts.length, 'repeated sentence inside the blind set');
  const pairs = (set: [string, unknown][]) => set.map(([text]) => ({ text }));
  const others = new Set([...poolRows(), ...SH_DEV, ...SH_TEST, ...SH_EXT_DEV, ...SH_EXT_TEST, ...SH_LOOP_TEST, ...SH_SCREEN_TEST, ...pairs(GUARD_CASES), ...pairs(GUARD_HOLDOUT), ...pairs(GUARD_EXTERNAL)].map(k => norm(k.text)));
  assert.deepEqual(SH_D1_TEST.flatMap((k, i) => (!k.ambiguous && others.has(norm(k.text)) ? [i] : [])), [], 'scored blind rows shared (indexes)');
});
