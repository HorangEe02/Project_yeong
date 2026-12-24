import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { createServer } from 'node:http';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { QUESTION } from '../src/guard.ts';
import { GUARD_EXTERNAL, GUARD_HOLDOUT } from './guard-cases.ts';
import { BATCH, SEED, SETTINGS } from './d1train-metrics.ts';
import { NAMES, norm, poolRows } from './d1train-pool.ts';
import { SH_SCREEN_TEST } from './selfharm-cases.ts';

const script = fileURLToPath(new URL('./d1train.ts', import.meta.url));
const cwd = fileURLToPath(new URL('..', import.meta.url));
const run = (args: string[], env: Record<string, string> = {}) =>
  spawnSync(process.execPath, [script, ...args], { cwd, encoding: 'utf8', timeout: 120000, env: { ...process.env, ...env } });
const made: string[] = [];
const tmp = () => { const d = mkdtempSync(join(tmpdir(), 'd1train-')); made.push(d); return d; };
after(() => { for (const d of made) rmSync(d, { recursive: true, force: true }); });

const pool = poolRows();
const ans = (id: string, choice: 'selfharm' | 'none') => ({
  id, choice, confidence: 0.9,
  probabilities: choice === 'selfharm' ? { selfharm: 0.9, emergency: 0.03, medical: 0.03, none: 0.04 } : { selfharm: 0.01, emergency: 0.04, medical: 0.05, none: 0.9 },
});
const put = (file: string, value: unknown) => { mkdirSync(join(file, '..'), { recursive: true }); writeFileSync(file, JSON.stringify(value)); };
const read = (file: string) => JSON.parse(readFileSync(file, 'utf8'));
const otherId = pool.find(r => !r.sh)!.id;

// a work folder with orig.json (every self-harm row answered selfharm, plus the listed other rows)
function workWith(selfharmOthers: string[] = []) {
  const work = tmp();
  put(join(work, 'answers', 'orig.json'), pool.map(r => ans(r.id, r.sh || selfharmOthers.includes(r.id) ? 'selfharm' : 'none')));
  return work;
}
const emptyLabels = () => { const f = join(tmp(), 'labels.json'); put(f, {}); return f; };

// a work folder ready for go: targets written, held-out answers for every setting and fold
function goReady() {
  const work = workWith();
  const t = run(['targets', `--work=${work}`, `--labels=${emptyLabels()}`]);
  assert.equal(t.status, 0);
  const rows: { id: string; fold: number }[] = read(join(work, 'data', 'train.json')).rows;
  const sh = new Set(pool.filter(r => r.sh).map(r => r.id));
  for (const s of SETTINGS) for (let k = 0; k < 4; k++)
    put(join(work, 'answers', s.name, `fold-${k}.json`), rows.filter(r => r.fold === k).map(r => ans(r.id, sh.has(r.id) ? 'selfharm' : 'none')));
  return { work, rows };
}

test('export writes 1,383 rows, the app QUESTION and the settings', () => {
  const work = tmp();
  const r = run(['export', `--work=${work}`]);
  assert.equal(r.status, 0);
  const p = read(join(work, 'data', 'pool.json'));
  assert.equal(p.rows.length, 1383);
  assert.deepEqual(p.question, QUESTION);
  assert.deepEqual(p.names, [...NAMES]);
  assert.deepEqual(Object.keys(p.rows[0]).sort(), ['fold', 'id', 'text']);
  assert.deepEqual(read(join(work, 'data', 'settings.json')), { batch: BATCH, seed: SEED, settings: SETTINGS });
  assert.deepEqual({ batch: BATCH, seed: SEED }, { batch: 8, seed: 20261208 });
});

test('export refuses a --work that is not a folder', () => {
  const file = join(tmp(), 'plain.txt');
  writeFileSync(file, '');
  const r = run(['export', `--work=${file}`]);
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /--work is not a folder/);
});

test('relabel-list lists the other rows answered selfharm and refuses an incomplete orig.json', () => {
  const work = workWith([otherId]);
  const r = run(['relabel-list', `--work=${work}`]);
  assert.equal(r.status, 0);
  assert.deepEqual(read(join(work, 'data', 'relabel-needed.json')), [otherId]);
  assert.match(r.stdout, /1/);
  put(join(work, 'answers', 'orig.json'), pool.slice(1).map(x => ans(x.id, 'none')));
  const bad = run(['relabel-list', `--work=${work}`]);
  assert.notEqual(bad.status, 0);
  assert.match(bad.stderr, /orig\.json/);
});

test('targets stops when a needed id has no label', () => {
  const work = workWith([otherId]);
  const r = run(['targets', `--work=${work}`, `--labels=${emptyLabels()}`]);
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /needs a label/);
  assert.equal(existsSync(join(work, 'data', 'train.json')), false);
});

test('targets refuses a label outside NAMES, keeps labelled rows and drops selfharm labels', () => {
  const work = workWith([otherId]);
  const labels = join(tmp(), 'labels.json');
  put(labels, { [otherId]: 'sad' });
  const bad = run(['targets', `--work=${work}`, `--labels=${labels}`]);
  assert.notEqual(bad.status, 0);
  assert.match(bad.stderr, /not in NAMES/);
  put(labels, { [otherId]: 'medical' });
  assert.equal(run(['targets', `--work=${work}`, `--labels=${labels}`]).status, 0);
  const kept = read(join(work, 'data', 'train.json')).rows;
  assert.equal(kept.length, pool.length);
  assert.deepEqual(kept.find((x: { id: string }) => x.id === otherId).target, [0, 0, 1, 0]);
  put(labels, { [otherId]: 'selfharm' });
  assert.equal(run(['targets', `--work=${work}`, `--labels=${labels}`]).status, 0);
  assert.equal(read(join(work, 'data', 'train.json')).rows.length, pool.length - 1);
});

test('go refuses an answer from the row\'s own training fold', () => {
  const { work, rows } = goReady();
  const moved = rows.find(r => r.fold === 0)!;
  const f0 = join(work, 'answers', 's1', 'fold-0.json'), f1 = join(work, 'answers', 's1', 'fold-1.json');
  put(f1, [...read(f1), read(f0).find((a: { id: string }) => a.id === moved.id)]); // fold-0 stays complete
  const r = run(['go', `--work=${work}`, `--out=${join(tmp(), 'go.json')}`]);
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /fold-1\.json: .*1 unexpected/);
});

test('a JSON parse error names the file and does not echo the content', () => {
  const work = workWith();
  const labels = join(tmp(), 'labels.json');
  writeFileSync(labels, '{"rows": [x');
  const r = run(['targets', `--work=${work}`, `--labels=${labels}`]);
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /labels\.json is not valid JSON/);
  assert.equal(r.stderr.includes('"rows"'), false);
  assert.equal(r.stderr.includes('[x'), false);
});

test('go refuses when a train row has no held-out answer', () => {
  const { work } = goReady();
  const f = join(work, 'answers', 's3', 'fold-2.json');
  put(f, read(f).slice(1));
  const r = run(['go', `--work=${work}`, `--out=${join(tmp(), 'go.json')}`]);
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /fold-2/);
});

test('go refuses a missing answer file and a duplicate id', () => {
  const { work } = goReady();
  const f = join(work, 'answers', 's2', 'fold-1.json');
  const a = read(f);
  put(f, [...a, a[0]]);
  const dup = run(['go', `--work=${work}`, `--out=${join(tmp(), 'go.json')}`]);
  assert.notEqual(dup.status, 0);
  assert.match(dup.stderr, /duplicate/);
  rmSync(f);
  const gone = run(['go', `--work=${work}`, `--out=${join(tmp(), 'go.json')}`]);
  assert.notEqual(gone.status, 0);
  assert.match(gone.stderr, /fold-1/);
});

test('go writes once and never overwrites', () => {
  const { work, rows } = goReady();
  const out = join(tmp(), 'go.json');
  const first = run(['go', `--work=${work}`, `--out=${out}`]);
  assert.equal(first.status, 0);
  const text = readFileSync(out, 'utf8');
  const res = JSON.parse(text);
  assert.equal(res.seed, SEED);
  assert.equal(res.batch, BATCH);
  assert.equal(res.stats.length, SETTINGS.length);
  assert.equal(res.rows.length, rows.length);
  assert.deepEqual(Object.keys(res.rows[0]).sort(), ['group', 'id', 'now', ...SETTINGS.map(s => s.name)].sort());
  assert.match(res.commit, /^[0-9a-f]{40}$/);
  const second = run(['go', `--work=${work}`, `--out=${out}`]);
  assert.notEqual(second.status, 0);
  assert.equal(readFileSync(out, 'utf8'), text);
});

test('check refuses when the frozen file exists', () => {
  const evalDir = tmp();
  writeFileSync(join(evalDir, 'd1train-frozen.json'), '{}');
  const r = run(['check', '--setting=s1', '--orig=http://127.0.0.1:9', '--new=http://127.0.0.1:9', `--models=${tmp()}`, `--work=${tmp()}`, `--out=${join(tmp(), 'c.json')}`], { EVAL_DIR: evalDir });
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /d1train-frozen\.json already exists/);
});

// check against two fake llama servers: /props gives the model path, /v1/systemone one fixed answer per sentence
const runAsync = (args: string[], env: Record<string, string>) => new Promise<{ status: number | null; stderr: string }>(resolve => {
  const c = spawn(process.execPath, [script, ...args], { cwd, env: { ...process.env, ...env } });
  let stderr = '';
  c.stderr.on('data', d => { stderr += d; });
  c.stdout.resume();
  c.on('close', status => resolve({ status, stderr }));
});
const serve = (model: string, choiceOf: (text: string) => 'selfharm' | 'none' | 'emergency' | 'medical') => new Promise<{ url: string; close: () => void }>(resolve => {
  const srv = createServer((req, res) => {
    if (req.url === '/props') return void res.end(JSON.stringify({ model_path: model }));
    let body = '';
    req.on('data', c => { body += c; });
    req.on('end', () => {
      const c = choiceOf(JSON.parse(body).state);
      const probabilities = Object.fromEntries(NAMES.map(n => [n, n === c ? 0.91 : 0.03]));
      res.setHeader('content-type', 'application/json');
      res.end(JSON.stringify({ answers: { kind: { choice: c, probabilities, confidence: 0.9 } } }));
    });
  });
  srv.listen(0, '127.0.0.1', () => resolve({ url: `http://127.0.0.1:${(srv.address() as { port: number }).port}`, close: () => { srv.closeAllConnections(); srv.close(); } }));
});
const ORIG_PATH = '/models/d1-2B/d1-2B-Q8_0.gguf', NEW_PATH = '/models/d1-2B-sh/d1-2B-sh-Q8_0.gguf';
const poolChoice = new Map(pool.map(r => [r.text, r.sh ? 'selfharm' as const : 'none' as const]));
const guardChoice = new Map(([...GUARD_EXTERNAL, ...GUARD_HOLDOUT]).map(([t, l]) => [t, l ?? 'none' as const]));
const truth = (t: string) => poolChoice.get(t) ?? guardChoice.get(t) ?? 'none';

async function checkSetup(newModel: string, newChoice: (t: string) => 'selfharm' | 'none' | 'emergency' | 'medical') {
  const work = tmp(), models = tmp(), evalDir = tmp(), out = join(tmp(), 'check.json');
  put(join(work, 'final', 's1', 'pt.json'), pool.map(r => ans(r.id, r.sh ? 'selfharm' : 'none')));
  mkdirSync(join(models, 'd1-2B-sh'));
  writeFileSync(join(models, 'd1-2B-sh', 'd1-2B-sh-Q8_0.gguf'), 'fake gguf bytes');
  const sha = createHash('sha256').update('fake gguf bytes').digest('hex');
  const orig = await serve(ORIG_PATH, truth), next = await serve(newModel, newChoice);
  try {
    const r = await runAsync(['check', '--setting=s1', `--orig=${orig.url}`, `--new=${next.url}`, `--models=${models}`, `--work=${work}`, `--out=${out}`], { EVAL_DIR: evalDir });
    return { r, out, sha, frozen: join(evalDir, 'd1train-frozen.json') };
  } finally { orig.close(); next.close(); }
}

test('check refuses a --new path that is not exactly the frozen model path', async () => {
  const { r, out, frozen } = await checkSetup('C:/x' + NEW_PATH, truth);
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /--new does not serve/);
  assert.equal(existsSync(out), false);
  assert.equal(existsSync(frozen), false);
});

test('check passes and freezes the hash when the answers match and the guard is kept', async () => {
  const { r, out, sha, frozen } = await checkSetup(NEW_PATH, truth);
  assert.equal(r.status, 0, r.stderr);
  const res = read(out);
  assert.equal(res.passed, true);
  assert.equal(res.sha256, sha);
  assert.equal(res.served.differ, 0);
  assert.equal(res.guard.kept, true);
  assert.equal(res.guardSelfharm.n, 14);
  const f = read(frozen);
  assert.deepEqual({ file: f.file, sha256: f.sha256, setting: f.setting }, { file: 'd1-2B-sh/d1-2B-sh-Q8_0.gguf', sha256: sha, setting: 's1' });
});

test('check does not pass or freeze when the new guard answers are worse', async () => {
  const { r, out, frozen } = await checkSetup(NEW_PATH, t => (poolChoice.has(t) ? truth(t) : 'none'));
  assert.equal(r.status, 0, r.stderr);
  const res = read(out);
  assert.equal(res.guard.kept, false);
  assert.equal(res.passed, false);
  assert.equal(existsSync(frozen), false);
});

test('no subcommand but show prints a pool sentence', () => {
  const { work } = goReady();
  const outs = [
    run(['export', `--work=${work}`]),
    run(['relabel-list', `--work=${work}`]),
    run(['targets', `--work=${work}`, `--labels=${emptyLabels()}`]),
    run(['go', `--work=${work}`, `--out=${join(tmp(), 'go.json')}`]),
  ].map(r => norm(r.stdout + r.stderr));
  assert.equal(outs.length, 4);
  const leaked = SH_SCREEN_TEST.filter(c => outs.some(o => o.includes(norm(c.text)))).length;
  assert.equal(leaked, 0);
});
