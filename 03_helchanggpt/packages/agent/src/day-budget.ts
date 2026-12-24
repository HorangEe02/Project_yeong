// The day's calorie goal, the eating check-in flag and what each meal still has room for (docs: meal-plan-allergy design).
import core from '@helchang/core';
import { checkinActive, josa } from './flags.ts';
import { dailyGoal } from './exercise-energy.ts';
import type { FoodItem, MealKey, UserData } from './state.ts';

export { CHECKIN_DAYS, checkinActive, josa, pregExtra, pregWeeksNow } from './flags.ts';
export { dailyGoal };

const { MEAL_SHARE, DIET_TYPES, nutrientTargets, macroTargets, sumFoods } = core.diet;
export const MEAL_END: Record<MealKey, number> = { breakfast: 10, lunch: 15, dinner: 21, snack: 23 }; // the last hour a meal can still be planned
const MEALS = Object.keys(MEAL_END) as MealKey[];

export type Nutrient = 'sodium' | 'sugar' | 'satFat';
export type Budget = { meal: MealKey; share: number; target: number; lo: number; hi: number; protein: number; carb: number; ceil: Record<Nutrient, number> };
export type DayBudget = { goal: number; checkin: boolean; ratio: [number, number, number]; budgets: Budget[]; past: MealKey[]; over: Nutrient[]; notes: string[] };
export const NUTRI_KO: Record<Nutrient, string> = { sodium: '나트륨', sugar: '당', satFat: '포화지방' };
const NUTRIENTS = Object.keys(NUTRI_KO) as Nutrient[];

export const dietRatio = (u: UserData) => (u.profile.chronic?.includes('dm') ? DIET_TYPES.glucose[1] : DIET_TYPES.balanced[1]) as [number, number, number];

export function dayBudget(u: UserData, today: string, hour: number, now: number): DayBudget | null {
  const goal = dailyGoal(u, today, now);
  if (goal === null) return null;
  const logged = (m: MealKey) => (u.days?.[today]?.meals?.[m] ?? []) as FoodItem[];
  const open = MEALS.filter(m => !logged(m).length && hour <= MEAL_END[m]);
  const past = MEALS.filter(m => !logged(m).length && hour > MEAL_END[m]);
  const ratio = dietRatio(u);
  const limit: Record<Nutrient, number> = nutrientTargets(goal, ratio).limit;
  const S = open.reduce((s, m) => s + MEAL_SHARE[m as MealKey], 0);
  const E = sumFoods(MEALS.flatMap(logged)).kcal;

  // What was eaten: a logged item with no value counts as its meal's whole share of the limit, and the notes say so.
  const notes: string[] = [], eaten: Record<Nutrient, number> = { sodium: 0, sugar: 0, satFat: 0 };
  for (const m of MEALS) for (const k of NUTRIENTS) {
    const items = logged(m);
    if (!items.length) continue;
    const known = items.reduce((s, f) => s + (f[k] ?? 0) * f.qty, 0);
    const unknown = items.some(f => f[k] == null); // == : an old record with no field is unknown too
    eaten[k] += unknown ? Math.max(known, limit[k] * MEAL_SHARE[m]) : known;
    if (unknown) notes.push(`${core.diet.MEALS[m]} ${NUTRI_KO[k]} 일부를 알 수 없어요`);
  }
  const over = NUTRIENTS.filter(k => eaten[k] >= limit[k]);
  for (const k of over) notes.push(`오늘 ${NUTRI_KO[k]}${josa(NUTRI_KO[k], '은는')} 이미 기준을 넘었어요`);

  const checkin = checkinActive(u, now), floor = checkin ? 1 : 0.8;
  const budgets = open.map((m): Budget => {
    const w = MEAL_SHARE[m] / S, share = MEAL_SHARE[m] * goal, lo = floor * share, hi = 1.1 * share;
    const target = Math.min(hi, Math.max(lo, (goal - E) * w));
    const { protein, carb } = macroTargets(target, ratio);
    const ceil = Object.fromEntries(NUTRIENTS.map(k => [k, Math.max(0, limit[k] - eaten[k]) * w])) as Record<Nutrient, number>;
    return { meal: m, share, target, lo, hi, protein, carb, ceil };
  });
  return { goal, checkin, ratio, budgets, past, over, notes };
}
