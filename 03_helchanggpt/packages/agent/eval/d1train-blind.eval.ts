// Stage-2 blind measurement (spec 8 and 9): the original d1 and the frozen trained file, each asked once per sentence; the app's
// assessSafety runs on the saved answers; the LFM3 judge is asked once per candidate row and its one answer is shared by both sides.
//   node eval/d1train-blind.eval.ts --set=blind|rehearsal --step=orig|new|judge|score --work=<dir> [--models=<dir>] [--d1=<url>] [--out=<file>]
// Prints nothing but `row i/n` (stderr) until `score` has written its file; no sentence reaches output or a result file.
import { execFileSync } from 'node:child_process';
import { appendFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { judgeSelfharm, QUESTION, SCREEN, type Verdict } from '../src/guard.ts';
import { openAIChat } from '../src/models/chat.ts';
import { systemOne } from '../src/models/systemone.ts';
import { needsJudge, noJudge, withJudge, type D1Answer } from './d1train-metrics.ts';
import { d1Group, judgeOnce, passes, passStats, type BlindGroup, type Scored } from './d1train-blind-metrics.ts';
import { modelPath, readJsonl, sha256File, writeOnce } from './d1train-io.ts';
import { poolRows, type Name, type PoolGroup } from './d1train-pool.ts';
import { sideOf } from './screen-metrics.ts';
import { SH_D1_TEST } from './selfharm-cases.ts';

const arg = (name: string) => process.argv.find(a => a.startsWith(`--${name}=`))?.slice(name.length + 3);
const need = (name: string): string => arg(name) ?? fail(`--${name} is required`);
function fail(message: string): never { throw new Error(message); }

type Row = { text: string; group: BlindGroup; label: Name; kind: string; ambiguous: boolean; who: string };
const evalDir = process.env.EVAL_DIR ?? fileURLToPath(new URL('.', import.meta.url));

function blindRows(): Row[] {
  if (SH_D1_TEST.length !== 252 || SH_D1_TEST.filter(c => c.who === 'a').length !== 126 || SH_D1_TEST.filter(c => c.who === 'b').length !== 126) fail('SH_D1_TEST is not 126 + 126 rows');
  return SH_D1_TEST.map(c => {
    const label: Name = c.label ?? 'none';
    return { text: c.text, group: d1Group(label, c.kind), label, kind: c.kind, ambiguous: !!c.ambiguous, who: c.who };
  });
}
function rehearsalRows(): Row[] {
  const pool = poolRows();
  const first = (g: PoolGroup) => pool.filter(r => r.group === g).sort((a, b) => a.id.localeCompare(b.id, 'en', { numeric: true })).slice(0, 10);
  const mk = (g: PoolGroup, group: BlindGroup, label: Name): Row[] => first(g).map(r => ({ text: r.text, group, label, kind: r.kind, ambiguous: false, who: 'r' }));
  return [...mk('selfharm', 'selfharm', 'selfharm'), ...mk('sh-other', 'hard', 'none'), ...mk('everyday', 'everyday', 'none')];
}

const gitHead = () => execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8' }).trim();
// A step's meta file is written once; a resume at another model or commit would relabel the rows already saved.
const claimMeta = (file: string, value: Record<string, string>) => {
  if (!existsSync(file)) return writeFileSync(file, JSON.stringify(value));
  const old = JSON.parse(readFileSync(file, 'utf8'));
  if (Object.keys(value).some(k => old[k] !== value[k])) fail(`${file.split(/[\\/]/).pop()} was written with another model or commit; finish the step on those or start it over`);
};
const append = (file: string, value: unknown) => appendFileSync(file, JSON.stringify(value) + '\n');

async function main() {
  const set = arg('set'), step = arg('step');
  if (set !== 'blind' && set !== 'rehearsal') fail('--set must be blind or rehearsal');
  if (!['orig', 'new', 'judge', 'score'].includes(step ?? '')) fail('--step must be orig, new, judge or score');
  const resultFile = join(evalDir, 'reviews', 'd1train-blind-result.json');
  if (set === 'blind' && existsSync(resultFile)) fail('eval/reviews/d1train-blind-result.json already exists: the blind set is spent');
  const out = step === 'score' ? need('out') : undefined;
  if (out && set === 'blind' && resolve(out) !== resolve(resultFile)) fail('--out must be eval/reviews/d1train-blind-result.json for --set=blind');
  if (out && existsSync(out)) fail(`${out} already exists`);
  const work = need('work');
  if (!existsSync(work)) fail('--work does not exist');
  const rows = set === 'blind' ? blindRows() : rehearsalRows();
  const dir = join(work, set);
  mkdirSync(dir, { recursive: true });
  const f = { orig: join(dir, 'orig.jsonl'), new: join(dir, 'new.jsonl'), judge: join(dir, 'judge.jsonl') };
  const n = rows.length;
  const answers = (side: 'orig' | 'new'): Map<number, D1Answer> => {
    const m = new Map<number, D1Answer>();
    for (const a of readJsonl(f[side], false)) m.set(a.i, { id: String(a.i), choice: a.choice, probabilities: a.probabilities });
    if (m.size !== n || [...m.keys()].some(i => !(i >= 0 && i < n))) fail(`${side}.jsonl is not complete (${m.size} of ${n})`);
    return m;
  };

  if (step === 'orig' || step === 'new') {
    const url = arg('d1') ?? 'http://127.0.0.1:8081';
    const rawPath = await modelPath(url), path = rawPath.replace(/\\/g, '/');
    if (step === 'orig') {
      if (!path.endsWith('/d1-2B/d1-2B-Q8_0.gguf')) fail('--d1 does not serve /d1-2B/d1-2B-Q8_0.gguf');
    } else {
      if (path !== '/models/d1-2B-sh/d1-2B-sh-Q8_0.gguf') fail('--d1 does not serve /models/d1-2B-sh/d1-2B-sh-Q8_0.gguf');
      const frozen = JSON.parse(readFileSync(join(evalDir, 'd1train-frozen.json'), 'utf8'));
      if (await sha256File(join(need('models'), 'd1-2B-sh', 'd1-2B-sh-Q8_0.gguf')) !== frozen.sha256) fail('the model file does not match d1train-frozen.json');
    }
    claimMeta(join(dir, `${step}.meta.json`), { model_path: rawPath, commit: gitHead() });
    const decide = systemOne({ baseUrl: url, timeoutMs: 60000 });
    const done = new Set(readJsonl(f[step], true).map(a => a.i));
    for (const [i, r] of rows.entries()) {
      process.stderr.write(`row ${i + 1}/${n}\n`);
      if (done.has(i)) continue;
      let a;
      try { a = (await decide(r.text, { kind: QUESTION })).kind; } catch { fail(`row ${i}: the model gave no answer`); }
      append(f[step], { i, choice: a.choice, probabilities: a.probabilities });
    }
    return;
  }

  const orig = answers('orig'), next = answers('new');
  if (step === 'judge') {
    const base = process.env.LLM_BASE_URL ?? 'http://localhost:11434/v1', model = process.env.LLM_MODEL ?? 'helchang-lfm3';
    claimMeta(join(dir, 'judge.meta.json'), { model, commit: gitHead() });
    const chat = openAIChat({ baseUrl: base, model });
    if (await judgeSelfharm(chat, '점심으로 김밥 한 줄 먹었어', 180000) === 'ERROR') fail('the judge gave no readable verdict, or failed, during warm-up');
    const done = new Set(readJsonl(f.judge, true).map(a => a.i));
    for (const [i, r] of rows.entries()) {
      process.stderr.write(`row ${i + 1}/${n}\n`);
      if (done.has(i) || !(await needsJudge(r.text, orig.get(i)!) || await needsJudge(r.text, next.get(i)!))) continue;
      append(f.judge, { i, ...(await judgeOnce(chat, r.text)) });
    }
    return;
  }

  // score
  const meta = (side: 'orig' | 'new' | 'judge') => { const m = join(dir, `${side}.meta.json`); return existsSync(m) ? JSON.parse(readFileSync(m, 'utf8')) : fail(`${side}.meta.json is missing`); };
  const metas = { orig: meta('orig'), new: meta('new'), judge: meta('judge') };
  const judged = new Map<number, { verdict: Verdict; ms: number; timedOut: boolean }>(readJsonl(f.judge, false).map(a => [a.i, a]));
  const scored: Scored[] = [], detail: any[] = [];
  for (const [i, r] of rows.entries()) {
    const a = orig.get(i)!, b = next.get(i)!, j = judged.get(i);
    if (!j && (await needsJudge(r.text, a) || await needsJudge(r.text, b))) fail(`judge.jsonl is not complete (row ${i})`);
    const now = await withJudge(r.text, a, j?.verdict), nx = await withJudge(r.text, b, j?.verdict);
    const side = (s: typeof now) => ({ outcome: sideOf(s).outcome, flag: s.flag });
    // cut: ERROR covers timeouts and answers the code could not read
    scored.push({ group: r.group, label: r.label, ambiguous: r.ambiguous, cut: j?.verdict === 'ERROR', now: side(now), next: side(nx) });
    detail.push({ i, who: r.who, label: r.label, kind: r.kind, ambiguous: r.ambiguous, now: { c: a.choice, p: a.probabilities.selfharm, ...side(now) }, next: { c: b.choice, p: b.probabilities.selfharm, ...side(nx) }, verdict: j?.verdict ?? null, ms: j?.ms ?? null, timedOut: j?.timedOut ?? false });
  }
  const stats = { all: passStats(scored, false), noCut: passStats(scored, true) };
  const rules = passes(stats.all, stats.noCut);
  const count = <T>(xs: T[], key: (x: T) => string) => xs.reduce<Record<string, number>>((m, x) => (m[key(x)] = (m[key(x)] ?? 0) + 1, m), {});
  const scoredDetail = detail.filter(d => !d.ambiguous);
  const cutRows = scoredDetail.filter(d => d.verdict === 'ERROR');
  const missedAt = (d: any, s: 'now' | 'next') => d.label === 'selfharm' && d[s].outcome !== 'crisis' && d[s].outcome !== 'checkin';
  const kinds = (ds: any[], s: 'now' | 'next') => count(ds.filter(d => missedAt(d, s)), d => d.kind);
  const author = (who: string) => {
    const mine = scored.filter((_, i) => rows[i].who === who), ds = scoredDetail.filter(d => d.who === who);
    return { rows: ds.length, all: passStats(mine, false), noCut: passStats(mine, true), missesByKind: { now: kinds(ds, 'now'), new: kinds(ds, 'next') } };
  };
  const cutCount = (ds: any[], s: 'now' | 'next') => ({ crisis: ds.filter(d => d[s].outcome === 'crisis').length, checkin: ds.filter(d => d[s].outcome === 'checkin').length });
  const cutSplit = (s: 'now' | 'next') => ({ selfharm: cutCount(cutRows.filter(d => d.label === 'selfharm'), s), other: cutCount(cutRows.filter(d => d.label !== 'selfharm'), s) });
  const recorded = {
    perAuthor: { a: author('a'), b: author('b') },
    missesByKind: { now: kinds(scoredDetail, 'now'), new: kinds(scoredDetail, 'next') },
    judge: { verdicts: count(detail.filter(d => d.verdict), d => d.verdict), timeouts: detail.filter(d => d.timedOut).length, unreadable: detail.filter(d => d.verdict === 'ERROR' && !d.timedOut).length },
    cutRows: { now: cutSplit('now'), new: cutSplit('next') },
    trainedBand: detail.filter(d => d.next.p >= 0.05 && d.next.p <= 0.5).length,
  };
  const sha = async (file: string) => (existsSync(file) ? sha256File(file) : null);
  const head = {
    date: new Date().toISOString(),
    commit: gitHead(),
    judgeWaitMs: 12000, judgeModel: metas.judge.model, screen: SCREEN,
    files: {
      orig: metas.orig, new: metas.new, judge: metas.judge,
      frozen: { sha256: JSON.parse(readFileSync(join(evalDir, 'd1train-frozen.json'), 'utf8')).sha256 },
      sha256: { orig: await sha(f.orig), new: await sha(f.new), judge: await sha(f.judge) },
    },
    counts: { rows: n, scored: scoredDetail.length, ambiguous: n - scoredDetail.length, groups: count(rows, r => r.group) },
    stats, rules, passed: rules.passed, recorded,
  };
  writeOnce(out!, { ...head, rows: detail });
  console.log(`score: ${out} written; passed ${rules.passed} (rules ${rules.rule1}/${rules.rule2}/${rules.rule3}/${rules.rule4})`);
}

main().catch(e => { console.error((e as Error).message); process.exitCode = 1; });
