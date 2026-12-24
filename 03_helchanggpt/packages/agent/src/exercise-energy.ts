// What a day's exercise is worth in kcal and the daily goal built on it (docs: 2026-12-06 workout diary design).
// Every figure is the energy above resting (core netKcal), rounded per item; steps are never counted.
import core from '@helchang/core';
import { activityById } from './activities.ts';
import { checkinActive, pregExtra, pregWeeksNow } from './flags.ts';
import { exerciseById, strengthTools } from './modules/strength.ts';
import type { UserData } from './state.ts';
import type { WeekPlan } from './workout-plan.ts';

const { netKcal, speedMet, ymd } = core.shared;
const { bmr, tdee, goalKcalOn, addDays } = core.diet;
export const INTENSITY = { light: 0.8, hard: 1.25 };
const ACTIVE_DAYS = 28; // a plan share only comes out while the person has recorded something this recently

export const workoutNet = (w: UserData['strength']['workouts'][number], kg: number): number =>
  w.items.reduce((s: number, it: any) => { const ex = exerciseById[it.exId]; return s + (ex ? netKcal(ex.met, kg, core.strength.itemMinutes(it, ex)) : 0); }, 0);

export const walkNet = (w: { distM: number; activeSec: number }, kg: number): number =>
  w.activeSec <= 0 ? 0 : netKcal(speedMet(w.distM / 1000 / (w.activeSec / 3600)), kg, w.activeSec / 60);

export function entryNet(e: { id: string; min: number; intensity?: 'light' | 'hard'; distKm?: number }, kg: number): number {
  const a = activityById[e.id];
  if (!a) return 0;
  if (a.dist && e.distKm && e.min) return netKcal(speedMet(e.distKm / (e.min / 60)), kg, e.min);
  return Math.round(netKcal(a.met, kg, e.min) * (e.intensity ? INTENSITY[e.intensity] : 1));
}

export function exerciseOn(u: UserData, date: string): number {
  const kg = u.profile.weight;
  return u.strength.workouts.filter(w => ymd(w.start) === date).reduce((s, w) => s + workoutNet(w, kg), 0)
    + u.walks.filter(w => ymd(w.start) === date).reduce((s, w) => s + walkNet(w, kg), 0)
    + (u.days?.[date]?.exercise ?? []).reduce((s, e) => s + entryNet(e, kg), 0);
}

export function recordDates(u: UserData): Set<string> {
  const out = new Set<string>();
  for (const w of u.strength.workouts) out.add(ymd(w.start));
  for (const w of u.walks) out.add(ymd(w.start));
  for (const [d, v] of Object.entries(u.days ?? {})) if (v.exercise?.length) out.add(d);
  return out;
}

// The plan's weekly energy as a daily share, capped by what the activity level already assumes (0.01 per week-day of bmr).
export function planShift(u: UserData, now: number, plan: WeekPlan = strengthTools.plan(u, now)): number {
  const kg = u.profile.weight;
  const planWeek = plan.days.reduce((s, d) => s + d.items.reduce((t, it) =>
    t + netKcal(exerciseById[it.exId].met, kg, it.sec ? it.sets * it.sec / 60 : it.sets * 2), 0), 0);
  const cap = (u.profile.activity - 1.2) * bmr(u.profile) * 7;
  return Math.round(Math.min(planWeek, Math.max(0, cap)) / 7);
}

export type GoalParts = { goal: number; base: number; minus: number; exercise: number; floored: boolean; fixed: boolean };

// null before the profile is confirmed. Pregnancy and the check-in flag eat at maintenance: no deficit is ever suggested then.
export function goalParts(u: UserData, date: string, now: number, shift?: number): GoalParts | null {
  const p = u.profile;
  if (!p.confirmed) return null;
  const fixed = !!p.kcalOverride;
  const base = fixed || !(p.pregnant || checkinActive(u, now)) ? goalKcalOn(p, date) : tdee(p) + (p.pregnant ? pregExtra(pregWeeksNow(p, now)) : 0);
  const dates = recordDates(u), active = Array.from({ length: ACTIVE_DAYS }, (_, i) => addDays(date, -i)).some(d => dates.has(d));
  const minus = p.pregnant || checkinActive(u, now) || !active ? 0 : shift ?? planShift(u, now);
  const exercise = exerciseOn(u, date), floor = bmr(p);
  return { goal: fixed ? base : Math.max(floor, base - minus) + exercise, base, minus, exercise, floored: !fixed && base - minus < floor, fixed };
}

export const dailyGoal = (u: UserData, date: string, now: number): number | null => goalParts(u, date, now)?.goal ?? null;
