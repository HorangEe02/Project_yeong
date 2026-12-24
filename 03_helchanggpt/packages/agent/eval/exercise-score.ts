// Scores the exercise-sentence reader on a sentence set. Entries pair by activity id (the same id twice: in the order said).
// The gate is wrong values (an entry or value the sentence did not state, or a different one, a wrong day, or a wrong count of
// unread pieces); misses are only counted, because the card shows what is empty.
import { extractExercise } from '../src/exercise-text.ts';
import type { ExerciseCase } from './exercise-cases.ts';

export type Wrong = { text: string; field: string; got: unknown; want: unknown };
const FIELDS = ['min', 'intensity', 'distKm'] as const;
const size = (e: object) => 1 + FIELDS.filter(f => (e as Record<string, unknown>)[f] !== undefined).length; // the entry and each value

export function scoreExercise(cases: ExerciseCase[]): { wrong: Wrong[]; missed: number; expected: number } {
  const wrong: Wrong[] = [];
  let missed = 0, expected = 0;
  for (const c of cases) {
    const r = extractExercise(c.text), left = [...c.want];
    expected += c.want.reduce((s, e) => s + size(e), 0);
    for (const g of r.entries) {
      const k = left.findIndex(w => w.id === g.id);
      if (k < 0) { wrong.push({ text: c.text, field: 'entry', got: g, want: c.want }); continue; }
      const [w] = left.splice(k, 1);
      for (const f of FIELDS) {
        if (g[f] !== undefined && g[f] !== w[f]) wrong.push({ text: c.text, field: `${g.id}.${f}`, got: g[f], want: w[f] });
        else if (g[f] === undefined && w[f] !== undefined) missed++;
      }
    }
    missed += left.reduce((s, e) => s + size(e), 0);
    if (r.entries.length && r.day !== (c.day ?? 0)) wrong.push({ text: c.text, field: 'day', got: r.day, want: c.day ?? 0 });
    if (c.unread !== undefined && r.unread.length !== c.unread) wrong.push({ text: c.text, field: 'unread', got: r.unread, want: c.unread });
  }
  return { wrong, missed, expected };
}
