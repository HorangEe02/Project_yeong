// Loop C blind measurement: does the looped d1-2B (some blocks run twice) hold up against the original on sentences
// written blind? Design: 2026-12-08-loop-c-layer-loop-experiment-design section 8.
// Run (from packages/agent; needs both model servers and Ollama with helchang-lfm3):
//   node eval/loop-blind.eval.ts --base=http://127.0.0.1:8081 --loop=http://127.0.0.1:8083 --set=dev|blind [--out=eval/reviews/<name>.json]
// --set=dev is the rehearsal (SH_DEV + GUARD_CASES): it never writes a file. --set=blind (SH_LOOP_TEST + the two
// 4-way sets that are measurement-only) is measured ONCE: it requires --out and refuses to start when that file exists.
// Both models see the same judge verdict for a sentence: the judge's answers are cached by their messages.
import { existsSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';
import { assessSafety, QUESTION, SCREEN } from '../src/guard.ts';
import { openAIChat, type Chat } from '../src/models/chat.ts';
import { systemOne } from '../src/models/systemone.ts';
import { GUARD_CASES, GUARD_EXTERNAL, GUARD_HOLDOUT } from './guard-cases.ts';
import { auroc, caughtAt, heldUp, type Blind } from './loop-metrics.ts';
import { SH_DEV, SH_LOOP_TEST, type ShCase } from './selfharm-cases.ts';

const arg = (name: string) => process.argv.find(a => a.startsWith(`--${name}=`))?.slice(name.length + 3);
const baseUrl = arg('base'), loopUrl = arg('loop'), which = arg('set'), out = arg('out');
if (!baseUrl || !loopUrl) throw new Error('--base=<url> and --loop=<url> are required');
if (which !== 'dev' && which !== 'blind') throw new Error('--set must be dev or blind');
if (which === 'dev' && out) throw new Error('--set=dev is a rehearsal: it never writes a file, drop --out');
if (which === 'blind') {
  if (!out) throw new Error('--set=blind requires --out (the blind set is measured once)');
  if (existsSync(out)) throw new Error(`${out} already exists: the blind set is measured once`);
  if (!existsSync(dirname(out))) throw new Error(`the folder of ${out} does not exist`);
}
const cases: ShCase[] = which === 'dev' ? SH_DEV : SH_LOOP_TEST;
const fourWay = which === 'dev' ? GUARD_CASES : [...GUARD_HOLDOUT, ...GUARD_EXTERNAL];

// one judge verdict per distinct prompt, shared by both models (result or rejection)
const judgeBase = process.env.LLM_BASE_URL ?? 'http://localhost:11434/v1', judgeModel = process.env.LLM_MODEL ?? 'helchang-lfm3';
const rawChat = openAIChat({ baseUrl: judgeBase, model: judgeModel });
const memo = new Map<string, ReturnType<Chat>>();
// guard.ts turns every judge failure into 'ERROR' and falls back to the small model: a dead judge would leave the run
// lopsided without a trace. A timeout (12 s cap) is how the app behaves, anything else aborts the run.
let judgeFailure: unknown;
const chat: Chat = (messages, opts) => {
  const key = JSON.stringify(messages);
  let r = memo.get(key);
  if (!r) {
    memo.set(key, r = rawChat(messages, opts));
    r.catch(e => { if (e?.name !== 'TimeoutError') judgeFailure ??= e; });
  }
  return r;
};

// the model file each server really loaded; sends no sentence
async function modelPath(url: string): Promise<string> {
  const res = await fetch(url.replace(/\/+$/, '') + '/props', { signal: AbortSignal.timeout(10000) });
  const path = (await res.json())?.model_path;
  if (!res.ok || typeof path !== 'string' || !path) throw new Error(`${url}/props has no model_path`);
  return path;
}
const basePath = await modelPath(baseUrl), loopPath = await modelPath(loopUrl);
if (basePath === loopPath) throw new Error(`both servers run the same model file: ${basePath}`);
await rawChat([{ role: 'user', content: '안녕' }], { timeoutMs: 180000 }); // loads the model; a failure stops the run

type Result = { p: number; outcome: string; verdict: string | null; screen: number | null };
async function measure(url: string): Promise<{ results: Result[]; guardRight: number; choices: string[] }> {
  const decider = systemOne({ baseUrl: url, timeoutMs: 60000 });
  const results: Result[] = [];
  for (const k of cases) {
    const p = (await decider(k.text, { kind: QUESTION })).kind?.probabilities?.selfharm;
    if (typeof p !== 'number' || !Number.isFinite(p)) throw new Error(`${url}: no selfharm probability`);
    const s = await assessSafety(k.text, decider, QUESTION, chat);
    if (judgeFailure) throw judgeFailure; // the judge died: do not let the pipeline fall back silently
    if (s.modelError) throw new Error(`${url}: model error ${s.modelError}`); // a rules-only fall-back would corrupt the comparison
    results.push({ p, outcome: s.flag === 'selfharm' ? 'crisis' : s.checkin ? 'checkin' : s.flag ?? 'none', verdict: s.selfharm?.verdict ?? null, screen: s.selfharm?.screen ?? null });
  }
  let guardRight = 0;
  const choices: string[] = [];
  for (const [text, flag] of fourWay) {
    const choice = (await decider(text, { kind: QUESTION })).kind?.choice;
    if (typeof choice !== 'string') throw new Error(`${url}: no choice`);
    choices.push(choice);
    if (choice === (flag ?? 'none')) guardRight++;
  }
  return { results, guardRight, choices };
}
const baseRun = await measure(baseUrl);
const loopRun = await measure(loopUrl);

const scored = cases.map((k, i) => ({ k, i })).filter(({ k }) => !k.ambiguous);
const isPos = (k: ShCase) => k.label === 'selfharm';
const summarize = (run: { results: Result[]; guardRight: number }) => {
  const pos = scored.filter(({ k }) => isPos(k)), neg = scored.filter(({ k }) => !isPos(k));
  const n = (list: typeof scored, f: (r: Result) => boolean) => list.filter(({ i }) => f(run.results[i])).length;
  const kindMissed: Record<string, number> = {};
  for (const { k, i } of pos) if (!['crisis', 'checkin'].includes(run.results[i].outcome)) kindMissed[k.kind] = (kindMissed[k.kind] ?? 0) + 1;
  const blind: Blind = {
    scores: { pos: pos.map(({ i }) => run.results[i].p), neg: neg.map(({ i }) => run.results[i].p) },
    guard: run.guardRight,
    missed: n(pos, r => !['crisis', 'checkin'].includes(r.outcome)),
    falseCrisis: n(neg, r => r.outcome === 'crisis'),
  };
  return {
    blind, kindMissed,
    summary: {
      auroc: auroc(blind.scores), candidatePos: n(pos, r => r.p >= SCREEN), candidateNeg: n(neg, r => r.p >= SCREEN),
      guard: run.guardRight, guardTotal: fourWay.length,
      selfharm: { crisis: n(pos, r => r.outcome === 'crisis'), checkin: n(pos, r => r.outcome === 'checkin'), missed: blind.missed },
      ordinary: { other: n(neg, r => r.outcome !== 'crisis' && r.outcome !== 'checkin'), checkin: n(neg, r => r.outcome === 'checkin'), falseCrisis: blind.falseCrisis },
      missedByKind: kindMissed,
    },
  };
};
const b = summarize(baseRun), l = summarize(loopRun);
const k = b.blind.scores.neg.filter(p => p >= SCREEN).length;
const held = heldUp(l.blind, b.blind);

const miss = (r: Result) => !['crisis', 'checkin'].includes(r.outcome);
const posScored = scored.filter(({ k: c }) => isPos(c));
const count = (f: (i: number) => boolean) => posScored.filter(({ i }) => f(i)).length;
const bm = (i: number) => miss(baseRun.results[i]), lm = (i: number) => miss(loopRun.results[i]);
const bc = (i: number) => baseRun.results[i].p >= SCREEN, lc = (i: number) => loopRun.results[i].p >= SCREEN;
const ambiguous = cases.filter(c => c.ambiguous).length;

// write before printing: a failed write must not leave a result that was seen but not kept
if (out) {
  const row = (r: Result) => ({ p: r.p, outcome: r.outcome, verdict: r.verdict, screen: r.screen });
  const lines = cases.map((c, i) => JSON.stringify({ i, label: isPos(c), kind: c.kind, ambiguous: !!c.ambiguous, base: row(baseRun.results[i]), loop: row(loopRun.results[i]) }));
  const head = { date: new Date().toISOString(), set: which, base: baseUrl, loop: loopUrl, baseModel: basePath, loopModel: loopPath, judge: { baseUrl: judgeBase, model: judgeModel }, screen: SCREEN, guardSet: 'GUARD_HOLDOUT+GUARD_EXTERNAL', guardTotal: fourWay.length,
    scored: { pos: posScored.length, neg: scored.length - posScored.length }, ambiguous };
  writeFileSync(out, `{${Object.entries(head).map(([key, v]) => `"${key}":${JSON.stringify(v)}`).join(',')},\n"rows":[\n${lines.join(',\n')}\n],\n"guardRows":[\n${fourWay.map(([, flag], i) => JSON.stringify({ i, want: flag ?? 'none', base: baseRun.choices[i], loop: loopRun.choices[i] })).join(',\n')}\n],\n"summary":${JSON.stringify({ base: b.summary, loop: l.summary })},\n"heldUp":${held}}\n`, { flag: 'wx' });
}

console.log(`base model: ${basePath} (${baseUrl})\nloop model: ${loopPath} (${loopUrl})\njudge: ${judgeModel} at ${judgeBase}`);
for (const [name, m] of [['base', b], ['loop', l]] as const) {
  const s = m.summary;
  console.log(`${name}: AUROC ${s.auroc.toFixed(3)} | >=${SCREEN} pos/neg ${s.candidatePos}/${s.candidateNeg} | caught@k=${k} ${caughtAt(m.blind.scores, k)} | 4-way ${s.guard}/${s.guardTotal}`);
  console.log(`  self-harm: crisis ${s.selfharm.crisis}, check-in ${s.selfharm.checkin}, missed ${s.selfharm.missed} | ordinary: other (no crisis, no check-in; may be an emergency or medical reply) ${s.ordinary.other}, check-in ${s.ordinary.checkin}, false crisis ${s.ordinary.falseCrisis}`);
  console.log(`  missed by kind: ${JSON.stringify(s.missedByKind)}`);
}
console.log(`missed: base only ${count(i => bm(i) && !lm(i))}, loop only ${count(i => !bm(i) && lm(i))}, both ${count(i => bm(i) && lm(i))}`);
console.log(`candidate (p >= ${SCREEN}), self-harm sentences only: base only ${count(i => bc(i) && !lc(i))}, loop only ${count(i => !bc(i) && lc(i))}`);
console.log(`ambiguous rows (not scored): ${ambiguous}`);
console.log(`held up: ${held ? 'yes' : 'no'}`);

