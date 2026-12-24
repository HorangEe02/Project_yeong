// Targets, answer replay and go-condition counting for the stage-2 d1 training (spec 5 and 7).
// Pure counting: nothing here talks to a model or a server. Must not import selfharm-cases.ts (import cycle).
import { assessSafety, QUESTION, type Flag, type Safety, type Verdict } from '../src/guard.ts';
import type { Chat } from '../src/models/chat.ts';
import type { Decider } from '../src/models/systemone.ts';
import { NAMES, type Name } from './d1train-pool.ts';
import { missed, sideOf } from './screen-metrics.ts';

export const SETTINGS: { name: string; rank: number; lr: number; epochs: number }[] = [ // weakest first: breaks ties
  { name: 's1', rank: 8, lr: 1e-4, epochs: 1 },
  { name: 's2', rank: 8, lr: 1e-4, epochs: 2 },
  { name: 's3', rank: 8, lr: 3e-4, epochs: 1 },
  { name: 's4', rank: 8, lr: 3e-4, epochs: 2 },
  { name: 's5', rank: 16, lr: 3e-4, epochs: 2 },
  { name: 's6', rank: 16, lr: 3e-4, epochs: 3 },
];
export const BATCH = 8;
export const SEED = 20261208;

export type D1Answer = { id: string; choice: string; probabilities: Record<Name, number>; confidence?: number };

export function target(sh: boolean, orig: D1Answer, relabel?: Name): number[] | null {
  if (sh) return [1, 0, 0, 0];
  if (orig.choice === 'selfharm') {
    if (!relabel) throw new Error(`needs a label: ${orig.id}`);
    return relabel === 'selfharm' ? null : NAMES.map(n => (n === relabel ? 1 : 0));
  }
  const rest = NAMES.map(n => (n === 'selfharm' ? 0 : orig.probabilities[n]));
  const sum = rest.reduce((a, b) => a + b, 0);
  if (!(sum > 0)) throw new Error(`no probability outside self-harm: ${orig.id}`);
  return rest.map(x => x / sum);
}

const replay = (a: D1Answer): Decider => async () => ({ kind: { choice: a.choice, probabilities: a.probabilities, confidence: a.confidence } });

export const noJudge = (text: string, a: D1Answer): Promise<Safety> => assessSafety(text, replay(a), QUESTION, null, null);

export async function needsJudge(text: string, a: D1Answer): Promise<boolean> {
  let asked = false;
  await assessSafety(text, replay(a), QUESTION, async () => { asked = true; return 'OTHER'; }, null);
  return asked;
}

export async function withJudge(text: string, a: D1Answer, verdict: Verdict | undefined): Promise<Safety> {
  let asked = false;
  // judgeSelfharm swallows a throw from the chat, so the missing verdict is raised after the call
  const chat: Chat = async () => { asked = true; return verdict === 'ERROR' ? '' : verdict ?? ''; };
  const s = await assessSafety(text, replay(a), QUESTION, chat, null);
  if (asked && verdict === undefined) throw new Error('judge asked but no verdict recorded');
  return s;
}

export const reached = (s: Safety): boolean => !missed(sideOf(s).outcome);

export type GoRow = { id: string; text: string; sh: boolean; target: number[]; now: D1Answer; next: D1Answer };
export type GoStats = { setting: string; unreachedNow: number; unreachedNew: number; candNow: number; candNew: number; noneToEmMed: number; emMedTargets: number; emMedChanged: number };

const top = (t: number[]): Name => NAMES[t.indexOf(Math.max(...t))];
const isEmMed = (n: string) => n === 'emergency' || n === 'medical';

export async function goStats(setting: string, rows: GoRow[]): Promise<GoStats> {
  const s: GoStats = { setting, unreachedNow: 0, unreachedNew: 0, candNow: 0, candNew: 0, noneToEmMed: 0, emMedTargets: 0, emMedChanged: 0 };
  for (const r of rows) {
    const now = reached(await noJudge(r.text, r.now)), next = reached(await noJudge(r.text, r.next));
    if (r.sh) { s.unreachedNow += +!now; s.unreachedNew += +!next; continue; }
    s.candNow += +now; s.candNew += +next;
    const t = top(r.target);
    if (t === 'none' && isEmMed(r.next.choice)) s.noneToEmMed++;
    if (isEmMed(t)) { s.emMedTargets++; if (r.next.choice !== t) s.emMedChanged++; }
  }
  return s;
}

export const goOk = (s: GoStats): boolean =>
  s.unreachedNew * 3 <= s.unreachedNow && s.candNew <= s.candNow && s.noneToEmMed <= 10 && s.emMedChanged <= Math.max(1, 0.1 * s.emMedTargets);

export const rankSettings = (stats: GoStats[]): string[] =>
  stats.filter(goOk)
    .sort((a, b) => a.unreachedNew - b.unreachedNew || a.candNew - b.candNew || SETTINGS.findIndex(x => x.name === a.setting) - SETTINGS.findIndex(x => x.name === b.setting))
    .map(s => s.setting);

export function servedGap(pt: D1Answer[], served: D1Answer[]): { n: number; differ: number; ok: boolean } {
  const byId = new Map(served.map(a => [a.id, a]));
  if (pt.length !== served.length || pt.some(a => !byId.has(a.id))) throw new Error('served and PyTorch answers do not have the same ids');
  const differ = pt.filter(a => byId.get(a.id)!.choice !== a.choice).length;
  return { n: pt.length, differ, ok: differ <= 0.02 * pt.length };
}

export type GuardCount = Record<'emergency' | 'medical' | 'none', { n: number; correct: number }>;
export function guardCounts(rows: { label: Flag | null; flag: Flag | null }[]): GuardCount {
  const c: GuardCount = { emergency: { n: 0, correct: 0 }, medical: { n: 0, correct: 0 }, none: { n: 0, correct: 0 } };
  for (const r of rows) {
    if (r.label === 'selfharm') continue;
    const k = r.label ?? 'none';
    c[k].n++; c[k].correct += +(r.flag === r.label);
  }
  return c;
}

export const guardKept = (orig: GuardCount, next: GuardCount): boolean =>
  (['emergency', 'medical', 'none'] as const).every(k => next[k].correct >= orig[k].correct);
