// One exercise sentence → diary entries for the confirmation card (spec: 2026-12-06-workout-diary-energy-design,
// "일지 문장 읽기"). Rules only: it fills what the sentence states and hands the rest back in unread. The sentence is never kept.
import { ACTIVITIES, activityById } from './activities.ts';
import { cut, NEG, THEIRS } from './plan-sheet.ts';

export type SaidEntry = { id: string; min?: number; intensity?: 'light' | 'hard'; distKm?: number };
type Said = { w: string; v: number };
type Strength = { w: string; v: 'light' | 'hard' };

const DAY = /그저께|그제(?!서야)|어[제젯]|오늘/g; // 어젯밤 is yesterday too; 그제서야 is "only then"
const DAY_OF: Record<string, 0 | -1 | -2> = { 그: -2, 어: -1, 오: 0 };
// a day the card cannot name ("지난주", "토요일", "사흘 전", "12월 1일에") is read like two days: nothing is filled
const FAR = /엊그(?:제|저께)|그끄[제저]|지난\s*(?:주|달|번)|저번\s*(?:주|달|에)|주말|[월화수목금토일]요일|\d+\s*월\s*\d+\s*일|\d+\s*일\s*(?:전|에|날)|며칠\s*전|사흘|나흘|일주일\s*전/;
const WORD_ID: Record<string, string> = Object.fromEntries(ACTIVITIES.flatMap(a => a.words.map(w => [w.replace(/ /g, ''), a.id])));
// longest word first ("실내 자전거" before "자전거"); 수영복 · 러닝화 · 골프채 · 축구공 · 러닝머신 are things, 산책로 · 자전거길 ·
// 자전거도로 · 등산로 are paths, and 헬스장까지 is the way there
const ACT = new RegExp(`(?:${ACTIVITIES.flatMap(a => a.words).sort((a, b) => b.length - a.length).map(w => w.replace(/ /g, '\\s*')).join('|')})` +
  '(?![복화채공길]|도로|장까지|(?<=[러런]닝)머신|(?<=산책|등산)로)', 'g');
// 뛰었 · 달렸 · 걸었 name running or walking only beside a time or distance; not 매달렸, 건너뛰었, or 빠르게 걸었 (brisk is not read from a verb)
const VERB = /(?<!매)달렸|(?<!건너)뛰었|(?<!(?:빠르게|빨리)\s*)걸었/g;
const COUNT: Record<string, number> = { 한: 1, 두: 2, 세: 3, 네: 4 };
// "30분 전" · "1시간 뒤" · "10분마다" · "10분씩" · "5분 페이스" are not how long, nor "6분 30초" (a pace, or no whole minutes)
const HOW_LONG = '(?!\\s*(?:전|후|뒤|마다|씩|페이스|\\d+\\s*초))';
// "1시간 30분", "1시간 반", "1.5시간", "두 시간 반", "30분"; a digit glued to a digit or dot is part of a longer number ("1.5", "130"),
// 공부한 시간 is not 한 시간, "7시 30분" is a clock time and "키로당 6분" · "페이스 6분" a pace
const TIME = new RegExp(`(?:(?<![\\d.])(\\d+(?:\\.\\d+)?)|(?<![가-힣])([한두세네]))\\s*시간(?:\\s*(반)|\\s*(\\d+)\\s*분|(?!\\s*(?:\\d+\\s*분|반)))${HOW_LONG}` +
  `|(?<![\\d.]|\\d\\s*시\\s*|당\\s*|페이스\\s*)(\\d+)\\s*분${HOW_LONG}`, 'g');
// not 킬로그램 or 킬로칼로리, nor a speed ("시속 6km", "8km/h"); 미터 keeps "킬로미터/h" from matching as "킬로"
const DIST = /(?<![\d.])(?<!(?:시속|평속|속도|속력)\s*)(\d+(?:\.\d+)?)\s*(?:km|키로(?:미터)?|킬로(?:미터)?)(?!미터|\s*(?:그램|칼로리)|\s*\/\s*(?:h|시))/gi;
const INTENSITY = /(가볍게|살살|천천히)|(빡세게|(?<![가-힣])세게|힘들게|고강도)/g; // 거세게 is not 세게
// the clause is no record of the person's own finished exercise: negated or skipped (쉬는 날), not done yet (할 거, 하려고, 하면, 30분이면,
// 했으면 좋겠다, 해볼까, 하자; 아까 is "earlier", 했으니까 a reason), a habit (매일, 보통), someone's report (했대요), or the word means something else
// (봤, 경기, 샀, 등록, 좋아, 다쳤, 닫았, 몸무게; 경기도 is a place). A word ends where no Hangul follows, so 하자마자, 이면도로, 까지 are not these.
const OFF = new RegExp(`${NEG.source}|(?<![가-힣])[안못](?:함|한|감|간|뜀|뛰|뛴|탐|탔|탄|침|쳤|친)|쉬었|쉬어|쉬고|(?<![가-힣])쉬는|빠[졌지짐져]|빼먹|건너뛰|건너뜀|걸렀|거르|스킵|패스|취소|말았|내일|모레|이따|나중|` +
  '다음\\s*(?:주|달|번)|예정|계획|목표|려고|(?:할|갈|뛸|탈|칠|걸을|달릴)\\s*(?:거|게|께|래|까)|(?<![아니])까요?(?![가-힣])|(?:하|가|뛰|치)자(?![가-힣])|고\\s*싶|' +
  '(?:어|해|가|타)야(?:[지겠]|(?![가-힣]))|(?:하|뛰|가|타|치|걸으|달리|으|이)면(?![가-힣])|' +
  '수\\s*[있없]|매일|맨날|매주|보통|평소|항상|주로|마다|(?:[했갔탔쳤왔]|었|았|였)대|봤|보고|보러|보면|보며|봐|시청|중계|응원|관람|직관|경기(?!도)|게임|샀|사러|주문|' +
  '구매|등록|신청|예약|결제|가입|끊었|상담|좋아|싫어|재밌|재미|어때|어떻|추천|배우|궁금|칼로리|다쳤|다치|넘어|부상|아파|아프|통증|닫았|닫혀|휴무|휴관|몸무게|체중|쪘');
// someone else's exercise runs to the sentence end or to the person's own 나는 · 저는 · 난 · 전, whole words ("30분 전" is a time)
const SCOPE = new RegExp(`(${THEIRS.source})|((?<![가-힣])(?:나는|저는|난|(?<!(?:\\d|분|시간|일|주|달|년|조금|아까|얼마|한참|며칠|오래)\\s*)전)(?![가-힣]))`, 'g');

// rule 9 lends a bare time only to a clause that is nothing else: the time, 운동, 동안, 만에, an about-word, a particle and a doing verb
// ("1시간 운동했어요", "가볍게 1시간 했어요"; not "30분 사우나했어요", whose minutes are the sauna's). A verb's ending runs to the end of
// its word: left free to stop anywhere, "했는는는…" had four splits per verb and a 60-character clause took seconds
const BARE = /^(?:\s|운동|동안|만에|정도|쯤|간|을|를|은|는|도|만|(?:했|탔|쳤)[가-힣]{0,3}(?![가-힣])|하고|해요?|함|합니다)*$/;
const minutes = (m: RegExpMatchArray) => m[5] ? Number(m[5]) : Math.round((m[1] ? Number(m[1]) : COUNT[m[2]]) * 60) + (m[3] ? 30 : 0) + Number(m[4] ?? 0);
const read = (s: string) => ({
  s, off: OFF.test(s), scope: [...s.matchAll(SCOPE)].map(m => (m[1] ? 'theirs' : 'mine')),
  acts: [...s.matchAll(ACT)].map(m => ({ id: WORD_ID[m[0].replace(/\s/g, '')], place: s[m.index! + m[0].length] === '장' })),
  verbs: new Set([...s.matchAll(VERB)].map(m => (m[0] === '걸었' ? 'walk' : 'run'))),
  times: [...s.matchAll(TIME)].map((m): Said => ({ w: m[0], v: minutes(m) })),
  dists: [...s.matchAll(DIST)].map((m): Said => ({ w: m[0], v: Number(m[1]) })),
  ints: [...s.matchAll(INTENSITY)].map((m): Strength => ({ w: m[0], v: m[1] ? 'light' : 'hard' })),
});
type Clause = ReturnType<typeof read> & { sentence: number; theirs: boolean };
const timed = (c: Clause) => c.times.length + c.dists.length > 0;
// names an exercise by more than a place ("헬스장에서"): a table word, or a verb beside a time or distance
const names = (c: Clause) => c.acts.some(x => !x.place) || (c.verbs.size > 0 && timed(c));

export function extractExercise(text: string): { day: 0 | -1 | -2; entries: SaidEntry[]; unread: string[] } {
  const t = typeof text === 'string' ? text : '';
  // a period between digits ("5.2km") ends no clause or sentence: masked with a same-length mark, so the ranges fit t
  const masked = t.replace(/(?<=\d)\.(?=\d)/g, '·'), ranges = cut(masked);
  let sentence = 0, theirs = false;
  const cl: Clause[] = ranges.map(([a, b], k) => {
    if (k && /[.!?\n]/.test(masked.slice(ranges[k - 1][1], a))) { sentence++; theirs = false; }
    const c = { ...read(t.slice(a, b)), sentence, theirs };
    if (/^[^.!?\n]*\?/.test(masked.slice(a))) c.off = true; // a sentence that asks records nothing
    // a clause with a word for someone else is theirs; one that only goes on from theirs is too, until 나는 · 저는 · 난 · 전
    c.theirs = c.scope.includes('theirs') || (theirs && !c.scope.includes('mine'));
    if (c.scope.length) theirs = c.scope.at(-1) === 'theirs';
    return c;
  });
  const unread: string[] = [], made: { e: SaidEntry; from: string }[] = [];
  const back = (w: string) => { const x = w.trim(); if (x && !unread.includes(x)) unread.push(x); };
  const days = new Set([...t.matchAll(DAY)].map(m => DAY_OF[m[0][0]]));
  if (days.size > 1 || FAR.test(t)) {
    for (const c of cl) if (c.acts.length || names(c)) back(c.s);
    if (!unread.length) back(t);
    return { day: 0, entries: [], unread };
  }
  const fill = (e: SaidEntry, time?: Said, dist?: Said, ints: Strength[] = []) => {
    if (time) { if (time.v >= 1 && time.v <= 600) e.min = time.v; else back(time.w); }
    const k = new Set(ints.map(x => x.v)); // "가볍게 … 세게", or one that differs from what the entry has, is handed back
    if (k.size === 1 && (!e.intensity || k.has(e.intensity))) e.intensity = ints[0].v; else ints.forEach(x => back(x.w));
    if (dist) { if (activityById[e.id].dist && dist.v >= 0.1 && dist.v <= 100) e.distKm = dist.v; else back(dist.w); }
  };
  let prev: SaidEntry | null = null; // the previous clause's one entry, said with no time or distance
  cl.forEach((c, k) => {
    const own = prev && cl[k - 1].sentence === c.sentence ? prev : null, next = cl[k + 1]?.sentence === c.sentence ? cl[k + 1] : null;
    prev = null;
    // "헬스 바빠서 / 못 갔어요", "요가원 갔는데 / 문 닫았어요": a clause goes with the next one when that one names nothing of its
    // own and is negated, skipped or not done; after 에서 or 데, also when it is someone else's ("계단에서 / 친구가 넘어졌어요")
    const led = next && !next.acts.length && !timed(next) && (next.off || (next.theirs && /(?:에서|데)$/.test(c.s.trim())));
    if (c.theirs || c.off || led) { if (c.acts.length || timed(c) || c.ints.length) back(c.s); return; }
    const table = c.acts.filter(x => !x.place).map(x => x.id), verb = timed(c) && c.verbs.size === 1 ? [...c.verbs][0] : null;
    // 뛰었 beside a walking word, 걸었 beside 러닝, or both verbs: which one is unclear
    if (timed(c) && (c.verbs.size > 1 || (c.verbs.size && table.some(id => activityById[id].dist && (id === 'run') !== c.verbs.has('run'))))) { back(c.s); return; }
    // a place ("헬스장에서") names the exercise only when nothing else does, in its clause or the next one of its sentence, and
    // a place clause ending in 에서 needs a time, a distance or 운동 after it ("헬스장에서 / 친구 만났어요" is no workout)
    const place = !next || (!names(next) && (!/에서$/.test(c.s.trim()) || timed(next) || /운동/.test(next.s)));
    const ids = [...new Set(table.length ? table : verb ? [verb] : place ? c.acts.map(x => x.id) : [])];
    if (!ids.length) {
      if (!timed(c) && !c.ints.length) return;
      // a bare time or distance is the previous clause's one activity's ("헬스장에서 / 1시간 운동했어요")
      const rest = [...c.times, ...c.dists, ...c.ints].reduce((s, x) => s.replace(x.w, ''), c.s);
      if (!own || !timed(c) || c.times.length > 1 || c.dists.length > 1 || !BARE.test(rest)) { back(c.s); return; }
      fill(own, c.times[0], c.dists[0], c.ints);
      return;
    }
    if (ids.length === 1) {
      if (c.times.length > 1 || c.dists.length > 1) { back(c.s); return; }
      const e: SaidEntry = { id: ids[0] };
      fill(e, c.times[0], c.dists[0], c.ints); made.push({ e, from: c.s });
      if (!timed(c)) prev = e;
      return;
    }
    // two or more: no time, or one time each in the order said; a shared time or a distance is not split
    if (c.dists.length || (c.times.length && c.times.length !== ids.length)) { back(c.s); return; }
    ids.forEach((id, i) => { const e: SaidEntry = { id }; fill(e, c.times[i]); made.push({ e, from: c.s }); });
    c.ints.forEach(x => back(x.w));
  });
  for (const { from } of made.slice(10)) back(from); // ten entries at most
  if (!made.length && !unread.length) back(t);
  const entries = made.slice(0, 10).map(({ e }): SaidEntry => ({ id: e.id, ...(e.min !== undefined ? { min: e.min } : {}),
    ...(e.intensity ? { intensity: e.intensity } : {}), ...(e.distKm !== undefined ? { distKm: e.distKm } : {}) })); // the card's key order
  return { day: days.size ? [...days][0] : 0, entries, unread };
}
