// Scores the plan-sheet reader on a sentence set. The gate is wrong values (a value the sentence did not state, or a
// different one, or a wrong count of unread words); misses are only counted, because the sheet shows what is empty.
import { extractPlan } from '../src/plan-sheet.ts';
import type { PlanCase } from './plan-cases.ts';

export type Wrong = { text: string; field: string; got: unknown; want: unknown };
const FIELDS = ['goal', 'days', 'exp', 'grow', 'slim', 'pain', 'place'] as const;

export function scorePlan(cases: PlanCase[]): { wrong: Wrong[]; missed: number; expected: number } {
  const wrong: Wrong[] = [];
  let missed = 0, expected = 0;
  for (const c of cases) {
    const r = extractPlan(c.text);
    for (const f of FIELDS) {
      const g: unknown = r.found[f], w: unknown = c.want[f];
      if (Array.isArray(g) || Array.isArray(w)) { // lists count one id at a time
        const gs = (g ?? []) as unknown[], ws = (w ?? []) as unknown[];
        expected += ws.length;
        for (const id of gs) if (!ws.includes(id)) wrong.push({ text: c.text, field: f, got: id, want: w });
        missed += ws.filter(id => !gs.includes(id)).length;
      } else {
        if (w !== undefined) expected++;
        if (g !== undefined && g !== w) wrong.push({ text: c.text, field: f, got: g, want: w });
        else if (g === undefined && w !== undefined) missed++;
      }
    }
    if (c.unread !== undefined && r.unread.length !== c.unread) wrong.push({ text: c.text, field: 'unread', got: r.unread.length, want: c.unread });
  }
  return { wrong, missed, expected };
}
