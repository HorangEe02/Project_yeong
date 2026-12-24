// Meal log on the server (2026-12-05-meal-log-design): card items from a sentence, saved meals
// rebuilt from the food DB (never the client's numbers), and the days around today with their totals.
import core from '@helchang/core';
import { findFoods, foodById, handFood, type Candidate } from './food-search.ts';
import { checkinActive, dailyGoal, dietRatio } from './day-budget.ts';
import { goalParts, planShift, type GoalParts } from './exercise-energy.ts';
import { strengthTools } from './modules/strength.ts';
import { outlook, type Outlook } from './weight-outlook.ts';
import { assessSafety, CHECKIN, QUESTION, SAFE_REPLY, safetyNotes } from './guard.ts';
import { amountSaid, parseMealText, qtyFor } from './meal-text.ts';
import type { Models } from './models/config.ts';
import type { FoodItem, MealKey, UserData } from './state.ts';

export type ParsedItem = { said: string; qty: number; qtySaid?: string; candidates: Candidate[] }; // [] = 찾지 못했어요
export type MealParse = { blocked: true; flag: 'selfharm' | 'emergency'; reply: string }
  | { blocked: false; notes: string[]; date: string; meal: MealKey; items: ParsedItem[] };
export type SaveItem = { src: 'db'; id: string; qty: number } | { src: 'hand'; name: string; qty: number }
  | { src: 'manual'; name: string; kcal: number; qty: number };
export type DayView = { meals: Partial<Record<MealKey, FoodItem[]>>; kcal: Partial<Record<MealKey, number>>;
  totals: { kcal: number; carb: number; protein: number; fat: number }; partial: ('carb' | 'protein' | 'fat')[] };
export type GoalView = GoalParts & { carb: number; protein: number };
export type MealsView = { goal: number | null; checkin: boolean; days: Record<string, DayView>; goals: Record<string, GoalView>;
  bmr: number | null; planDays: number; outlook: Outlook | null };

const { addDays, sumFoods } = core.diet;
const MEALS = Object.keys(core.diet.MEALS) as MealKey[];
const MACROS = ['carb', 'protein', 'fat'] as const;
export const bad = (field: string, rule: string): never => { throw new RangeError(`${field}: ${rule}`); };
export const num = (v: unknown, lo: number, hi: number) => typeof v === 'number' && Number.isFinite(v) && v >= lo && v <= hi;
const clampQty = (q: number) => Math.min(10, Math.max(0.1, Math.round(q * 100) / 100));

// The phone's local date may be a day ahead of or behind the server's (just after midnight, another time zone).
export function checkToday(today: unknown, now: number): string {
  const t = core.shared.ymd(now);
  if (typeof today !== 'string' || ![addDays(t, -1), t, addDays(t, 1)].includes(today)) bad('today', `YYYY-MM-DD within a day of ${t}`);
  return today as string;
}

export async function parseMeal(text: string, today: string, hour: number, models: Models, active = false): Promise<MealParse> {
  const safety = await assessSafety(text, models.decider, QUESTION, models.chat);
  if (safety.flag === 'selfharm' || safety.flag === 'emergency')
    return { blocked: true, flag: safety.flag, reply: SAFE_REPLY[safety.flag] + (safety.checkin ? '\n\n' + CHECKIN : '') };
  const notes = safetyNotes(safety, text, active);
  const p = parseMealText(text, hour);
  const items = p.foods.map(f => {
    const candidates = findFoods(f.said);
    const q = candidates.length ? qtyFor(f, candidates[0]) : { qty: clampQty(f.n ?? 1), qtySaid: f.unit || f.grams !== undefined ? amountSaid(f) : undefined };
    return { said: f.said, qty: q.qty, ...(q.qtySaid ? { qtySaid: q.qtySaid } : {}), candidates };
  });
  return { blocked: false, notes, date: addDays(today, p.day), meal: p.meal, items };
}

// The save date: today and the six days before it.
export function checkDate(date: unknown, today: string): string {
  if (!Array.from({ length: 7 }, (_, i) => addDays(today, -i)).includes(date as string)) bad('date', `YYYY-MM-DD from ${addDays(today, -6)} to ${today}`);
  return date as string;
}

// The confirmed card, checked field by field (RangeError('<field>: <rule>')); db and hand items are rebuilt from their source.
export function buildMeal(body: unknown, now: number): { date: string; meal: MealKey; items: FoodItem[] } {
  const b = (body && typeof body === 'object' ? body : {}) as Record<string, any>;
  const today = checkToday(b.today, now);
  const date = checkDate(b.date, today);
  if (!MEALS.includes(b.meal)) bad('meal', MEALS.join('|'));
  if (!Array.isArray(b.items) || b.items.length > 20) bad('items', '0-20');
  const items = b.items.map((it: any): FoodItem => {
    const qty = it?.qty;
    if (!num(qty, 0.1, 10)) bad('qty', 'number 0.1-10');
    if (it.src === 'db' || it.src === 'hand') {
      const c = it.src === 'db' ? typeof it.id === 'string' && foodById(it.id) : typeof it.name === 'string' && handFood(it.name);
      return c ? { ...c, qty } : bad('items', 'unknown food');
    }
    if (it.src !== 'manual') bad('src', 'db|hand|manual');
    const name = typeof it.name === 'string' ? it.name.trim() : '';
    if (!name || name.length > 30) bad('name', '1-30 chars');
    if (!num(it.kcal, 0, 5000)) bad('kcal', 'number 0-5000');
    return { src: 'manual', name, serving: '1회', g: 0, unit: 'g', kcal: Math.round(it.kcal), carb: null, protein: null, fat: null,
      sugar: null, sodium: null, satFat: null, tag: '직접 입력', qty };
  });
  return { date, meal: b.meal, items };
}

// Replaces the meal (a retried save is one copy); an empty list removes it, and a day left with neither meals nor exercise goes too.
export function saveMeal(u: UserData, m: { date: string; meal: MealKey; items: FoodItem[] }): void {
  const days = u.days ??= {};
  const day = days[m.date] ??= { meals: {} };
  if (m.items.length) day.meals[m.meal] = m.items; else delete day.meals[m.meal];
  if (!Object.keys(day.meals).length && !day.exercise?.length) delete days[m.date];
}

// The diet screen's days: 8 back for the week strip, 1 ahead for a phone already past midnight.
export function mealsView(u: UserData, now: number): MealsView {
  const t = core.shared.ymd(now), days: Record<string, DayView> = {}, goals: Record<string, GoalView> = {};
  const plan = strengthTools.plan(u, now), shift = planShift(u, now, plan);
  for (let i = -8; i <= 1; i++) {
    const d = addDays(t, i), meals = u.days?.[d]?.meals, parts = goalParts(u, d, now, shift);
    if (parts) { const { carb, protein } = core.diet.macroTargets(parts.exercise, dietRatio(u)); goals[d] = { ...parts, carb, protein }; }
    if (!meals || !Object.keys(meals).length) continue;
    const all = Object.values(meals).flat() as FoodItem[], s = sumFoods(all); // null counts as 0: partial says which totals are short
    days[d] = { meals, kcal: Object.fromEntries(Object.entries(meals).map(([k, v]) => [k, sumFoods(v).kcal])),
      totals: { kcal: s.kcal, carb: s.carb, protein: s.protein, fat: s.fat }, partial: MACROS.filter(k => all.some(f => f[k] === null)) };
  }
  return { goal: dailyGoal(u, t, now), checkin: checkinActive(u, now), days, goals, bmr: u.profile.confirmed ? core.diet.bmr(u.profile) : null,
    planDays: plan.days.length, outlook: outlook(u, t, now, shift) };
}
