// One calculated line on where the weight is heading, from the logged days or else from eating to the goal (docs: 2026-12-06 workout diary design).
import core from '@helchang/core';
import { checkinActive } from './flags.ts';
import { goalParts, planShift } from './exercise-energy.ts';
import type { FoodItem, UserData } from './state.ts';

export type Outlook = { line: string; basis: string };

const { addDays, sumFoods, tdee, weeksToGoal } = core.diet;
const FULL = ['breakfast', 'lunch', 'dinner'] as const;

// null before the profile is confirmed, during pregnancy and while the eating check-in flag is on.
export function outlook(u: UserData, today: string, now: number, shift: number = planShift(u, now)): Outlook | null {
  const p = u.profile;
  if (!p.confirmed || p.pregnant || checkinActive(u, now)) return null;
  const maintain = (d: string) => { const g = goalParts(u, d, now, shift)!; return tdee(p) - g.minus + g.exercise; };
  const logged = Array.from({ length: 7 }, (_, i) => addDays(today, i - 7)).filter(d => FULL.every(m => u.days?.[d]?.meals?.[m]?.length));
  const record = logged.length >= 4;
  const gap = record ? logged.reduce((s, d) => s + sumFoods(Object.values(u.days![d].meals).flat() as FoodItem[]).kcal - maintain(d), 0) / logged.length
    : goalParts(u, today, now, shift)!.goal - maintain(today);
  const basis = record ? `지난 7일 중 다 적은 ${logged.length}일 기준` : '목표대로 먹을 때';
  if (record && gap < -1000) return { line: '기록된 식사가 목표보다 많이 적어요. 빠뜨린 끼니가 없는지 봐 주세요', basis };
  const rate = Math.round(gap * 7 / 7700 * 100) / 100;
  if (!rate) return { line: '계산상 몸무게 변화 없음', basis };
  const weeks = typeof p.target === 'number' ? weeksToGoal(p.weight, p.target, gap) : null;
  const tail = weeks === 0 ? ' · 목표 체중 근처예요' : weeks && weeks <= 104 ? ` · 목표 ${p.target}kg까지 약 ${weeks}주` : '';
  return { line: `계산상 주 ${rate > 0 ? '+' : '−'}${Math.abs(rate).toFixed(2)}kg${tail}`, basis };
}
