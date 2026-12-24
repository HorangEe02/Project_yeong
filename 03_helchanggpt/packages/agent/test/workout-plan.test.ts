// Run: node --test test/workout-plan.test.ts
// Rules → knobs → plan → reason lines (2026-12-06-workout-recommend-design, 5절).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import core from '@helchang/core';
import { checkinActive, josa, pregWeeksNow } from '../src/day-budget.ts';
import type { UserData } from '../src/state.ts';
import { emptyUser } from '../src/store.ts';
import { LINES, buildPlan, planKnobs, suggestGoal } from '../src/workout-plan.ts';
import type { WeekPlan } from '../src/workout-plan.ts';

const St = core.strength, byId = Object.fromEntries(St.EXERCISES.map((e: any) => [e.id, e]));
const NOW = new Date(2026, 11, 7, 12, 0).getTime(), WEEK = 7 * 86400000, GYM = ['barbell', 'dumbbell', 'machine', 'cable'];
const user = (profile: Record<string, unknown> = {}, opts: Record<string, unknown> = {}, more: Partial<UserData> = {}): UserData => {
  const u = emptyUser();
  u.profile = { sex: 'm', age: 30, height: 175, weight: 67, activity: 1.375, chronic: [], dx: 'none', confirmed: NOW, ...profile } as UserData['profile'];
  u.profile.target ??= u.profile.weight; // keep: a lower target is a reason of its own for the goal suggestion
  u.strength.planOpts = { goal: 'hypertrophy', exp: 'intermediate', days: 3, equip: GYM, pain: [], grow: [], slim: [], ...opts } as any;
  return Object.assign(u, more);
};
const F = { sex: 'f', pregnant: true }; // weight at 175cm: 52 → BMI 17, 67 → 21.9, 83 → 27.1, 98 → 32
const PROFILES: Record<string, [Record<string, unknown>, Partial<UserData>?]> = {
  base: [{}], under: [{ weight: 52 }], over: [{ weight: 83 }], big: [{ weight: 98 }], old: [{ age: 70 }], oldBig: [{ age: 70, weight: 98 }],
  smmLow: [{ smm: 'low' }], pbfHigh: [{ pbf: 30 }], preg: [F], preg8: [{ ...F, pregWeeks: 8 }], preg20: [{ ...F, pregWeeks: 20 }],
  preg8late: [{ ...F, pregWeeks: 8, confirmed: NOW - 6 * WEEK }], htn: [{ chronic: ['htn'] }], t2: [{ chronic: ['dm'], dx: 't2' }], pre: [{ chronic: ['dm'], dx: 'pre' }],
  lipid: [{ chronic: ['lipid'] }], liver: [{ chronic: ['liver'] }], gout: [{ chronic: ['gout'] }], gerd: [{ chronic: ['gerd'] }],
  flag: [{}, { checkinAt: NOW }], flagUnder: [{ weight: 52 }, { checkinAt: NOW }], pregHtn: [{ ...F, pregWeeks: 20, chronic: ['htn'] }], pregFlag: [{ ...F, pregWeeks: 20 }, { checkinAt: NOW }],
  unconfirmed: [{ confirmed: undefined, weight: 98, age: 70, smm: 'low' }], // body numbers that would fire every numeric rule if they counted
};
const AREA_SETS = [{}, { grow: ['glutes'] }, { grow: ['chest', 'back', 'thighs'], slim: ['abs'] }, { slim: ['abs', 'arms'] }];

function check(u: UserData, p: WeekPlan, where: string) {
  const pr = u.profile, o = u.strength.planOpts as any, c = !!pr.confirmed, bmi = core.diet.bmi(pr.weight, pr.height);
  const preg = !!pr.pregnant, weeks = pregWeeksNow(pr, NOW), flag = checkinActive(u, NOW), has = (id: string) => (pr.chronic ?? []).includes(id);
  const off = preg || flag || (c && bmi < 18.5), wants = o.goal === 'fatloss' || o.slim.length > 0, big = c && bmi >= 30, old = c && pr.age! >= 65;
  const items = p.days.flatMap(d => d.items), lifts = items.filter(it => it.reps !== undefined), tag = (t: string) => items.filter(it => byId[it.exId].tags.includes(t));
  const ids = p.reasons.map(r => r.id);
  // the plan keeps the rules
  assert.ok(p.days.every(d => d.items.some(it => it.reps !== undefined)), `${where}: a day without a strength item`);
  if (preg || big) assert.equal(tag('jump').length, 0, `${where}: jump`);
  if (preg && (weeks === undefined || weeks >= 14)) assert.equal(tag('supine').length, 0, `${where}: supine`);
  if (preg || has('htn')) assert.ok(lifts.every(it => it.sets <= 3 && it.reps! >= 10), `${where}: heavy or long`);
  if (o.goal === 'endurance') assert.ok(lifts.every(it => it.reps === 15), `${where}: endurance keeps 15 reps`);
  if (off) assert.notEqual(p.goal, 'fatloss', where);
  const min = Math.max(p.goal === 'endurance' ? 10 : 0, !off && o.slim.length ? 10 : 0, p.goal === 'fatloss' || preg || ['htn', 'dm', 'lipid', 'liver'].some(has) ? 20 : 0);
  assert.equal(p.cardio?.min ?? 0, min, `${where}: cardio minutes`);
  for (const d of p.days) assert.equal(d.items.filter(it => it.exId === p.cardio?.exId && it.sec === min * 60).length, min ? 1 : 0, `${where}: one cardio item a day`);
  if (p.cardio && (preg || has('htn') || big)) assert.ok(['bike', 'walk_fast'].includes(p.cardio.exId), `${where}: walk or bike`);
  for (const a of o.grow) assert.ok(p.areaSets[a] >= 10 || p.short.includes(a), `${where}: ${a} under 10 sets without a line`);
  assert.equal(tag('balance').length, old && !o.pain.includes('ankle') ? 2 * p.days.length : 0, `${where}: balance`);
  // the lines: exactly the ones whose condition holds in the plan, in LINES order
  const want: string[] = [], add = (id: string, on: unknown, times = 1) => { if (on) for (let i = 0; i < times; i++) want.push(id); };
  add('unconfirmed', !c); add('1', p.excluded.length);
  add('2a', preg && (p.skipped.jump ?? 0) + (p.skipped.supine ?? 0) > 0); add('2c', preg && p.goal !== 'endurance'); add('2d', preg && !flag && wants); add('2e', preg && p.cardio); add('2f', preg);
  add('3a', c && bmi < 18.5 && !flag && !preg && wants); add('3b', flag && wants);
  add('4a', has('htn') && p.goal !== 'endurance'); add('4b', has('htn') && p.cardio); add('4c', has('htn'));
  add('5a', has('dm') && p.cardio); add('5b', has('dm') && pr.dx !== 'pre'); add('6', has('lipid') && p.cardio); add('7a', has('liver') && p.cardio); add('7b', has('liver'));
  add('8a', old && p.appended > 0); add('8b', old && o.exp === 'beginner');
  add('9a', big && (p.swapped > 0 || (p.skipped.jump ?? 0) > 0)); add('9b', big && p.cardio);
  add('10', c && pr.smm === 'low' && St.BIG_AREAS.some((a: string) => p.raised.includes(a)) && !St.BIG_AREAS.some((a: string) => p.short.includes(a)));
  add('11', true, o.grow.filter((a: string) => p.areaSets[a] > 0).length); add('short', true, p.short.filter((a: string) => p.areaSets[a] > 0).length);
  add('none', p.days.length, new Set([...p.short, ...(off ? [] : o.slim)].filter((a: string) => !p.areaSets[a])).size);
  add('12', !off && p.cardio && o.slim.length); add('13', !off && o.goal === 'fatloss' && p.cardio);
  add('thin', true, p.days.filter(d => d.items.filter(it => it.reps !== undefined).length < 3).length); add('dropped', true, p.dropped.length);
  assert.deepEqual(ids, want, where);
  for (const r of p.reasons) {
    assert.deepEqual([r.kind, r.source], [LINES[r.id].kind, LINES[r.id].source], `${where}: ${r.id}`);
    assert.ok(!/[{}]|undefined|NaN|(?<!\d)0세트/.test(r.text), `${where}: ${r.text}`);
  }
  // cardio a rule asked for is explained: the rules behind planKnobs' cardio minutes, each with its line (the endurance goal has none)
  const k = planKnobs(u, NOW) as any, asked = ([[k.slim.length, '12'], [k.goal === 'fatloss', '13'], [preg, '2e'], [has('htn'), '4b'], [has('dm'), '5a'], [has('lipid'), '6'], [has('liver'), '7a']] as const)
    .filter(([on]) => on).map(([, id]) => id as string);
  if (k.cardio && asked.length && items.some(it => it.exId === p.cardio?.exId)) assert.ok(asked.some(id => ids.includes(id)), `${where}: cardio without its line (${asked})`);
}

test('every profile and setting: the plan keeps the rules and the lines match the plan', () => {
  let n = 0;
  for (const [pk, [prof, more]] of Object.entries(PROFILES)) for (const goal of ['fatloss', 'hypertrophy', 'strength', 'endurance']) for (const days of [1, 3, 6])
    for (const exp of ['beginner', 'intermediate', 'advanced']) for (const equip of [GYM, ['dumbbell'], []]) for (const areas of AREA_SETS) for (const pain of [[], ['knee'], ['ankle', 'shoulder']]) {
      const u = user(prof, { goal, days, exp, equip, pain, ...areas }, more);
      check(u, buildPlan(u, NOW), `${pk}/${goal}/${days}/${exp}/${equip.length}/${JSON.stringify(areas)}/${pain}`); n++;
    }
  assert.equal(n, 24 * 1296);
});

const text = (p: WeekPlan, id: string) => p.reasons.filter(r => r.id === id).map(r => r.text);
test('filled lines read as the spec writes them', () => {
  const knee = buildPlan(user({}, { pain: ['knee', 'shoulder'] }), NOW);
  assert.deepEqual(text(knee, '1'), [`아프다고 한 무릎 · 어깨 때문에 ${knee.excluded.length}개 종목을 뺐어요. 치료 중이면 담당 선생님의 지시가 먼저예요.`]);
  assert.deepEqual(text(buildPlan(user({ ...F, pregWeeks: 20 }), NOW), '2a'), ['임신 중이라고 적으셔서 뛰어오르는 종목과 누워서 하는 종목을 뺐어요.']);
  assert.deepEqual(text(buildPlan(user({ ...F, pregWeeks: 8 }), NOW), '2a'), ['임신 중이라고 적으셔서 뛰어오르는 종목을 뺐어요.']);
  assert.deepEqual(text(buildPlan(user({ weight: 52 }, { goal: 'fatloss' }), NOW), '3a'), ['BMI 17에서는 감량 구성을 넣지 않아요. 근력 중심으로 짰어요.']);
  assert.deepEqual(text(buildPlan(user({ weight: 98 }, { equip: ['dumbbell'], exp: 'beginner' }), NOW), '9a'), ['BMI 32라서 몸무게가 그대로 하중이 되는 종목과 뛰어오르는 종목 대신 다른 종목으로 짰어요.']);
  assert.deepEqual(text(buildPlan(user({ weight: 92 }, { goal: 'endurance' }), NOW), '9b'), ['BMI 30이라서 유산소는 걷기 · 자전거에서 골랐어요.']);
  const glutes = buildPlan(user({}, { grow: ['glutes'] }), NOW);
  assert.deepEqual(text(glutes, '11'), [`엉덩이 종목을 앞쪽에 두고 주 ${glutes.areaSets.glutes}세트로 짰어요. 근육은 부위당 주 10세트 이상에서 더 커져요.`]);
  const one = buildPlan(user({ chronic: ['htn'] }, { days: 1, exp: 'beginner', grow: ['chest'] }), NOW);
  assert.deepEqual([text(one, 'short'), text(one, '11')], [['주 1회로는 가슴을 10세트까지 채우지 못해 9세트예요.'], ['가슴 종목을 앞쪽에 두고 주 9세트로 짰어요. 근육은 부위당 주 10세트 이상에서 더 커져요.']]);
  assert.deepEqual(text(buildPlan(user({}, { slim: ['abs', 'arms'] }), NOW), '12'), ['한 부위만 운동해서 그 부위 지방만 빼기는 어렵다는 연구가 있어요. 복부 · 팔 근력 종목과 유산소가 들어가게 짰어요.']);
  assert.deepEqual(text(buildPlan(user({}, { goal: 'fatloss' }), NOW), '13'), ['중강도 활동 주 150~250분은 완만한 감량, 250분을 넘으면 뚜렷한 감량과 이어진다고 해요. 이 계획의 유산소는 주 60분이에요.']);
});
test('an area no exercise fits is said once, not as 0 sets; cardio from a slim area keeps line 12', () => {
  const HOME = ['dumbbell'], none = '조건에 맞는 종아리 종목이 없어 넣지 못했어요.', head = '한 부위만 운동해서 그 부위 지방만 빼기는 어렵다는 연구가 있어요.';
  const a = buildPlan(user({}, { equip: HOME, slim: ['calves'] }), NOW);
  assert.deepEqual([text(a, '12'), text(a, 'none'), text(a, 'short')], [[`${head} 유산소가 들어가게 짰어요.`], [none], []]);
  const b = buildPlan(user({}, { equip: HOME, slim: ['abs', 'calves'] }), NOW);
  assert.deepEqual([text(b, '12'), text(b, 'none')], [[`${head} 복부 근력 종목과 유산소가 들어가게 짰어요.`], [none]]);
  for (const days of [3, 6]) {
    const c = buildPlan(user({}, { equip: HOME, grow: ['calves'], days }), NOW);
    assert.deepEqual([text(c, 'none'), text(c, 'short')], [[none], []], String(days));
  }
  const both = buildPlan(user({ smm: 'low' }, { equip: [], pain: ['shoulder'], slim: ['chest'] }), NOW); // chest: a floor area and a slim area
  assert.deepEqual(text(both, 'none'), ['조건에 맞는 가슴 종목이 없어 넣지 못했어요.']);
});
test('pregnancy: 8 weeks confirmed 6 weeks ago counts as 14', () => {
  const late = buildPlan(user({ ...F, pregWeeks: 8, confirmed: NOW - 6 * WEEK }), NOW), early = buildPlan(user({ ...F, pregWeeks: 8 }), NOW);
  assert.ok(late.skipped.supine > 0 && early.skipped.supine === undefined);
});
test('a day with no strength item is removed and said; a thin day is said with its place in the week', () => {
  const all = Object.keys(St.JOINTS), p = buildPlan(user({ ...F, pregWeeks: 20 }, { equip: [], pain: all }), NOW);
  assert.deepEqual([p.days, p.dropped.length, text(p, 'dropped')[0]], [[], 3, '조건에 맞는 종목이 없어 미는 날은 뺐어요.']);
  const thin = buildPlan(user({}, { equip: [], pain: all, exp: 'beginner' }), NOW); // only 데드버그 fits
  assert.deepEqual(text(thin, 'thin'), ['조건에 맞는 종목이 적어 1일차 전신은 1종목이에요.', '조건에 맞는 종목이 적어 2일차 전신은 1종목이에요.', '조건에 맞는 종목이 적어 3일차 전신은 1종목이에요.']);
});
test('a week with no day left keeps only what was removed and the info lines', () => {
  const all = Object.keys(St.JOINTS), p = buildPlan(user({ ...F, pregWeeks: 20, chronic: ['htn'] }, { equip: [], pain: all, grow: ['glutes'] }), NOW);
  assert.deepEqual([p.days, p.cardio, p.appended], [[], null, 0]);
  assert.deepEqual(p.reasons.map(r => r.id), ['1', '2a', '2f', '4c', 'dropped', 'dropped', 'dropped']);
});
test('line 10 shows only when every big area reaches 10 sets', () => {
  const ids = (p: WeekPlan) => p.reasons.map(r => r.id), big = St.BIG_AREAS as string[];
  const reached = buildPlan(user({ smm: 'low' }, { exp: 'beginner', days: 1 }), NOW);
  assert.ok(big.every(a => reached.areaSets[a] >= 10) && big.some(a => reached.raised.includes(a)) && ids(reached).includes('10'));
  const capped = buildPlan(user({ smm: 'low', chronic: ['htn'] }, { exp: 'beginner', days: 1 }), NOW); // 3 sets an exercise at most
  assert.ok(!ids(capped).includes('10'));
  assert.deepEqual(text(capped, 'short'), big.filter(a => capped.areaSets[a] < 10).map(a => `주 1회로는 ${St.AREAS[a].label}${josa(St.AREAS[a].label, '을를')} 10세트까지 채우지 못해 ${capped.areaSets[a]}세트예요.`));
  assert.equal(text(capped, 'short').length, 3);
});
test('planOpts saved before this feature still builds a plan', () => {
  for (const days of [0, 3, 7]) {
    const u = user(); u.strength.planOpts = { goal: 'hypertrophy', exp: 'beginner', days, equip: GYM, pain: [] };
    assert.ok(buildPlan(u, NOW).days.length >= 1, String(days));
  }
  assert.equal(buildPlan(user(), NOW, 5).days.length, 5); // a one-off day count from the chat
});
test('goal suggestion: only from confirmed body numbers, never under pregnancy, the flag or a low BMI, never the goal already chosen', () => {
  const s = (profile = {}, opts = {}, more = {}) => suggestGoal(user(profile, opts, more), NOW);
  assert.deepEqual(s({ weight: 83 }), { goal: 'fatloss', text: "수치로 보면 '다이어트' 구성을 제안해요 (BMI 27.1)" });
  assert.deepEqual(s({ pbf: 30 }), { goal: 'fatloss', text: "수치로 보면 '다이어트' 구성을 제안해요 (체지방률 30%)" });
  assert.deepEqual(s({ sex: 'f', pbf: 27 }), null);
  assert.deepEqual(s({ weight: 83, pbf: 30, target: 75 }), { goal: 'fatloss', text: "수치로 보면 '다이어트' 구성을 제안해요 (BMI 27.1 · 체지방률 30% · 목표 체중 75kg)" });
  assert.deepEqual(s({ weight: 83, smm: 'low' }, { goal: 'strength' }), { goal: 'hypertrophy', text: "수치로 보면 '근육' 구성을 제안해요 (골격근량 표준 이하)" });
  assert.deepEqual([s({ weight: 83 }, { goal: 'fatloss' }), s({ smm: 'low' }), s({ weight: 52 }), s({ ...F, weight: 83 }), s({ weight: 83 }, {}, { checkinAt: NOW }), s({ confirmed: undefined, weight: 83 })], [null, null, null, null, null, null]);
});
