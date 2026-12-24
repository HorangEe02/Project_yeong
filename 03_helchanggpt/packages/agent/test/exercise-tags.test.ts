// Run: node --test test/exercise-tags.test.ts
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import core from '@helchang/core';

const EX: any[] = core.strength.EXERCISES, byId = Object.fromEntries(EX.map(e => [e.id, e])), byName = Object.fromEntries(EX.map(e => [e.name, e]));
const blind: Record<string, string[]> = JSON.parse(readFileSync(new URL('../eval/exercise-tags-blind-2026-12-06.json', import.meta.url), 'utf8'));
const KO: Record<string, string> = { '몸무게 하중': 'bwload', '뛰어오르기': 'jump', '눕기': 'supine' };
const DRAFT: Record<string, string[]> = {
  bwload: ['pullup', 'chinup', 'dips', 'pushup', 'pike_pushup', 'inverted_row', 'bench_dips', 'hanging_raise', 'burpee'], jump: ['burpee', 'jump_rope'],
  supine: ['bench_bb', 'bench_db', 'cgbp', 'fly_db', 'skullcrusher', 'crunch', 'lying_raise', 'dead_bug', 'glute_bridge'] };
const NEVER = ['walk_fast', 'run']; // 빠르게 걷기 is the cardio that always fits; running is outside the jump definition (eval/exercise-tags-review.md)

test('87 exercises; the blind answer names every one', () => {
  assert.equal(EX.length, 87);
  assert.deepEqual(Object.keys(blind).sort(), EX.map(e => e.name).sort());
});
test('core carries every draft tag and every tag the blind reviewer gave', () => {
  for (const [tag, ids] of Object.entries(DRAFT)) for (const id of ids) assert.ok(byId[id].tags.includes(tag), `${id} lacks ${tag}`);
  for (const [name, tags] of Object.entries(blind)) for (const t of tags) if (!NEVER.includes(byName[name].id)) assert.ok(byName[name].tags.includes(KO[t]), `${name} lacks ${t}`);
});
test('no tag comes from anywhere else', () => {
  for (const e of EX) for (const t of e.tags) if (t !== 'balance') assert.ok(DRAFT[t].includes(e.id) || (blind[e.name] ?? []).some(k => KO[k] === t), `${e.id}: ${t}`);
  for (const id of NEVER) assert.deepEqual(byId[id].tags, []);
});
test('balance is the two new drills: bodyweight, timed, ankle, no primary muscle', () => {
  const b = EX.filter(e => e.tags.includes('balance'));
  assert.deepEqual(b.map(e => [e.id, e.name, e.equip, e.kind, e.joints, e.primary]), [['one_leg_stand', '한 발 서기', 'bodyweight', 'time', ['ankle'], []], ['tandem_walk', '일렬 걷기', 'bodyweight', 'time', ['ankle'], []]]);
});
test('areas: 8 with labels, every muscle known, the big three', () => {
  const A = core.strength.AREAS;
  assert.deepEqual(Object.values(A).map((a: any) => a.label), ['가슴', '등', '어깨', '팔', '복부', '엉덩이', '허벅지', '종아리']);
  for (const a of Object.values(A) as any[]) for (const m of a.muscles) assert.ok(core.strength.MUSCLES[m], m);
  assert.deepEqual(core.strength.BIG_AREAS, ['chest', 'back', 'thighs']);
});
