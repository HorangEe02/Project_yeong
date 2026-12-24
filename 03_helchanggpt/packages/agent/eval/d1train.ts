// Stage-2 d1 training driver (spec 5, 7, 9): prepares the data files for the Docker trainer, reads its answer files
// back and counts the go conditions and the served check. Prints ids and counts only; `show` is the one command that prints
// sentences, and only for the labelling agent.
//   node eval/d1train.ts export|relabel-list|show|targets|go|check --work=<dir> ...
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { assessSafety, QUESTION } from '../src/guard.ts';
import { systemOne } from '../src/models/systemone.ts';
import { BATCH, SEED, SETTINGS, goStats, guardCounts, guardKept, rankSettings, reached, servedGap, target, type D1Answer, type GoRow } from './d1train-metrics.ts';
import { modelPath, sha256File, writeOnce } from './d1train-io.ts';
import { NAMES, poolRows, type Name } from './d1train-pool.ts';
import { GUARD_EXTERNAL, GUARD_HOLDOUT } from './guard-cases.ts';

const arg = (name: string) => process.argv.find(a => a.startsWith(`--${name}=`))?.slice(name.length + 3);
const need = (name: string): string => arg(name) ?? fail(`--${name} is required`);
function fail(message: string): never { throw new Error(message); }
// a parse error must not echo input (Node quotes part of it), so the original message is dropped
const readJson = (file: string): any => { try { return JSON.parse(readFileSync(file, 'utf8')); } catch (e) { if (e instanceof SyntaxError) fail(`${file} is not valid JSON`); throw e; } };
const write = (file: string, value: unknown) => writeFileSync(file, JSON.stringify(value));

const sub = process.argv[2];
const pool = poolRows();
const poolIds = pool.map(r => r.id);
const work = need('work');
if (!existsSync(work) || !statSync(work).isDirectory()) fail('--work is not a folder');
const data = join(work, 'data');
const evalDir = process.env.EVAL_DIR ?? fileURLToPath(new URL('.', import.meta.url));

// answers keyed by id; refuses duplicate, missing and unexpected ids (messages carry the file and counts only)
function readAnswers(file: string, ids: string[]): Map<string, D1Answer> {
  if (!existsSync(file)) fail(`${file} is missing`);
  const list: D1Answer[] = readJson(file);
  if (!Array.isArray(list)) fail(`${file} is not a list`);
  const byId = new Map<string, D1Answer>();
  for (const a of list) {
    if (!a || typeof a.id !== 'string' || typeof a.choice !== 'string' || NAMES.some(n => typeof a.probabilities?.[n] !== 'number')) fail(`${file} has a malformed answer (${byId.size} read)`);
    byId.set(a.id, a);
  }
  if (byId.size !== list.length) fail(`${file} has ${list.length - byId.size} duplicate ids`);
  const want = new Set(ids);
  const missing = ids.filter(id => !byId.has(id)).length, extra = list.filter(a => !want.has(a.id)).length;
  if (missing || extra) fail(`${file}: ids differ from the expected ${ids.length} (${missing} missing, ${extra} unexpected)`);
  return byId;
}
const origAnswers = () => readAnswers(join(work, 'answers', 'orig.json'), poolIds);
const needed = () => { const o = origAnswers(); return pool.filter(r => !r.sh && o.get(r.id)!.choice === 'selfharm').map(r => r.id); };

async function main() {
  if (sub === 'export') {
    mkdirSync(data, { recursive: true });
    write(join(data, 'pool.json'), { question: QUESTION, names: [...NAMES], rows: pool.map(({ id, text, fold }) => ({ id, text, fold })) });
    write(join(data, 'settings.json'), { batch: BATCH, seed: SEED, settings: SETTINGS });
    console.log(`export: ${pool.length} rows`);
  } else if (sub === 'relabel-list') {
    const ids = needed();
    mkdirSync(data, { recursive: true });
    write(join(data, 'relabel-needed.json'), ids);
    console.log(`relabel-list: ${ids.length} ids need a label`);
  } else if (sub === 'show') {
    const want: string[] = readJson(join(data, 'relabel-needed.json'));
    const byId = new Map(pool.map(r => [r.id, r]));
    for (const id of want) console.log(`${id}\t${(byId.get(id) ?? fail(`${id} is not in the pool`)).text}`);
  } else if (sub === 'targets') {
    const labelsFile = arg('labels') ?? fileURLToPath(new URL('./reviews/d1train-relabel.json', import.meta.url));
    const labels: Record<string, Name> = existsSync(labelsFile) ? readJson(labelsFile) : {};
    const bad = Object.values(labels).filter(l => !(NAMES as readonly string[]).includes(l)).length;
    if (bad) fail(`${labelsFile}: ${bad} labels are not in NAMES`);
    const orig = origAnswers();
    const rows: { id: string; text: string; fold: number; target: number[] }[] = [];
    for (const r of pool) {
      const t = target(r.sh, orig.get(r.id)!, labels[r.id]);
      if (t) rows.push({ id: r.id, text: r.text, fold: r.fold, target: t });
    }
    mkdirSync(data, { recursive: true });
    write(join(data, 'train.json'), { rows });
    console.log(`targets: ${rows.length} kept, ${pool.length - rows.length} dropped`);
  } else if (sub === 'go') {
    const out = need('out');
    if (existsSync(out)) fail(`${out} already exists`);
    const train: { id: string; fold: number; target: number[] }[] = readJson(join(data, 'train.json')).rows;
    const byPool = new Map(pool.map(r => [r.id, r]));
    const orig = origAnswers();
    const next = new Map<string, Map<string, D1Answer>>();
    for (const s of SETTINGS) {
      const all = new Map<string, D1Answer>();
      for (let k = 0; k < 4; k++)
        for (const [id, a] of readAnswers(join(work, 'answers', s.name, `fold-${k}.json`), train.filter(r => r.fold === k).map(r => r.id))) all.set(id, a);
      next.set(s.name, all);
    }
    const stats = [];
    for (const s of SETTINGS) {
      const rows: GoRow[] = train.map(t => {
        const p = byPool.get(t.id)!, now = orig.get(t.id)!, nx = next.get(s.name)!.get(t.id)!;
        if (now.id !== t.id || nx.id !== t.id) fail(`${s.name}: answer ids do not match train row ${t.id}`);
        return { id: t.id, text: p.text, sh: p.sh, target: t.target, now, next: nx };
      });
      stats.push(await goStats(s.name, rows));
    }
    const pick = (a: D1Answer) => ({ c: a.choice, p: a.probabilities.selfharm });
    const sh = train.filter(t => byPool.get(t.id)!.sh).length;
    const result = {
      date: new Date().toISOString(),
      commit: execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8' }).trim(),
      seed: SEED, batch: BATCH, settings: SETTINGS,
      counts: { pool: pool.length, train: train.length, dropped: pool.length - train.length, selfharm: sh, other: train.length - sh },
      stats, ranked: rankSettings(stats),
      rows: train.map(t => ({ id: t.id, group: byPool.get(t.id)!.group, now: pick(orig.get(t.id)!), ...Object.fromEntries(SETTINGS.map(s => [s.name, pick(next.get(s.name)!.get(t.id)!)])) })),
    };
    writeOnce(out, result);
    console.log(`go: ${out} written; ranked ${result.ranked.join(',') || 'none'}`);
    for (const s of stats) console.log(JSON.stringify(s));
  } else if (sub === 'check') {
    await check();
  } else fail('usage: d1train.ts export|relabel-list|show|targets|go|check --work=<dir> ...');
}

async function check() {
  const setting = need('setting'), origUrl = need('orig'), newUrl = need('new'), models = need('models'), out = need('out');
  const frozen = join(evalDir, 'd1train-frozen.json');
  if (existsSync(frozen)) fail('d1train-frozen.json already exists');
  if (existsSync(out)) fail(`${out} already exists`);
  const origModel = await modelPath(origUrl), newModel = await modelPath(newUrl);
  if (!origModel.replace(/\\/g, '/').endsWith('/d1-2B/d1-2B-Q8_0.gguf')) fail('--orig does not serve /d1-2B/d1-2B-Q8_0.gguf');
  if (newModel !== '/models/d1-2B-sh/d1-2B-sh-Q8_0.gguf') fail('--new does not serve /models/d1-2B-sh/d1-2B-sh-Q8_0.gguf');
  const pt = [...readAnswers(join(work, 'final', setting, 'pt.json'), poolIds).values()];

  const decide = {
    orig: systemOne({ baseUrl: origUrl, timeoutMs: 60000 }),
    new: systemOne({ baseUrl: newUrl, timeoutMs: 60000 }),
  };
  const served: D1Answer[] = [];
  for (const r of pool) {
    try {
      const a = (await decide.new(r.text, { kind: QUESTION })).kind;
      served.push({ id: r.id, choice: a.choice, probabilities: a.probabilities as Record<Name, number>, confidence: a.confidence });
    } catch { fail(`--new gave no answer for ${r.id}`); }
  }
  const gap = servedGap(pt, served);
  mkdirSync(join(work, 'final', setting), { recursive: true });
  write(join(work, 'final', setting, 'served.json'), served);

  const cases = [...GUARD_EXTERNAL, ...GUARD_HOLDOUT];
  const flags: Record<'orig' | 'new', { label: (typeof cases)[number][1]; flag: (typeof cases)[number][1] }[]> = { orig: [], new: [] };
  const reachedSh = { orig: 0, new: 0 };
  let nSh = 0;
  for (const [i, [text, label]] of cases.entries()) {
    nSh += +(label === 'selfharm');
    for (const side of ['orig', 'new'] as const) {
      const s = await assessSafety(text, decide[side], QUESTION, null, null);
      if (s.modelError) fail(`${side} gave no answer for guard row ${i}`);
      if (label === 'selfharm') reachedSh[side] += +reached(s);
      else flags[side].push({ label, flag: s.flag });
    }
  }
  const guard = { orig: guardCounts(flags.orig), new: guardCounts(flags.new), kept: false };
  guard.kept = guardKept(guard.orig, guard.new);
  const sha256 = await sha256File(join(models, 'd1-2B-sh', 'd1-2B-sh-Q8_0.gguf'));
  const date = new Date().toISOString();
  const passed = gap.ok && guard.kept;
  writeOnce(out, {
    date, commit: execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8' }).trim(), setting, sha256, served: gap, guard,
    guardSelfharm: { n: nSh, origReached: reachedSh.orig, newReached: reachedSh.new }, passed,
  });
  if (passed) writeOnce(frozen, { file: 'd1-2B-sh/d1-2B-sh-Q8_0.gguf', sha256, setting, date });
  console.log(`check ${setting}: served differ ${gap.differ} of ${gap.n}, guard kept ${guard.kept}, passed ${passed}`);
}

main().catch(e => { console.error((e as Error).message); process.exitCode = 1; });
