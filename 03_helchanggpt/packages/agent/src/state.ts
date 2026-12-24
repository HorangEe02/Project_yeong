import { Annotation } from '@langchain/langgraph';
import type { Safety } from './guard.ts';

export type Domain = 'strength' | 'activity';

// What a domain node hands to coach: ready-made sentences built from tool numbers, plus the raw numbers.
export type DomainResult = { domain: Domain; topic: string; facts: string[]; data: Record<string, unknown> };

export type AvoidSet = { allergens: string[]; dislikes: string[]; other: string[] };
// A diary entry: a workout typed in by hand (minutes of an activity from the table; a distance only for walking and running).
export type ExerciseEntry = { at: number; id: string; min: number; intensity?: 'light' | 'hard'; distKm?: number };
export type Walk = { start: number; distM: number; activeSec: number };
// A logged food: core hand-list names (sumFoods/dayTotals read it as is), values for one serving, qty = servings eaten.
export type MealKey = 'breakfast' | 'lunch' | 'dinner' | 'snack';
export type Nutri = { kcal: number; carb: number | null; protein: number | null; fat: number | null; sugar: number | null; sodium: number | null; satFat: number | null };
export type FoodItem = Nutri & { src: 'db' | 'hand' | 'manual'; id?: string; brand?: string; name: string; serving: string; g: number; unit: 'g' | 'ml'; tag?: string; qty: number };
// diet-coach/core names, so goalKcal, glucoseTarget and the habit missions take it as is.
export type Profile = {
  weight: number; height: number; // placeholders 65 / 170 until confirmed
  confirmed?: number; // ms: when the person confirmed all five required values (sex, age, height, weight, activity) together
  sex?: 'm' | 'f'; age?: number; activity?: number; target?: number; kcalOverride?: number;
  chronic?: string[]; chronicOther?: string; dx?: string; pregnant?: boolean; pregWeeks?: number;
  pbf?: number; smm?: 'low' | 'mid' | 'high'; // body fat percent; InBody muscle bar (below / within / above standard)
};
export type UserData = {
  profile: Profile;
  // Same shapes as egg-kim-coach's saved state (workouts, settings) plus the options genPlan takes.
  strength: {
    settings: { weeklyGoal: number };
    planOpts: { goal: string; exp: string; days: number; equip: string[]; pain: string[]; grow?: string[]; slim?: string[] };
    workouts: any[];
    planNext?: number; // which plan day comes next; moves on when a plan workout is saved
  };
  walks: Walk[]; // Pace-Coach records (analysis results only for now)
  steps?: Record<string, number>; // YYYY-MM-DD → step count from the phone's step sensor
  days?: Record<string, { meals: Partial<Record<MealKey, FoodItem[]>>; exercise?: ExerciseEntry[] }>; // YYYY-MM-DD (the phone's date) → confirmed meals
  avoid?: AvoidSet; // allergies and foods not to eat: toggle ids plus the person's own words
  planStyle?: Partial<Record<'breakfast' | 'lunch' | 'dinner', 'home' | 'out'>>;
  checkinAt?: number; // ms: the last time a reply showed the check-in line (109 or eating), or a blocked sentence was an eating concern; POST /api/checkin { on: true } sets it, { on: false } removes it, a card question does not set it
};

export const State = Annotation.Root({
  input: Annotation<string>(),
  now: Annotation<number>(),
  user: Annotation<UserData>(),
  safety: Annotation<Safety>(),
  intents: Annotation<Domain[]>(),
  // Domain nodes run in parallel, so their results are appended instead of overwritten.
  results: Annotation<DomainResult[]>({ reducer: (a, b) => a.concat(b), default: () => [] }),
  reply: Annotation<string>(),
});

export type GraphState = typeof State.State;
