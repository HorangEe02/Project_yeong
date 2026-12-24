// The exercise diary on the server: typed entries saved per day (days[date].exercise), and the list the screen shows
// with the set workouts and walks of the same days. Energy comes from exercise-energy.ts, never from the client.
import core from '@helchang/core';
import { ACTIVITIES, activityById } from './activities.ts';
import { entryNet, walkNet, workoutNet } from './exercise-energy.ts';
import { extractExercise, type SaidEntry } from './exercise-text.ts';
import { checkinActive } from './flags.ts';
import { bad, checkDate, checkToday, num } from './meals.ts';
import type { Models } from './models/config.ts';
import { guardText } from './profile.ts';
import type { ExerciseEntry, UserData } from './state.ts';

const { addDays } = core.diet;
const { ymd } = core.shared;
export type DiaryItem = { src: 'sets' | 'walk' | 'diary'; name: string; desc: string; kcal: number | null; entry?: ExerciseEntry };
export type ExerciseView = { activities: { id: string; name: string; met: number; dist: boolean }[]; kg: number | null;
  days: { date: string; kcal: number | null; items: DiaryItem[] }[] };

// The confirmed list, checked field by field (RangeError('<field>: <rule>')); only { at, id, min, intensity?, distKm? } is kept.
export function buildExercise(body: unknown, now: number): { date: string; entries: ExerciseEntry[] } {
  const b = (body && typeof body === 'object' ? body : {}) as Record<string, any>;
  const date = checkDate(b.date, checkToday(b.today, now));
  if (!Array.isArray(b.entries) || b.entries.length > 10) bad('entries', '0-10');
  const seen = new Set<number>();
  const entries = b.entries.map((e: any): ExerciseEntry => {
    if (!Number.isSafeInteger(e?.at) || e.at <= 0 || seen.has(e.at)) bad('at', 'unique integer');
    seen.add(e.at);
    const a = typeof e.id === 'string' && Object.hasOwn(activityById, e.id) ? activityById[e.id] : bad('id', 'unknown activity');
    if (!Number.isInteger(e.min) || !num(e.min, 1, 600)) bad('min', 'integer 1-600');
    if (e.intensity !== undefined && e.intensity !== 'light' && e.intensity !== 'hard') bad('intensity', 'light|hard');
    if (e.distKm !== undefined && !(a.dist && num(e.distKm, 0.1, 100))) bad('distKm', 'number 0.1-100, walking and running only');
    return { at: e.at, id: e.id, min: e.min, ...(e.intensity ? { intensity: e.intensity } : {}), ...(e.distKm !== undefined ? { distKm: e.distKm } : {}) };
  });
  if (entries.reduce((s: number, e: ExerciseEntry) => s + e.min, 0) > 1440) bad('entries', 'at most 1440 minutes a day');
  return { date, entries };
}

// Replaces the day's list (a retried save is one copy); an empty list removes it, and a day with neither meals nor exercise goes too.
export function saveExercise(u: UserData, x: { date: string; entries: ExerciseEntry[] }): void {
  const days = u.days ??= {};
  const day = x.entries.length ? days[x.date] ??= { meals: {} } : days[x.date];
  if (!day) return;
  if (x.entries.length) day.exercise = x.entries; else delete day.exercise;
  if (!Object.keys(day.meals).length && !day.exercise) delete days[x.date];
}

export function dayItems(u: UserData, date: string, kg: number | null): DiaryItem[] {
  const k = (f: (kg: number) => number) => kg === null ? null : Math.round(f(kg)), by = (a: { start: number }, b: { start: number }) => a.start - b.start;
  return [
    ...u.strength.workouts.filter(w => ymd(w.start) === date).sort(by).map((w): DiaryItem => ({ src: 'sets', name: w.name,
      desc: `${w.items.reduce((s, it) => s + it.sets.filter(x => x.done && x.type !== 'warmup').length, 0)}세트`, kcal: k(x => workoutNet(w, x)) })),
    ...u.walks.filter(w => ymd(w.start) === date).sort(by).map((w): DiaryItem => ({ src: 'walk', name: '산책',
      desc: `${(w.distM / 1000).toFixed(1)}km · ${Math.round(w.activeSec / 60)}분`, kcal: k(x => walkNet(w, x)) })),
    ...[...(u.days?.[date]?.exercise ?? [])].sort((a, b) => a.at - b.at).map((e): DiaryItem => ({ src: 'diary', name: activityById[e.id]?.name ?? e.id,
      desc: `${e.distKm ? e.distKm + 'km · ' : ''}${e.min}분${e.intensity === 'light' ? ' · 가볍게' : e.intensity === 'hard' ? ' · 세게' : ''}`,
      kcal: k(x => entryNet(e, x)), entry: e })),
  ];
}

// kcal shows only for a confirmed weight, and not while the check-in flag is on
const kgFor = (u: UserData, now: number) => u.profile.confirmed && !checkinActive(u, now) ? u.profile.weight : null;

// Days from 7 back to 1 ahead (a phone past midnight), newest first, only those with something in them.
export function exerciseView(u: UserData, now: number): ExerciseView {
  const t = ymd(now), kg = kgFor(u, now);
  const days = Array.from({ length: 9 }, (_, i) => addDays(t, 1 - i)).map(date => ({ date, items: dayItems(u, date, kg) })).filter(d => d.items.length)
    .map(d => ({ date: d.date, kcal: kg === null ? null : d.items.reduce((s, it) => s + (it.kcal ?? 0), 0), items: d.items }));
  return { activities: ACTIVITIES.map(a => ({ id: a.id, name: a.name, met: a.met, dist: !!a.dist })), kg, days };
}

export const SETS_DUP = '이 날 근력 기록이 이미 있어요. 같은 운동이면 저장하지 마세요';
export const WALK_DUP = '이 날 산책 기록이 이미 있어요. 같은 운동이면 저장하지 마세요';
export type ExerciseParse = { blocked: true; flag: 'selfharm' | 'emergency'; reply: string }
  | { blocked: false; notes: string[]; date: string; entries: SaidEntry[]; unread: string[]; already: DiaryItem[] };

// One sentence → card values; nothing is stored. The guard runs first; a read entry that may repeat that day's set workout
// or walk adds a line to the guard's notes (never merged by itself).
export async function parseExercise(text: string, today: string, u: UserData, now: number, models: Models): Promise<ExerciseParse> {
  const g = await guardText(text, models, checkinActive(u, now));
  if (g.blocked) return g;
  const { day, entries, unread } = extractExercise(text);
  const date = addDays(today, day), already = dayItems(u, date, kgFor(u, now));
  const dup = (ids: string[], src: DiaryItem['src'], note: string) => entries.some(e => ids.includes(e.id)) && already.some(x => x.src === src) ? [note] : [];
  return { blocked: false, notes: [...g.notes, ...dup(['weights'], 'sets', SETS_DUP), ...dup(['walk', 'walk_brisk', 'run'], 'walk', WALK_DUP)], date, entries, unread, already };
}
