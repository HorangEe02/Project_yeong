import type { Profile, UserData } from './state.ts';

const DAY = 86400000;
export const CHECKIN_DAYS = 30;

export const checkinActive = (u: UserData, now: number): boolean => u.checkinAt !== undefined && now - u.checkinAt < CHECKIN_DAYS * DAY;
// Weeks today: the weeks on the profile plus the whole weeks since it was confirmed; 42 at most, never below what was written.
export const pregWeeksNow = (p: Profile, now: number): number | undefined =>
  p.pregWeeks === undefined ? undefined : Math.min(42, p.pregWeeks + (p.confirmed === undefined ? 0 : Math.max(0, Math.floor((now - p.confirmed) / (7 * DAY)))));
export const pregExtra = (weeks?: number): number => weeks === undefined || weeks < 14 ? 0 : weeks < 28 ? 340 : 450;

export const josa = (word: string, pair: '은는' | '이가' | '을를'): string => {
  const c = word.charCodeAt(word.length - 1) - 0xAC00;
  return c >= 0 && c < 11172 && c % 28 ? pair[0] : pair[1];
};
