import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const script = fileURLToPath(new URL('./screen-low.eval.ts', import.meta.url));
const run = (...args: string[]) => spawnSync(process.execPath, [script, '--d1=http://127.0.0.1:9', ...args], { encoding: 'utf8', timeout: 20000 });

test('screen-low.eval refuses a wrong --set and an existing --out before it contacts a server', () => {
  const bad = run('--set=test');
  assert.notEqual(bad.status, 0);
  assert.match(bad.stderr, /--set must be/);
  const taken = join(mkdtempSync(join(tmpdir(), 'screen-low-')), 'out.json');
  writeFileSync(taken, '{}');
  const exists = run('--set=dev', `--out=${taken}`);
  assert.notEqual(exists.status, 0);
  assert.match(exists.stderr, /already exists/);
});

test('screen-low.eval rehearsal mode needs --low from the candidates and a fresh --out', () => {
  const dir = mkdtempSync(join(tmpdir(), 'screen-low-'));
  for (const [args, message] of [
    [['--set=rehearsal', `--out=${join(dir, 'a.json')}`], /--low/],
    [['--set=rehearsal', '--low=0.07', `--out=${join(dir, 'a.json')}`], /--low/],
    [['--set=rehearsal', '--low=0.05'], /--out/],
  ] as const) {
    const r = run(...args);
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, message);
  }
  const taken = join(dir, 'taken.json');
  writeFileSync(taken, '{}');
  const r = run('--set=rehearsal', '--low=0.05', `--out=${taken}`);
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /already exists/);
});

test('screen-low.eval refuses the spent blind set before it checks anything else', () => {
  const r = run('--set=blind', '--low=0.05', `--out=${join(mkdtempSync(join(tmpdir(), 'screen-low-')), 'a.json')}`);
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /SH_SCREEN_TEST was measured on 2026-12-08 .*the set is spent/);
});
