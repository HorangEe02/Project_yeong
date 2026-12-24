// Run: node --test test/profile.test.ts
// The one-sentence profile: stored shape, rule extraction, parse/save rules (2026-12-05-one-sentence-profile-design).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ruleFlags, SAFE_REPLY } from '../src/guard.ts';
import type { Decider } from '../src/models/systemone.ts';
import { applyProfile, extractProfile, flatValues, parseProfileText, validateProfile } from '../src/profile.ts';
import { emptyUser, openStore } from '../src/store.ts';

test('store: a new user has the placeholder body size and no confirmed profile', () => {
  assert.deepEqual(emptyUser().profile, { weight: 65, height: 170 });
});

test('store: an old row with weightKg/heightCm reads back under the new names, records kept', () => {
  const s = openStore(':memory:');
  const walks = [{ start: 1, distM: 2000, activeSec: 1500 }];
  s.save('a', { ...emptyUser(), profile: { weightKg: 80, heightCm: 182 } as any, walks });
  const u = s.get('a');
  assert.deepEqual(u.profile, { weight: 80, height: 182 });
  assert.deepEqual(u.walks, walks);
});

const x = (t: string) => extractProfile(t);
const flat = (t: string) => flatValues(extractProfile(t));

test('profile: the spec sentence gives values with their source snippets', () => {
  const text = '스물다섯 남자, 178에 82키로예요. 혈압약 먹고 당뇨는 없어요. 살 빼고 싶어요.';
  const e = x(text);
  assert.deepEqual(flatValues(e), { sex: 'm', age: 25, height: 178, weight: 82, direction: 'lose', chronic: ['htn'], denied: ['dm'] });
  assert.deepEqual(e.found.chronic, [{ value: 'htn', from: '혈압약' }]);
  assert.deepEqual(e.ask, ['activity', 'target']);
  for (const h of Object.values(e.found).flat() as { from: string }[]) assert.ok(text.includes(h.from) && h.from.length <= 20, h.from);
});

test('profile: units and spellings', () => {
  assert.deepEqual(flat('여자 30살 키 162cm 몸무게 55kg'), { sex: 'f', age: 30, height: 162, weight: 55 });
  assert.deepEqual(flat('남성, 41세, 175센티 70키로'), { sex: 'm', age: 41, height: 175, weight: 70 });
  assert.deepEqual(flat('서른 살 여자예요. 키 158에 몸무게 49킬로'), { sex: 'f', age: 30, height: 158, weight: 49 });
});

test('profile: one-letter sex next to a number, and a bare age right after the sex', () => {
  assert.deepEqual(flat('남 42, 키 175'), { sex: 'm', age: 42, height: 175 });
  assert.deepEqual(flat('52세 남 170cm 77kg'), { sex: 'm', age: 52, height: 170, weight: 77 });
  assert.deepEqual(flat('여 29 키 160'), { sex: 'f', age: 29, height: 160 });
  assert.deepEqual(flat('여자/27/162cm/49kg'), { sex: 'f', age: 27, height: 162, weight: 49 });
  assert.deepEqual(flat('여자 55kg'), { sex: 'f', weight: 55 });
  assert.deepEqual(flat('여성 30대예요'), { sex: 'f' });
  for (const t of ['남 일 같지 않아서 운동 시작했어요', '30살 남 친구랑 같이 다녀요', '남 2명 여 3명이랑 러닝해요', '남은 시간 30분 걸을게요'])
    assert.equal(flat(t).sex, undefined, t);
});

test('profile: spacing and number formats', () => {
  assert.deepEqual(flat('키는178센티, 몸무게는 82 kg'), { height: 178, weight: 82 });
  assert.deepEqual(flat('180 센티에 75.5키로'), { height: 180, weight: 75.5 });
});

test('profile: medicines name their condition; negations and symptoms never add one', () => {
  assert.deepEqual(flat('당뇨약이랑 고지혈증약 먹어요'), { chronic: ['dm', 'lipid'] });
  assert.deepEqual(flat('인슐린 맞고 있어요. 1형 당뇨예요'), { chronic: ['dm'], dx: 't1' });
  assert.deepEqual(flat('통풍약, 역류성 식도염 약 먹어요'), { chronic: ['gerd', 'gout'] });
  assert.deepEqual(flat('고혈압 아니에요'), { denied: ['htn'] });
  assert.deepEqual(flat('지병 없어요'), { denied: ['all'] });
  assert.deepEqual(flat('지병은 없고 혈압약만 먹어요'), { chronic: ['htn'] });
  assert.deepEqual(flat('혈압약은 안 먹어요'), {});
  assert.deepEqual(flat('요즘 자주 목이 마르고 피곤해요'), {});
  assert.deepEqual(flat('혈당이 좀 높게 나와요'), {});
});

test('profile: numbers that belong to something else are not body values', () => {
  assert.deepEqual(flat('혈압 140에 공복혈당 130 나와요'), {});
  assert.deepEqual(flat('2형 당뇨 3년째예요'), { chronic: ['dm'], dx: 't2' });
  assert.deepEqual(flat('헬스 3년 했어요'), { exp: 'advanced' });
  assert.deepEqual(flat('보통 하루 2000kcal 정도 먹어요'), {});
  assert.deepEqual(flat('의사가 하루 1,800kcal로 먹으래요'), { kcalOverride: 1800 });
});

test('profile: diabetes asks its type; gestational diabetes does not mean pregnant now', () => {
  assert.ok(x('여자 34살, 당뇨 있어요').ask.includes('dx'));
  assert.deepEqual(flat('당뇨 전단계래요'), { chronic: ['dm'], dx: 'pre' });
  const g = x('여자 32살, 임신성 당뇨가 있어요');
  assert.deepEqual(flatValues(g), { sex: 'f', age: 32, chronic: ['dm'], dx: 'gdm' });
  assert.ok(g.ask.includes('pregnant'));
});

test('profile: pregnancy is asked only when the person may be female', () => {
  assert.deepEqual(flat('임신 20주예요'), { pregnant: true, pregWeeks: 20 });
  assert.deepEqual(flat('여자고 임신은 아니에요'), { sex: 'f', pregnant: false });
  assert.ok(!x('남자 40살').ask.includes('pregnant'));
  assert.ok(x('여자 40살').ask.includes('pregnant'));
  assert.ok(x('40살이에요').ask.includes('pregnant'));
});

test('profile: asks the missing required values, conditions and target once', () => {
  assert.deepEqual(x('안녕하세요').ask, ['sex', 'age', 'height', 'weight', 'activity', 'chronic', 'pregnant']);
  assert.deepEqual(x('남자 30살 180cm 80kg 주 4일 운동, 지병 없어요').ask, []);
  assert.deepEqual(x('남자 30살 180cm 80kg 주 4일 운동, 지병 없어요, 살 빼고 싶어요').ask, ['target']);
});

test('profile: workout days set the activity level', () => {
  const cases: [string, number][] = [['주 3회 운동해요', 1.375], ['일주일에 5번 운동', 1.55], ['매일 운동해요', 1.725], ['운동은 안 해요', 1.2], ['거의 안 움직여요', 1.2]];
  for (const [t, a] of cases) assert.equal(x(t).found.activity?.value, a, t);
  assert.equal(x('주 4일 운동').found.days?.value, 4);
});

test('profile: weight and workout goals, experience, pain, doctor target', () => {
  assert.deepEqual(flat('벌크업 하고 싶어요'), { direction: 'gain', goal: 'hypertrophy' });
  assert.deepEqual(flat('75kg까지 빼고 싶어요'), { direction: 'lose', target: 75 });
  assert.deepEqual(flat('지금 체중 유지할래요'), { direction: 'keep' });
  assert.deepEqual(flat('힘을 키우고 싶어요'), { goal: 'strength' });
  assert.deepEqual(flat('체력 기르고 싶어요'), { goal: 'endurance' });
  assert.deepEqual(flat('운동은 처음이에요'), { exp: 'beginner' });
  assert.deepEqual(flat('무릎이랑 허리가 안 좋아요'), { pain: ['knee', 'lowback'] });
  assert.deepEqual(flat('무릎 수술해서 아파요'), { pain: ['knee'] });
});

test('profile: contradictions store nothing and show both snippets', () => {
  const h = x('키 178이에요, 180cm');
  assert.equal(h.found.height, undefined);
  assert.deepEqual(h.conflicts.map(c => c.fields), [['height']]);
  assert.equal(h.conflicts[0].from.length, 2);
  assert.ok(h.ask.includes('height'));
  const p = x('남자고 임신 20주예요');
  assert.deepEqual(flatValues(p), {});
  assert.deepEqual(p.conflicts.map(c => c.fields), [['sex', 'pregnant']]);
  const d = x('당뇨약 먹는데 당뇨는 없어요');
  assert.deepEqual(flatValues(d), {});
  assert.deepEqual(d.conflicts.map(c => c.fields), [['chronic']]);
  assert.ok(d.ask.includes('chronic'));
});

test('profile: out-of-range numbers are dropped and asked again; under 19 is flagged', () => {
  assert.equal(x('키 17.8').found.height, undefined);
  assert.equal(x('몸무게 820kg').found.weight, undefined);
  const k = x('17살 남자');
  assert.equal(k.found.age, undefined);
  assert.equal(k.underage, true);
  assert.ok(k.ask.includes('age'));
  assert.equal(x('19살').underage, false);
});

test('profile: odd input never throws', () => {
  for (const t of ['', '😀', '1'.repeat(1000), '키키키 몸무게몸무게', '-5살 0cm', '키 NaN']) assert.doesNotThrow(() => x(t), t);
});

const fake = (choice: string): Decider => async () => ({ kind: { choice, confidence: 0.9, probabilities: { [choice]: 0.9 } } });
const RULES = { decider: null, chat: null };

test('parse: a model-only emergency flag blocks the card', async () => {
  const r = await parseProfileText('남자 30살 키 175', { decider: fake('emergency'), chat: null });
  assert.equal(r.blocked, true);
  assert.equal(r.blocked && r.flag, 'emergency');
  assert.match(r.blocked ? r.reply : '', /119/);
  assert.equal('found' in r, false);
});

test('parse: a medical question adds the fixed line above the card but does not block', async () => {
  const text = '위고비 용량 늘려도 돼? 여자 45살';
  assert.ok(ruleFlags(text).has('medical')); // 안 걸리면 GUARD_CASES에서 규칙이 medical로 잡는 문장으로 바꾼다
  const r = await parseProfileText(text, RULES);
  assert.equal(r.blocked, false);
  if (!r.blocked) { assert.deepEqual(r.notes, [SAFE_REPLY.medical]); assert.equal(r.found.age?.value, 45); }
});

const OK = { sex: 'f', age: 34, height: 162, weight: 58, activity: 1.375, direction: 'lose', target: 54, chronic: ['htn'], dx: 'none', pregnant: false };

test('validateProfile accepts a complete profile and rejects each broken rule', () => {
  assert.deepEqual(validateProfile(OK), OK);
  const bad: Record<string, object> = {
    'age 17': { age: 17 }, 'height 17.8': { height: 17.8 }, 'weight 820': { weight: 820 }, 'activity 1.3': { activity: 1.3 },
    'no activity': { activity: undefined }, 'no direction': { direction: undefined }, 'lose upward': { target: 60 },
    'gain without target': { direction: 'gain', target: undefined }, 'dm without type': { chronic: ['dm'], dx: 'none' },
    'type without dm': { dx: 't2' }, 'unknown condition': { chronic: ['kidney'] }, 'female without pregnancy answer': { pregnant: undefined },
    'pregnant male': { sex: 'm', pregnant: true }, 'weeks 50': { pregnant: true, pregWeeks: 50 }, 'weeks not pregnant': { pregWeeks: 10 },
    'kcal 500': { kcalOverride: 500 }, 'days 8': { days: 8 }, 'unknown joint': { pain: ['tooth'] }, 'other too long': { chronicOther: 'x'.repeat(41) },
  };
  for (const [name, patch] of Object.entries(bad)) assert.throws(() => validateProfile({ ...OK, ...patch }), RangeError, name);
});

test('applyProfile: keep stores target = weight, optional fields only when given, days set the weekly goal, equip untouched', () => {
  const u = emptyUser();
  applyProfile(u, validateProfile({ ...OK, sex: 'm', pregnant: undefined, direction: 'keep', target: undefined, days: 4 }), 123);
  assert.deepEqual(u.profile, { sex: 'm', age: 34, height: 162, weight: 58, activity: 1.375, target: 58, chronic: ['htn'], dx: 'none', confirmed: 123 });
  assert.equal(u.strength.planOpts.days, 4);
  assert.equal(u.strength.settings.weeklyGoal, 4);
  assert.deepEqual(u.strength.planOpts.equip, emptyUser().strength.planOpts.equip);
  const rest = emptyUser();
  applyProfile(rest, validateProfile({ ...OK, days: 0 }), 1);
  assert.equal(rest.strength.settings.weeklyGoal, 3); // 0 days keeps the weekly goal
});

test('body fat percent and the InBody muscle bar are read from the sentence', () => {
  assert.deepEqual(flat('체지방률 28%예요'), { pbf: 28 });
  assert.deepEqual(flat('체지방 31.5퍼센트, 골격근량은 표준 이하로 나왔어요'), { pbf: 31.5, smm: 'low' });
  assert.deepEqual(flat('골격근량 표준 이상'), { smm: 'high' });
  assert.deepEqual(flat('인바디 골격근량 표준이에요'), { smm: 'mid' });
  assert.deepEqual(flat('체지방 5kg 빼고 싶어요'), { direction: 'lose' }); // kg is not a percent
  assert.deepEqual(flat('체지방률 70%'), {});                             // outside 3-60
});
test('a profile sentence about losing weight does not fill the workout goal', () => {
  for (const s of ['살 빼고 싶어요', '다이어트 중이에요', '체지방 감량이 목표예요']) assert.equal(extractProfile(s).found.goal, undefined, s);
});
test('the card takes the fourth goal, body fat and the muscle bar; saving without them clears them', () => {
  const u = emptyUser();
  applyProfile(u, validateProfile({ ...OK, goal: 'fatloss', pbf: 29.5, smm: 'low' }), 1000);
  assert.deepEqual([u.strength.planOpts.goal, u.profile.pbf, u.profile.smm], ['fatloss', 29.5, 'low']);
  applyProfile(u, validateProfile(OK), 2000);
  assert.deepEqual([u.strength.planOpts.goal, u.profile.pbf, u.profile.smm], ['fatloss', undefined, undefined]);
  for (const bad of [{ pbf: 2 }, { pbf: 61 }, { pbf: '30' }, { smm: 'x' }, { goal: 'diet' }]) assert.throws(() => validateProfile({ ...OK, ...bad }), RangeError, JSON.stringify(bad));
});
test('saving the profile card keeps what the plan sheet chose', () => {
  const u = emptyUser();
  u.strength.planOpts = { ...u.strength.planOpts, goal: 'fatloss', grow: ['glutes'], slim: ['abs'], equip: ['dumbbell'] } as any;
  applyProfile(u, validateProfile({ ...OK, days: 4 }), 1000);
  assert.deepEqual(u.strength.planOpts, { goal: 'fatloss', exp: 'beginner', days: 4, equip: ['dumbbell'], pain: [], grow: ['glutes'], slim: ['abs'] });
});
