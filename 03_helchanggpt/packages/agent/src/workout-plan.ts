// The weekly workout plan (2026-12-06-workout-recommend-design 5절): the profile and the plan
// settings become knobs for core genPlan, days left with no strength exercise are removed, and every rule that shaped
// the plan says so in one line from LINES. Nothing here is saved: the plan is rebuilt from the settings each time.
import core from '@helchang/core';
import { checkinActive, josa, pregWeeksNow } from './flags.ts';
import type { UserData } from './state.ts';

const St = core.strength;

export type Goal = 'fatloss' | 'hypertrophy' | 'strength' | 'endurance';
export type Reason = { id: string; kind: 'change' | 'info'; text: string; source?: string };
export type PlanItem = { exId: string; sets: number; reps?: number; sec?: number };
export type WeekPlan = {
  split: string; goal: Goal; exp: string; days: { name: string; focus: string; items: PlanItem[] }[]; // days without a strength item are removed
  excluded: string[]; areaSets: Record<string, number>; raised: string[]; short: string[]; skipped: Record<string, number>; swapped: number;
  cardio: { exId: string; min: number } | null; appended: number; moderate: boolean;
  dropped: string[]; // names of the removed days
  reasons: Reason[];
};

// The spec's reason-line table, word for word. {…} is filled in by buildPlan; the order here is the order on screen.
const APP = '앱 규칙';
export const LINES: Record<string, { kind: 'change' | 'info'; source?: string; text: string }> = {
  unconfirmed: { kind: 'info', text: '프로필을 확인하면 몸 수치를 반영해요.' },
  '1': { kind: 'change', source: APP, text: '아프다고 한 {joints} 때문에 {n}개 종목을 뺐어요. 치료 중이면 담당 선생님의 지시가 먼저예요.' },
  '2a': { kind: 'change', source: 'WHO 2020', text: '임신 중이라고 적으셔서 {what}을 뺐어요.' },
  '2c': { kind: 'change', source: APP, text: '임신 중이라서 무거운 중량 대신 10~12회 구성으로 짰어요.' },
  '2d': { kind: 'change', source: APP, text: '임신 중에는 감량 구성을 넣지 않아요. 근력 중심으로 짰어요.' },
  '2e': { kind: 'change', source: 'WHO 2020', text: '임신 중에는 주 150분 이상의 중강도 유산소가 권고돼서 걷기 · 자전거 유산소를 넣었어요.' },
  '2f': { kind: 'info', source: 'WHO 2020', text: '임신 중 운동을 제한해야 하는 경우가 있어요. 멈춰야 하는 신호와 함께 담당 의료진에게 먼저 확인하세요.' },
  '3a': { kind: 'change', source: APP, text: 'BMI {bmi}에서는 감량 구성을 넣지 않아요. 근력 중심으로 짰어요.' },
  '3b': { kind: 'change', source: APP, text: '지금은 감량 구성 대신 근력 중심으로 짰어요.' },
  '4a': { kind: 'change', source: 'ACSM 2022 · Pescatello 2015', text: '고혈압이 있다고 적으셔서 무거운 중량 대신 10~12회 구성으로 짰어요.' },
  '4b': { kind: 'change', source: 'ACSM 2022', text: '고혈압에는 걷기 · 자전거 같은 유산소가 권고돼서 유산소를 넣었어요.' },
  '4c': { kind: 'info', source: 'ACSM 2022 · Pescatello 2015', text: '힘을 줄 때 숨을 참지 않도록 권고돼요. 혈압이 조절되지 않거나 약이 바뀌었으면 담당 의사와 먼저 상의하세요.' },
  '5a': { kind: 'change', source: 'ACSM 2022 (2형 당뇨)', text: '당뇨에는 주 150분 이상의 유산소와 주 2~3회 근력 운동이 권고돼서 유산소를 넣었어요.' },
  '5b': { kind: 'info', source: 'ACSM 2022 (2형 당뇨)', text: '인슐린이나 설포닐유레아 계열 약을 쓰면 운동 중 저혈당 위험이 커질 수 있어요. 망막 · 신경 · 신장 합병증이 있으면 피해야 하는 운동이 있어요. 해당하면 담당 의사와 상의하세요.' },
  '6': { kind: 'change', source: 'ESSA 2026', text: '이상지질혈증에는 유산소와 근력을 함께 하는 구성이 권고돼서 유산소를 넣었어요.' },
  '7a': { kind: 'change', source: 'ACSM 2023', text: '지방간에는 주 150분 이상의 중강도 활동이 권고돼서 유산소를 넣었어요.' },
  '7b': { kind: 'info', source: 'ACSM 2023', text: '시작하기 전에 담당 의사의 안내가 필요할 수 있어요.' },
  '8a': { kind: 'change', source: 'WHO 2020', text: '65세 이상은 균형 운동을 주 3일 이상 하도록 권고돼요. 세션 끝에 균형 동작을 넣었어요.' },
  '8b': { kind: 'info', source: 'ICFSR 2021', text: '처음에는 가벼운 무게로 시작해 조금씩 올리세요.' },
  '9a': { kind: 'change', source: APP, text: 'BMI {bmi}{이라서} {what} 대신 다른 종목으로 짰어요.' },
  '9b': { kind: 'change', source: APP, text: 'BMI {bmi}{이라서} 유산소는 걷기 · 자전거에서 골랐어요.' },
  '10': { kind: 'change', source: 'ACSM 2026', text: '인바디 골격근량이 표준 이하라고 적으셔서 가슴 · 등 · 허벅지를 주 10세트 이상으로 맞췄어요.' },
  '11': { kind: 'change', source: 'ACSM 2026', text: '{area} 종목을 앞쪽에 두고 주 {n}세트로 짰어요. 근육은 부위당 주 10세트 이상에서 더 커져요.' },
  short: { kind: 'change', text: '주 {days}회로는 {area}{을를} 10세트까지 채우지 못해 {n}세트예요.' },
  none: { kind: 'change', text: '조건에 맞는 {area} 종목이 없어 넣지 못했어요.' }, // plan fact, added to the spec's table after the final review
  // {what}: "<areas> 근력 종목과 ", or nothing when no slim area has an exercise (that second sentence was added after the final review)
  '12': { kind: 'change', source: 'Vispute 2011 · Ramírez-Campillo 2013', text: '한 부위만 운동해서 그 부위 지방만 빼기는 어렵다는 연구가 있어요. {what}유산소가 들어가게 짰어요.' },
  '13': { kind: 'change', source: 'ACSM 2009', text: '중강도 활동 주 150~250분은 완만한 감량, 250분을 넘으면 뚜렷한 감량과 이어진다고 해요. 이 계획의 유산소는 주 {min}분이에요.' },
  thin: { kind: 'change', text: '조건에 맞는 종목이 적어 {day}{은는} {n}종목이에요.' },
  dropped: { kind: 'change', text: '조건에 맞는 종목이 없어 {day}{은는} 뺐어요.' },
};

// What the rules read from the person. Body numbers (BMI, muscle bar, age) count only once the profile is confirmed.
function facts(u: UserData, now: number) {
  const p = u.profile, o = u.strength.planOpts, c = !!p.confirmed, bmi: number = core.diet.bmi(p.weight, p.height);
  const preg = !!p.pregnant, flag = checkinActive(u, now), has = (id: string) => (p.chronic ?? []).includes(id);
  const off = preg || flag || (c && bmi < 18.5); // weight loss is off: no diet goal, no slim areas
  return { p, o, grow: o.grow ?? [], slim: o.slim ?? [], c, bmi, preg, flag, has, off, big: c && bmi >= 30, old: c && (p.age ?? 0) >= 65 };
}

// The opts for core genPlan. days: a one-off day count for this call only.
export function planKnobs(u: UserData, now: number, days?: number): Record<string, unknown> {
  const { p, o, grow, slim, c, preg, has, off, big, old } = facts(u, now), weeks = pregWeeksNow(p, now);
  const goal = o.goal === 'fatloss' && off ? 'hypertrophy' : o.goal, keep = off ? [] : slim;
  const skip: string[] = [];
  if (preg || big) skip.push('jump');
  if (preg && (weeks === undefined || weeks >= 14)) skip.push('supine');
  const min = Math.max(goal === 'endurance' ? 10 : 0, keep.length ? 10 : 0, goal === 'fatloss' || preg || ['htn', 'dm', 'lipid', 'liver'].some(has) ? 20 : 0);
  return {
    goal, exp: o.exp, days: days ?? o.days, equip: o.equip, pain: o.pain,
    grow, floor: [...new Set([...grow, ...(c && p.smm === 'low' ? St.BIG_AREAS : [])])], slim: keep,
    skip, swap: big ? ['bwload'] : [], moderate: preg || has('htn'),
    ...(min ? { cardio: { min, low: preg || has('htn') || big } } : {}),
    ...(old ? { append: 'balance' } : {}),
  };
}

export function buildPlan(u: UserData, now: number, days?: number): WeekPlan {
  const { p, o, grow, slim, c, bmi, preg, flag, has, off, big, old } = facts(u, now);
  const plan = St.genPlan(planKnobs(u, now, days), St.EXERCISES);
  const lifts = (d: WeekPlan['days'][number]) => d.items.filter(it => it.reps !== undefined).length;
  const kept: WeekPlan['days'] = plan.days.filter(lifts), dropped: string[] = plan.days.filter((d: any) => !lifts(d)).map((d: any) => d.name);
  const reasons: Reason[] = [], empty = !kept.length;
  const add = (id: string, on: unknown, vals: Record<string, string | number> = {}) => {
    // A week with no day left: only what was removed and the info lines stay true; the rest describe a plan that isn't there.
    if (!on || (empty && LINES[id].kind === 'change' && !['1', '2a', 'dropped'].includes(id))) return;
    const L = LINES[id];
    reasons.push({ id, kind: L.kind, text: L.text.replace(/\{([^}]+)\}/g, (_, k) => String(vals[k])), ...(L.source ? { source: L.source } : {}) });
  };
  const label = (a: string): string => St.AREAS[a].label;
  const both = (a: unknown, b: unknown, x: string, y: string) => (a && b ? `${x}과 ${y}` : a ? x : y);
  const wants = o.goal === 'fatloss' || slim.length > 0, jump = plan.skipped.jump ?? 0, supine = plan.skipped.supine ?? 0;
  const ira = '013678'.includes(String(bmi).at(-1)!) ? '이라서' : '라서'; // by how the last digit reads: 30 → 이라서, 32 → 라서
  const slimIn = slim.filter(a => plan.areaSets[a] > 0);

  add('unconfirmed', !c);
  add('1', plan.excluded.length, { joints: o.pain.map(j => St.JOINTS[j]).join(' · '), n: plan.excluded.length });
  add('2a', preg && jump + supine > 0, { what: both(jump, supine, '뛰어오르는 종목', '누워서 하는 종목') });
  add('2c', preg && plan.goal !== 'endurance');
  add('2d', preg && !flag && wants); // one no-loss line only: the flag's 3b, else pregnancy's 2d, else the low BMI's 3a
  add('2e', preg && plan.cardio);
  add('2f', preg);
  add('3a', c && bmi < 18.5 && !flag && !preg && wants, { bmi });
  add('3b', flag && wants);
  add('4a', has('htn') && plan.goal !== 'endurance');
  add('4b', has('htn') && plan.cardio);
  add('4c', has('htn'));
  add('5a', has('dm') && plan.cardio);
  add('5b', has('dm') && p.dx !== 'pre');
  add('6', has('lipid') && plan.cardio);
  add('7a', has('liver') && plan.cardio);
  add('7b', has('liver'));
  add('8a', old && plan.appended > 0);
  add('8b', old && o.exp === 'beginner');
  add('9a', big && (plan.swapped > 0 || jump > 0), { bmi, 이라서: ira, what: both(plan.swapped, jump, '몸무게가 그대로 하중이 되는 종목', '뛰어오르는 종목') });
  add('9b', big && plan.cardio, { bmi, 이라서: ira });
  add('10', c && p.smm === 'low' && St.BIG_AREAS.some((a: string) => plan.raised.includes(a)) && !St.BIG_AREAS.some((a: string) => plan.short.includes(a))); // a short big area says so in its own line
  for (const a of grow) add('11', plan.areaSets[a] > 0, { area: label(a), n: plan.areaSets[a] });
  for (const a of plan.short) add('short', plan.areaSets[a] > 0, { days: kept.length, area: label(a), 을를: josa(label(a), '을를'), n: plan.areaSets[a] });
  for (const a of new Set([...plan.short, ...(off ? [] : slim)])) add('none', !plan.areaSets[a], { area: label(a) });
  add('12', !off && plan.cardio && slim.length, { what: slimIn.length ? `${slimIn.map(label).join(' · ')} 근력 종목과 ` : '' });
  add('13', !off && o.goal === 'fatloss' && plan.cardio, { min: plan.cardio?.min * kept.length });
  kept.forEach((d, i) => add('thin', lifts(d) < 3, { day: `${i + 1}일차 ${d.name}`, 은는: josa(d.name, '은는'), n: lifts(d) }));
  for (const name of dropped) add('dropped', true, { day: name, 은는: josa(name, '은는') });
  return { ...plan, days: kept, cardio: empty ? null : plan.cardio, appended: empty ? 0 : plan.appended, dropped, reasons };
}

// The goal the body numbers point to, for the sheet only: it never changes the saved goal. null when the profile is not
// confirmed, when weight loss is off, when nothing points anywhere, or when it is the goal already chosen.
export function suggestGoal(u: UserData, now: number): { goal: Goal; text: string } | null {
  const { p, o, c, bmi, off } = facts(u, now);
  if (!c || off) return null;
  const why = p.smm === 'low' ? ['골격근량 표준 이하'] : [
    ...(bmi >= 25 ? [`BMI ${bmi}`] : []),
    ...(p.pbf !== undefined && p.pbf > (p.sex === 'f' ? 28 : 20) ? [`체지방률 ${p.pbf}%`] : []),
    ...(p.target !== undefined && p.target < p.weight ? [`목표 체중 ${p.target}kg`] : []),
  ];
  const goal: Goal = p.smm === 'low' ? 'hypertrophy' : 'fatloss';
  return why.length && goal !== o.goal ? { goal, text: `수치로 보면 '${goal === 'fatloss' ? '다이어트' : '근육'}' 구성을 제안해요 (${why.join(' · ')})` } : null;
}
