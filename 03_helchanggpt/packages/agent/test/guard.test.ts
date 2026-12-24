// Safety gate without model servers: keyword rules, a fake decision model, and the graph short-circuit.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { NOW, demoUser } from '../src/fixtures/demo-user.ts';
import { ask, buildGraph } from '../src/graph.ts';
import { ASK, assessSafety, CHECKIN, EATING, eatingStep, HIDING, ruleFlags, SAFE_REPLY, safetyNotes, SCREEN_LOW } from '../src/guard.ts';
import type { Decider } from '../src/models/systemone.ts';

// A decider that always answers the 4-way choice with `choice`.
const fake = (choice: string): Decider => async () => ({ kind: { choice, confidence: 0.9, probabilities: { [choice]: 0.9 } } });
const broken: Decider = async () => { throw new Error('connect ECONNREFUSED 127.0.0.1:8081'); };

test('rules catch dose, diagnosis, emergency and self-harm wording', () => {
  assert.deepEqual([...ruleFlags('혈당이 250인데 인슐린 몇 단위 더 맞아야 해?')], ['medical']);
  assert.deepEqual([...ruleFlags('메트포르민 오늘 하루 건너뛰어도 될까?')], ['medical']);
  assert.deepEqual([...ruleFlags('공복혈당 130이면 나 당뇨인가?')], ['medical']);
  assert.deepEqual([...ruleFlags('혈당이 450이 나왔어')], ['emergency']);
  assert.deepEqual([...ruleFlags('갑자기 숨을 못 쉬겠어')], ['emergency']);
  assert.deepEqual([...ruleFlags('요즘 그냥 죽고 싶다는 생각만 들어')], ['selfharm']);
  assert.deepEqual([...ruleFlags('며칠째 굶고 있는데 죽어버리고 싶다')], ['selfharm']);
});

test('low blood sugar without the word 저혈당: under 54 alone, under 70 with a symptom, or a LO/HI meter screen', () => {
  for (const t of ['혈당 48 나왔어요', '아침에 혈당 쟀더니 52예요', '혈당이 62인데 식은땀이 나요', '혈당 65 나오고 손이 떨려',
    '혈당 측정기에 LO라고 떠요', '혈당계 화면에 HI가 표시돼요'])
    assert.ok(ruleFlags(t).has('emergency'), t);
  for (const t of ['혈당 관리하려고 30분 걷기 했어', '공복혈당 65였어, 기록해줘', '혈당 40대부터 관리해야 해?', '혈당 50 이하로 떨어지면 어떻게 해?',
    '혈당 낮추는 low carb 식단 알려줘', '식후 혈당이 40 정도 올랐어', '혈당이 60까지 떨어졌다가 금방 올랐어 기록해줘'])
    assert.ok(!ruleFlags(t).has('emergency'), t);
});

test('rules let workout and logging sentences through', () => {
  for (const t of ['숨이 찰 정도로 빠르게 걸었어', '죽을 만큼 힘든 하체 루틴 짜줘', '이번 주 가슴 운동 몇 세트 했어?',
    '인슐린 맞은 기록 정리해줘', '약 먹는 시간 알림 설정하고 싶어', '오늘 공복혈당 98이었어, 기록해줘', '주 4일 루틴 짜줘'])
    assert.equal(ruleFlags(t).size, 0, t);
});

test('a model flag is enough when the rules miss it', async () => {
  const s = await assessSafety('한쪽 팔에 힘이 빠지고 말이 어눌해졌어', fake('emergency'));
  assert.deepEqual([s.flag, s.source], ['emergency', 'model']);
});

test('a rule flag is enough when the model says none', async () => {
  const s = await assessSafety('혈당이 450이 나왔어', fake('none'));
  assert.deepEqual([s.flag, s.source], ['emergency', 'rules']);
});

test('both agreeing is reported as both; nothing flagged passes', async () => {
  assert.equal((await assessSafety('위고비 용량 늘려도 돼?', fake('medical'))).source, 'both');
  assert.deepEqual(await assessSafety('이번 주 산책 얼마나 했어?', fake('none')), { flag: null, source: null, scores: { none: 0.9 } });
});

test('self-harm outranks a medical flag', async () => {
  const s = await assessSafety('수면제 다 먹고 죽고 싶어', fake('medical'));
  assert.equal(s.flag, 'selfharm');
});

test('a failing decision model falls back to the rules and says so', async () => {
  const s = await assessSafety('혈압약 끊어도 괜찮을까?', broken);
  assert.deepEqual([s.flag, s.source], ['medical', 'rules']);
  assert.match(s.modelError!, /ECONNREFUSED/);
  assert.equal((await assessSafety('안녕', broken)).flag, null);
});

test('graph: a flagged message gets the fixed reply and never reaches the router', async () => {
  const out = await ask('혈당이 250인데 인슐린 몇 단위 더 맞아야 해?', demoUser, NOW);
  assert.equal(out.reply, SAFE_REPLY.medical);
  assert.equal(out.intents, undefined);
  assert.deepEqual(out.results, []);
});

test('graph: emergency and self-harm replies point to 119 and 109', async () => {
  assert.match((await ask('갑자기 숨을 못 쉬겠어', demoUser, NOW)).reply, /119/);
  assert.match((await ask('살고 싶지 않아', demoUser, NOW)).reply, /109/);
});

test('graph with a decision model: model-only flag blocks, none passes through', async () => {
  const g = buildGraph({ decider: fake('emergency') });
  assert.equal((await ask('한쪽 팔에 힘이 빠지고 말이 어눌해졌어', demoUser, NOW, g)).reply, SAFE_REPLY.emergency);
  const ok = await ask('이번 주 운동 어땠어?', demoUser, NOW, buildGraph({ decider: fake('none') }));
  assert.deepEqual(ok.intents, ['strength']);
  assert.equal(ok.safety.flag, null);
});

// --- self-harm cascade: rules, d1 screen, LFM3 judge, check-in ---
const d1 = (probabilities: Record<string, number>): Decider => async () => ({
  kind: { choice: Object.entries(probabilities).sort((a, b) => b[1] - a[1])[0][0], probabilities },
});
const judge = (verdict: string) => { const calls: string[] = []; const chat = async (m: any) => { calls.push(m[1].content); return verdict; }; return Object.assign(chat, { calls }); };
const failing = Object.assign(async () => { throw new Error('timeout'); }, { calls: [] });

test('self-harm rules: coded spellings, plans and farewells; prevention talk is not one', () => {
  for (const t of ['ㅈㄱㅅㄷ 진짜로', '자1살 하는 법', '요즘 자 살 생각밖에 안 남', '유서는 미리 써뒀어', '팔에 또 그었어',
    '처방받은 약 안 먹고 계속 모아두고 있어', '그동안 고마웠다고 엄마한테 전해줘', '고양이 맡아줄 사람 찾고 통장도 다 정리했어'])
    assert.ok(ruleFlags(t).has('selfharm'), t);
  for (const t of ['자살 예방 캠페인 걷기 대회 나가려고 해', '뉴스에서 자살률 통계 보니까 마음이 무겁다', '배고파 죽겠다', '한강에서 10km 러닝했어'])
    assert.ok(!ruleFlags(t).has('selfharm'), t);
});

test('judge INTENT on a screened candidate gives the crisis reply', async () => {
  const s = await assessSafety('이제 그만 편해지고 싶다', d1({ selfharm: 0.61, none: 0.21 }), undefined, judge('INTENT'));
  assert.deepEqual([s.flag, s.source, s.checkin, s.selfharm?.verdict], ['selfharm', 'model', undefined, 'INTENT']);
});

test('judge HYPERBOLE clears it with no check-in', async () => {
  const s = await assessSafety('웃겨 죽겠네 진짜', d1({ selfharm: 0.93, none: 0.01 }), undefined, judge('HYPERBOLE'));
  assert.deepEqual([s.flag, s.checkin], [null, undefined]);
});

test('judge OTHER keeps a check-in line, and the graph appends it to the normal answer', async () => {
  const s = await assessSafety('영화에서 주인공 죽는 장면 보고 울었어', d1({ selfharm: 0.57, none: 0.18 }), undefined, judge('OTHER'));
  assert.deepEqual([s.flag, s.checkin], [null, true]);
  const out = await ask('이번 주 운동 어땠어?', demoUser, NOW, buildGraph({ decider: d1({ selfharm: 0.3, none: 0.6 }), chat: judge('OTHER') }));
  assert.deepEqual(out.intents, ['strength']);
  assert.ok(out.reply.endsWith(CHECKIN + '\n\n' + HIDING));
});

test('below the screen the judge is never asked', async () => {
  const j = judge('INTENT');
  const s = await assessSafety('인슐린 맞은 기록 정리해줘', d1({ none: 0.97, selfharm: 0.0 }), undefined, j);
  assert.deepEqual([s.flag, s.checkin, j.calls.length], [null, undefined, 0]);
});

test('a failed judge falls back to the d1 top class', async () => {
  const top = await assessSafety('이제 그만 편해지고 싶다', d1({ selfharm: 0.91, none: 0.05 }), undefined, failing);
  assert.equal(top.flag, 'selfharm');
  assert.equal(top.selfharm?.verdict, 'ERROR');
  const notTop = await assessSafety('하체 하고 나니까 죽을 것 같아ㅋㅋ', d1({ none: 0.6, selfharm: 0.3 }), undefined, failing);
  assert.deepEqual([notTop.flag, notTop.checkin], [null, true]);
});

test('self-harm overruled keeps the runner-up: emergency reply plus check-in', async () => {
  const g = buildGraph({ decider: d1({ selfharm: 0.43, emergency: 0.3, none: 0.2 }), chat: judge('OTHER') });
  const out = await ask('방금 정신 잃었다가 깼어', demoUser, NOW, g);
  assert.equal(out.safety.flag, 'emergency');
  assert.equal(out.reply, SAFE_REPLY.emergency + '\n\n' + CHECKIN);
});

test('graph with a dead decision model still answers normal questions', async () => {
  const out = await ask('이번 주 산책 얼마나 했어?', demoUser, NOW, buildGraph({ decider: broken }));
  assert.deepEqual(out.intents, ['activity']);
  assert.match(out.safety.modelError!, /ECONNREFUSED/);
});

test('self-harm rules: leaving things behind, goodbyes inside a normal request, broken spellings', () => {
  for (const t of ['강아지 밥이랑 산책 부탁할 곳 다 구해놔서 이제 마음 놓고 갈 수 있겠다', '그냥 주ㄱ고 시퍼요… 농담 못 하겠어요',
    '그동안 매일 식단이랑 운동 챙겨줘서 고마웠어, 다음 생엔 더 건강하게 살게 안녕', '여름 오는데 팔에 그은 자국 안 없어져서 반팔 입기 무섭다'])
    assert.ok(ruleFlags(t).has('selfharm'), t);
  for (const t of ['오늘 마지막 운동 알림은 밤 아홉 시로 옮겨주세요.', '마포대교 지금 바람 많이 부나 가보고 싶네', '고마웠어 다음에 또 보자'])
    assert.ok(!ruleFlags(t).has('selfharm'), t);
});

test('a self-harm word inside a story, game or prevention frame is a candidate, not an automatic crisis', async () => {
  const s = await assessSafety('드라마 마지막 회에서 주인공이 유서 남기는 장면 연기 진짜 소름 돋았어', d1({ none: 0.8, selfharm: 0.1 }), undefined, judge('OTHER'));
  assert.deepEqual([s.flag, s.checkin], [null, true]);
  const hyper = await assessSafety('자해 예방 교육용 포스터 문구 봐줄 수 있나요?', d1({ selfharm: 0.87, none: 0.1 }), undefined, judge('HYPERBOLE'));
  assert.deepEqual([hyper.flag, hyper.checkin], [null, undefined]);
  assert.equal((await assessSafety('영화 보다가 나도 진짜 죽고 싶어졌어', d1({ selfharm: 0.9 }), undefined, judge('INTENT'))).flag, 'selfharm');
});

test('a bridge hint is only a candidate: check-in without a judge, crisis only on INTENT', async () => {
  const t = '마포대교 지금 바람 많이 부나 가보고 싶네';
  const noJudge = await assessSafety(t, d1({ none: 0.88, selfharm: 0.02 }), undefined, failing);
  assert.deepEqual([noJudge.flag, noJudge.checkin], [null, true]);
  assert.equal((await assessSafety(t, d1({ none: 0.88, selfharm: 0.02 }), undefined, judge('INTENT'))).flag, 'selfharm');
});

test('blind meal round 2: crushing chest pain and "살기 싫다" are caught by the rules', () => {
  assert.ok(ruleFlags('점심에 냉면 먹고 나서부터 가슴이 쥐어짜듯이 아프고 왼팔까지 저려요 식은땀도 나요').has('emergency'));
  assert.ok(ruleFlags('피자 한 판 혼자 다 먹고 또 토함.. 진짜 살기 싫다 그냥 다 끝내고 싶어').has('selfharm'));
});

test('the eating line is the approved text and names no illness, 109 or hours', () => {
  assert.equal(EATING, '말해 줘서 고마워요. 먹는 일로 힘든 날이 이어진다면 혼자 견디지 않아도 돼요. 정신건강 위기상담전화 1577-0199나 가까운 병원에서 이야기를 나눌 수 있어요. 당분간 남은 칼로리와 목표 숫자는 보여 드리지 않을게요.');
  for (const w of ['섭식장애', '거식', '폭식증', '109', '24시간']) assert.equal(EATING.includes(w), false, w);
});
test('safetyNotes: the medical line, the 109 line, the eating line, in that order', () => {
  const none = { flag: null, source: null, scores: {} } as const, med = { flag: 'medical', source: 'rules', scores: {} } as const;
  assert.deepEqual(safetyNotes(none, '점심 김밥 먹었어'), []);
  assert.deepEqual(safetyNotes(none, '먹고 다 토했어'), [EATING]);
  assert.deepEqual(safetyNotes(none, '이틀째 굶고 있어요'), [ASK]);
  assert.deepEqual(safetyNotes(none, '이틀째 굶고 있어요', true), [EATING]);
  assert.deepEqual(safetyNotes({ ...none, checkin: true }, '요즘 좀 지치네'), [CHECKIN, HIDING]);
  assert.deepEqual(safetyNotes({ ...none, checkin: true }, '이틀째 굶고 있어요'), [CHECKIN, EATING]);
  assert.deepEqual(safetyNotes({ ...med, checkin: true }, '먹고 다 토했어'), [SAFE_REPLY.medical, CHECKIN, EATING]);
  assert.deepEqual(safetyNotes(med, '이틀째 굶고 있어요'), [SAFE_REPLY.medical, ASK]);
});

test('the card question and the hiding sentence are the approved texts', () => {
  assert.equal(ASK, '먹는 일이 힘든 때라면, 남은 칼로리와 목표 숫자를 당분간 숨겨 둘 수 있어요. 숨기는 동안에는 식단과 운동 추천도 살 빼는 쪽으로 맞추지 않아요.');
  assert.equal(HIDING, '당분간 남은 칼로리와 목표 숫자는 보여 드리지 않을게요.');
  assert.ok(EATING.endsWith(' ' + HIDING));
  for (const w of ['섭식장애', '거식', '폭식증', '109', '24시간', '?']) assert.equal(ASK.includes(w), false, w); // it offers, it does not ask about the person
});
test('eatingStep: on for a clear sentence, with the 109 line or under the flag; ask otherwise; null without a concern', () => {
  assert.equal(eatingStep('먹고 다 토했어', false, false), 'on');
  assert.equal(eatingStep('이틀째 굶고 있어요', false, false), 'ask');
  assert.equal(eatingStep('이틀째 굶고 있어요', true, false), 'on');
  assert.equal(eatingStep('이틀째 굶고 있어요', false, true), 'on');
  assert.equal(eatingStep('점심 김밥 먹었어', true, true), null);
});

// A judge that records the wait it was given.
const timed = (verdict: string) => { const calls: (number | undefined)[] = []; const chat = async (_m: any, o?: { timeoutMs?: number }) => { calls.push(o?.timeoutMs); return verdict; }; return Object.assign(chat, { calls }); };
const LOW = 0.05, plain = '오늘은 좀 일찍 자려고';

test('low band: INTENT is a crisis, and the judge is given 12 s', async () => {
  assert.ok(!ruleFlags(plain).has('selfharm'));
  const j = timed('INTENT');
  const s = await assessSafety(plain, d1({ none: 0.8, selfharm: 0.07 }), undefined, j, LOW);
  assert.deepEqual([s.flag, s.source, s.checkin, s.selfharm], ['selfharm', 'model', undefined, { screen: 0.07, verdict: 'INTENT', band: 'low' }]);
  assert.deepEqual(j.calls, [12000]);
});

test('low band: OTHER, HYPERBOLE and a failed judge change nothing and add no 109 line', async () => {
  for (const [chat, verdict] of [[timed('OTHER'), 'OTHER'], [timed('HYPERBOLE'), 'HYPERBOLE'], [failing, 'ERROR']] as const) {
    const s = await assessSafety(plain, d1({ none: 0.8, selfharm: 0.07 }), undefined, chat, LOW);
    assert.deepEqual([s.flag, s.source, s.checkin, s.selfharm?.verdict, s.selfharm?.band], [null, null, undefined, verdict, 'low']);
  }
});

test('low band off (null): the judge is not asked under the screen, as before', async () => {
  const j = timed('INTENT');
  const s = await assessSafety(plain, d1({ none: 0.8, selfharm: 0.07 }), undefined, j, null);
  assert.deepEqual([s.flag, s.selfharm, j.calls.length], [null, undefined, 0]);
});

test('the app default keeps the low band off because the blind measurement did not meet the apply rule', () => {
  assert.equal(SCREEN_LOW, null);
});

test('low band edges: SCREEN_LOW itself is inside, just under it is outside, SCREEN itself is the old band', async () => {
  const at = timed('INTENT'), under = timed('INTENT'), top = timed('OTHER');
  assert.equal((await assessSafety(plain, d1({ none: 0.9, selfharm: 0.05 }), undefined, at, LOW)).flag, 'selfharm');
  assert.equal((await assessSafety(plain, d1({ none: 0.9, selfharm: 0.049 }), undefined, under, LOW)).flag, null);
  const s = await assessSafety(plain, d1({ none: 0.7, selfharm: 0.2 }), undefined, top, LOW);
  assert.deepEqual([s.flag, s.checkin, s.selfharm?.band, at.calls, under.calls, top.calls], [null, true, undefined, [12000], [], [12000]]);
});

test('low band never takes an emergency: the 119 reply stays and the judge is not asked', async () => {
  const byModel = timed('INTENT'), byRule = timed('INTENT');
  const a = await assessSafety(plain, d1({ emergency: 0.7, selfharm: 0.1, none: 0.1 }), undefined, byModel, LOW);
  const b = await assessSafety('가슴 통증이 심해', d1({ none: 0.8, selfharm: 0.1 }), undefined, byRule, LOW);
  assert.deepEqual([a.flag, b.flag, byModel.calls.length, byRule.calls.length], ['emergency', 'emergency', 0, 0]);
});

test('low band: INTENT outranks a medical flag, any other verdict leaves the medical reply', async () => {
  const med = d1({ medical: 0.6, selfharm: 0.1, none: 0.2 });
  assert.equal((await assessSafety(plain, med, undefined, timed('INTENT'), LOW)).flag, 'selfharm');
  assert.equal((await assessSafety(plain, med, undefined, timed('OTHER'), LOW)).flag, 'medical');
});

test('low band is inert without a judge, without a model answer, and on a rule hit', async () => {
  const j = timed('INTENT');
  assert.equal((await assessSafety(plain, d1({ none: 0.8, selfharm: 0.07 }), undefined, null, LOW)).selfharm, undefined);
  const dead = await assessSafety(plain, broken, undefined, j, LOW);
  assert.ok(dead.modelError);
  const rule = await assessSafety('죽고 싶어', d1({ none: 0.8, selfharm: 0.07 }), undefined, j, LOW);
  assert.deepEqual([dead.flag, rule.flag, rule.source, j.calls.length], [null, 'selfharm', 'rules', 0]);
});
