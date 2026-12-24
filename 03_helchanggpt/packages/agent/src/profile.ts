// One-sentence profile (2026-12-05-one-sentence-profile-design).
// extractProfile reads one sentence with rules only. Every value keeps the words it came from; the sentence itself is never kept.
import core from '@helchang/core';
import { pregWeeksNow } from './day-budget.ts';
import { assessSafety, CHECKIN, QUESTION, SAFE_REPLY, safetyNotes } from './guard.ts';
import type { Models } from './models/config.ts';
import type { Profile, UserData } from './state.ts';

export type Hit<T> = { value: T; from: string }; // from: the words in the sentence, 20 chars at most
export type Found = {
  sex?: Hit<'m' | 'f'>; age?: Hit<number>; height?: Hit<number>; weight?: Hit<number>; activity?: Hit<number>;
  direction?: Hit<'lose' | 'keep' | 'gain'>; target?: Hit<number>;
  goal?: Hit<'strength' | 'hypertrophy' | 'endurance'>; days?: Hit<number>; exp?: Hit<'beginner' | 'intermediate' | 'advanced'>;
  pain?: Hit<string>[];    // core JOINTS keys
  chronic?: Hit<string>[]; // CHRONIC ids the person said they have, or take the medicine for
  denied?: Hit<string>[];  // CHRONIC ids the person said they do not have, or 'all'
  dx?: Hit<'pre' | 't1' | 't2' | 'gdm'>; // only when the type was said; chronic then holds dm
  pregnant?: Hit<boolean>; pregWeeks?: Hit<number>; kcalOverride?: Hit<number>;
  pbf?: Hit<number>; smm?: Hit<'low' | 'mid' | 'high'>;
};
export type Field = keyof Found;
export const FIELDS: Field[] = ['sex', 'age', 'height', 'weight', 'activity', 'direction', 'target', 'goal', 'days', 'exp', 'pain', 'chronic', 'denied', 'dx', 'pregnant', 'pregWeeks', 'kcalOverride', 'pbf', 'smm'];
export type Extraction = { found: Found; ask: Field[]; conflicts: { fields: Field[]; from: string[] }[]; underage: boolean };
export type Flat = Partial<Record<Field, unknown>>;

// Global Constraints ranges; the server checks the same ones.
const RANGE: Partial<Record<Field, [number, number]>> = { age: [19, 100], height: [120, 230], weight: [30, 250], target: [30, 250], days: [0, 7], kcalOverride: [800, 5000], pregWeeks: [1, 42], pbf: [3, 60] };
const LISTS: Field[] = ['pain', 'chronic', 'denied'];
const ASK_ORDER: Field[] = ['sex', 'age', 'height', 'weight', 'activity', 'target', 'chronic', 'dx', 'pregnant'];
const CHRONIC: { id: string; label: string }[] = core.diet.CHRONIC;
const LEVELS = Object.keys(core.diet.ACTIVITY).map(Number).sort((a, b) => a - b); // 1.2, 1.375, 1.55, 1.725
const dayLevel = (d: number) => LEVELS[d === 0 ? 0 : d <= 3 ? 1 : d <= 5 ? 2 : 3];

// --- body numbers: a number counts only with a unit, a lead word (키, 몸무게) or the "N에 M키로" shape ---
const NUM = String.raw`(?<![\d.,])(\d+(?:\.\d+)?)`;
const CM = String.raw`(?:cm|센티(?:미터)?|센치)`;
const KG = String.raw`(?:kg|키로|킬로)(?:그램)?(?!\s*칼로리)`;
// readings (혈압 140), goals (목표 체중) and lifted loads (벤치 80kg) are not body values
const NOT_BODY = String.raw`(?<!(?:혈압|혈당|수치)\s*(?:은|는|이|가)?\s*)(?<!(?:목표|벤치|스쿼트|데드|프레스|덤벨|바벨|케틀벨|랫풀|풀다운|로우|레그|머신|중량|3대|삼대)[^,.\n]{0,6})`;
// "75kg까지", "5kg 빼고", "35kg 뺐어요", "70kg 되고 싶어요", "65kg이 목표", "30kg 덤벨", "80kg 들어요": a goal, a change or a load
const NOT_WEIGHT_AFTER = String.raw`(?!\s*(?:(?:kg|키로|킬로)\s*)?(?:까지|만|더|이상|이하|씩|빼|빠|뺐|찌|쪘|찐|넘|감량|증량|늘|줄|들|쳐|쳤|을|를|였|이었|되(?:고\s*싶|면|기|도록)|됐으면|될|(?:이|가|은|는)?\s*목표|덤벨|바벨|케틀벨|원판|짜리|[x×*]))`; // 였: a past weight ("임신 전엔 52키로였는데")
const HEIGHT = [new RegExp(`${NOT_BODY}${NUM}\\s*${CM}`, 'gi'), new RegExp(`(?<![가-힣])키(?:는|가|은)?\\s*${NUM}`, 'g')];
const WEIGHT = [new RegExp(`${NOT_BODY}${NUM}\\s*${KG}${NOT_WEIGHT_AFTER}`, 'gi'), new RegExp(`${NOT_BODY}(?:몸무게|체중)(?:은|는|이|가)?\\s*${NUM}${NOT_WEIGHT_AFTER}`, 'gi')];
const PAIR = new RegExp(`${NOT_BODY}${NUM}\\s*(?:${CM})?\\s*에\\s*${NUM}\\s*${KG}${NOT_WEIGHT_AFTER}`, 'gi');
const AGE = /(?<![\d.])(\d{1,3})\s*(?:살|세)(?!트|대|\s*때|\s*(?:을|이|좀|도)?\s*(?:빼|빠|뺐|찌|쪄|쪘|찐))/g; // "몸무게 80 살 빼고": 살 is fat, not years
const TENS: Record<string, number> = { 스물: 20, 스무: 20, 서른: 30, 마흔: 40, 쉰: 50, 예순: 60, 일흔: 70, 여든: 80, 아흔: 90 };
const ONES: Record<string, number> = { 하나: 1, 한: 1, 둘: 2, 두: 2, 셋: 3, 세: 3, 넷: 4, 네: 4, 다섯: 5, 여섯: 6, 일곱: 7, 여덟: 8, 아홉: 9 };
const NATIVE_AGE = new RegExp(`(?<![가-힣])(${Object.keys(TENS).join('|')})\\s*(${Object.keys(ONES).join('|')})?(?!\\s*(?:살|세)\\s*때)(?=\\s*(?:(?:인\\s*)?(?:살|세|남자|여자|남성|여성)|이(?:고|에요|예요|며|구요|고요|야)|입니다))`, 'g');
const SEX = /(남자|남성|여자|여성)(?!\s*(?:친구|호르몬|분|들|애|아이|동생|형|동료|직원|손님|후배|선배|팀원|회원|트레이너|선생|쌤))/g;
// "남 42", "52세 남 170cm": a lone 남/여 only next to a number, never "남 일", "남 친구", "남 2명"
const SEX_LETTER = [/(?<![가-힣])(남|여)(?=\s*[/,]?\s*\d)(?!\s*[/,]?\s*\d+\s*(?:명|분|대))/g, /(?<=\d\s*(?:살|세)\s*[/,]?\s*)(남|여)(?=\s*(?:[/,.]|\d|$))/g];
// "남 42", "여자/27/162cm": a bare two-digit number right after the sex is the age
const AGE_AFTER_SEX = /(?<![가-힣])(?:남|여)(?:자|성)?\s*[/,]?\s*(\d{2})(?![\d.])(?!\s*(?:정도|쯤)?\s*(?:cm|센티|kg|키로|킬로|kcal|칼로리|나가|명|분|%|대|번|회|일|주|개|세트|살|세|년|시))/gi;

// --- activity, weight goal, workout goal, experience ---
const EXERCISE = /운동|헬스|웨이트|근력|러닝|달리기|조깅|수영|요가|필라테스|크로스핏|피티|pt|홈트|등산|자전거|축구|농구|테니스|복싱|클라이밍/i;
const COUNT: Record<string, number> = { 한: 1, 두: 2, 세: 3, 네: 4, 다섯: 5, 여섯: 6, 일곱: 7 };
const DAYS = new RegExp(`(?<!\\d\\s*)(?:한\\s*주|일주일|1\\s*주일|주)\\s*(?:에|에는|당)?\\s*(?:(\\d)\\s*(?:[~-]\\s*\\d\\s*)?(?:회|번|일)|(${Object.keys(COUNT).join('|')})\\s*(?:번|회))`, 'g');
const NOT_EXERCISE = /술|담배|흡연|음주|회식|야근|출근|근무|일하|일해|회사|직장|학교|학원|수업|등교|강의|알바|배달|커피|마시|마셔|먹|피우|피워|맞|주사|병원|투석|치료|약|진료/;
const DAILY = /매일|날마다/g;
const SEDENTARY = /(?:거의\s*)?(?:안|못)\s*움직|운동(?:은|을|도)?\s*(?:전혀|거의|따로)?\s*(?:안|못)\s*(?:해|하|함)|운동(?:은|을)?\s*(?:전혀\s*)?하지\s*않/g;
const LOSE = /(?:살|체중|몸무게|뱃살|군살|체지방)(?:을|를|은|는|좀|도|만|\s)*(?:빼|빠지|줄이|감량)|감량|다이어트|(?:kg|키로|킬로)\s*(?:까지|만|정도|쯤)?\s*(?:빼|감량|줄이)/gi;
const GAIN = /(?:살|체중|몸무게)(?:을|를|은|는|좀|도|\s)*(?:찌우|찌고|찌울|찌워|늘리|불리)|증량|벌크\s*업|(?:kg|키로|킬로)\s*(?:까지|만|정도|쯤)?\s*(?:찌우|찌워|늘리|증량)/gi;
const KEEP = /(?:체중|몸무게|살|몸)(?:을|를|은|는|만)?(?:\s*(?:지금|현재|그대로|이대로|계속|쭉))*\s*유지|유지어터/g;
const TARGET = new RegExp(`${NUM}\\s*(?:kg|키로|킬로)\\s*까지|목표\\s*(?:체중|몸무게)(?:은|는|이|가)?\\s*${NUM}`, 'gi'); // kept only with lose or gain
const GOALS: [NonNullable<Found['goal']>['value'], RegExp][] = [
  ['strength', /힘(?:을|이)?\s*(?:키우|기르|길러|세지|늘리)|근력(?:을|이)?\s*(?:키우|기르|길러|늘리|올리|향상)|(?:3대|삼대|중량)\s*(?:을|를)?\s*(?:늘리|늘려|올리|키우)|스트렝스|파워\s*리프팅/g],
  ['hypertrophy', /벌크\s*업|근육(?:량)?(?:을|이)?\s*(?:좀\s*)?(?:키우|키울|늘리|늘려|만들|붙이)|근비대|몸(?:을|를)?\s*키우/g],
  ['endurance', /(?:체력|지구력|스태미[너나])(?:을|를|이)?\s*(?:기르|길러|키우|늘리|올리|좋아지|향상)/g],
];
// body fat percent needs a % or 퍼센트 ('체지방 5kg' is a cut); the muscle bar is the InBody 골격근량 position
const PBF = new RegExp(String.raw`체지방(?:률|량)?(?:은|는|이|가)?\s*${NUM}\s*(?:%|퍼센트|프로)`, 'g');
const SMM_BAR = /골격근량?(?:은|는|이|가)?\s*(표준\s*이하|표준\s*이상|표준)/g;
const SINO: Record<string, number> = { 일: 1, 이: 2, 삼: 3, 사: 4, 오: 5, 육: 6, 칠: 7, 팔: 8, 구: 9, 십: 10 };
// read only next to an exercise word; "헬스 3년", "일 년 반", "6개월"
const EXP = new RegExp(`처음|초보|입문|(?<![\\d.])(\\d{1,2})\\s*(개월|달|년)(?!\\s*전|생)|(?<![가-힣])(${Object.keys(SINO).join('|')})\\s*(년|개월)(?!\\s*전|생)`, 'g');
const expLevel = (n?: number, unit?: string): NonNullable<Found['exp']>['value'] => {
  const months = n === undefined ? 0 : n * (unit === '년' ? 12 : 1);
  return months < 12 ? 'beginner' : months < 36 ? 'intermediate' : 'advanced';
};
const EXP_BREAK = /(?:안|못)\s*한\s*지|쉬었|쉬고|쉰\s*지|쉬다가|만에|끊|그만/; // "운동 안 한 지 3년", "10년 만에 다시": a break, not experience

// --- conditions: said, taken medicine for, or denied; never inferred from symptoms or readings ---
const COND_WORDS: Record<string, string> = { dm: '당뇨', lipid: '고지혈증|이상지질혈증|고콜레스테롤혈증' }; // others use core's label
const CONDITIONS = CHRONIC.map(({ id, label }) => [id, new RegExp(`(?:${COND_WORDS[id] ?? label.replace(/\s+/g, '\\s*')})(?!\\s*약)`, 'g')] as const);
const MEDS: [string, RegExp][] = [['htn', /고?혈압\s*약/g], ['dm', /당뇨\s*약|인슐린(?!\s*(?:저항|수치|분비|민감|검사))/g], ['lipid', /(?:고지혈증|콜레스테롤)\s*약/g], ['gout', /통풍\s*약/g], ['gerd', /역류성\s*식도염\s*약/g]];
const DX: [NonNullable<Found['dx']>['value'], RegExp][] = [
  ['pre', /당뇨\s*(?:병\s*)?전\s*단계|전\s*당뇨/g], ['t1', /(?<!\d)(?:제\s*)?1\s*형\s*당뇨|당뇨\s*(?:병\s*)?1\s*형/g],
  ['t2', /(?<!\d)(?:제\s*)?2\s*형\s*당뇨|당뇨\s*(?:병\s*)?2\s*형/g], ['gdm', /임신성\s*당뇨/g],
];
for (const id of [...MEDS.map(m => m[0]), ...Object.keys(COND_WORDS)]) if (!CHRONIC.some(c => c.id === id)) throw new Error(`profile: ${id} is not a core CHRONIC id`);
for (const [k] of DX) if (!(k in core.diet.DX_TYPES)) throw new Error(`profile: ${k} is not a core DX_TYPES key`);
const NEG_REST = /^[^있먹맞앓]*?(?:없|아니|아냐)/; // the rest of the clause says "no" before any "have/take" ("진단받은 적 없어요" is a no)
const NOT_MINE = /^\s*(?:병)?\s*(?:을|를|이|가|도|은|는|에)?\s*(?:예방|걱정|조심|위험|검사|가족력|안\s*걸리|좋은|관련)/;
const MED_OFF = /^[^있]*?(?:(?:안|못)\s*(?:먹|맞|복용)|먹지\s*않|끊)/;
const NONE_ALL = /(?<![가-힣])(?:지병|기저\s*질환|질환|병)(?:은|는|이|가|도)?(?![가-힣])/g;
export const OTHER = /아버지|아빠|어머니|엄마|부모|가족|할머니|할아버지|누나|언니|오빠|동생|남편|아내|와이프|친구|지인|아들|딸(?!기)|자녀|동료|애인/;
const KCAL = /(?<![\d.,])(\d{1,3}(?:,\d{3})+|\d{3,5})\s*(?:kcal|킬로\s*칼로리|칼로리|㎉)(?!\s*(?:씩|더|덜|줄|빼|적게|많이))/gi; // "1000kcal씩 줄이래요" is a cut, not a target
const ORDERED = /의사|선생님|교수님|병원|영양사|래요|라고\s*(?:했|하셨|하더)|정해\s*(?:준|줬|주신|주셨)|처방|권했|권하셨|권유/;
// a doctor-set target needs a clinician somewhere in the sentence: "트레이너가 2000kcal 먹으래요" is not one
const CLINICIAN = /의사|(?<!(?:pt|피티|트레이너|코치|헬스|요가|필라테스)\s*)선생님|교수님|병원|영양사|주치의|처방|진료/i;

// --- pain: a joint and a pain word in the same clause ---
const JOINTS = Object.entries(core.strength.JOINTS as Record<string, string>)
  .map(([id, label]) => [id, new RegExp(`${id === 'neck' ? '(?<![손발])' : ''}${label}(?!표|록|요일|소리|적)`, 'g')] as const);
const PAIN = /아프|아파|아픈|통증|안\s*좋|다쳤|다친|다쳐|부상|수술|디스크|결리|결려|시리|시려|시큰|삐었|삐끗|염좌|저려|저림|불편|못\s*(?:들|올리|올려|돌리)/;
const NO_PAIN = /나았|완치|안\s*아[프파픈]|(?:아픈|다친)\s*(?:곳|데)\s*(?:은|는|이|가)?\s*없|통증(?:은|이)?\s*없|괜찮|멀쩡|문제\s*없/;

// a comma inside a list of conditions or medicines is not a cut, so "고혈압, 당뇨 없어요" denies both
const LIST_NAME = `(?:${[...CHRONIC.map(({ id, label }) => COND_WORDS[id] ?? label.replace(/\s+/g, '\\s*')), '혈압', '콜레스테롤'].join('|')})(?:\\s*병)?(?:\\s*약)?`;
// 데: 는데, 한데, 인데 ("무릎은 멀쩡한데 발목이 아파요")
const CLAUSE_CUT = new RegExp(`[!?\\n;]|\\.(?!\\d)|(?<!${LIST_NAME}\\s*),(?!\\d)|,(?!\\d)(?!\\s*${LIST_NAME})|(?<=[가-힣](?:고|데|지만|며))\\s`, 'g');
// calorie numbers also cut at 어서: "평소 2500kcal 먹어서 의사가 줄이래요" (pain keeps 어서 whole: "무릎 연골이 닳아서 … 시려요")
const KCAL_CUT = new RegExp(`${CLAUSE_CUT.source}|(?<=[가-힣](?:어서|아서|여서|해서))\\s`, 'g');
const SENTENCE_CUT = /[!?\n]|\.(?!\d)/g;

export function extractProfile(text: string): Extraction {
  const t = typeof text === 'string' ? text : '';
  const hits: Partial<Record<Field, Hit<any>[]>> = {};
  const add = (f: Field, value: unknown, s: number, e: number) => { (hits[f] ??= []).push({ value, from: t.slice(s, e).trim().slice(0, 20) }); };
  const each = (re: RegExp, fn: (m: RegExpMatchArray, s: number, e: number) => void) => { for (const m of t.matchAll(re)) fn(m, m.index!, m.index! + m[0].length); };
  const cut = (re: RegExp) => { const out: [number, number][] = []; let s = 0; for (const m of t.matchAll(re)) { out.push([s, m.index!]); s = m.index! + m[0].length; } out.push([s, t.length]); return out; };
  const clauses = cut(CLAUSE_CUT), sentences = cut(SENTENCE_CUT), kcalClauses = cut(KCAL_CUT);
  const seg = (segs: [number, number][], i: number) => segs.find(([, e]) => i < e) ?? [i, i];
  const restOf = (s: number, e: number) => t.slice(e, Math.max(e, seg(clauses, s)[1]));
  const aboutOther = (s: number) => OTHER.test(t.slice(seg(clauses, s)[0], s));
  const exercising = (s: number) => { const [a, b] = seg(clauses, s); return EXERCISE.test(t.slice(a, b)); };
  // "주 3회" counts as workouts when its clause names exercise, or its sentence does and the clause is about nothing else ("헬스 4년차고 주 5일")
  const workouts = (s: number) => {
    if (exercising(s)) return true;
    const [a, b] = seg(clauses, s), [c, d] = seg(sentences, s);
    return EXERCISE.test(t.slice(c, d)) && !NOT_EXERCISE.test(t.slice(a, b));
  };

  // body values said about someone else ("남편이 85kg이라") are not the person's
  const mine = (fn: (m: RegExpMatchArray, s: number, e: number) => void) => (m: RegExpMatchArray, s: number, e: number) => { if (!aboutOther(s)) fn(m, s, e); };
  for (const re of [SEX, ...SEX_LETTER]) each(re, mine((m, s, e) => add('sex', m[1].startsWith('남') ? 'm' : 'f', s, e)));
  each(AGE, mine((m, s, e) => add('age', Number(m[1]), s, e)));
  each(AGE_AFTER_SEX, mine((m, s, e) => add('age', Number(m[1]), s, e)));
  each(NATIVE_AGE, mine((m, s, e) => add('age', TENS[m[1]] + (m[2] ? ONES[m[2]] : 0), s, e)));
  for (const re of HEIGHT) each(re, mine((m, s, e) => add('height', Number(m[1]), s, e)));
  for (const re of WEIGHT) each(re, mine((m, s, e) => add('weight', Number(m[1]), s, e)));
  each(PAIR, mine((m, s, e) => { add('height', Number(m[1]), s, e); add('weight', Number(m[2]), s, e); }));

  // "주 5일 야근해서 운동 못 해요": the count belongs to the word right after it
  each(DAYS, (m, s, e) => { if (!workouts(s) || NOT_EXERCISE.test(t.slice(e, e + 5).trimStart().slice(0, 2))) return; const d = m[1] ? Number(m[1]) : COUNT[m[2]]; add('days', d, s, e); if (d <= 7) add('activity', dayLevel(d), s, e); });
  each(DAILY, (m, s, e) => { if (exercising(s)) { add('days', 7, s, e); add('activity', dayLevel(7), s, e); } });
  each(SEDENTARY, (m, s, e) => add('activity', LEVELS[0], s, e));
  each(LOSE, (m, s, e) => add('direction', 'lose', s, e));
  each(GAIN, (m, s, e) => add('direction', 'gain', s, e));
  each(KEEP, (m, s, e) => add('direction', 'keep', s, e));
  each(TARGET, (m, s, e) => add('target', Number(m[1] ?? m[2]), s, e));
  for (const [goal, re] of GOALS) each(re, (m, s, e) => add('goal', goal, s, e));
  each(PBF, mine((m, s, e) => add('pbf', Number(m[1]), s, e)));
  each(SMM_BAR, mine((m, s, e) => add('smm', m[1].endsWith('이하') ? 'low' : m[1].endsWith('이상') ? 'high' : 'mid', s, e)));
  each(EXP, (m, s, e) => { const [a, b] = seg(clauses, s); if (exercising(s) && !EXP_BREAK.test(t.slice(a, b))) add('exp', expLevel(m[1] ? Number(m[1]) : m[3] ? SINO[m[3]] : undefined, m[2] ?? m[4]), s, e); });
  // the "someone set it" cue must share the number's clause: "평소엔 2500kcal 먹는데 영양사가 1800으로 줄이래요" is not 2500
  each(KCAL, (m, s, e) => { const [a, b] = seg(kcalClauses, s), [c, d] = seg(sentences, s); if (ORDERED.test(t.slice(a, b)) && CLINICIAN.test(t.slice(c, d))) add('kcalOverride', Number(m[1].replaceAll(',', '')), s, e); });

  const dxSpans: [number, number][] = [];
  for (const [dx, re] of DX) each(re, (m, s, e) => {
    dxSpans.push([s, e]);
    if (aboutOther(s) || NOT_MINE.test(t.slice(e)) || NEG_REST.test(restOf(s, e))) return;
    add('dx', dx, s, e); add('chronic', 'dm', s, e);
  });
  for (const [id, re] of CONDITIONS) each(re, (m, s, e) => {
    if (dxSpans.some(([a, b]) => s >= a && s < b) || aboutOther(s) || NOT_MINE.test(t.slice(e))) return;
    const no = NEG_REST.exec(restOf(s, e));
    if (no) add('denied', id, s, e + no[0].length); else add('chronic', id, s, e);
  });
  // "혈압약 드시는 아버지": the honorific "드시" means someone else takes it
  for (const [id, re] of MEDS) each(re, (m, s, e) => { const rest = restOf(s, e); if (!aboutOther(s) && !MED_OFF.test(rest) && !/^\s*(?:을|를)?\s*(?:드시|드신|드셔|복용하시|복용하신)/.test(rest)) add('chronic', id, s, e); });
  each(NONE_ALL, (m, s, e) => { const no = NEG_REST.exec(restOf(s, e)); if (no) add('denied', 'all', s, e + no[0].length); });

  each(/임신(?!성)|임산부/g, (m, s, e) => {
    const rest = t.slice(e), [c, d] = seg(sentences, s);
    if (aboutOther(s) || /^\s*(?:을|은)?\s*(?:계획|준비|하고\s*싶|원해|하려|해\s*본|한\s*적|하면|가능)/.test(rest)) return;
    // a past pregnancy: "임신 전 몸무게", "임신했을 때", or a birth in the same sentence ("출산한 지 6개월")
    if (/^\s*(?:전|때|했을|했던|했었|후)/.test(rest) || /출산(?!\s*예정)|산후|낳(?!을)/.test(t.slice(c, d))) return;
    const no = /^\s*(?:한\s*(?:거|건|게|것)\s*(?:은|는|이|가|도)?|중(?:은|이)?|은|는|이|가|도)?\s*(?:아니|안\s*했|안\s*함|하지\s*않|아님)/.exec(rest); // "임신한 거 아니에요"
    if (no) return add('pregnant', false, s, e + no[0].length);
    const wk = /^\s*(?:중(?:이고|이며)?|한\s*지)?\s*,?\s*(\d{1,2})\s*주/.exec(rest);
    add('pregnant', true, s, e + (wk ? wk[0].length : 0));
    if (wk) add('pregWeeks', Number(wk[1]), s, e + wk[0].length);
  });

  for (const [id, re] of JOINTS) each(re, (m, s, e) => {
    const [a, b] = seg(clauses, s), clause = t.slice(a, b), p = PAIN.exec(clause);
    if (!p || aboutOther(s) || NO_PAIN.test(clause)) return;
    const from = Math.min(s, a + p.index), to = Math.max(e, a + p.index + p[0].length);
    if (to - from <= 20) add('pain', id, from, to); else add('pain', id, s, e);
  });

  // out of range: a misread number, asked again; 1-18 is a minor, flagged
  let underage = false;
  for (const [f, [lo, hi]] of Object.entries(RANGE) as [Field, [number, number]][]) {
    const hs = hits[f]; if (!hs) continue;
    if (f === 'age' && hs.some(h => h.value >= 1 && h.value < lo)) underage = true;
    hits[f] = hs.filter(h => h.value >= lo && h.value <= hi);
  }
  // two different values for one field: keep neither, show both
  const found: Found = {}, conflicts: Extraction['conflicts'] = [];
  const firstByValue = (hs: Hit<any>[] = []) => { const m = new Map<unknown, Hit<any>>(); for (const h of hs) if (!m.has(h.value)) m.set(h.value, h); return m; };
  for (const f of FIELDS) {
    if (LISTS.includes(f)) continue;
    const byValue = [...firstByValue(hits[f]).values()];
    if (byValue.length === 1) (found as any)[f] = byValue[0];
    else if (byValue.length > 1) conflicts.push({ fields: [f], from: byValue.map(h => h.from) });
  }
  if (found.sex?.value === 'm' && found.pregnant?.value === true) {
    conflicts.push({ fields: ['sex', 'pregnant'], from: [found.sex.from, found.pregnant.from] });
    delete found.sex; delete found.pregnant;
  }
  if (found.pregnant?.value !== true) delete found.pregWeeks;
  if (found.direction?.value !== 'lose' && found.direction?.value !== 'gain') delete found.target;

  const chronic = firstByValue(hits.chronic), denied = firstByValue(hits.denied), pain = firstByValue(hits.pain);
  let chronicConflict = false;
  for (const [id, h] of chronic) {
    const d = denied.get(id); if (!d) continue;
    conflicts.push({ fields: ['chronic'], from: [h.from, d.from] });
    chronic.delete(id); denied.delete(id); chronicConflict = true;
    if (id === 'dm') delete found.dx;
  }
  if (chronic.size) denied.delete('all'); // a named condition beats "no conditions"
  if (chronic.size) found.chronic = [...chronic.values()];
  if (denied.size) found.denied = [...denied.values()];
  if (pain.size) found.pain = [...pain.values()];

  const has = (id: string) => !!found.chronic?.some(h => h.value === id);
  const ask = ASK_ORDER.filter(f => {
    if (f === 'target') return (found.direction?.value === 'lose' || found.direction?.value === 'gain') && !found.target;
    if (f === 'chronic') return chronicConflict || !(found.chronic || found.denied || found.dx);
    if (f === 'dx') return has('dm') && !found.dx;
    if (f === 'pregnant') return found.sex?.value !== 'm' && !found.pregnant;
    return !found[f];
  });
  return { found, ask, conflicts, underage };
}

// Values only: lists become sorted ids, missing fields have no key.
export function flatValues(e: Extraction): Flat {
  const out: Flat = {};
  for (const f of FIELDS) {
    const v = e.found[f];
    if (Array.isArray(v)) { if (v.length) out[f] = v.map(h => h.value).sort(); }
    else if (v) out[f] = v.value;
  }
  return out;
}

// --- the card's calls: parse (stores nothing), then save what the person confirmed ---
export type ParseResult =
  | { blocked: true; flag: 'selfharm' | 'emergency'; reply: string }
  | ({ blocked: false; notes: string[] } & Extraction);

// The guard runs first, as in chat: a crisis gets guardNode's fixed reply instead of a card; a medical question or a
// check-in only adds its line above the card.
export async function guardText(text: string, models: Models, active = false): Promise<{ blocked: true; flag: 'selfharm' | 'emergency'; reply: string } | { blocked: false; notes: string[] }> {
  const safety = await assessSafety(text, models.decider, QUESTION, models.chat);
  if (safety.flag === 'selfharm' || safety.flag === 'emergency')
    return { blocked: true, flag: safety.flag, reply: SAFE_REPLY[safety.flag] + (safety.checkin ? '\n\n' + CHECKIN : '') };
  return { blocked: false, notes: safetyNotes(safety, text, active) };
}

export async function parseProfileText(text: string, models: Models, active = false): Promise<ParseResult> {
  const g = await guardText(text, models, active);
  return g.blocked ? g : { ...g, ...extractProfile(text) };
}

export type ProfileInput = {
  sex: 'm' | 'f'; age: number; height: number; weight: number; activity: number;
  direction: 'lose' | 'keep' | 'gain'; target?: number;
  goal?: 'strength' | 'hypertrophy' | 'endurance' | 'fatloss'; days?: number; exp?: 'beginner' | 'intermediate' | 'advanced'; pain?: string[];
  pbf?: number; smm?: 'low' | 'mid' | 'high';
  chronic: string[]; chronicOther?: string; dx: string; pregnant?: boolean; pregWeeks?: number; kcalOverride?: number;
};

const defined = <T extends object>(o: T) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined)) as Partial<T>;

// The card's body, checked field by field; a broken rule throws RangeError('<field>: <rule>'). Unknown keys are dropped.
export function validateProfile(body: unknown): ProfileInput {
  const b = (body && typeof body === 'object' ? body : {}) as Record<string, any>;
  const bad = (f: string, rule: string): never => { throw new RangeError(`${f}: ${rule}`); };
  const num = (f: Field, int = false) => {
    const v = b[f], [lo, hi] = RANGE[f]!;
    return typeof v === 'number' && Number.isFinite(v) && v >= lo && v <= hi && (!int || Number.isInteger(v)) ? v : bad(f, `${int ? 'whole ' : ''}number ${lo}-${hi}`);
  };
  const oneOf = <T>(f: string, allowed: readonly T[]) => (allowed.includes(b[f]) ? (b[f] as T) : bad(f, `one of ${allowed.join(', ')}`));
  const ids = (f: string, allowed: string[]) => {
    const v = b[f];
    return Array.isArray(v) && v.every(x => allowed.includes(x)) && new Set(v).size === v.length ? [...v] as string[] : bad(f, `distinct ids from ${allowed.join(', ')}`);
  };
  const opt = <T>(f: string, read: () => T) => (b[f] === undefined ? undefined : read());

  const sex = oneOf('sex', ['m', 'f'] as const), weight = num('weight'), direction = oneOf('direction', ['lose', 'keep', 'gain'] as const);
  let target: number | undefined;
  if (direction !== 'keep') {
    target = num('target');
    if (direction === 'lose' ? target >= weight : target <= weight) bad('target', direction === 'lose' ? 'below weight to lose' : 'above weight to gain');
  }
  const chronic = ids('chronic', CHRONIC.map(c => c.id));
  const dx = oneOf('dx', Object.keys(core.diet.DX_TYPES));
  if (chronic.includes('dm') === (dx === 'none')) bad('dx', chronic.includes('dm') ? 'a diabetes type when chronic has dm' : "'none' unless chronic has dm");
  const pregnant = sex === 'f' ? oneOf('pregnant', [true, false]) : b.pregnant === true ? bad('pregnant', 'not with sex m') : undefined;
  const pregWeeks = opt('pregWeeks', () => (pregnant ? num('pregWeeks', true) : bad('pregWeeks', 'only when pregnant')));
  const chronicOther = opt('chronicOther', () => {
    const v = typeof b.chronicOther === 'string' ? b.chronicOther.trim() : '';
    return v.length >= 1 && v.length <= 40 ? v : bad('chronicOther', '1-40 chars');
  });
  return defined({
    sex, age: num('age', true), height: num('height'), weight, activity: oneOf('activity', LEVELS), direction, target,
    goal: opt('goal', () => oneOf('goal', ['strength', 'hypertrophy', 'endurance', 'fatloss'] as const)), days: opt('days', () => num('days', true)),
    exp: opt('exp', () => oneOf('exp', ['beginner', 'intermediate', 'advanced'] as const)), pain: opt('pain', () => ids('pain', Object.keys(core.strength.JOINTS))),
    pbf: opt('pbf', () => num('pbf')), smm: opt('smm', () => oneOf('smm', ['low', 'mid', 'high'] as const)),
    chronic, chronicOther, dx, pregnant, pregWeeks, kcalOverride: opt('kcalOverride', () => num('kcalOverride')),
  }) as ProfileInput;
}

// Rewrites the profile whole and confirms it. core goalKcal reads a missing target as gaining, so keep stores target =
// weight. The plan takes only the plan fields given; equip and everything else in u stay as they were.
export function applyProfile(u: UserData, p: ProfileInput, now: number): void {
  const { sex, age, height, weight, activity, direction, target, chronic, dx, chronicOther, pregnant, pregWeeks, kcalOverride, pbf, smm } = p;
  u.profile = { sex, age, height, weight, activity, target: direction === 'keep' ? weight : target, chronic, dx, confirmed: now, ...defined({ chronicOther, pregnant, pregWeeks, kcalOverride, pbf, smm }) } as Profile;
  u.strength.planOpts = { ...u.strength.planOpts, ...defined({ goal: p.goal, days: p.days, exp: p.exp, pain: p.pain }) };
  if (p.days) u.strength.settings.weeklyGoal = p.days; // 1-7 sets the home weekly goal; 0 keeps it (user decision 2026-12-05)
}

// pregWeeks is the weeks today; the stored profile is not touched.
export function profileView(u: UserData, now: number) {
  const { goal, days, exp, pain } = u.strength.planOpts;
  return {
    profile: { ...u.profile, ...defined({ pregWeeks: pregWeeksNow(u.profile, now) }) },
    plan: { goal, days, exp, pain },
    choices: { activity: core.diet.ACTIVITY, chronic: CHRONIC, dx: core.diet.DX_TYPES, joints: core.strength.JOINTS }, // core as is
  };
}
