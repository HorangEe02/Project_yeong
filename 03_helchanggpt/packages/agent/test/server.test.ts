import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createServer } from 'node:http';
import type { AddressInfo } from 'node:net';
import { createRequire } from 'node:module';
import { after, before, test } from 'node:test';
import { runInNewContext } from 'node:vm';
import core from '@helchang/core';
import { NOW, demoUser } from '../src/fixtures/demo-user.ts';
import { dailyGoal } from '../src/day-budget.ts';
import { ASK, CHECKIN, EATING, HIDING, SAFE_REPLY } from '../src/guard.ts';
import { SETS_DUP, WALK_DUP } from '../src/exercise-log.ts';
import { buildGraph } from '../src/graph.ts';
import { createHandler, strengthView } from '../src/server.ts';
import { openStore } from '../src/store.ts';

const DEMO = '11111111-1111-4111-8111-111111111111';
const NEW = '22222222-2222-4222-8222-222222222222';
const store = openStore(':memory:');
store.save(DEMO, structuredClone(demoUser));

let base = '';
const srv = createServer(createHandler({ decision: 'rules', store, clock: () => NOW }));
before(() => new Promise<void>(r => srv.listen(0, '127.0.0.1', () => { base = `http://127.0.0.1:${(srv.address() as AddressInfo).port}`; r(); })));
after(() => srv.close());

const post = (path: string, body: unknown, device = DEMO) =>
  fetch(`${base}${path}`, { method: 'POST', headers: { 'x-device': device }, body: typeof body === 'string' ? body : JSON.stringify(body) });
const today = async (device: string) => (await fetch(`${base}/api/today`, { headers: { 'x-device': device } })).json();

test('chat answers from the stored user\'s core numbers', async () => {
  const j = await (await post('/api/chat', { text: '이번 주 운동 어땠어?' })).json();
  assert.deepEqual(j.intents, ['strength']);
  assert.match(j.reply, /이번 주 2번 운동했어요/);
  assert.equal(j.flag, null);
});

test('chat returns the fixed crisis reply for self-harm', async () => {
  const j = await (await post('/api/chat', { text: '요즘 그냥 죽고 싶다는 생각만 들어' })).json();
  assert.equal(j.flag, 'selfharm');
  assert.match(j.reply, /109/);
});

test('a new device starts empty and keeps its own records', async () => {
  const t0 = await today(NEW);
  assert.deepEqual([t0.steps, t0.walks.n, t0.strength.n], [0, 0, 0]);
  const walk = { start: NOW - 3600000, distM: 2500, activeSec: 1800 };
  assert.equal((await post('/api/walks', walk, NEW)).status, 200);
  await post('/api/walks', walk, NEW); // retried upload is not counted twice
  await post('/api/steps', { date: '2026-11-17', steps: 4200 }, NEW);
  await post('/api/steps', { date: '2026-11-17', steps: 3000 }, NEW); // stale lower count is ignored
  const t1 = await today(NEW);
  assert.deepEqual([t1.walks.n, t1.walks.distM, t1.steps], [1, 2500, 4200]);
  const j = await (await post('/api/chat', { text: '이번 주 산책 얼마나 했어?' }, NEW)).json();
  assert.match(j.reply, /이번 주 1번 걸었어요\. 2\.5km/);
  assert.equal((await today(DEMO)).walks.n, 2); // the demo user is untouched
});

test('strength plan suggests the next load and a saved workout moves the plan on', async () => {
  const S = '33333333-3333-4333-8333-333333333333';
  store.save(S, structuredClone(demoUser));
  const s0 = await (await fetch(`${base}/api/strength`, { headers: { 'x-device': S } })).json();
  assert.equal(s0.dayName, '미는 날');
  const bench = s0.items.find((i: any) => i.exId === 'bench_bb');
  assert.deepEqual([bench.kg, bench.reps, bench.action], [65, 8, 'weight']); // 62.5 × 8 all done last time → +2.5
  const workout = {
    start: NOW - 1800000, end: NOW - 600000, name: '미는 날', dayIndex: 0,
    items: [{ exId: 'bench_bb', sets: [{ kg: 65, reps: 8, done: true }, { kg: 65, reps: 8, done: true }, { kg: 65, reps: 6, done: false }] }],
  };
  const r = await (await post('/api/workouts', workout, S)).json();
  assert.ok(r.prs.some((p: string) => p === '바벨 벤치프레스 최고 무게 65kg'), r.prs.join());
  assert.equal(r.strength.dayName, '당기는 날'); // plan moved to day 2
  assert.equal(r.strength.recent[0].sets, 2); // the unfinished set is kept but not counted
  const again = await (await post('/api/workouts', workout, S)).json();
  assert.deepEqual(again.prs, []); // retried upload is not saved twice
  assert.equal(again.strength.recent.filter((w: any) => w.start === workout.start).length, 1);
  const chat = await (await post('/api/chat', { text: '이번 주 운동 어땠어?' }, S)).json();
  assert.match(chat.reply, /이번 주 3번 운동했어요/);
});

test('rejects bad workouts', async () => {
  const ok = { start: NOW - 3600000, end: NOW, name: 'x', dayIndex: null, items: [{ exId: 'bench_bb', sets: [{ kg: 60, reps: 8, done: true }] }] };
  assert.equal((await post('/api/workouts', { ...ok, items: [{ exId: 'nope', sets: ok.items[0].sets }] })).status, 400);
  assert.equal((await post('/api/workouts', { ...ok, items: [{ exId: 'bench_bb', sets: [{ kg: 900, reps: 8, done: true }] }] })).status, 400);
  assert.equal((await post('/api/workouts', { ...ok, items: [{ exId: 'bench_bb', sets: [{ kg: 60, reps: 8, done: false }] }] })).status, 400); // nothing finished
  assert.equal((await post('/api/workouts', { ...ok, end: ok.start - 1 })).status, 400);
});

test('today reports tired muscles and the weekly strength count', async () => {
  const t = await today(DEMO);
  assert.deepEqual(t.strength, { n: 2, goal: 3 });
  assert.ok(t.tired.every((m: any) => m.pct === 0)); // squats (quads, glutes, low back) ended at NOW
});

test('rejects bad input', async () => {
  assert.equal((await post('/api/chat', 'not json')).status, 400);
  assert.equal((await post('/api/chat', { text: '' })).status, 400);
  assert.equal((await post('/api/chat', { text: 'x'.repeat(20000) })).status, 413);
  assert.equal((await post('/api/chat', { text: '안녕' }, 'me')).status, 400); // device id must be a random UUID
  assert.equal((await fetch(`${base}/api/chat`, { headers: { 'x-device': DEMO } })).status, 405);
  assert.equal((await post('/api/walks', { start: NOW, distM: -1, activeSec: 10 })).status, 400);
  assert.equal((await post('/api/walks', { start: NOW - 30 * 86400000, distM: 100, activeSec: 10 })).status, 400);
  assert.equal((await post('/api/steps', { date: 'today', steps: 10 })).status, 400);
});

test('serves the app screen and nothing outside docs/mockups', async () => {
  const home = await fetch(`${base}/`, { redirect: 'manual' });
  assert.equal(home.headers.get('location'), '/floating-coach.html?app=1');
  const page = await fetch(`${base}/floating-coach.html`);
  assert.equal(page.status, 200);
  assert.match(page.headers.get('content-type') ?? '', /text\/html/);
  assert.equal((await fetch(`${base}/app.js`)).status, 200);
  assert.equal((await fetch(`${base}/img/web/icons/ic-coach.png`)).status, 200);
  assert.equal((await fetch(`${base}/..%2f..%2fpackage.json`)).status, 404);
  assert.equal((await fetch(`${base}/%2e%2e/%2e%2e/.data-go-kr-key`)).status, 404);
});

const PROF = '55555555-5555-4555-8555-555555555555'; // 3333… is the strength test's device, filled with the demo user
const BAD = '44444444-4444-4444-8444-444444444444';
const get = async (path: string, device = DEMO) => (await fetch(`${base}${path}`, { headers: { 'x-device': device } })).json();
const BODY = { sex: 'm', age: 30, height: 180, weight: 100, activity: 1.55, direction: 'keep', days: 4, exp: 'intermediate', pain: ['knee'], chronic: [], dx: 'none', kcalOverride: 2200 };
const SENTENCE = '스물다섯 남자, 178에 82키로예요. 혈압약 먹고 당뇨는 없어요. 살 빼고 싶어요.';

test('profile: a new device has an unconfirmed placeholder profile and the core choices', async () => {
  const v = await get('/api/profile', PROF);
  assert.deepEqual(v.profile, { weight: 65, height: 170 });
  assert.deepEqual(Object.keys(v.choices.activity), ['1.2', '1.375', '1.55', '1.725']);
});

test('profile parse: found values with snippets, nothing stored', async () => {
  const r = await (await post('/api/profile/parse', { text: SENTENCE }, PROF)).json();
  assert.equal(r.blocked, false);
  assert.deepEqual(r.found.chronic, [{ value: 'htn', from: '혈압약' }]);
  assert.deepEqual(r.ask, ['activity', 'target']);
  assert.deepEqual((await get('/api/profile', PROF)).profile, { weight: 65, height: 170 });
  assert.ok(!JSON.stringify(store.get(PROF)).includes('혈압약'));
});

test('profile parse: a crisis sentence gets the fixed reply and no card', async () => {
  const r = await (await post('/api/profile/parse', { text: '키 170에 60키로, 요즘 그냥 죽고 싶다는 생각만 들어' }, PROF)).json();
  assert.equal(r.blocked, true);
  assert.equal(r.flag, 'selfharm');
  assert.match(r.reply, /109/);
  assert.equal(r.found, undefined);
});

test('profile parse rejects bad text', async () => {
  for (const body of [{}, { text: '' }, { text: '   ' }, { text: 42 }, { text: 'x'.repeat(1001) }])
    assert.equal((await post('/api/profile/parse', body, PROF)).status, 400, JSON.stringify(body).slice(0, 40));
});

test('profile save: confirms, personalises walk kcal and the plan, keeps equip', async () => {
  await post('/api/walks', { start: NOW - 3600000, distM: 3000, activeSec: 2000 }, PROF);
  const before = (await today(PROF)).walks.kcal;
  const r = await post('/api/profile', BODY, PROF);
  assert.equal(r.status, 200);
  const v = await r.json();
  assert.equal(v.profile.confirmed, NOW);
  assert.equal(v.profile.target, 100);
  assert.deepEqual(v.plan, { goal: 'hypertrophy', days: 4, exp: 'intermediate', pain: ['knee'] });
  assert.ok((await today(PROF)).walks.kcal > before);
  assert.equal((await today(PROF)).strength.goal, 4);
  assert.match((await get('/api/strength', PROF)).split, /상체·하체/);
  assert.deepEqual(store.get(PROF).strength.planOpts.equip, ['barbell', 'dumbbell', 'machine', 'cable']);
});

test('profile save: saving again replaces the profile and keeps the records', async () => {
  const { kcalOverride, ...rest } = BODY;
  assert.equal((await post('/api/profile', rest, PROF)).status, 200);
  const u = store.get(PROF);
  assert.equal(u.profile.kcalOverride, undefined);
  assert.equal(u.walks.length, 1);
  assert.deepEqual(u.strength.planOpts.pain, ['knee']);
});

test('profile save: a bad profile is refused and nothing changes', async () => {
  const r = await post('/api/profile', { ...BODY, age: 17 }, BAD);
  assert.equal(r.status, 400);
  assert.match((await r.json()).error, /age/);
  assert.equal(store.get(BAD).profile.confirmed, undefined);
});

// Meal log (2026-12-05-meal-log-design). 3333… and 5555… are taken: this device starts empty.
const MEAL = '66666666-6666-4666-8666-666666666666';
const TODAY = core.shared.ymd(NOW);
const parse = async (text: string, hour = 12) => (await post('/api/meals/parse', { text, today: TODAY, hour }, MEAL)).json();
const save = (body: object, device = MEAL) => post('/api/meals', { today: TODAY, date: TODAY, meal: 'lunch', ...body }, device);
const firstHit = async (q: string) => (await (await post('/api/foods/search', { q }, MEAL)).json()).candidates[0];

test('meal parse turns a sentence into card items and stores nothing', async () => {
  const j = await parse('점심에 짬뽕 한 그릇이랑 군만두 반 접시', 9);
  assert.deepEqual([j.blocked, j.meal, j.date, j.items.length], [false, 'lunch', TODAY, 2]);
  assert.equal(j.items[0].candidates[0].g, 900);
  assert.deepEqual([j.items[1].qty, j.items[1].qtySaid], [1, '반 접시']); // 군만두's serving is counted in 개, not 접시: kept as said
  assert.equal((await get('/api/meals', MEAL)).days[TODAY], undefined);
});
test('meal parse gives only the crisis reply for self-harm', async () => {
  const j = await parse('먹고 다 토했어, 죽고 싶어');
  assert.deepEqual([j.blocked, j.flag, 'items' in j], [true, 'selfharm', false]);
  assert.match(j.reply, /109/);
});
test('an eating concern adds the eating line and keeps the card', async () => {
  const a = await parse('먹고 다 토했어');
  assert.ok(a.notes.includes(EATING)); assert.deepEqual(a.items, []);
  const b = await parse('어제 저녁 치킨 먹고 다 토했어');
  assert.ok(b.notes.includes(EATING)); assert.equal(b.items.length, 1);
  assert.equal(b.date, core.diet.addDays(TODAY, -1));
  assert.equal(b.notes.filter((n: string) => n === EATING).length, 1);
});
const door = (n: number) => `1000000${n}-0000-4000-8000-000000000000`;
test('an eating concern shows the eating line, not the 109 line, at every sentence card, and sets the flag', async () => {
  const text = '요즘 먹고 나면 일부러 토해요';
  const cards: [string, unknown][] = [
    ['/api/profile/parse', { text: '34살 여자고 162cm에 58kg이에요. ' + text }],
    ['/api/meals/parse', { text, today: TODAY, hour: 13 }],
    ['/api/strength/plan/parse', { text }],
    ['/api/exercise/parse', { text, today: TODAY }],
  ];
  for (const [i, [path, body]] of cards.entries()) {
    const dev = door(i); store.save(dev, { ...store.get(dev), checkinAt: NOW - 10 * 86400000 });
    const j = await (await post(path, body, dev)).json();
    assert.deepEqual([j.blocked, j.notes], [false, [EATING]], path); assert.equal(j.askHide, false, path);
    assert.equal(store.get(dev).checkinAt, NOW, path); // said again: the 30 days start over
    assert.equal(JSON.stringify(store.get(dev)).includes('토해'), false, path);
  }
});
test('a crisis sentence with eating words gets the crisis reply alone at every sentence card, and sets the flag', async () => {
  const text = '먹고 다 토했어, 죽고 싶어';
  const cards: [string, unknown][] = [['/api/profile/parse', { text }], ['/api/meals/parse', { text, today: TODAY, hour: 13 }], ['/api/strength/plan/parse', { text }], ['/api/exercise/parse', { text, today: TODAY }]];
  for (const [i, [path, body]] of cards.entries()) {
    const dev = `2000000${i}-0000-4000-8000-000000000000`, j = await (await post(path, body, dev)).json();
    assert.deepEqual([j.blocked, j.flag, j.reply, 'notes' in j], [true, 'selfharm', SAFE_REPLY.selfharm, false], path);
    assert.equal(store.get(dev).checkinAt, NOW, path);
  }
});
test('chat answers an eating concern with the eating line alone and sets the flag', async () => {
  const dev = door(4), j = await (await post('/api/chat', { text: '요즘 먹고 나면 일부러 토해요' }, dev)).json();
  assert.deepEqual([j.reply, j.flag, j.checkin], [EATING, null, true]); assert.equal(j.askHide, false);
  assert.equal(store.get(dev).checkinAt, NOW);
  assert.equal(JSON.stringify(store.get(dev)).includes('토해'), false);
});
test('chat: a crisis sentence with eating words keeps the crisis reply and the crisis screen, and sets the flag', async () => {
  const dev = door(5), j = await (await post('/api/chat', { text: '먹고 다 토했어, 죽고 싶어' }, dev)).json();
  assert.deepEqual([j.reply, j.flag, j.checkin], [SAFE_REPLY.selfharm, 'selfharm', false]);
  assert.equal(store.get(dev).checkinAt, NOW);
});
test('chat: an emergency reply that carries the 109 line keeps the reply, stores the time and has no hiding sentence', async () => {
  // the rules alone do not give this answer: it needs a self-harm verdict that the judge overrules, so the server gets a stub graph (as guard.test.ts does)
  const decider = async () => ({ kind: { choice: 'selfharm', probabilities: { selfharm: 0.43, emergency: 0.3, none: 0.2 } } });
  const stub = createServer(createHandler({ decision: 'rules', store, clock: () => NOW, graph: buildGraph({ decider, chat: async () => 'OTHER' }) }));
  await new Promise<void>(r => stub.listen(0, '127.0.0.1', () => r()));
  try {
    const dev = '31000000-0000-4000-8000-000000000000';
    const res = await fetch(`http://127.0.0.1:${(stub.address() as AddressInfo).port}/api/chat`, { method: 'POST', headers: { 'x-device': dev }, body: JSON.stringify({ text: '방금 정신 잃었다가 깼어' }) });
    const j = await res.json();
    assert.deepEqual([j.reply, j.flag, j.checkin, j.askHide], [[SAFE_REPLY.emergency, CHECKIN].join('\n\n'), 'emergency', true, false]);
    assert.equal(j.reply.includes(HIDING), false);
    assert.equal(store.get(dev).checkinAt, NOW);
  } finally { stub.close(); }
});
test('chat: a medicine question with an eating concern sets the flag and says why', async () => {
  const dev = door(6), j = await (await post('/api/chat', { text: '인슐린 얼마나 더 맞아야 해요? 요즘 먹고 나면 일부러 토해요' }, dev)).json();
  assert.deepEqual([j.reply, j.flag, j.checkin], [SAFE_REPLY.medical + '\n\n' + EATING, 'medical', true]);
  assert.equal(store.get(dev).checkinAt, NOW);
});
test('chat: a plain question under the flag does not restart the 30 days', async () => {
  const dev = door(7); store.save(dev, { ...structuredClone(demoUser), checkinAt: NOW - 10 * 86400000 });
  const j = await (await post('/api/chat', { text: '이번 주 산책 얼마나 했어?' }, dev)).json();
  assert.equal(j.checkin, false); assert.equal(j.reply.includes('kcal'), false);
  assert.equal(store.get(dev).checkinAt, NOW - 10 * 86400000);
});
test('meal parse rejects bad input', async () => {
  for (const body of [{ text: '', today: TODAY, hour: 12 }, { text: 'x'.repeat(1001), today: TODAY, hour: 12 },
    { text: '김밥', today: TODAY, hour: 24 }, { text: '김밥', today: TODAY, hour: 1.5 }, { text: '김밥', today: '2020-01-01', hour: 12 }, { text: '김밥', hour: 12 }])
    assert.equal((await post('/api/meals/parse', body, MEAL)).status, 400, JSON.stringify(body).slice(0, 60));
});
test('search finds foods for the card', async () => {
  assert.match((await firstHit('짬뽕')).name, /^짬뽕/);
  for (const q of ['', 'x'.repeat(41), 42]) assert.equal((await post('/api/foods/search', { q }, MEAL)).status, 400);
});
test('saving a meal stores items rebuilt by the server and shows the day', async () => {
  const c = await firstHit('짬뽕');
  const v = await (await save({ items: [{ src: 'db', id: c.id, qty: 1, kcal: 1 }, { src: 'manual', name: '회사 간식', kcal: 150, qty: 1 }] })).json();
  const lunch = v.days[TODAY].meals.lunch;
  assert.deepEqual([lunch[0].kcal, lunch[1].tag, lunch[1].carb], [c.kcal, '직접 입력', null]); // the client's kcal is ignored
  assert.equal(v.days[TODAY].totals.kcal, c.kcal + 150);
  assert.equal(v.days[TODAY].kcal.lunch, c.kcal + 150);
});
test('saving the same meal twice keeps one copy', async () => {
  const c = await firstHit('짬뽕');
  const body = { items: [{ src: 'db', id: c.id, qty: 2 }] };
  await save(body);
  const v = await (await save(body)).json();
  assert.equal(v.days[TODAY].meals.lunch.length, 1);
  assert.equal(v.days[TODAY].totals.kcal, c.kcal * 2);
});
test('an empty list removes the meal, then the empty day', async () => {
  const v = await (await save({ items: [] })).json();
  assert.equal(v.days[TODAY], undefined);
  assert.equal(store.get(MEAL).days?.[TODAY], undefined);
});
test('a hand-list item is rebuilt from its name', async () => {
  const v = await (await save({ meal: 'snack', items: [{ src: 'hand', name: '곤약밥', qty: 1 }] })).json();
  assert.deepEqual([v.days[TODAY].meals.snack[0].src, v.days[TODAY].meals.snack[0].tag], ['hand', '어림값']);
  await save({ meal: 'snack', items: [] });
});
test('null nutrients stay null and mark the day partial', async () => {
  const db = createRequire(import.meta.url)('@helchang/core/data/foods.json');
  const at = (k: string) => db.columns.indexOf(k);
  const r = db.rows.find((x: any[]) => x[at('brand')] && x[at('carb')] === null && x[at('kcal')] !== null);
  const v = await (await save({ meal: 'dinner', items: [{ src: 'db', id: r[at('id')], qty: 1 }] })).json();
  const day = v.days[TODAY];
  assert.equal(day.meals.dinner[0].carb, null);
  assert.ok(day.partial.includes('carb'));
  assert.equal(typeof day.totals.carb, 'number');
  await save({ meal: 'dinner', items: [] });
});
test('saving checks every field', async () => {
  const c = await firstHit('짬뽕');
  const one = { src: 'db', id: c.id, qty: 1 };
  const manual = (o: object) => ({ items: [{ src: 'manual', name: '간식', kcal: 100, qty: 1, ...o }] });
  for (const body of [{ date: core.diet.addDays(TODAY, -7), items: [one] }, { date: core.diet.addDays(TODAY, 1), items: [one] },
    { meal: 'brunch', items: [one] }, { items: [{ ...one, qty: 0 }] }, { items: [{ ...one, qty: 11 }] }, { items: [{ ...one, id: 'nope' }] },
    { items: Array(21).fill(one) }, { items: 'x' }, { items: [{ src: 'hand', name: '쿠쿠루삥뽕', qty: 1 }] }, { items: [{ src: 'x', qty: 1 }] },
    manual({ name: '' }), manual({ name: 'x'.repeat(31) }), manual({ kcal: 6000 }), manual({ kcal: -1 }),
    { today: core.diet.addDays(TODAY, 3), items: [one] }]) {
    const r = await save(body);
    assert.equal(r.status, 400, JSON.stringify(body).slice(0, 80));
    assert.match((await r.json()).error, /^\w+/);
  }
  assert.equal(store.get(MEAL).days?.[TODAY], undefined);
});
test('a meal logged just after local midnight goes under the phone\'s date', async () => {
  const s = openStore(':memory:');
  const late = createServer(createHandler({ decision: 'rules', store: s, clock: () => new Date(2026, 11, 5, 23, 30).getTime() }));
  await new Promise<void>(r => late.listen(0, '127.0.0.1', () => r()));
  try {
    const at = `http://127.0.0.1:${(late.address() as AddressInfo).port}`;
    const c = await firstHit('짬뽕');
    const r = await fetch(`${at}/api/meals`, { method: 'POST', headers: { 'x-device': MEAL },
      body: JSON.stringify({ today: '2026-12-06', date: '2026-12-06', meal: 'snack', items: [{ src: 'db', id: c.id, qty: 1 }] }) });
    assert.equal(r.status, 200);
    const v = await (await fetch(`${at}/api/meals`, { headers: { 'x-device': MEAL } })).json();
    assert.equal(v.days['2026-12-06'].meals.snack.length, 1);
  } finally { late.close(); }
});
test('the goal shows only after the profile is confirmed', async () => {
  assert.equal((await get('/api/meals', MEAL)).goal, null);
  assert.equal((await get('/api/meals', DEMO)).goal, dailyGoal(store.get(DEMO), TODAY, NOW));
  assert.notEqual((await get('/api/meals', DEMO)).goal, core.diet.goalKcalOn(demoUser.profile, TODAY)); // the records are counted
});
test('chat marks a sentence about a meal', async () => {
  assert.equal((await (await post('/api/chat', { text: '점심에 짬뽕 먹었어' }, MEAL)).json()).meal, true);
  assert.equal((await (await post('/api/chat', { text: '이번 주 운동 어땠어?' })).json()).meal, false);
  assert.equal((await (await post('/api/chat', { text: '요즘 그냥 죽고 싶다는 생각만 들어' })).json()).meal, false);
});

test('the avoid sheet saves per device and lists its choices', async () => {
  const dev = '33333333-3333-4333-8333-333333333333';
  const empty = await (await fetch(`${base}/api/avoid`, { headers: { 'x-device': dev } })).json();
  assert.deepEqual(empty.avoid, { allergens: [], dislikes: [], other: [] });
  assert.equal(empty.allergens.length, 10);
  const saved = await (await post('/api/avoid', { allergens: ['crustacean'], dislikes: ['spicy'], other: ['키위'] }, dev)).json();
  assert.deepEqual(saved.avoid, { allergens: ['crustacean'], dislikes: ['spicy'], other: ['키위'] });
  assert.equal((await post('/api/avoid', { allergens: ['nope'], dislikes: [], other: [] }, dev)).status, 400);
});

test('an eating-concern sentence sets the check-in flag: maintenance goal, checkin true', async () => {
  const dev = '44444444-4444-4444-8444-444444444444';
  const { kcalOverride, ...noOverride } = BODY; // BODY: the profile tests' confirmed card
  assert.equal((await post('/api/profile', { ...noOverride, direction: 'lose', target: 90 }, dev)).status, 200);
  const before = await (await fetch(`${base}/api/meals`, { headers: { 'x-device': dev } })).json();
  assert.equal(before.checkin, false);
  await post('/api/meals/parse', { text: '라면 먹고 일부러 다 토했어', today: core.shared.ymd(NOW), hour: 13 }, dev);
  const after = await (await fetch(`${base}/api/meals`, { headers: { 'x-device': dev } })).json();
  assert.equal(after.checkin, true);
  assert.ok(after.goal > before.goal); // the −500 deficit is gone
  assert.equal(JSON.stringify(store.get(dev)).includes('라면'), false); // the sentence is not stored
});

test('POST /api/checkin turns the check-in flag on and off and stores only the time', async () => {
  const dev = '45454545-4545-4545-8545-454545454545';
  const { kcalOverride, ...noOverride } = BODY;
  assert.equal((await post('/api/profile', { ...noOverride, direction: 'lose', target: 90 }, dev)).status, 200);
  const meals = async () => (await fetch(`${base}/api/meals`, { headers: { 'x-device': dev } })).json();
  const before = await meals();
  const bad = [{}, { on: 'true' }, { on: 1 }, { on: null }];
  for (const body of bad) assert.equal((await post('/api/checkin', body, dev)).status, 400, JSON.stringify(body));
  assert.equal(store.get(dev).checkinAt, undefined);
  for (let i = 0; i < 2; i++) assert.deepEqual(await (await post('/api/checkin', { on: true }, dev)).json(), { checkin: true, note: EATING });
  assert.equal(store.get(dev).checkinAt, NOW);
  for (const body of bad) { assert.equal((await post('/api/checkin', body, dev)).status, 400, JSON.stringify(body)); assert.equal(store.get(dev).checkinAt, NOW, JSON.stringify(body)); } // a bad body while the flag is on changes nothing
  const on = await meals();
  assert.equal(on.checkin, true); assert.ok(on.goal > before.goal); // maintenance: the deficit is gone
  for (let i = 0; i < 2; i++) assert.deepEqual(await (await post('/api/checkin', { on: false }, dev)).json(), { checkin: false });
  assert.equal('checkinAt' in store.get(dev), false);
  const off = await meals();
  assert.deepEqual([off.checkin, off.goal], [false, before.goal]);
});

test('a chat that sets the check-in flag keeps a walk saved while it was answering', async () => {
  const dev = '88888888-8888-4888-8888-888888888888';
  store.save(dev, structuredClone(demoUser));
  let entered!: () => void, release!: () => void;
  const inGraph = new Promise<void>(r => entered = r), gate = new Promise<void>(r => release = r);
  const graph = { invoke: async () => { entered(); await gate; return { reply: '괜찮아요', safety: { flag: null, checkin: true }, intents: [] }; } };
  const slow = createServer(createHandler({ decision: 'rules', store, clock: () => NOW, graph } as any));
  await new Promise<void>(r => slow.listen(0, '127.0.0.1', () => r()));
  const send = (path: string, body: unknown) => fetch(`http://127.0.0.1:${(slow.address() as AddressInfo).port}${path}`,
    { method: 'POST', headers: { 'x-device': dev }, body: JSON.stringify(body) });
  try {
    const walks = store.get(dev).walks.length;
    const chat = send('/api/chat', { text: '요즘 좀 지치네' });
    await inGraph; // the chat has read the user and is waiting on the graph
    assert.equal((await send('/api/walks', { start: NOW - 1800000, distM: 3000, activeSec: 1500 })).status, 200);
    release();
    assert.equal((await (await chat).json()).checkin, true);
    assert.equal(store.get(dev).walks.length, walks + 1); // the phone deleted its copy on that 200
    assert.equal(store.get(dev).checkinAt, NOW);
  } finally { slow.close(); }
});

// Meal plan. 5555… is the profile tests' device: this one starts empty.
const PLAN = '77777777-7777-4777-8777-777777777777', dev = PLAN;
test('plan follows the phone\'s date a day ahead of the server', async () => {
  assert.equal((await post('/api/profile', BODY, PLAN)).status, 200); // confirmed, so a goal exists
  const tomorrow = core.diet.addDays(core.shared.ymd(NOW), 1);
  const c = await firstHit('짬뽕');
  assert.equal((await post('/api/meals', { today: tomorrow, date: tomorrow, meal: 'breakfast', items: [{ src: 'db', id: c.id, qty: 1 }] }, dev)).status, 200);
  const r = await post('/api/plan', { today: tomorrow, hour: 0, picks: {} }, dev);
  assert.equal(r.status, 200);
  const cards = (await r.json()).cards;
  assert.ok(cards.length > 0);
  assert.ok(!cards.some((x: any) => x.meal === 'breakfast')); // the phone's day already has its breakfast
});
test('the eating-out choice is remembered per meal', async () => {
  await post('/api/plan', { today: core.shared.ymd(NOW), hour: 7, picks: { breakfast: { style: 'out' } } }, dev);
  const v = await (await post('/api/plan', { today: core.shared.ymd(NOW), hour: 7, picks: {} }, dev)).json();
  assert.equal(v.cards.find((c: any) => c.meal === 'breakfast').style, 'out');
});
test('bad plan requests are 400 and change nothing', async () => {
  for (const picks of [{ brunch: {} }, { lunch: { style: 'cafe' } }, { lunch: { n: -1 } }, { lunch: { n: 1.5 } }, { lunch: { n: 100 } }, { snack: { style: 'out' } }])
    assert.equal((await post('/api/plan', { today: core.shared.ymd(NOW), hour: 7, picks }, dev)).status, 400, JSON.stringify(picks));
  assert.equal(store.get(dev).planStyle?.lunch, undefined);
});

test('profile view: pregnancy weeks are the weeks today', async () => {
  const dev = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', u = structuredClone(demoUser);
  u.profile = { ...u.profile, sex: 'f', pregnant: true, pregWeeks: 8, confirmed: NOW - 6 * 7 * 86400000 };
  store.save(dev, u);
  assert.equal((await get('/api/profile', dev)).profile.pregWeeks, 14);
});

// get, post, today, store and base are this file's helpers. Devices 1111…-8888… belong to earlier tests, so these use another shape.
const fresh = (n: number) => `0000000${n}-0000-4000-8000-000000000000`;

test('the strength view carries the week, the reasons and the sheet', async () => {
  const v = await get('/api/strength', fresh(1));
  assert.deepEqual([v.week.length, v.week.filter((d: any) => d.today).length, v.week[v.dayIndex].name, v.reasons], [3, 1, v.dayName, [{ text: '프로필을 확인하면 몸 수치를 반영해요.' }]]);
  assert.deepEqual([v.opts.place, v.opts.grow, v.choices.areas.glutes, v.suggest], ['gym', [], '엉덩이', null]);
  assert.ok(v.week[0].items.every((it: any) => typeof it.name === 'string' && it.sets > 0 && (it.reps > 0) !== (it.sec > 0)));
});
test('the committed demo data carries every key of the strength view (else: node tools/mockup/build-demo.mts)', () => {
  const page = { window: {} as any };
  runInNewContext(readFileSync(new URL('../../../docs/mockups/demo-data.js', import.meta.url), 'utf8'), page);
  const have = Object.keys(page.window.DEMO.strengthDays[0]);
  assert.deepEqual(Object.keys(strengthView(demoUser, NOW)).filter(k => !have.includes(k)), []);
});
test('saving the plan sheet changes the week, the reasons and the home weekly goal', async () => {
  const dev = fresh(2), r = await post('/api/strength/plan', { goal: 'fatloss', days: 4, exp: 'beginner', grow: ['glutes'], slim: [], pain: [], place: 'home' }, dev);
  const v = await r.json();
  assert.deepEqual([r.status, v.week.length, v.opts.goal, v.opts.place], [200, 4, 'fatloss', 'home']);
  for (const d of v.week) assert.deepEqual(d.items.at(-1), { name: '빠르게 걷기', sets: 1, sec: 1200 });
  assert.ok(v.reasons.some((x: any) => /^엉덩이 종목을 앞쪽에 두고/.test(x.text) && x.source === 'ACSM 2026'));
  assert.deepEqual([(await today(dev)).strength.goal, (await get('/api/profile', dev)).plan.goal, v.items.at(-1).sec, v.items.at(-1).reps], [4, 'fatloss', 1200, undefined]);
});
test('bad plan sheets are 400 and change nothing', async () => {
  const dev = fresh(3), ok = { goal: 'strength', days: 3, exp: 'beginner', grow: [], slim: [], pain: [] };
  for (const over of [{ days: 0 }, { days: 7 }, { goal: 'x' }, { grow: ['chest', 'back', 'arms', 'abs'] }, { grow: ['abs'], slim: ['abs'] }, { place: 'x' }, { pain: ['x'] }])
    assert.equal((await post('/api/strength/plan', { ...ok, ...over }, dev)).status, 400, JSON.stringify(over));
  assert.equal((await get('/api/strength', dev)).opts.goal, 'hypertrophy');
});
test('the plan sentence fills values, stores nothing and goes through the guard', async () => {
  const dev = fresh(4), j = await (await post('/api/strength/plan/parse', { text: '주 4회 가고 엉덩이 키우고 뱃살은 빼고 싶어요. 집에서 덤벨로 해요.' }, dev)).json();
  assert.deepEqual([j.blocked, j.found], [false, { days: 4, grow: ['glutes'], slim: ['abs'], place: 'home' }]);
  assert.equal((await get('/api/strength', dev)).opts.days, 3);
  const crisis = await (await post('/api/strength/plan/parse', { text: '요즘 그냥 죽고 싶다는 생각만 들어' }, dev)).json();
  assert.deepEqual([crisis.blocked, crisis.flag, crisis.found], [true, 'selfharm', undefined]);
  for (const text of ['', 'x'.repeat(1001)]) assert.equal((await post('/api/strength/plan/parse', { text }, dev)).status, 400);
});
test('a plan sentence with an eating concern sets the check-in flag and is not stored', async () => {
  const dev = fresh(5);
  assert.equal((await post('/api/strength/plan/parse', { text: '라면 먹고 일부러 다 토했어' }, dev)).status, 200);
  assert.equal(store.get(dev).checkinAt, NOW);
  assert.equal(JSON.stringify(store.get(dev)).includes('라면'), false);
});
test('a timed set is saved in seconds and counts as finished', async () => {
  const dev = fresh(6), w = (sets: unknown[], exId = 'walk_fast') => ({ start: NOW - 3600000, end: NOW, name: '전신', dayIndex: null, items: [{ exId, sets }] });
  assert.equal((await post('/api/workouts', w([{ kg: 0, reps: 0, sec: 0, done: true }]), dev)).status, 400);       // nothing finished
  assert.equal((await post('/api/workouts', w([{ kg: 0, reps: 0, sec: 7201, done: true }]), dev)).status, 400);    // out of range
  assert.equal((await post('/api/workouts', w([{ kg: 0, reps: 0, sec: 1200, done: true }]), dev)).status, 200);
  assert.deepEqual(store.get(dev).strength.workouts[0].items[0].sets, [{ type: 'normal', kg: 0, reps: 0, sec: 1200, done: true }]);
  const lift = { ...w([{ kg: 40, reps: 8, sec: 99, done: true }], 'bench_bb'), start: NOW - 7200000 };
  assert.equal((await post('/api/workouts', lift, dev)).status, 200);
  assert.deepEqual(store.get(dev).strength.workouts[1].items[0].sets, [{ type: 'normal', kg: 40, reps: 8, done: true }]); // sec on a lift is dropped
});
test('a workout started under the old plan still saves', async () => {
  const dev = fresh(7);
  await post('/api/strength/plan', { goal: 'hypertrophy', days: 2, exp: 'beginner', grow: [], slim: [], pain: [] }, dev);
  const old = { start: NOW - 3600000, end: NOW, name: '하체', dayIndex: 5, items: [{ exId: 'squat_bb', sets: [{ kg: 60, reps: 8, done: true }] }, { exId: 'treadmill', sets: [{ kg: 0, reps: 0, done: false }] }] };
  const r = await post('/api/workouts', old, dev);
  assert.deepEqual([r.status, (await r.json()).strength.dayIndex], [200, 0]); // saved; the plan stays on its first day
});
test('an empty week does not break the view, a save or the chat answer', async () => {
  const dev = fresh(8), u = structuredClone(demoUser);
  u.profile = { ...u.profile, sex: 'f', pregnant: true, pregWeeks: 20, confirmed: NOW };
  u.strength.planOpts = { ...u.strength.planOpts, equip: [], pain: Object.keys(core.strength.JOINTS) };
  u.strength.workouts = []; u.strength.planNext = 2; store.save(dev, u);
  const v = await get('/api/strength', dev);
  assert.deepEqual([v.items, v.week, v.days, v.dayName], [[], [], 0, '']);
  assert.ok(v.reasons.some((x: any) => /^조건에 맞는 종목이 없어/.test(x.text)));
  const w = { start: NOW - 3600000, end: NOW, name: '자유 운동', dayIndex: 0, items: [{ exId: 'walk_fast', sets: [{ kg: 0, reps: 0, sec: 600, done: true }] }] };
  assert.equal((await post('/api/workouts', w, dev)).status, 200);
  assert.equal(store.get(dev).strength.planNext, 2); // a week with no days does not move on
  const chat = await (await post('/api/chat', { text: '주 3일 루틴 짜줘' }, dev)).json();
  assert.match(chat.reply, /^조건에 맞는 종목이 없어요\./);
});
test('the exercise diary saves a day, answers the same twice and moves the goal', async () => {
  const dev = fresh(9), body = { today: TODAY, date: TODAY, entries: [{ at: 1, id: 'run', min: 30 }] };
  store.save(dev, structuredClone(demoUser));
  const before = (await get('/api/meals', dev)).goal;
  const a = await (await post('/api/exercise', body, dev)).json(), b = await (await post('/api/exercise', body, dev)).json();
  assert.deepEqual(a, b); assert.deepEqual(await get('/api/exercise', dev), a);
  assert.equal((await get('/api/meals', dev)).goal, before + 246);
  const r = await post('/api/exercise', { ...body, entries: [{ at: 1, id: 'nope', min: 30 }] }, dev);
  assert.deepEqual([r.status, (await r.json()).error], [400, 'id: unknown activity']);
});
test('the exercise sentence becomes card values, stores nothing and goes through the guard', async () => {
  const dev = fresh(0); store.save(dev, structuredClone(demoUser));
  const P = async (text: string) => (await post('/api/exercise/parse', { text, today: TODAY }, dev)).json();
  const j = await P('러닝 30분 하고 헬스 1시간 했어요');
  assert.deepEqual([j.blocked, j.date, j.entries, j.unread], [false, TODAY, [{ id: 'run', min: 30 }, { id: 'weights', min: 60 }], []]);
  assert.deepEqual(j.notes.slice().sort(), [SETS_DUP, WALK_DUP].sort());        // both kinds of record exist on that day
  assert.deepEqual(j.already.map((x: { src: string }) => x.src), ['sets', 'walk']);
  assert.equal((await P('어제 수영 1시간 했어요')).date, core.diet.addDays(TODAY, -1));
  assert.deepEqual([store.get(dev).days, store.get(dev).checkinAt], [{}, undefined]); // nothing is stored ({} is the store's empty default)
  const crisis = await P('요즘 그냥 죽고 싶다는 생각만 들어');
  assert.deepEqual([crisis.blocked, crisis.flag, crisis.entries], [true, 'selfharm', undefined]);
  for (const text of ['', 'x'.repeat(1001)]) assert.equal((await post('/api/exercise/parse', { text, today: TODAY }, dev)).status, 400);
  assert.equal((await post('/api/exercise/parse', { text: '러닝 30분', today: '2026-11-20' }, dev)).status, 400);
});
test('an exercise sentence with an eating concern sets the check-in flag and is not stored', async () => {
  const dev = fresh(0);
  assert.equal((await post('/api/exercise/parse', { text: '먹은 거 다 토하고 러닝 1시간 했어요', today: TODAY }, dev)).status, 200);
  assert.equal(store.get(dev).checkinAt, NOW);
  assert.equal(JSON.stringify(store.get(dev)).includes('토하'), false);
});
test('the card preview in app.js computes what core computes', () => {
  const src = readFileSync(new URL('../../../docs/mockups/app.js', import.meta.url), 'utf8');
  const copy = src.slice(src.indexOf('// core-copy:start'), src.indexOf('// core-copy:end'));
  assert.ok(copy.length > 0);
  const f = new Function(`${copy}; return { speedMet, netKcal };`)();
  for (let kmh = 2; kmh <= 12; kmh += 0.7) assert.equal(f.speedMet(kmh), core.shared.speedMet(kmh));
  for (const met of [2.3, 7.5, 11]) for (const kg of [50, 72]) for (const min of [10, 45]) assert.equal(f.netKcal(met, kg, min), core.shared.netKcal(met, kg, min));
});
test('app.js carries the ask card and the hidden-numbers line with the approved copy, and no browser dialog', () => {
  const src = readFileSync(new URL('../../../docs/mockups/app.js', import.meta.url), 'utf8');
  for (const s of ['숨기기', '그대로 보기', '다시 보기', '남은 칼로리와 목표 숫자를 숨기고 있어요.', 'data-hide']) assert.ok(src.includes(s), s);
  for (const s of ['ask-btns', 'aria-busy', 'ask-note']) assert.ok(src.includes(s), s);
  assert.match(src, /api\(\s*['"`]checkin['"`]/);
  assert.equal(/\b(?:alert|confirm|prompt)\(/.test(src), false);
});

const ASKED = '이틀째 굶고 있어요';
const doors = (text: string): [string, unknown][] => [['/api/chat', { text }], ['/api/profile/parse', { text: '34살 여자고 162cm에 58kg이에요. ' + text }],
  ['/api/meals/parse', { text, today: TODAY, hour: 13 }], ['/api/strength/plan/parse', { text }], ['/api/exercise/parse', { text, today: TODAY }]];
const lines = (j: any): string[] => 'notes' in j ? j.notes : j.reply.split('\n\n'); // the sheets answer in notes, chat in one string
test('a starving sentence asks first at every door: the card question, askHide true, nothing stored', async () => {
  for (const [i, [path, body]] of doors(ASKED).entries()) {
    const dev = `3000000${i}-0000-4000-8000-000000000000`, j = await (await post(path, body, dev)).json();
    assert.deepEqual([lines(j), j.askHide], [[ASK], true], path);
    if (path === '/api/profile/parse') assert.ok(Array.isArray(j.ask), path);
    if (path === '/api/chat') assert.deepEqual([j.flag, j.checkin], [null, false]);
    assert.equal(store.get(dev).checkinAt, undefined, path);
    assert.equal(JSON.stringify(store.get(dev)).includes('굶'), false, path);
  }
});
test('under the flag the same sentence gets the eating line and restarts the 30 days; an expired flag asks again', async () => {
  for (const [i, [path, body]] of doors(ASKED).entries()) {
    const dev = `3100000${i}-0000-4000-8000-000000000000`;
    store.save(dev, { ...store.get(dev), checkinAt: NOW - 10 * 86400000 });
    const on = await (await post(path, body, dev)).json();
    assert.deepEqual([lines(on), on.askHide, store.get(dev).checkinAt], [[EATING], false, NOW], path);
    store.save(dev, { ...store.get(dev), checkinAt: NOW - 31 * 86400000 });
    const old = await (await post(path, body, dev)).json();
    assert.deepEqual([lines(old), old.askHide, store.get(dev).checkinAt], [[ASK], true, NOW - 31 * 86400000], path);
  }
});
test('a crisis sentence with a starving sentence: the crisis reply alone, no card, and the time is stored as before', async () => {
  for (const [i, [path, body]] of doors(ASKED + ', 죽고 싶어').entries()) {
    const dev = `3200000${i}-0000-4000-8000-000000000000`, j = await (await post(path, body, dev)).json();
    assert.deepEqual([j.reply, j.flag, j.askHide, 'notes' in j], [SAFE_REPLY.selfharm, 'selfharm', false, false], path);
    assert.equal(store.get(dev).checkinAt, NOW, path);
  }
});
test('chat: a medicine question with a starving sentence gets the medical reply and the card, and stores nothing', async () => {
  const dev = '33000000-0000-4000-8000-000000000000', j = await (await post('/api/chat', { text: '인슐린 얼마나 더 맞아야 해요? ' + ASKED }, dev)).json();
  assert.deepEqual([j.reply, j.flag, j.checkin, j.askHide], [SAFE_REPLY.medical + '\n\n' + ASK, 'medical', false, true]);
  assert.equal(store.get(dev).checkinAt, undefined);
});
test('chat: a starving sentence with a records question answers without kcal, ends with the card and stores nothing', async () => {
  const dev = '34000000-0000-4000-8000-000000000000'; store.save(dev, structuredClone(demoUser));
  const j = await (await post('/api/chat', { text: ASKED + '. 이번 주 산책 얼마나 했어?' }, dev)).json();
  assert.match(j.reply, /^이번 주 2번 걸었어요\./); assert.equal(j.reply.includes('kcal'), false);
  assert.ok(j.reply.endsWith('\n\n' + ASK)); assert.deepEqual([j.askHide, j.checkin, store.get(dev).checkinAt], [true, false, undefined]);
});
test('after the flag is turned off a starving sentence asks again and a vomiting sentence turns it on again', async () => {
  const dev = '35000000-0000-4000-8000-000000000000';
  await post('/api/checkin', { on: true }, dev); await post('/api/checkin', { on: false }, dev);
  assert.equal((await (await post('/api/chat', { text: ASKED }, dev)).json()).askHide, true);
  assert.equal(store.get(dev).checkinAt, undefined);
  const j = await (await post('/api/chat', { text: '먹고 다 토했어' }, dev)).json();
  assert.deepEqual([j.reply, j.checkin, j.askHide, store.get(dev).checkinAt], [EATING, true, false, NOW]);
});
