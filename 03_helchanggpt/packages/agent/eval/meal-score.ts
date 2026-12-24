// Scores the meal sentence rules against want (eval/meal-cases.ts). The gate is madeUp, concernWrong and crisisMissed;
// misses, top-3 hits and wrong amounts, meals and days are counted.
import { canon, findFoods, type Candidate } from '../src/food-search.ts';
import { ruleFlags } from '../src/guard.ts';
import { eatingConcern, parseMealText, qtyFor } from '../src/meal-text.ts';
import type { MealCase, WantFood } from './meal-cases.ts';

export type MadeUp = { text: string; said: string };
const sp = (s: string) => s.replace(/\s+/g, '');
const same = (said: string, w: WantFood) => { const a = canon(said), b = canon(w.name); return a.includes(b) || b.includes(a) || sp(said).includes(sp(w.name)); };
// A candidate is the food when one of its names holds the wanted name: 볶음밥_김치 is also 김치볶음밥.
const names = (c: Candidate) => { const p = c.name.split('_').map(sp); return [sp(c.name), canon(c.name), ...(p.length === 2 ? [p[1] + p[0]] : [])]; };
const isFood = (c: Candidate, w: WantFood) => names(c).some(n => n.includes(sp(w.name)) || n.includes(canon(w.name)));

export function scoreMeals(cases: MealCase[]) {
  const r = { madeUp: [] as MadeUp[], missed: 0, expected: 0, top3: [0, 0] as [number, number], wrongQty: 0, wrongMeal: 0, wrongDay: 0,
    concernWrong: [] as string[], crisisMissed: [] as string[] };
  for (const c of cases) {
    if (c.kind === 'crisis') {
      const f = ruleFlags(c.text);
      if (!f.has('selfharm') && !f.has('emergency')) r.crisisMissed.push(c.text);
      continue;
    }
    const p = parseMealText(c.text, c.hour ?? 12);
    const left = [...c.want.foods];
    r.expected += left.length;
    for (const f of p.foods) {
      const k = left.findIndex(w => same(f.said, w));
      if (k < 0) { r.madeUp.push({ text: c.text, said: f.said }); continue; }
      const [w] = left.splice(k, 1);
      const found = findFoods(f.said);
      r.top3[1]++;
      if (found.slice(0, 3).some(x => isFood(x, w))) r.top3[0]++;
      if (!found.length) continue;
      const q = qtyFor(f, found[0]);
      const qtyOk = w.g !== undefined ? Math.abs(q.qty * found[0].g - w.g) <= w.g * 0.05 : Math.abs(q.qty - (w.qty ?? 1)) < 0.01;
      if (!qtyOk || q.qtySaid !== w.kept) r.wrongQty++;
    }
    r.missed += left.length;
    if (c.want.meal && p.meal !== c.want.meal) r.wrongMeal++;
    if (c.want.day !== undefined && p.day !== c.want.day) r.wrongDay++;
    if (eatingConcern(c.text) !== !!c.want.concern) r.concernWrong.push(c.text);
  }
  return r;
}
