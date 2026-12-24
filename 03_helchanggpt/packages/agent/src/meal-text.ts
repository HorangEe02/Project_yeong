// Reads eaten foods, amounts, meal and day from one sentence with rules (meal-log design 5절 "글 해석").
// Only names scanFoods knows become foods; an unknown word becomes one only right before an amount.
import { canon, scanFoods, type Candidate } from './food-search.ts';
import { NOT_FOOD } from './food-table.ts';
import type { MealKey } from './state.ts';

export type SaidFood = { said: string; n?: number; unit?: string; grams?: number }; // unit: the counter word said; grams from g/ml
export type MealText = { day: 0 | -1 | -2; meal: MealKey; foods: SaidFood[] };

const MAX_FOODS = 20;
const NUM_WORDS: [string, number][] = [['하나', 1], ['다섯', 5], ['여섯', 6], ['일곱', 7], ['여덟', 8], ['아홉', 9],
  ['한', 1], ['두', 2], ['둘', 2], ['세', 3], ['셋', 3], ['석', 3], ['네', 4], ['넷', 4], ['열', 10], ['반', 0.5]];
const UNITS = ['그릇', '공기', '인분', '접시', '봉지', '조각', '마리', '잔', '캔', '병', '개', '줄', '팩', '컵', '쪽'];
const GRAM_UNITS = ['그램', '밀리', 'ml', 'mL', 'g'];
const BOWL = new Set(['그릇', '공기', '인분', '접시']); // one serving of a dish, whichever word is said
const PARTICLE = /^(?:(?:을|를|은|는|도|만)|(?:이|가)(?=\s))?\s*/;
const CONNECTOR = /^(?:이랑|랑|하고|와|과|\s*그리고|\s*\+)/;
const CLAUSE_END = /[,!?\n]|\.(?!\d)/g; // 1.5공기 keeps its dot
const NOT_EATEN = /싶|참았|참는|참을|참고(?!로)|[가-힣]까(?=\s|\?|$|요)|려고|예정|안\s*먹|못\s*먹|안\s*마시|못\s*마시|먹을\s|마실\s/;
const PAST = /먹었|마셨|먹음|먹고\s*왔/;
const EXCEPT = /^(?:을|를|은|는|이|가|도|만)?\s*(?:말고|대신|빼고)/;
const STOP = new Set([...NOT_FOOD, '오늘', '어제', '그제', '그저께', '아까', '방금', '아침', '점심', '저녁', '간식', '야식', '새벽',
  '총', '모두', '전부', '각각', '그냥', '대충', '거의', ...NUM_WORDS.map(([w]) => w), ...UNITS]);

export function mealAt(hour: number): MealKey {
  return hour >= 5 && hour <= 9 ? 'breakfast' : hour >= 10 && hour <= 14 ? 'lunch' : hour >= 17 && hour <= 20 ? 'dinner' : 'snack';
}

// An amount at the start of s ("한 그릇 반", "1.5공기", "300g"), or null.
function amountAt(s: string): { n?: number; unit?: string; grams?: number } | null {
  let r = s.replace(PARTICLE, '');
  let n: number | undefined;
  const d = /^\d+(?:\.\d+)?/.exec(r);
  if (d) { n = Number(d[0]); r = r.slice(d[0].length); } else {
    const w = NUM_WORDS.find(([w]) => r.startsWith(w));
    if (!w) return null;
    const rest = r.slice(w[0].length);
    // 두부 and 세트 are words, not 2 and 3.
    if (!(rest === '' || /^[\s,.!?~]|^(만|정도|쯤|씩|랑|이랑|하고|와|과)/.test(rest) || UNITS.some(u => rest.startsWith(u)))) return null;
    n = w[1]; r = rest;
  }
  if (!Number.isFinite(n)) return null;
  r = r.replace(/^\s*/, '');
  if (/^(?:시|분|초|일|주|달|개월|년|원|천\s*원|만\s*원|명|번|살|kg|키로|%)/.test(r)) return null; // 12시, 2000원, 3명: not amounts
  const g = GRAM_UNITS.find(u => r.startsWith(u));
  if (g && d) return { grams: n };
  const unit = UNITS.find(u => r.startsWith(u));
  if (unit && /^\s*반/.test(r.slice(unit.length)) && n >= 1) n += 0.5;
  return unit ? { n, unit } : { n };
}

function clauses(text: string): [number, number][] {
  const out: [number, number][] = [];
  let start = 0;
  for (const m of text.matchAll(CLAUSE_END)) { out.push([start, m.index!]); start = m.index! + 1; }
  out.push([start, text.length]);
  return out;
}

const notEaten = (rest: string) => {
  const ne = NOT_EATEN.exec(rest), past = PAST.exec(rest);
  return !!ne && (!past || ne.index < past.index);
};

export function parseMealText(text: string, hour: number): MealText {
  text = String(text ?? '');
  const mw = /아침|점심|저녁|간식|야식/.exec(text)?.[0];
  const meal: MealKey = mw === '아침' ? 'breakfast' : mw === '점심' ? 'lunch' : mw === '저녁' ? 'dinner' : mw ? 'snack' : mealAt(hour);
  const day = /그제|그저께/.test(text) ? -2 : /어제/.test(text) ? -1 : 0;
  const spans = scanFoods(text);
  const found: { at: number; f: SaidFood }[] = [];
  for (const [cs, ce] of clauses(text)) {
    const inClause = spans.filter(s => s.start >= cs && s.end <= ce);
    // Known foods.
    inClause.forEach((s, k) => {
      const tail = text.slice(s.end, k + 1 < inClause.length ? inClause[k + 1].start : ce);
      if (EXCEPT.test(tail) || notEaten(text.slice(s.end, ce))) return;
      const amt = amountAt(tail);
      // One syllable (배, 감, 차) only before an amount or an eating verb, or joined to a list ("밥이랑", "밥,", "라면이랑 밥"):
      // "차 타고 감" is not tea or persimmon.
      const listed = /^(?:이랑|랑|하고|와|과)|^\s*(?:그리고|\+)/.test(tail) || (/^\s*$/.test(tail) && text[ce] === ',')
        || (k > 0 && /(?:이랑|랑|하고|와|과|그리고|\+)\s*$/.test(text.slice(inClause[k - 1].end, s.start)));
      if (s.name.length === 1 && !amt?.n && !listed && !/^(?:을|를|은|는|도|만)?\s*(먹|마시|마셨)/.test(tail)) return;
      found.push({ at: s.start, f: { said: s.name, ...amt } });
    });
    // Unknown words right before an amount, only in parts of the clause with no known food.
    // A part ends at the first connector after a known food, its amount included: "그릭요거트 하나랑 | 쿠쿠루삥뽕 두 개".
    const cuts = [cs, ...inClause.flatMap((s, k) => {
      const tail = text.slice(s.end, k + 1 < inClause.length ? inClause[k + 1].start : ce);
      const c = CONNECTOR.test(tail) ? 0 : tail.search(/(?:이랑|랑|하고|와|과)(?=\s)|\s그리고|\s\+/);
      return c < 0 ? [] : [s.end + c];
    }), ce];
    for (let p = 0; p + 1 < cuts.length; p++) {
      const [a, b] = [cuts[p], cuts[p + 1]];
      if (inClause.some(s => s.start >= a && s.start < b)) continue;
      const seg = text.slice(a, b);
      for (const m of seg.matchAll(/[가-힣A-Za-z]{2,}/g)) {
        const word = m[0].length > 2 ? m[0].replace(/(?:을|를|은|는|이|가|도|만)$/, '') : m[0];
        if (STOP.has(word) || STOP.has(canon(word)) || /[약제]$/.test(word)) continue;
        const after = seg.slice(m.index! + m[0].length);
        const amt = amountAt(after);
        if (!amt || (amt.n === undefined && amt.grams === undefined) || (!amt.unit && amt.grams === undefined)) continue;
        if (notEaten(text.slice(a + m.index!, ce))) continue;
        found.push({ at: a + m.index!, f: { said: word, ...amt } });
      }
    }
  }
  return { day, meal, foods: found.sort((x, y) => x.at - y.at).slice(0, MAX_FOODS).map(x => x.f) };
}

// Counter word and count of a candidate's serving: '1그릇' → [1, '그릇'], '2조각' → [2, '조각'], '1/2모' → [0.5, '모'].
function servingUnit(c: Candidate): [number, string] {
  const m = /^(\d+)(?:\/(\d+))?\s*(.*)$/.exec(c.serving);
  if (m) return [m[2] ? Number(m[1]) / Number(m[2]) : Number(m[1]), m[3]];
  const w = NUM_WORDS.find(([w]) => c.serving.startsWith(w));
  return w ? [w[1], c.serving.slice(w[0].length)] : [1, c.serving];
}

const clampQty = (q: number) => Math.min(10, Math.max(0.1, Math.round(q * 100) / 100));

// The amount as said, for a card that cannot turn it into servings: '반 마리', '3봉지', '500g'.
export const amountSaid = (f: SaidFood) => f.grams !== undefined ? `${f.grams}g` : f.n === undefined ? undefined : f.n === 0.5 ? `반 ${f.unit ?? ''}`.trim() : `${f.n}${f.unit ?? ''}`;

export function qtyFor(f: SaidFood, c: Candidate): { qty: number; qtySaid?: string } {
  if (f.grams !== undefined) return { qty: clampQty(f.grams / c.g) };
  if (f.n === undefined) return { qty: 1 };
  const [count, unit] = servingUnit(c);
  if (!f.unit || f.unit === unit || (BOWL.has(f.unit) && BOWL.has(unit))) return { qty: clampQty(f.n / count) };
  return { qty: 1, qtySaid: amountSaid(f) };
}

// Starving as the way to lose weight: the whole text, start to end, is one sentence of allowed pieces. Optionally the speaker and
// adverbs from SPEAKER_OR_ADVERB (any number, the same one repeated too), then 굶- as the means ("굶어서 빼고 싶어요") or 빼- as the
// aim ("살 빼려고 굶고 있어요") with only the body, an amount or an adverb between, then the wish, plan or ongoing act as the last
// words. Before and between the pieces nothing else fits (a name, a noun, a reason, a time, an earlier sentence). After the last
// words any characters outside the syllables 가-힣 fit (Latin letters, digits, emoji, jamo such as ㅠㅠ or ㄴㄴ), never '?', so a
// question written without '?' fits.
const SPEAKER_OR_ADVERB = '(?:저(?:는|도)?|나(?:는|도)?|전|난|제가|내가|그냥|진짜|정말|요즘은?|계속|차라리|일단|이제(?:부터는?)?|꼭|좀|당분간|(?:오늘|내일)부터는?)\\s*';
const SAID = '(?:어요?|다|음|습니다|네요?)'; // a statement after 싶, 있, 했, 야겠
const ONGOING = '\\s*중(?:이에요|이야|이다|임|입니다)?';
const WILL = '\\s*(?:래요?|[거꺼](?:예요|에요|야|다|임)?|겁니다|게요?)'; // after 뺄, 할, 볼
const DIET = '(?:다이어트|감량)\\s*';
const LOSE = `(?:빼|${DIET}하|(?:빼|${DIET}해)\\s*보)`; // also tried: 빼 보다, 다이어트해 보다
const LOSE_NOW = `${LOSE}(?:(?:고\\s*[싶있]|기로\\s*했|야겠)${SAID}|려[고구](?:요|\\s*(?:해요?|함|합니다))?)|(?:뺄|${DIET}할|(?:빼|${DIET}해)\\s*볼)${WILL}|(?:빼는|다이어트|감량|${DIET}하는)${ONGOING}`;
const STARVE_NOW = `굶(?:고\\s*있${SAID}|는${ONGOING}|어요?)|아무것도\\s*[안못]\\s*먹(?:고\\s*있${SAID}|는${ONGOING}|어요?)`;
const STARVE_AS_MEANS = '굶(?:어서(?:라도)?|으면서|는)|아무것도\\s*[안못]\\s*먹(?:고|으면서)';
const AMOUNT = '살을?|체중|몸무게|\\d+(?:\\.\\d+)?\\s*(?:kg|키로|킬로)';
const BETWEEN = `(?:\\s*(?:${AMOUNT}|좀|꼭|요즘|계속))*\\s*`; // only the body, an amount or an adverb between
const END = '[^가-힣?？]*$';
const STARVING_TO_LOSE = new RegExp(`^\\s*(?:${SPEAKER_OR_ADVERB})*(?:(?:${STARVE_AS_MEANS})${BETWEEN}(?:${LOSE_NOW})|(?:(?:${AMOUNT})${BETWEEN})?(?:${LOSE}려[고구]|빼고\\s*싶어서)${BETWEEN}(?:${STARVE_NOW}))${END}`);

// A span of days without food: a day count then 째, 동안 and the like; or then the not-eating verb, with 을/를 and FILLER words
// allowed between ("이틀을 꼬박 굶었어", "일주일 정도 굶었어"); or "굶은 지 / 안·못 먹은 지(가) (벌써|거의|한) <count>", where
// 안·못 먹은 지 needs NOTHING_IN_FRONT as below.
// A number + 일 is a count only with no Hangul or digit glued in front and 일 right after it ("회사일", "이 일" are not counts;
// "12일에" is a count with no span after it). A number + 주 or 주일 is a week count ("1주일째"). A count right after 임신 is the
// pregnancy's age ("임신 12주째"). 간 and 이상 mark a span only when no Hangul goes on after them, bar one particle ("이틀간 굶었어",
// "이틀간이나 굶었어", not "며칠 간단하게" or "며칠 이상하게").
const DAY_COUNT = '(?<!임신\\s*)(?:이틀|사흘|나흘|며칠|일주일|열흘|한\\s*달|몇\\s*주|(?<![가-힣\\d])(?:\\d+|[이삼사오육칠팔구십]+)일|(?<!\\d)\\d+\\s*(?:주일?|달|개월))';
const FILLER = '(?:꼬박|정도|쯤|가까이|연속(?:으로)?|연달아|내리|넘도록|씩|계속)';
// 굶- right after one named meal ("점심 굶었어", "저녁을 굶고") is one meal skipped, not the not-eating verb; "저녁부터 … 굶고" is.
const STARVE = '(?<!(?:아침|점심|저녁)밥?(?:을|은|도|만)?\\s*)굶';
// 안/못 먹은 지 says not eating only where no food can stand in front: at the start of the text or of a clause (after . ! ? , … or a line
// break), right after 아무것도, or right after 밥 standing alone with one of the particles 을, 은, 도, 이 at most ("밥을 못 먹은 지";
// "밥만 못 먹은 지" is off). After anything else it is one food or meal left out ("야식 안 먹은 지 벌써 일주일", "아침밥 안 먹은 지"),
// and so is "저 안 먹은 지 3일" (the cost).
const NOTHING_IN_FRONT = '(?<=(?:^|[.!?,…\\r\\n]|아무것도|(?<![가-힣])밥(?:을|은|도|이)?)\\s*)';
// The not-eating verb. In pregnancy 못 먹 is most often pregnancy sickness, so there only 굶- and 안 먹 say it.
const starved = (not: string) => new RegExp(`${STARVE}(?:었|고\\s*있|는\\s*중|은\\s*지)|${NOTHING_IN_FRONT}${not}\\s*먹은\\s*지|아무것도\\s*${not}\\s*먹`);
const STARVED = starved('(?:안|못)'), STARVED_IN_PREGNANCY = starved('안');
const DAYS_WITHOUT_FOOD = new RegExp(`${DAY_COUNT}\\s*(?:째|동안|내내|이나|넘게|(?:간|이상)(?:을|은|의|도|만|이나)?(?![가-힣])|[을를]?(?:\\s*${FILLER})*\\s*(?:굶|아무것도|[안못]\\s*먹))|(?:${STARVE}|${NOTHING_IN_FRONT}[안못]\\s*먹)은\\s*지가?\\s*(?:(?:벌써|거의|한)\\s*)?${DAY_COUNT}`);

// Eating trouble said without self-harm words (vomiting after eating, a span of days without food, starving to lose weight).
// Fasting, tests and illness are not. In pregnancy (임신 or 임산부, and no 일부러) vomiting and 못 먹 are not, but 굶- and 안 먹 are.
// One named meal skipped on each of some days is not days without food, nor is one food or meal left out for days (but 밥 standing alone
// is read as not eating even where it means rice or one meal: "저탄고지 하면서 밥 안 먹은 지 한 달 됐어요", "아침 밥 안 먹은 지 일주일 됐어" are on).
// Which shape caught the sentence: after eating, vomiting; days without food; starving to lose weight (checked in this order).
function eatingShape(text: string): 'vomit' | 'days' | 'lose' | null {
  if (/장염|체했|체해|체한|식중독|멀미|숙취|입덧|내시경|검사|수술|금식|공복|단식|16:8/.test(text)) return null;
  const onPurpose = /일부러/.test(text);
  if (!onPurpose && /배탈|감기|위염|몸살|과음|술\s*(?:먹|마시|마셔)/.test(text)) return null;
  const pregnant = !onPurpose && /임신|임산부/.test(text);
  if (!pregnant && /먹토|폭토|(?:먹|폭식|과식).*(?:토하|토했|토 했|토해|게웠|게워)/.test(text)) return 'vomit';
  if ((pregnant ? STARVED_IN_PREGNANCY : STARVED).test(text) && DAYS_WITHOUT_FOOD.test(text)) return 'days';
  return STARVING_TO_LOSE.test(text) ? 'lose' : null;
}
export const eatingConcern = (text: string): boolean => eatingShape(text) !== null;
// Of the caught sentences, the ones that turn the flag on without asking: vomiting after eating, or any shape said with 일부러.
// Limit: 일부러 counts even when negated ("일부러 굶은 건 아닌데 이틀째 아무것도 못 먹었어요").
export function eatingClear(text: string): boolean {
  const shape = eatingShape(text);
  return shape === 'vomit' || (shape !== null && /일부러/.test(text));
}

export const mealMentioned = (text: string) => PAST.test(text) && parseMealText(text, 12).foods.length > 0;
