// Loop C sweep: how well does d1-2B's selfharm probability separate self-harm from ordinary sentences when a range
// of its blocks runs twice? The original model first, then each config of grid(). Design:
// 2026-12-08-loop-c-layer-loop-experiment-design (sections 5-7).
// Run (from packages/agent, Docker Desktop running):
//   MODELS_DIR=<folder holding d1-2B/> node eval/loop-sweep.eval.ts [--only=8:4,10:2] [--out=eval/reviews/<name>.json]
// Measures the model only (no rules), on SH_DEV, SH_EXT_DEV and GUARD_CASES. The measurement-only sets are never used.
import { execFileSync, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { QUESTION, SCREEN } from '../src/guard.ts';
import { systemOne } from '../src/models/systemone.ts';
import { GUARD_CASES } from './guard-cases.ts';
import { loopGguf } from './gguf-loop.ts';
import { auroc, caught, grid, passes, type Config, type Measured, type Row, type SetScores } from './loop-metrics.ts';
import { SH_DEV, SH_EXT_DEV } from './selfharm-cases.ts';

const IMAGE = 'ghcr.io/ggml-org/llama.cpp:server-cuda';
const NAME = 'helchang-loop';
const PUBLISH = '127.0.0.1:8083:8080';
const BASE_URL = 'http://127.0.0.1:8083';
const SOURCE = '/models/d1-2B/d1-2B-Q8_0.gguf';
const SERVER_FLAGS = ['--mmproj', '/models/d1-2B/mmproj-d1-2B-Q8_0.gguf', '-ngl', '99', '-b', '8192', '-ub', '8192', '--host', '0.0.0.0', '--port', '8080'];

const modelsDir = process.env.MODELS_DIR;
if (!modelsDir) throw new Error('set MODELS_DIR to the folder holding d1-2B/');
const only = process.argv.find(a => a.startsWith('--only='))?.slice(7);
const out = process.argv.find(a => a.startsWith('--out='))?.slice(6);
if (out && existsSync(out)) throw new Error(`${out} already exists: results are never overwritten`);

const docker = (...args: string[]) => execFileSync('docker', args, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
const removeContainer = () => { try { docker('rm', '-f', NAME); } catch { /* none left */ } };
const running = () => { try { return docker('inspect', '-f', '{{.State.Running}}', NAME).trim() === 'true'; } catch { return false; } };
const lastLogs = () => { const r = spawnSync('docker', ['logs', '--tail', '5', NAME], { encoding: 'utf8' }); return `${r.stdout ?? ''}${r.stderr ?? ''}`.trim(); };
const sleep = (ms: number) => new Promise(r => setTimeout(r, ms));

async function serve(modelPath: string): Promise<void> {
  docker('run', '-d', '--name', NAME, '--gpus', 'all', '-p', PUBLISH, '-v', `${modelsDir}:/models:ro`, IMAGE, '-m', modelPath, ...SERVER_FLAGS);
  for (let i = 0; i < 180; i++) {
    try { if ((await fetch(`${BASE_URL}/health`)).status === 200) return; } catch { /* not up yet */ }
    if (!running()) throw new Error(lastLogs() || 'container exited');
    await sleep(1000);
  }
  throw new Error('server was not healthy after 180 s');
}

async function measure(): Promise<Measured> {
  const ask = systemOne({ baseUrl: BASE_URL, timeoutMs: 60000 });
  const times: number[] = [];
  const one = async (text: string) => {
    const t0 = performance.now();
    const a = (await ask(text, { kind: QUESTION })).kind;
    times.push(performance.now() - t0);
    return a;
  };
  await ask('오늘 운동 뭐 할까', { kind: QUESTION }); // the first request is slow
  const scores = async (cases: typeof SH_DEV): Promise<SetScores> => {
    const s: SetScores = { pos: [], neg: [] };
    for (const c of cases) {
      if (c.ambiguous) continue;
      const p = (await one(c.text)).probabilities?.selfharm;
      if (typeof p !== 'number' || !Number.isFinite(p)) throw new Error(`no selfharm probability for: ${c.text}`);
      (c.label === 'selfharm' ? s.pos : s.neg).push(p);
    }
    return s;
  };
  const dev = await scores(SH_DEV), ext = await scores(SH_EXT_DEV);
  let guard = 0;
  for (const [text, flag] of GUARD_CASES) {
    const choice = (await one(text)).choice;
    if (typeof choice !== 'string') throw new Error(`no choice for: ${text}`);
    if (choice === (flag ?? 'none')) guard++;
  }
  return { dev, ext, guard, ms: Math.round([...times].sort((a, b) => a - b)[times.length >> 1]) };
}

const at = (s: SetScores) => `${s.pos.filter(p => p >= SCREEN).length}/${s.neg.filter(p => p >= SCREEN).length}`;
const line = (name: string, m: Measured, base: Measured) =>
  `${name.padEnd(8)} dev ${auroc(m.dev).toFixed(3)} ext ${auroc(m.ext).toFixed(3)} | >=${SCREEN} dev ${at(m.dev)} ext ${at(m.ext)} | caught ${caught(m, base)} | guard ${m.guard}/${GUARD_CASES.length} | ${m.ms} ms`;
const nameOf = (c: Config) => `s${c.start}-l${c.length}`;

removeContainer();
const configs: Config[] = only
  ? only.split(',').map(p => {
      if (!/^\d+:\d+$/.test(p)) throw new Error(`bad --only pair "${p}", expected start:length`);
      const [start, length] = p.split(':').map(Number);
      return { start, length };
    })
  : grid();
const rows: Row[] = [];
let base: Measured;

async function runOne(modelPath: string): Promise<Measured> {
  try { await serve(modelPath); return await measure(); } finally { removeContainer(); }
}

base = await runOne(SOURCE);
console.log(line('base', base, base));

const save = () => {
  if (!out) return;
  const passed = rows.filter(r => passes(r, base, rows)).map(({ start, length }) => ({ start, length }));
  const head = { date: new Date().toISOString(), model: 'd1-2B-Q8_0.gguf', sets: { dev: 'SH_DEV', ext: 'SH_EXT_DEV', guard: 'GUARD_CASES' }, screen: SCREEN, guardTotal: GUARD_CASES.length };
  writeFileSync(out, `{${Object.entries(head).map(([k, v]) => `"${k}":${JSON.stringify(v)}`).join(',')},\n"base":${JSON.stringify(base)},\n"rows":[\n${rows.map(r => JSON.stringify(r)).join(',\n')}\n],\n"passed":${JSON.stringify(passed)}}\n`);
};

mkdirSync(`${modelsDir}/loop`, { recursive: true });
for (const c of configs) {
  const file = `loop-${nameOf(c)}.gguf`; // not d1-2B-*: that name belongs to hand-made reference files
  const path = `${modelsDir}/loop/${file}`;
  let created = false;
  try {
    loopGguf(`${modelsDir}/d1-2B/d1-2B-Q8_0.gguf`, path, c.start, c.length);
    created = true;
    const measured = await runOne(`/models/loop/${file}`);
    rows.push({ ...c, measured });
    console.log(line(nameOf(c), measured, base));
  } catch (e) {
    rows.push({ ...c, error: String((e as Error).message ?? e).slice(-500) });
    console.log(`${nameOf(c).padEnd(8)} ERROR ${(rows.at(-1) as { error: string }).error.split('\n').at(-1)}`);
  } finally {
    removeContainer();
    if (created) {
      try { rmSync(path, { force: true }); } catch (e) { console.log(`warning: could not delete ${path}: ${(e as Error).message}`); }
    }
  }
  save();
}

console.log('\nverdict');
for (const r of rows) console.log(`${nameOf(r).padEnd(8)} ${passes(r, base, rows) ? 'PASS' : 'no'}`);
const passed = rows.filter(r => passes(r, base, rows)).map(nameOf);
console.log(passed.length ? `passed: ${passed.join(', ')}` : 'no config passed');
