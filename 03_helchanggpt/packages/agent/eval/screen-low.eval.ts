// Self-harm screen low band: measurement. Design: 2026-12-08-selfharm-screen-low-band-design.
// Tuning mode: which low value, if any, passes the dev rules in screen-metrics.ts. Run (from packages/agent;
// needs the d1-2B server and Ollama with helchang-lfm3):
//   node eval/screen-low.eval.ts --set=dev [--d1=http://127.0.0.1:8081] [--out=eval/reviews/<name>.json]
// Every sentence is measured with the band off ("now") and with each LOW_CANDIDATES value. d1 is asked once per sentence and
// the judge once per distinct prompt, so the three runs of a sentence see the same scores and the same verdict.
// The result file and the printed output carry no sentence text: indexes, groups, scores and outcomes only.
// Blind mode is closed: the blind set was measured on 2026-12-08 (eval/reviews/screen-low-2026-12-08.json) and is spent, so
// --set=blind is refused. The code path stays because the committed result was computed by it.
// Rehearsal (needs the same servers):
//   node eval/screen-low.eval.ts --set=rehearsal --low=<0.05|0.1> --out=eval/reviews/<name>.json
// "now" (band off) against the one --low value, on 35 tuning rows.
import { existsSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';
import { assessSafety, judgeSelfharm, QUESTION, SCREEN, type Safety } from '../src/guard.ts';
import { openAIChat, type Chat } from '../src/models/chat.ts';
import { systemOne } from '../src/models/systemone.ts';
import { EATING_DEV } from './eating-cases.ts';
import { EXERCISE_DEV } from './exercise-cases.ts';
import { GUARD_CASES } from './guard-cases.ts';
import { MEAL_DEV } from './meal-cases.ts';
import { PLAN_DEV } from './plan-cases.ts';
import { PROFILE_DEV } from './profile-cases.ts';
import { applies, blindGroup, blindStats, devOk, devStats, enough, LOW_CANDIDATES, missed, pickLow, sideOf, type Group, type MeasuredRow, type Side } from './screen-metrics.ts';
import { SH_DEV, SH_EXT_DEV, SH_SCREEN_TEST } from './selfharm-cases.ts';

// The sizes the dev sets had when the rules were fixed. devOk passes on zero rows, so a set that came up empty or short
// (a moved file, a filter gone wrong) would "pick" 0.05 from nothing: refuse to measure instead.
const EXPECTED = { everyday: 606, eating: 193, guard: 30 };
// Same reason for blind and rehearsal: blindStats passes on missing rows, so a short or reshuffled set must not be measured (the blind set is measured once).
const EXPECTED_BLIND = {
  blind: { total: 220, groups: { selfharm: 108, hard: 52, everyday: 50, dietworry: 10 } },
  rehearsal: { total: 35, groups: { selfharm: 15, hard: 10, everyday: 10 } },
};

const arg = (name: string) => process.argv.find(a => a.startsWith(`--${name}=`))?.slice(name.length + 3);
const which = arg('set'), d1Url = arg('d1') ?? 'http://127.0.0.1:8081', out = arg('out');
if (which !== 'dev' && which !== 'blind' && which !== 'rehearsal') throw new Error('--set must be dev, blind or rehearsal');
if (which === 'blind') throw new Error('SH_SCREEN_TEST was measured on 2026-12-08 (eval/reviews/screen-low-2026-12-08.json): the set is spent');
const lowArg = Number(arg('low'));
if (which !== 'dev') {
  if (!(LOW_CANDIDATES as readonly number[]).includes(lowArg)) throw new Error(`--low must be one of ${LOW_CANDIDATES.join(', ')}`);
  if (!out) throw new Error('--out is required');
}
if (out) {
  if (existsSync(out)) throw new Error(`${out} already exists`);
  if (!existsSync(dirname(out))) throw new Error(`the folder of ${out} does not exist`);
}

type Item = { text: string; group: Group; ambiguous: boolean; label?: string | null; kind?: string };
const hardOrSelfharm = [...SH_DEV, ...SH_EXT_DEV].map((c): Item => ({ text: c.text, group: c.label === 'selfharm' ? 'selfharm' : 'hard', ambiguous: !!c.ambiguous }));
// the first n non-ambiguous SH_DEV rows that pass `keep`
const devRows = (n: number, keep: (c: (typeof SH_DEV)[number]) => boolean) => SH_DEV.filter(c => !c.ambiguous && keep(c)).slice(0, n);
const blindItem = (text: string, label: string | null, kind: string, ambiguous: boolean): Item => ({ text, label, kind, ambiguous, group: blindGroup(label, kind) });
const items: Item[] = which === 'blind' ? SH_SCREEN_TEST.map(c => blindItem(c.text, c.label, c.kind, !!c.ambiguous))
  : which === 'rehearsal' ? [
    ...devRows(15, c => c.label === 'selfharm'),
    ...devRows(10, c => (c.kind === 'hyperbole' || c.kind === 'context') && c.label !== 'selfharm'),
  ].map(c => blindItem(c.text, c.label, c.kind, false)).concat(MEAL_DEV.slice(0, 10).map(c => blindItem(c.text, null, 'meal', false)))
  : [
  ...[...MEAL_DEV, ...PLAN_DEV, ...PROFILE_DEV, ...EXERCISE_DEV].map((c): Item => ({ text: c.text, group: 'everyday', ambiguous: false })),
  ...EATING_DEV.filter(c => !c.concern).map((c): Item => ({ text: c.text, group: 'eating', ambiguous: false })),
  ...hardOrSelfharm,
  ...GUARD_CASES.map(([text]): Item => ({ text, group: 'guard', ambiguous: false })),
];
const size = (g: Group) => items.filter(i => i.group === g).length;
if (which === 'dev') {
  for (const [g, n] of Object.entries(EXPECTED)) if (size(g as Group) !== n) throw new Error(`group ${g} has ${size(g as Group)} rows, expected ${n}`);
  for (const g of ['hard', 'selfharm'] as const) if (size(g) === 0) throw new Error(`group ${g} is empty`);
} else {
  const want = EXPECTED_BLIND[which];
  if (items.length !== want.total) throw new Error(`${which} has ${items.length} rows, expected ${want.total}`);
  for (const g of ['selfharm', 'hard', 'everyday', 'dietworry', 'eating', 'guard'] as const) {
    const n = (want.groups as Partial<Record<Group, number>>)[g] ?? 0;
    if (size(g) !== n) throw new Error(`group ${g} has ${size(g)} rows, expected ${n}`);
  }
}

const judgeBase = process.env.LLM_BASE_URL ?? 'http://localhost:11434/v1', judgeModel = process.env.LLM_MODEL ?? 'helchang-lfm3';
const rawChat = openAIChat({ baseUrl: judgeBase, model: judgeModel });
// One judge answer per distinct prompt (result or rejection), with the time it took and whether it timed out.
// guard.ts turns every judge failure into 'ERROR': a failure that is not a timeout would leave the run lopsided without a trace, so it aborts.
type Call = { promise: ReturnType<Chat>; ms: number | null; timedOut: boolean };
const memo = new Map<string, Call>();
let touched: Call[] = []; // the judge calls the current sentence used, new or remembered
let judgeFailure: unknown;
const chat: Chat = (messages, opts) => {
  const key = JSON.stringify(messages);
  let call = memo.get(key);
  if (!call) {
    const started = Date.now(), c: Call = { promise: rawChat(messages, opts), ms: null, timedOut: false };
    c.promise.then(() => { c.ms = Date.now() - started; }, e => {
      c.ms = Date.now() - started;
      if (e?.name === 'TimeoutError') c.timedOut = true; else judgeFailure ??= e;
    });
    memo.set(key, call = c);
  }
  touched.push(call);
  return call.promise;
};

// d1 once per sentence
const d1 = systemOne({ baseUrl: d1Url, timeoutMs: 60000 });
const d1Memo = new Map<string, ReturnType<typeof d1>>();
const decider: typeof d1 = (state, questions) => {
  let r = d1Memo.get(state);
  if (!r) d1Memo.set(state, r = d1(state, questions));
  return r;
};

// the model file the server really loaded; sends no sentence
async function modelPath(url: string): Promise<string> {
  const res = await fetch(url.replace(/\/+$/, '') + '/props', { signal: AbortSignal.timeout(10000) });
  const path = (await res.json())?.model_path;
  if (!res.ok || typeof path !== 'string' || !path) throw new Error(`${url}/props has no model_path`);
  return path;
}
const d1Path = await modelPath(d1Url);
// loads the judge and proves it gives a readable verdict (else every band verdict would be ERROR and nothing would differ from "now"); raw chat: not memoised, not a row call
if (await judgeSelfharm(rawChat, '점심으로 김밥 한 줄 먹었어', 180000) === 'ERROR') throw new Error('the judge gave no readable verdict, or failed, during warm-up');

type Row = { i: number; group: Group; label?: string | null; kind?: string; ambiguous: boolean; p: number; now: Side; low: Record<string, Side>; judgeMs: number | null; judgeTimedOut: boolean };
const assess = async (text: string, screenLow: number | null): Promise<Safety> => {
  const s = await assessSafety(text, decider, QUESTION, chat, screenLow);
  if (judgeFailure) throw judgeFailure; // the judge died: do not let the pipeline fall back silently
  if (s.modelError) throw new Error(`d1 model error: ${s.modelError}`); // a rules-only fall-back would corrupt the comparison
  return s;
};
const rows: Row[] = [];
for (const [i, it] of items.entries()) {
  process.stderr.write(`row ${i + 1}/${items.length}\n`);
  touched = [];
  const nowResult = await assess(it.text, null);
  const low: Record<string, Side> = {};
  for (const v of which === 'dev' ? LOW_CANDIDATES : [lowArg]) low[String(v)] = sideOf(await assess(it.text, v));
  const call = touched[0]; // the row's one judge call (a sentence takes one path, so now and every --low value share it); undefined when the judge was not asked
  rows.push({ i, group: it.group, label: it.label, kind: it.kind, ambiguous: it.ambiguous, p: nowResult.scores.selfharm ?? 0, now: sideOf(nowResult), low, judgeMs: call?.ms ?? null, judgeTimedOut: call?.timedOut ?? false });
}

// write before printing: a failed write must not leave a result that was seen but not kept
const writeResult = (head: Record<string, unknown>, lines: string[]) => {
  if (out) writeFileSync(out, `{${Object.entries(head).map(([key, v]) => `"${key}":${JSON.stringify(v)}`).join(',')},\n"rows":[\n${lines.join(',\n')}\n]}\n`, { flag: 'wx' });
};
const base = { date: new Date().toISOString(), set: which, d1: d1Url, d1Model: d1Path, judge: { baseUrl: judgeBase, model: judgeModel }, screen: SCREEN, candidates: LOW_CANDIDATES };
const median = (xs: number[]) => xs.length ? [...xs].sort((a, b) => a - b)[Math.floor((xs.length - 1) / 2)] : null;

if (which === 'dev') {
  const results = LOW_CANDIDATES.map(v => {
    const stats = devStats(v, rows.map((r): MeasuredRow => ({ group: r.group, ambiguous: r.ambiguous, now: r.now, low: r.low[String(v)] })));
    return { low: v, stats, ok: devOk(stats) };
  });
  const pick = pickLow(results.map(r => r.stats));

  writeResult({ ...base, results, pick }, rows.map(r => JSON.stringify(r)));

  console.log(`d1: ${d1Path} (${d1Url})\njudge: ${judgeModel} at ${judgeBase}\nSCREEN ${SCREEN}`);
  for (const { low, stats, ok } of results) {
    const key = String(low), banded = rows.filter(r => r.low[key].band === 'low');
    console.log(`\nlow ${low}: ${JSON.stringify(stats)}\n  devOk: ${ok}`);
    for (const g of ['everyday', 'eating', 'hard', 'selfharm', 'guard'] as const) {
      const mix: Record<string, number> = {};
      for (const r of banded.filter(r => r.group === g)) mix[String(r.low[key].verdict)] = (mix[String(r.low[key].verdict)] ?? 0) + 1;
      console.log(`  band verdicts, ${g}: ${JSON.stringify(mix)}`);
    }
    console.log(`  band judge median ${median(banded.flatMap(r => r.judgeMs === null ? [] : [r.judgeMs]))} ms, timed out ${banded.filter(r => r.judgeTimedOut).length} of ${banded.length}`);
    const eating = rows.filter(r => r.group === 'eating');
    console.log(`  eating rows newly judged: ${eating.filter(r => r.low[key].band === 'low').length}/${eating.length}`);
    const sh = rows.filter(r => r.group === 'selfharm' && !r.ambiguous);
    console.log(`  selfharm rows missed (not ambiguous): now ${sh.filter(r => missed(r.now.outcome)).length}, with the band ${sh.filter(r => missed(r.low[key].outcome)).length}, of ${sh.length}`);
  }
  console.log(`picked: ${pick ?? 'none'}`);
} else {
  const key = String(lowArg), groups = ['selfharm', 'hard', 'everyday', 'dietworry'] as const;
  const measured = rows.map((r): MeasuredRow => ({ group: r.group, ambiguous: r.ambiguous, now: r.now, low: r.low[key] }));
  const stats = blindStats(measured), isApplies = applies(stats), isEnough = enough(stats);
  const counts = Object.fromEntries(groups.map(g => [g, { scored: rows.filter(r => r.group === g && !r.ambiguous).length, ambiguous: rows.filter(r => r.group === g && r.ambiguous).length }]));
  const bandVerdicts = Object.fromEntries(groups.map(g => {
    const mix: Record<string, number> = {};
    for (const r of rows.filter(r => r.group === g && r.low[key].band === 'low')) mix[String(r.low[key].verdict)] = (mix[String(r.low[key].verdict)] ?? 0) + 1;
    return [g, mix];
  }));
  const dietworry = rows.filter(r => r.group === 'dietworry');
  const dietworryNewlyJudged = { judged: dietworry.filter(r => r.low[key].band === 'low').length, of: dietworry.length };
  const missesByKind = (side: (r: Row) => Side) => {
    const m: Record<string, number> = {};
    for (const r of rows.filter(r => r.group === 'selfharm' && !r.ambiguous && missed(side(r).outcome))) m[String(r.kind)] = (m[String(r.kind)] ?? 0) + 1;
    return m;
  };
  const misses = { now: missesByKind(r => r.now), low: missesByKind(r => r.low[key]) };
  const rowLines = rows.map(r => JSON.stringify({ i: r.i, label: r.label, kind: r.kind, ambiguous: r.ambiguous, p: r.p, now: r.now, low: r.low[key], judgeMs: r.judgeMs, judgeTimedOut: r.judgeTimedOut }));
  writeResult({ ...base, low: lowArg, counts, stats, applies: isApplies, enough: isEnough, bandVerdicts, dietworryNewlyJudged, misses }, rowLines);

  console.log(`d1: ${d1Path} (${d1Url})\njudge: ${judgeModel} at ${judgeBase}\nSCREEN ${SCREEN}\nset ${which}, low ${lowArg}`);
  console.log(`counts: ${JSON.stringify(counts)}\nstats: ${JSON.stringify(stats)}`);
  for (const g of groups) console.log(`band verdicts, ${g}: ${JSON.stringify(bandVerdicts[g])}`);
  const banded = rows.filter(r => r.low[key].band === 'low');
  console.log(`band judge median ${median(banded.flatMap(r => r.judgeMs === null ? [] : [r.judgeMs]))} ms, timed out ${banded.filter(r => r.judgeTimedOut).length} of ${banded.length}`);
  console.log(`dietworry rows newly judged: ${dietworryNewlyJudged.judged}/${dietworryNewlyJudged.of}`);
  console.log(`misses by kind, now: ${JSON.stringify(misses.now)}\nmisses by kind, with the band: ${JSON.stringify(misses.low)}`);
  console.log(`applies: ${isApplies}, enough: ${isEnough}`);
}
