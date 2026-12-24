// The plan sheet (spec: 2026-12-06-workout-recommend-design): check and save the sheet's
// choices, show them, and fill the sheet from one typed sentence with rules only. The sentence is never kept.
import core from '@helchang/core';
import type { Models } from './models/config.ts';
import { extractProfile, flatValues, guardText, OTHER } from './profile.ts';
import type { UserData } from './state.ts';
import { suggestGoal, type Goal } from './workout-plan.ts';

// --- tables ---
export type Place = 'gym' | 'home' | 'body';
export const PLACES: Record<Place, { label: string; equip: string[] }> = {
  gym: { label: '헬스장', equip: ['barbell', 'dumbbell', 'machine', 'cable'] },
  home: { label: '집', equip: ['dumbbell'] },
  body: { label: '맨몸', equip: [] },
};
export const GOALS: Record<Goal, string> = { fatloss: '다이어트', hypertrophy: '근육', strength: '힘', endurance: '체력' };
export const EXPS = { beginner: '처음', intermediate: '1~2년', advanced: '3년 이상' };
export type SheetInput = { goal: Goal; days: number; exp: keyof typeof EXPS; grow: string[]; slim: string[]; pain: string[]; place?: Place };

const AREAS: Record<string, { label: string }> = core.strength.AREAS;
const JOINTS: Record<string, string> = core.strength.JOINTS;
const MAX_AREAS = 3;

// --- check and save ---
// Unknown keys are dropped; a broken rule throws RangeError('<field>: <rule>').
export function validateSheet(body: unknown): SheetInput {
  const b = (body && typeof body === 'object' ? body : {}) as Record<string, any>;
  const bad = (f: string, rule: string): never => { throw new RangeError(`${f}: ${rule}`); };
  const oneOf = <T extends string>(f: string, allowed: readonly T[]) => (allowed.includes(b[f]) ? (b[f] as T) : bad(f, `one of ${allowed.join(', ')}`));
  const ids = (f: string, allowed: string[], max: number) => {
    const v = b[f];
    return Array.isArray(v) && v.length <= max && v.every(x => allowed.includes(x)) && new Set(v).size === v.length ? [...v] as string[] : bad(f, `up to ${max} distinct ids from ${allowed.join(', ')}`);
  };
  const goal = oneOf('goal', Object.keys(GOALS) as Goal[]);
  const days = Number.isInteger(b.days) && b.days >= 1 && b.days <= 6 ? (b.days as number) : bad('days', 'whole number 1-6');
  const exp = oneOf('exp', Object.keys(EXPS) as (keyof typeof EXPS)[]);
  const grow = ids('grow', Object.keys(AREAS), MAX_AREAS), slim = ids('slim', Object.keys(AREAS), MAX_AREAS);
  if (slim.some(a => grow.includes(a))) bad('slim', 'not also in grow');
  const pain = ids('pain', Object.keys(JOINTS), Object.keys(JOINTS).length);
  const place = b.place === undefined || b.place === null ? undefined : oneOf('place', Object.keys(PLACES) as Place[]);
  return place ? { goal, days, exp, grow, slim, pain, place } : { goal, days, exp, grow, slim, pain };
}

// Settings only: the plan itself is never stored. No place keeps the equipment as stored.
export function applySheet(u: UserData, s: SheetInput): void {
  const o = u.strength.planOpts;
  u.strength.planOpts = { goal: s.goal, exp: s.exp, days: s.days, equip: s.place ? [...PLACES[s.place].equip] : o.equip, pain: [...s.pain], grow: [...s.grow], slim: [...s.slim] };
  u.strength.settings.weeklyGoal = s.days;
}

const sameSet = (a: string[], b: string[]) => a.length === b.length && a.every(x => b.includes(x));

export function sheetView(u: UserData, now: number) {
  const o = u.strength.planOpts;
  const place = (Object.keys(PLACES) as Place[]).find(p => sameSet(PLACES[p].equip, o.equip)) ?? null;
  return { // days as core splitFor reads them (0 → 3), so an untouched save keeps the week
    opts: { goal: o.goal, days: Math.min(6, Math.max(1, Math.round(o.days) || 3)), exp: o.exp, grow: o.grow ?? [], slim: o.slim ?? [], pain: o.pain, place },
    suggest: suggestGoal(u, now),
    choices: {
      goal: { ...GOALS } as Record<string, string>, exp: { ...EXPS } as Record<string, string>,
      areas: Object.fromEntries(Object.entries(AREAS).map(([id, a]) => [id, a.label])),
      place: Object.fromEntries(Object.entries(PLACES).map(([id, p]) => [id, p.label])), joints: { ...JOINTS },
    },
  };
}

// --- one sentence ---
export type PlanFound = Partial<SheetInput>;

const COUNT: Record<string, number> = { 한: 1, 두: 2, 세: 3, 네: 4, 다섯: 5, 여섯: 6, 일곱: 7 };
// "주 3회", "일주일에 세 번"; the bare 주 must not sit inside a word ("일주일", "매주")
const DAYS = new RegExp(`(?:일주일|(?<![가-힣])주)\\s*(?:에|에는|당)?\\s*(?:(\\d)\\s*(?:회|번|일)|(${Object.keys(COUNT).join('|')})\\s*(?:번|회|일))`, 'g');
// a diet word; 살 must stand alone so "뱃살 빼" is an area, and 체지방률 is a body number
const DIET = /다이어트|(?<![가-힣])살\s*(?:을|좀)?\s*빼|체지방(?!률)|감량/g;
const PAIN_WORD = /아프|아파|아픈|통증|다쳤|다친|다쳐|부상/;
const GROW = /키우|늘리|크게|넓히|만들/, SLIM = /빼|줄이|슬림|얇|가늘/;
// …지(는) 않 · 진 않 (not 못지않게), 안 · 못 before a verb (not 안쪽, 안에), 싫, 필요 없, 말고 (not 말고도), 건 · 게 · 것은 아니:
// the clause fills nothing
export const NEG = /(?<!못)(?:지(?:는|도|만)?|진)\s*않|(?<![가-힣])[안못](?:\s+(?=[가-힣])|(?=[하해했할가갈갔]|다[니녀닐녔]))|싫|필요\s*없|말고(?!도)|(?:건|게|것은|것이)\s*아[니닌]/;

// "-살" words and 러브핸들 are slimming by themselves; the others need a verb in their clause.
// After a word only a particle or a non-Hangul may follow, so 등록, 배우, 팔십, 힙합, 집중 are not areas; nor 2배, 1등.
const PARTICLE = '(?:이랑|랑|하고|은|는|이|가|을|를|도|만|의|에서|에|으로|로|과|와)?(?![가-힣])';
const LEAD = '(?<![가-힣\\d])';
const AREA_WORDS: [string, string][] = [
  ['chest', '가슴'], ['back', '등|광배'], ['shoulders', '어깨'], ['arms', '팔|이두|삼두|팔뚝'], ['abs', '배|복부|복근|옆구리'],
  ['glutes', '엉덩이|힙'], ['thighs', '허벅지|하체|다리'], ['calves', '종아리'],
];
const FAT_WORDS: [string, string][] = [['abs', '뱃살|옆구리살|러브핸들'], ['arms', '팔뚝살'], ['thighs', '허벅지살'], ['calves', '종아리살']];
const WORDS = [...FAT_WORDS, ...AREA_WORDS].map(([, w]) => w).join('|');
// 두 배 · 몇 배 is a count, not the belly; 등 right after an area word ("가슴, 어깨 등을") is "etc.", not the back
const GUARD: Record<string, string> = { 배: '(?<!(?:\\d|[한두세네몇열]|다섯|여섯|일곱|여덟|아홉|여러)\\s*)', 등: `(?<!(?:${WORDS})\\s+)` };
const guarded = (w: string) => w.split('|').map(x => (GUARD[x] ?? '') + x).join('|');
const AREA_RE = [
  ...FAT_WORDS.map(([id, w]) => [id, new RegExp(`${LEAD}(${w})${PARTICLE}`, 'g'), true] as const),
  ...AREA_WORDS.map(([id, w]) => [id, new RegExp(`${LEAD}(${guarded(w)})${PARTICLE}`, 'g'), false] as const),
];
for (const [id] of AREA_WORDS) if (!(id in AREAS)) throw new Error(`plan-sheet: ${id} is not a core AREAS id`);
// "어깨, 팔 빼고 다": an area followed by only more listed areas, then 빼고 (not 빼고 싶…), is left out
const LEFT_OUT = new RegExp(`^(?:[\\s,]|및|(?:${WORDS})${PARTICLE})*빼고(?!\\s*싶)`);
// a clause ends at punctuation, or at a space after a connecting ending (고, 데, 지만, 며, 서) unless 싶 follows, so
// "빼고 싶지 않아요" is one clause; a comma between two area words is a list inside one clause ("가슴, 어깨 키우고")
const CLAUSE_CUT = new RegExp(`[!?\\n.;]|(?<!${LEAD}(?:${WORDS})),|,(?!\\s*(?:${WORDS})${PARTICLE})|(?<=[가-힣](?:고|데|지만|며|서))\\s(?!\\s*싶)`, 'g');

const PLACE_RE: [Place, RegExp][] = [
  ['body', /맨몸/g],
  // 집중 is not 집, and 집 가기 · 집에 가서 · 집에 와서 is going home, not the place (집에서 가볍게 still is)
  ['home', new RegExp(`${LEAD}(?:집(?!(?:에|으로)?\\s*(?:가(?![벼볍])|갈|간|갔|와|왔|오|올|온))(?:에서는|에서|에는|에|이랑|랑|은|는|도|만|으로)?(?![가-힣])|홈트)`, 'g')],
  ['gym', new RegExp(`헬스장|헬스클럽|${LEAD}짐(?:에서(?![가-힣])|(?:에|은|는|을|이|도)?(?![가-힣])(?! ?(?:많(?!이)|싸(?!게)|꾸리|옮|무[거겁]|챙)))`, 'g')],
];
// right after a place word, the going itself is negated ("헬스장은 못 가", "안 다녀", "말고", "가기 싫"): another place may fill
const PLACE_NOT = /^(?:에서는|에서|에는|에|으로|은|는|이|가|을|를|도|만)?\s*(?:[안못]\s*(?:[하해했할한가갈갔간]|다[니녀닐녔닌])|말고(?!도)|(?:가|다니)기\s*싫)/;
// a clause that is only a negated going verb ("못 가요", "가지 않아요") negates the place or count of an earlier clause
const GO_NOT = /^\s*(?:[안못]\s*(?:[가갈갔간]|다[니녀닐녔닌])|(?:가|다니)지\s*(?:않|못))[가-힣]*\s*$/;
// a word for another person, unless "with" follows ("친구랑", "친구들이랑" is company)
export const THEIRS = new RegExp(`(?:${OTHER.source})(?!들?(?:이랑|랑|하고|과|와))`);

export const cut = (t: string) => { const out: [number, number][] = []; let s = 0; for (const m of t.matchAll(CLAUSE_CUT)) { out.push([s, m.index!]); s = m.index! + m[0].length; } out.push([s, t.length]); return out; };

export function extractPlan(text: string): { found: PlanFound; unread: string[]; notes: string[] } {
  const t = typeof text === 'string' ? text : '';
  const found: PlanFound = {}, unread: string[] = [], notes: string[] = [];
  const fl = extractProfile(t).found;
  const clauses = cut(t), negAt = (i: number) => clauses.some(([a, b]) => a <= i && i < b && NEG.test(t.slice(a, b)));
  const where = (i: number) => clauses.findIndex(([a, b]) => a <= i && i < b);
  // someone else's plan ("친구는 주 5회 헬스장 다녀요"): it fills nothing and is handed back
  const other = (i: number) => THEIRS.test(t.slice(clauses[where(i)][0], i));
  const places = PLACE_RE.flatMap(([p, re]) => [...t.matchAll(re)].map(m => ({ p, w: m[0], i: m.index!, e: m.index! + m[0].length })));
  const weekly = [...t.matchAll(DAYS)];
  // "헬스장은 멀어서 못 가요": the bare negated going verb goes back to the nearest clause of its sentence with a place or count
  const gone = new Set<number>(), marks = [...places.map(x => x.i), ...weekly.map(m => m.index!)].map(where);
  clauses.forEach(([a, b], k) => {
    if (GO_NOT.test(t.slice(a, b))) for (let j = k - 1; j >= 0 && !/[!?\n.;]/.test(t.slice(clauses[j][1], clauses[j + 1][0])); j--) if (marks.includes(j)) { gone.add(j); break; }
  });

  // goal, experience and pain come from the profile reader
  const prof = flatValues({ found: fl, ask: [], conflicts: [], underage: false });
  if (prof.exp) found.exp = prof.exp as SheetInput['exp'];
  if (Array.isArray(prof.pain)) found.pain = (prof.pain as string[]).filter(j => j in JOINTS);
  const diet = [...t.matchAll(DIET)].filter(m => !negAt(m.index!));
  const goal = fl.goal && !negAt(t.indexOf(fl.goal.from)) ? fl.goal : undefined; // a profile hit keeps its words, not its place
  const goalAt = [...(goal ? [t.indexOf(goal.from)] : []), ...diet.map(m => m.index!)];
  // someone else's goal word fills nothing but still counts, so two goal words are handed back as before
  if (goalAt.length === 1 && !other(goalAt[0])) found.goal = goal ? goal.value : 'fatloss';
  else if (goalAt.length) unread.push(...(goal ? [goal.from] : []), ...diet.slice(0, 1).map(m => m[0]));

  // weekly count; a negated one fills nothing unless 밖에 comes before the negation ("주 2회밖에 못 가요"). A negation
  // never chooses between counts: two different counts ("주 3회 하다가 주 5회로"), or the same count twice with one
  // negated or someone else's, are handed back; so is one count that is someone else's
  const only = (e: number) => { const r = t.slice(e), n = r.search(NEG); return n > 0 && r.slice(0, n).includes('밖에'); };
  const counts = weekly.map(m => ({ n: m[1] ? Number(m[1]) : COUNT[m[2]], from: m[0], theirs: other(m.index!), off: gone.has(where(m.index!)) || (negAt(m.index!) && !only(m.index! + m[0].length)) }));
  const [first] = counts;
  if (new Set(counts.map(c => c.n)).size > 1 || (counts.length > 1 && counts.some(c => c.off || c.theirs))) unread.push(...new Set(counts.map(c => c.from)));
  else if (first?.theirs) unread.push(first.from);
  else if (first && !first.off) {
    if (first.n >= 1 && first.n <= 6) found.days = first.n;
    else { unread.push(first.from); notes.push('주 횟수는 1~6회에서 골라 주세요'); }
  }

  // place: one cleanly negated place word is dropped; any other negation in its clause ("헬스장이 멀지 않아서") may be
  // about something else, so it is handed back. A negation never chooses between place words: with two or more, if any
  // is negated or someone else's, none fills and every place word is handed back
  const dropped = places.map(x => !other(x.i) && (gone.has(where(x.i)) || PLACE_NOT.test(t.slice(x.e))));
  const has = (p: Place) => places.find(x => x.p === p)?.w;
  if (places.some((x, k) => dropped[k] || negAt(x.i) || other(x.i))) { if (places.length > 1 || !dropped[0]) unread.push(...new Set(places.map(x => x.w))); }
  else if (has('gym') && (has('home') || has('body'))) unread.push(has('gym')!, (has('home') ?? has('body'))!);
  else if (has('body')) found.place = 'body';
  else if (has('home')) found.place = 'home';
  else if (has('gym')) found.place = 'gym';

  // areas, clause by clause; a clause about pain names the sore spot, not a wish
  const grow: string[] = [], slim: string[] = [], words: Record<string, string> = {}, theirs: Record<string, string> = {};
  for (const [a, b] of clauses) {
    const clause = t.slice(a, b);
    if (PAIN_WORD.test(clause)) continue;
    const g = GROW.test(clause), s = SLIM.test(clause), neg = NEG.test(clause);
    const used: [number, number][] = [];
    for (const [id, re, fat] of AREA_RE) for (const m of clause.matchAll(re)) {
      const at: [number, number] = [m.index!, m.index! + m[0].length];
      if (used.some(([x, y]) => at[0] < y && x < at[1])) continue;
      used.push(at);
      const w = m[1], mine = !other(a + at[0]);
      // a -살 word slims by itself, even in a list left out with 빼고
      const out = neg || (!fat && LEFT_OUT.test(clause.slice(at[1])));
      const to = out ? null : fat ? slim : g && !s ? grow : !g && s ? slim : null;
      if (to && !to.includes(id)) { to.push(id); words[id] = w; if (!mine) theirs[id] = w; }
      else if (to && mine) delete theirs[id];
      else if (!to) unread.push(w);
    }
  }
  // the same area asked both ways is handed back
  for (const id of grow.filter(a => slim.includes(a))) { unread.push(words[id]); grow.splice(grow.indexOf(id), 1); slim.splice(slim.indexOf(id), 1); }
  for (const [list, key] of [[grow, 'grow'], [slim, 'slim']] as const) {
    if (list.length > MAX_AREAS) { for (const id of list.slice(MAX_AREAS)) unread.push(words[id]); list.length = MAX_AREAS; if (!notes.includes('부위는 3개까지 고를 수 있어요')) notes.push('부위는 3개까지 고를 수 있어요'); }
    // someone else's area counted in both checks above, so the person's own words fill no more than before; it fills nothing
    for (const id of list.filter(x => x in theirs)) { unread.push(theirs[id]); list.splice(list.indexOf(id), 1); }
    if (list.length) found[key] = list;
  }
  if (found.pain && !found.pain.length) delete found.pain;
  return { found, unread, notes };
}

export type PlanParse = { blocked: true; flag: 'selfharm' | 'emergency'; reply: string } | ({ blocked: false } & ReturnType<typeof extractPlan>);

// The guard runs first, as for the profile sentence; its notes go before the reader's.
export async function parsePlanText(text: string, models: Models, active = false): Promise<PlanParse> {
  const g = await guardText(text, models, active);
  if (g.blocked) return g;
  const r = extractPlan(text);
  return { blocked: false, ...r, notes: [...g.notes, ...r.notes] };
}
