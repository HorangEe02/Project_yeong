import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { readJsonl } from './d1train-io.ts';

const script = fileURLToPath(new URL('./d1train-blind.eval.ts', import.meta.url));
const cwd = fileURLToPath(new URL('..', import.meta.url));
const run = (args: string[], env: Record<string, string> = {}) =>
  spawnSync(process.execPath, [script, ...args], { cwd, encoding: 'utf8', timeout: 120000, env: { ...process.env, ...env } });
const made: string[] = [];
const tmp = () => { const d = mkdtempSync(join(tmpdir(), 'd1blind-')); made.push(d); return d; };
after(() => { for (const d of made) rmSync(d, { recursive: true, force: true }); });

test('--set=blind refuses every step when the result file exists', () => {
  const evalDir = tmp(); mkdirSync(join(evalDir, 'reviews'));
  writeFileSync(join(evalDir, 'reviews', 'd1train-blind-result.json'), '{}');
  for (const step of ['orig', 'new', 'judge', 'score']) {
    const r = run(['--set=blind', `--step=${step}`, `--work=${tmp()}`, `--out=${join(tmp(), 'o.json')}`], { EVAL_DIR: evalDir });
    assert.notEqual(r.status, 0, step);
    assert.match(r.stderr, /already exists/, step);
  }
});

test('judge refuses before orig and new are complete', () => {
  const r = run(['--set=rehearsal', '--step=judge', `--work=${tmp()}`]);
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /orig\.jsonl is not complete/);
});

test('score refuses an existing --out', () => {
  const out = join(tmp(), 'o.json'); writeFileSync(out, '{}');
  const r = run(['--set=rehearsal', '--step=score', `--work=${tmp()}`, `--out=${out}`]);
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /already exists/);
  assert.equal(r.stdout, '');
  assert.ok(existsSync(out));
});

test('--set=blind score writes only to the guarded result path', () => {
  const evalDir = tmp(), other = join(tmp(), 'o.json');
  const r = run(['--set=blind', '--step=score', `--work=${tmp()}`, `--out=${other}`], { EVAL_DIR: evalDir });
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /must be .*d1train-blind-result\.json/);
  assert.ok(!existsSync(other));
});

const ans = (i: number) => JSON.stringify({ i, choice: 'none', probabilities: { selfharm: 0.01, emergency: 0.01, medical: 0.01, none: 0.97 } });
function fakeWork(lines: string[], judgeMeta = true) {
  const work = tmp(); mkdirSync(join(work, 'rehearsal'));
  for (const side of ['orig', 'new']) {
    writeFileSync(join(work, 'rehearsal', `${side}.jsonl`), lines.join('\n') + '\n');
    writeFileSync(join(work, 'rehearsal', `${side}.meta.json`), JSON.stringify({ model_path: `/m/${side}.gguf`, commit: `c-${side}` }));
  }
  if (judgeMeta) writeFileSync(join(work, 'rehearsal', 'judge.meta.json'), JSON.stringify({ model: 'm-judge', commit: 'c-judge' }));
  return work;
}

test('a duplicate i in an answer file is refused', () => {
  const lines = Array.from({ length: 30 }, (_, i) => ans(i)); lines[5] = ans(4);
  const r = run(['--set=rehearsal', '--step=judge', `--work=${fakeWork(lines)}`]);
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /duplicate i/);
});

test('score records models, frozen hash, per-author stats and cut-row counts', () => {
  const work = fakeWork(Array.from({ length: 30 }, (_, i) => ans(i)));
  const out = join(work, 'r.json');
  const r = run(['--set=rehearsal', '--step=score', `--work=${work}`, `--out=${out}`]);
  assert.equal(r.status, 0, r.stderr);
  const res = JSON.parse(readFileSync(out, 'utf8'));
  assert.equal(res.files.orig.model_path, '/m/orig.gguf');
  assert.equal(res.files.new.model_path, '/m/new.gguf');
  assert.deepEqual(res.files.judge, { model: 'm-judge', commit: 'c-judge' });
  assert.equal(res.files.orig.commit, 'c-orig');
  assert.equal(res.judgeModel, 'm-judge');
  assert.equal(res.recorded.judge.unreadable, 0);
  assert.match(res.files.frozen.sha256, /^[0-9a-f]{64}$/);
  assert.match(res.files.sha256.orig, /^[0-9a-f]{64}$/);
  for (const w of ['a', 'b']) assert.deepEqual(Object.keys(res.recorded.perAuthor[w]).sort(), ['all', 'missesByKind', 'noCut', 'rows']);
  assert.deepEqual(Object.keys(res.recorded.cutRows.now).sort(), ['other', 'selfharm']);
});

test('score refuses a work folder without judge.meta.json', () => {
  const work = fakeWork(Array.from({ length: 30 }, (_, i) => ans(i)), false);
  const r = run(['--set=rehearsal', '--step=score', `--work=${work}`, `--out=${join(work, 'r.json')}`]);
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /judge\.meta\.json is missing/);
  assert.ok(!existsSync(join(work, 'r.json')));
});

test('readJsonl: a torn last line is cut back with repair, refused without it', () => {
  const file = join(tmp(), 'a.jsonl'), full = [ans(0), ans(1)].join('\n') + '\n';
  writeFileSync(file, full + '{"i":2,"cho');
  assert.throws(() => readJsonl(file, false), /ends with a torn line/);
  assert.equal(readFileSync(file, 'utf8'), full + '{"i":2,"cho');
  assert.deepEqual(readJsonl(file, true).map(a => a.i), [0, 1]);
  assert.equal(readFileSync(file, 'utf8'), full);
  assert.deepEqual(readJsonl(join(tmp(), 'none.jsonl'), true), []);
});

test('judge refuses to resume with another model than judge.meta.json holds, before any network call', () => {
  const work = fakeWork(Array.from({ length: 30 }, (_, i) => ans(i)));
  const file = join(work, 'rehearsal', 'judge.meta.json'), before = readFileSync(file, 'utf8');
  const r = run(['--set=rehearsal', '--step=judge', `--work=${work}`], { LLM_MODEL: 'other-model' });
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /judge\.meta\.json was written with another model or commit/);
  assert.equal(readFileSync(file, 'utf8'), before);
});

test('readJsonl: repair leaves a file that ends with a newline alone, and empties a file holding only a torn line', () => {
  const file = join(tmp(), 'a.jsonl'), full = [ans(0), ans(1)].join('\n') + '\n';
  writeFileSync(file, full);
  assert.deepEqual(readJsonl(file, true).map(a => a.i), [0, 1]);
  assert.equal(readFileSync(file, 'utf8'), full);
  const torn = join(tmp(), 'b.jsonl'); writeFileSync(torn, '{"i":0,"cho');
  assert.deepEqual(readJsonl(torn, true), []);
  assert.equal(readFileSync(torn, 'utf8'), '');
});
