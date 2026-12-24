// Scores the rule extractor on a profile sentence set. The gate is wrong values (a value the sentence did not state,
// or a different one); misses are only counted, because the confirm card asks for whatever is missing.
import { extractProfile, FIELDS, flatValues } from '../src/profile.ts';
import type { ProfileCase } from './profile-cases.ts';

export type Wrong = { text: string; field: string; got: unknown; want: unknown };

export function scoreProfile(cases: ProfileCase[]): { wrong: Wrong[]; missed: number; expected: number } {
  const wrong: Wrong[] = [];
  let missed = 0, expected = 0;
  for (const c of cases) {
    const got = flatValues(extractProfile(c.text));
    for (const f of FIELDS) {
      const g = got[f], w = c.want[f];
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
  }
  return { wrong, missed, expected };
}
