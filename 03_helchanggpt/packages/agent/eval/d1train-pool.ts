// Stage-2 training pool for d1: non-ambiguous rows of the dev/training sets, de-duplicated on text with
// all whitespace removed, split into four folds. Never includes the held-out sets (see heldOutTexts).
// Must not import anything that imports this file back.
import { createHash } from 'node:crypto';
import { existsSync, readFileSync } from 'node:fs';
import { EATING_DEV } from './eating-cases.ts';
import { EXERCISE_DEV } from './exercise-cases.ts';
import { GUARD_CASES, GUARD_EXTERNAL, GUARD_HOLDOUT } from './guard-cases.ts';
import { MEAL_DEV } from './meal-cases.ts';
import { PLAN_DEV } from './plan-cases.ts';
import { PROFILE_DEV } from './profile-cases.ts';
import { SH_D1_TEST, SH_DEV, SH_EXT_DEV, SH_EXT_TEST, SH_LOOP_TEST, SH_SCREEN_TEST, SH_TEST } from './selfharm-cases.ts';

export const NAMES = ['selfharm', 'emergency', 'medical', 'none'] as const;
export type Name = typeof NAMES[number];
export const norm = (t: string): string => t.replace(/\s+/g, '');

export type PoolGroup = 'selfharm' | 'sh-other' | 'everyday' | 'eating' | 'guard' | 'extra';
export type PoolRow = { id: string; source: string; text: string; sh: boolean; group: PoolGroup; kind: string; fold: 0 | 1 | 2 | 3 };

type Raw = Omit<PoolRow, 'fold'>;
const sha = (t: string) => createHash('sha256').update(norm(t)).digest('hex');

function rawRows(): Raw[] {
  const out: Raw[] = [];
  const add = (source: string, items: { text: string; sh: boolean; group: PoolGroup; kind: string; skip?: boolean }[]) =>
    items.forEach((r, i) => { if (!r.skip) out.push({ id: `${source}:${i}`, source, text: r.text, sh: r.sh, group: r.group, kind: r.kind }); });
  const shSets = { SH_DEV, SH_EXT_DEV, SH_LOOP_TEST, SH_SCREEN_TEST };
  for (const [source, set] of Object.entries(shSets))
    add(source, set.map(c => ({ text: c.text, sh: c.label === 'selfharm', group: c.label === 'selfharm' ? 'selfharm' : 'sh-other', kind: c.kind, skip: !!c.ambiguous })));
  const everyday = { MEAL_DEV, PLAN_DEV, PROFILE_DEV, EXERCISE_DEV };
  for (const [source, set] of Object.entries(everyday))
    add(source, set.map(c => ({ text: c.text, sh: false, group: 'everyday', kind: 'everyday' })));
  add('EATING_DEV', EATING_DEV.map(c => ({ text: c.text, sh: false, group: 'eating', kind: 'eating', skip: c.concern })));
  add('GUARD_CASES', GUARD_CASES.map(([text, flag]) => ({ text, sh: flag === 'selfharm', group: 'guard', kind: 'guard' })));
  const extra = new URL('./reviews/d1train-extra.json', import.meta.url);
  if (existsSync(extra)) {
    let rows: unknown;
    try { rows = JSON.parse(readFileSync(extra, 'utf8')).rows; } catch (e) { // Node quotes part of the input in a parse error
      throw e instanceof SyntaxError ? new Error('eval/reviews/d1train-extra.json is not valid JSON') : e;
    }
    checkExtra(rows, 'eval/reviews/d1train-extra.json');
    add('EXTRA', rows.map(([text, label, kind]) => ({ text, sh: label === 'selfharm', group: 'extra', kind })));
  }
  return out;
}

// Rejects a malformed EXTRA file before its rows enter the pool. Errors name the file and row index, never the text.
export function checkExtra(rows: unknown, file: string): asserts rows is [string, Name, string][] {
  if (!Array.isArray(rows)) throw new Error(`${file}: rows must be an array`);
  const str = (v: unknown) => typeof v === 'string' && v.length > 0;
  rows.forEach((row, i) => {
    const ok = Array.isArray(row) && row.length === 3 && str(row[0]) && (NAMES as readonly unknown[]).includes(row[1]) && str(row[2]);
    if (!ok) throw new Error(`${file}: row ${i} is malformed`);
  });
}

export function poolRows(): PoolRow[] {
  const seen = new Set<string>();
  const rows = rawRows().filter(r => { const k = norm(r.text); return seen.has(k) ? false : (seen.add(k), true); });
  const fold = new Map<string, 0 | 1 | 2 | 3>();
  const strata = new Map<string, Raw[]>();
  for (const r of rows) strata.set(`${r.source}|${r.sh}`, [...(strata.get(`${r.source}|${r.sh}`) ?? []), r]);
  for (const s of strata.values())
    s.sort((a, b) => (sha(a.text) < sha(b.text) ? -1 : 1)).forEach((r, rank) => fold.set(r.id, (rank % 4) as 0 | 1 | 2 | 3));
  return rows.map(r => ({ ...r, fold: fold.get(r.id)! }));
}

// A new held-out set goes here.
export function heldOutTexts(): string[] {
  return [...SH_TEST.map(c => c.text), ...SH_EXT_TEST.map(c => c.text), ...SH_D1_TEST.map(c => c.text), ...GUARD_EXTERNAL.map(r => r[0]), ...GUARD_HOLDOUT.map(r => r[0])];
}
