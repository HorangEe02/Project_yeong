// The meal planner (2026-12-06-meal-plan-allergy-design 5절): every meal still open today gets
// combinations of dish-table rows, filtered by the avoid sheet and the profile's conditions, then hard ceilings, then the kcal
// window, then a score. Every number on a card is sumFoods over DB ids and qty: what "이걸로 먹었어요" will log.
import core from '@helchang/core';
import { ALLERGENS, INGREDIENTS, SEARCHABLE, blockedBy, nameOnly } from './avoid.ts';
import { checkinActive, dayBudget, josa, NUTRI_KO, type Budget, type DayBudget, type Nutrient } from './day-budget.ts';
import { DISHES, type Dish, type Portion } from './dish-table.ts';
import { foodById, type Candidate } from './food-search.ts';
import { checkToday } from './meals.ts';
import type { AvoidSet, MealKey, UserData } from './state.ts';

export type Style = 'home' | 'out';
export type Option = { dishes: string[]; items: (Candidate & { qty: number })[]; kcal: number; protein: number;
  sodium: number; sugar: number; satFat: number; tips: string[]; notes: string[]; portion?: string }; // portion: the out variant's label, absent on the base row
export type Picks = Partial<Record<MealKey, { style?: Style; n?: number }>>;
export type PlanCard = { meal: MealKey; style: Style | null; n: number; count: number; option: Option | null; notes: string[] };
export type PlanView = { goal: number | null; checkin: boolean; showKcal: boolean; cards: PlanCard[]; past: MealKey[]; notes: string[] };
export const DEFAULT_STYLE: Record<'breakfast' | 'lunch' | 'dinner', Style> = { breakfast: 'home', lunch: 'out', dinner: 'home' };

const { sumFoods, addDays } = core.diet;
const CHRONIC: { id: string; label: string }[] = core.diet.CHRONIC;
const MEALS: MealKey[] = ['breakfast', 'lunch', 'dinner', 'snack'];
const EMPTY: AvoidSet = { allergens: [], dislikes: [], other: [] };
const RICE_Q = [0.5, 0.67, 1, 1.5], SOUP_Q = [0.5, 1], SET_Q = [1, 2]; // side and snack sets: 1-2 dishes × these
const K = ['kcal', 'protein', 'carb', 'sodium', 'sugar', 'satFat'] as const; // a combo's numbers, in this order (V below)
const NUTS: Nutrient[] = ['sodium', 'sugar', 'satFat']; // K[3..5]
const HARD: Record<string, Nutrient> = { htn: 'sodium', dm: 'sugar', lipid: 'satFat', liver: 'sugar' };
const BAN: Record<string, string[]> = { liver: ['alcohol'], gout: ['purine', 'alcohol'], pregnant: ['raw', 'alcohol'] };
const NOTHING = '고른 조건에 맞는 메뉴를 찾지 못했어요', OVER = '끼니 몫보다 조금 많아요', SHORT = '추천 음식으로는 끼니 몫을 채우기 어려워요';
const SULFITE = '아황산류는 말리거나 표백한 재료에 들 수 있어 재료 표로 걸러 낼 수 없어요'; // no dish-table word carries it

// Per-dish data, once: candidates by id, numbers per item list (items and each variant), spiciness, table index.
const FOOD = new Map<string, Candidate>();
const food = (id: string) => FOOD.get(id) ?? FOOD.set(id, foodById(id)!).get(id)!;
const VEC = new Map<Portion[], number[]>();
for (const d of DISHES) for (const items of [d.items, ...(d.variants ?? []).map(v => v.items)])
  VEC.set(items, K.map(k => items.reduce((s, p) => s + (food(p.id)[k] ?? 0) * p.qty, 0)));
// Spicy for penalties: the tag, or any ingredient the dictionary maps to 'spicy' (kimchi dishes are not all tagged).
const SPICY = new Set(DISHES.filter(d => d.tags.includes('spicy') || d.ingredients.some(w => INGREDIENTS[w]?.includes('spicy'))));
const IX = new Map(DISHES.map((d, i) => [d, i]));
const RICE_IDS = new Set(DISHES.filter(d => d.role === 'rice').flatMap(d => d.items.map(p => p.id))); // eaten every day: not a repeat
const ids = (d: Dish) => [d.items, ...(d.variants ?? []).map(v => v.items)].flat().map(p => p.id);

type Part = { d: Dish; items: Portion[]; q: number; v: number[]; label?: string };
type Group = { parts: Part[]; v: number[]; pen: number; main: number };

export function rankMeal(u: UserData, day: DayBudget, b: Budget, style: Style | null, today: string, max = 10): Option[] {
  const p = u.profile, chronic = p.chronic ?? [], avoid = u.avoid ?? EMPTY;
  const ban = new Set([...chronic.flatMap(c => BAN[c] ?? []), ...(p.pregnant ? BAN.pregnant : [])]);
  const eaten = new Set([today, addDays(today, -1)].flatMap(t => Object.values(u.days?.[t]?.meals ?? {}).flat())
    .map(f => f?.id).filter((id): id is string => !!id && !RICE_IDS.has(id)));
  const fried = (d: Dish) => d.tags.includes('fried');
  const PEN = new Map(DISHES.map(d => [d, (chronic.includes('lipid') && fried(d) ? 0.5 : 0)
    + (chronic.includes('gerd') ? (SPICY.has(d) ? 0.5 : 0) + (fried(d) ? 0.5 : 0) : 0)
    + (p.pregnant && d.tags.includes('caffeine') ? 0.5 : 0) + (ids(d).some(id => eaten.has(id)) ? 0.5 : 0)]));
  const ok = (role: Dish['role']) => DISHES.filter(d => d.role === role && !d.tags.some(t => ban.has(t)) && blockedBy(d, avoid) === null);
  const part = (d: Dish, items: Portion[], q: number, label?: string): Part => ({ d, items, q, v: VEC.get(items)!.map(x => x * q), label });
  const group = (parts: Part[]): Group => ({ parts, v: K.map((_, i) => parts.reduce((s, x) => s + x.v[i], 0)),
    pen: parts.reduce((s, x) => s + PEN.get(x.d)!, 0), main: parts.length ? IX.get(parts[0].d)! : -1 });
  const sets = (ds: Dish[]) => ds.flatMap((a, i) => SET_Q.flatMap(qa => [group([part(a, a.items, qa)]),
    ...ds.slice(i + 1).flatMap(z => SET_Q.map(qz => group([part(a, a.items, qa), part(z, z.items, qz)])))]));

  // V holds each combo's numbers (K order), P its dish penalties, M its main dish (table index).
  let n: number, V: Float64Array, P: Float64Array, M: Int32Array, partsOf: (c: number) => Part[];
  if (style === 'home') {
    // Rice is never enumerated on its own: per (soup, sides) only the kind × qty that best fits the target is kept.
    const rices = ok('rice').flatMap(d => RICE_Q.map(q => group([part(d, d.items, q)])));
    const soups = [...ok('soup').flatMap(d => SOUP_Q.map(q => group([part(d, d.items, q)]))), group([])];
    const sides = sets(ok('side')), ns = sides.length;
    n = rices.length ? soups.length * ns : 0;
    V = new Float64Array(n * 6); P = new Float64Array(n); M = new Int32Array(n);
    const R = new Uint8Array(n);
    for (let s = 0, c = 0; s < soups.length && n; s++) for (let t = 0; t < ns; t++, c++) {
      const so = soups[s], si = sides[t], k0 = so.v[0] + si.v[0];
      let r = 0, rk = Infinity;
      for (let j = 0; j < rices.length; j++) {
        const k = k0 + rices[j].v[0];
        const key = (k < b.lo ? 2e6 : k > b.hi ? 1e6 : 0) + Math.abs(k - b.target); // inside the window first, then above the floor
        if (key < rk) { rk = key; r = j; }
      }
      for (let i = 0; i < 6; i++) V[c * 6 + i] = so.v[i] + si.v[i] + rices[r].v[i];
      P[c] = so.pen + si.pen; M[c] = so.main >= 0 ? so.main : si.main; R[c] = r;
    }
    partsOf = c => [...rices[R[c]].parts, ...soups[Math.floor(c / ns)].parts, ...sides[c % ns].parts];
  } else {
    const G = style === 'out'
      ? ok('out').flatMap(d => [{ items: d.items, label: undefined }, ...(d.variants ?? [])].map(v => group([part(d, v.items, 1, v.label)])))
      : sets(ok('snack'));
    n = G.length; V = new Float64Array(n * 6); P = new Float64Array(n); M = new Int32Array(n);
    G.forEach((g, c) => { V.set(g.v, c * 6); P[c] = g.pen; M[c] = g.main; });
    partsOf = c => G[c].parts;
  }

  // Score, smaller is better: kcal off target, protein off target, dish penalties, what goes past the nutrients left, carbs for dm.
  const dm = chronic.includes('dm'), S = new Float64Array(n);
  for (let c = 0; c < n; c++) {
    const o = c * 6;
    let s = Math.abs(V[o] - b.target) / b.share + Math.abs(V[o + 1] - b.protein) / Math.max(b.protein, 1) + P[c];
    for (let i = 0; i < 3; i++) { const v = V[o + 3 + i], cap = b.ceil[NUTS[i]]; if (v > cap) s += (v - cap) / Math.max(cap, 1); }
    if (dm && V[o + 2] > b.carb) s += (V[o + 2] - b.carb) / Math.max(b.carb, 1);
    S[c] = s;
  }

  // Hard ceilings, one condition at a time: applied unless that would cost the kcal floor (then reported and ranked by the least of it);
  // when no combo reaches the floor anyway, there is no floor to protect and the ceiling applies.
  let idx = new Int32Array(n).map((_, c) => c);
  const failed: Nutrient[] = [], atFloor = (c: number) => V[c * 6] >= b.lo;
  for (const k of NUTS.filter(k => chronic.some(c => HARD[c] === k))) {
    const i = 3 + NUTS.indexOf(k), keep = idx.filter(c => V[c * 6 + i] <= b.ceil[k]);
    if (keep.length && (keep.some(atFloor) || !idx.some(atFloor))) idx = keep; else failed.push(k);
  }
  let tier = 0, sel = idx.filter(c => V[c * 6] >= b.lo && V[c * 6] <= b.hi);
  if (!sel.length) { tier = 1; sel = idx.filter(c => V[c * 6] >= b.lo); }
  if (!sel.length) { tier = 2; sel = idx; }
  const key = failed.length ? (c: number) => V[c * 6 + 3 + NUTS.indexOf(failed[0])]
    : tier === 1 ? (c: number) => Math.abs(V[c * 6] - b.target) : tier === 2 ? (c: number) => -V[c * 6] : (c: number) => S[c];
  const cmp = (x: number, y: number) => key(x) - key(y) || S[x] - S[y] || x - y; // ties: table order
  const best = new Map<number, number>(); // main dish → its best combo
  for (const c of sel) { const o = best.get(M[c]); if (o === undefined || cmp(c, o) < 0) best.set(M[c], c); }
  // OVER is left out under the check-in flag: to that person it reads as "eat less".
  const notes = [...failed.map(k => `남은 ${NUTRI_KO[k]}${josa(NUTRI_KO[k], '이가')} 적어 가장 적은 메뉴로 골랐어요`), ...(tier === 1 && !day.checkin ? [OVER] : tier === 2 ? [SHORT] : [])];
  return [...best.values()].sort(cmp).slice(0, max).map(c => option(partsOf(c), notes));
}

function option(parts: Part[], notes: string[]): Option {
  const items = parts.flatMap(p => p.items.map(x => ({ ...food(x.id), qty: x.qty * p.q })));
  const s = sumFoods(items);
  return { dishes: parts.map(p => p.d.name), items, kcal: s.kcal, protein: s.protein, sodium: s.sodium, sugar: s.sugar, satFat: s.satFat,
    tips: parts.flatMap(p => p.d.tips ?? []), notes: [...notes], ...(parts[0]?.label ? { portion: parts[0].label } : {}) };
}

export function planDay(u: UserData, today: string, hour: number, picks: Picks, now: number): PlanView {
  const checkin = checkinActive(u, now), day = dayBudget(u, today, hour, now);
  if (!day) return { goal: null, checkin, showKcal: true, cards: [], past: [], notes: ['프로필을 확인하면 추천해 드려요'] };
  const p = u.profile, avoid = u.avoid ?? EMPTY;
  const labels = [...CHRONIC.filter(c => p.chronic?.includes(c.id)).map(c => c.label), ...(p.pregnant ? ['임신'] : [])];
  const ask = [...[...ALLERGENS, ...SEARCHABLE].filter(c => avoid.allergens.includes(c.id)).map(c => c.label), ...avoid.other]; // what to ask a restaurant about
  const notes = [...day.notes, labels.length ? `프로필의 ${labels.join(' · ')} 기준으로 짰어요` : '기록된 질환이 없어 일반 기준으로 짰어요',
    ...nameOnly(avoid).map(w => `${w}${josa(w, '은는')} 재료 표로 걸러 낼 수 없어 음식 이름만 봤어요`), ...(avoid.allergens.includes('sulfite') ? [SULFITE] : [])];
  const cards = day.budgets.map((b): PlanCard => {
    const m = b.meal, style = m === 'snack' ? null : picks[m]?.style ?? u.planStyle?.[m] ?? DEFAULT_STYLE[m];
    const list = rankMeal(u, day, b, style, today), n = list.length ? (picks[m]?.n ?? 0) % list.length : 0; // past the last wraps to the first
    const option = list.length ? list[n] : null;
    const cardNotes = [...(option ? [] : [NOTHING]),
      ...(style === 'out' && option && ask.length ? [`식당마다 재료가 달라요. 주문할 때 ${ask.join(' · ')}${josa(ask.at(-1)!, '이가')} 들어가는지 물어보세요`] : []),
      ...(m === 'dinner' && p.chronic?.includes('gerd') ? ['잠들기 3시간 전에는 식사를 마쳐 주세요'] : [])];
    return { meal: m, style, n, count: list.length, option, notes: cardNotes };
  });
  return { goal: day.goal, checkin, showKcal: !checkin, cards, past: day.past, notes };
}

// The plan request, checked field by field (RangeError('<field>: <rule>')). Snacks have no home/out choice.
export function validatePlan(body: unknown, now: number): { today: string; hour: number; picks: Picks } {
  const b = (body && typeof body === 'object' ? body : {}) as Record<string, any>;
  const bad = (rule: string): never => { throw new RangeError(rule); };
  const today = checkToday(b.today, now);
  if (!Number.isInteger(b.hour) || b.hour < 0 || b.hour > 23) bad('hour: integer 0-23');
  const raw = b.picks ?? {};
  if (typeof raw !== 'object' || Array.isArray(raw)) bad('picks: object');
  const picks: Picks = {};
  for (const [m, v] of Object.entries(raw as Record<string, any>)) {
    if (!MEALS.includes(m as MealKey)) bad(`picks: ${MEALS.join('|')}`);
    if (!v || typeof v !== 'object' || Array.isArray(v)) bad('picks: { style, n }');
    if (v.style !== undefined && (m === 'snack' || !['home', 'out'].includes(v.style))) bad('style: home|out, not for snack');
    if (v.n !== undefined && (!Number.isInteger(v.n) || v.n < 0 || v.n > 99)) bad('n: integer 0-99');
    picks[m as MealKey] = { ...(v.style !== undefined ? { style: v.style } : {}), ...(v.n !== undefined ? { n: v.n } : {}) };
  }
  return { today, hour: b.hour, picks };
}
