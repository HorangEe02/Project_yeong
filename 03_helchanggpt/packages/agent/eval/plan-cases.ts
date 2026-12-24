// Plan-sheet sentences (spec: 2026-12-06-workout-recommend-design, 5절 "한 문장 입력").
// want = every value the sentence states, written from the sentence. Any other extracted value is a wrong value.
// unread = how many words the sheet must hand back. Rules are tuned on PLAN_DEV only; PLAN_HOLDOUT is measured once.
import type { PlanFound } from '../src/plan-sheet.ts';

export type PlanCase = { kind: 'area' | 'goal' | 'days' | 'place' | 'pain' | 'trap'; text: string; want: PlanFound; unread?: number };
export const PLAN_DEV: PlanCase[] = [
  { kind: 'area', text: '주 4회 가고 엉덩이 키우고 뱃살은 빼고 싶어요. 집에서 덤벨로 해요.', want: { days: 4, grow: ['glutes'], slim: ['abs'], place: 'home' } },
  { kind: 'area', text: '가슴이랑 어깨 키우고 싶어요', want: { grow: ['chest', 'shoulders'] } },
  { kind: 'area', text: '팔뚝살이랑 허벅지살 빼고 싶어요', want: { slim: ['arms', 'thighs'] } },
  { kind: 'area', text: '엉덩이는 키우고 싶은데 허벅지는 줄이고 싶어요', want: { grow: ['glutes'], slim: ['thighs'] } },
  { kind: 'area', text: '복근 만들고 싶어요', want: { grow: ['abs'] } },
  { kind: 'area', text: '종아리 알 빼고 싶어요', want: { slim: ['calves'] } },
  { kind: 'area', text: '하체랑 등 키우고 팔은 얇게 만들고 싶어요', want: { grow: ['thighs', 'back'] }, unread: 1 }, // 얇게 + 만들: both kinds of word in one clause
  { kind: 'area', text: '어깨 위주로 하고 싶어요', want: {}, unread: 1 },
  { kind: 'area', text: '가슴이랑 등이랑 어깨랑 팔 다 키우고 싶어요', want: { grow: ['chest', 'back', 'shoulders'] }, unread: 1 }, // three at most
  { kind: 'area', text: '홈트로 러브핸들 없애고 싶어요', want: { place: 'home', slim: ['abs'] } },
  { kind: 'goal', text: '다이어트가 목표고 헬스장 주 3번 가요', want: { goal: 'fatloss', days: 3, place: 'gym' } },
  { kind: 'goal', text: '살 빼고 싶어요. 맨몸으로만 할게요', want: { goal: 'fatloss', place: 'body' } },
  { kind: 'goal', text: '근육 키우고 싶고 운동은 처음이에요', want: { goal: 'hypertrophy', exp: 'beginner' } },
  { kind: 'goal', text: '헬스 3년 했고 힘을 키우고 싶어요', want: { goal: 'strength', exp: 'advanced' } },
  { kind: 'goal', text: '체력 기르려고 주 5일 헬스장 다녀요', want: { goal: 'endurance', days: 5, place: 'gym' } },
  { kind: 'goal', text: '다이어트 중인데 힘을 키우고 싶어요', want: {}, unread: 2 }, // two goals: neither is filled
  { kind: 'days', text: '주 2회', want: { days: 2 } },
  { kind: 'days', text: '일주일에 세 번 가요', want: { days: 3 } },
  { kind: 'days', text: '주 7회 운동', want: {}, unread: 1 }, // the sheet takes 1-6
  { kind: 'place', text: '집에서 맨몸으로 할 거예요', want: { place: 'body' } },
  { kind: 'place', text: '헬스장이랑 집에서 번갈아 해요', want: {}, unread: 2 },
  { kind: 'pain', text: '무릎이 아파요. 주 2회 운동해요', want: { pain: ['knee'], days: 2 } },
  { kind: 'pain', text: '어깨가 아파서 가슴 위주로 키우고 싶어요', want: { pain: ['shoulder'], grow: ['chest'] } },
  { kind: 'trap', text: '뱃살 빼고 싶어요', want: { slim: ['abs'] } },            // 뱃살 빼: an area, not the 다이어트 goal
  { kind: 'trap', text: '헬스장 등록했어요. 운동 배우고 싶어요', want: { place: 'gym' } }, // 등록, 배우: not 등, 배
  { kind: 'trap', text: '집중해서 운동하고 싶어요', want: {} },                    // 집중: not 집
  { kind: 'trap', text: '팔십 킬로까지 빼고 힙합 댄스도 배워요', want: {} },        // 팔십, 힙합
  { kind: 'trap', text: '체지방률 28%예요', want: {} },                            // a body number, not a goal
  // Blind round 1 (2026-12-06), run once as holdout (docs/DESIGN.md), then moved here
  { kind: 'area', text: '엉덩이 키우고 싶어요', want: { grow: ['glutes'] } },
  { kind: 'area', text: '뱃살 좀 빼고 가슴이랑 어깨는 키우고 싶음', want: { grow: ['chest', 'shoulders'], slim: ['abs'] } },
  { kind: 'area', text: '팔뚝살이 고민이에요ㅠ', want: { slim: ['arms'] } }, // 살 word alone means slim
  { kind: 'area', text: '등 넓히고 싶고 종아리는 가늘게 하고 싶어요', want: { grow: ['back'], slim: ['calves'] } },
  { kind: 'area', text: '복근 운동 하고 싶어요', want: {}, unread: 1 }, // area word, no direction word
  { kind: 'goal', text: '다이어트가 목표예요', want: { goal: 'fatloss' } },
  { kind: 'goal', text: '근육 늘리고 싶어요', want: { goal: 'hypertrophy' } }, // no area word, so no grow list
  { kind: 'goal', text: '체력 좀 키우려구요', want: { goal: 'endurance' } },
  { kind: 'goal', text: '힘이 세지고 싶어요', want: { goal: 'strength' } },
  { kind: 'days', text: '일주일에 세 번 운동해요', want: { days: 3 } },
  { kind: 'days', text: '주 5회 갑니다', want: { days: 5 } },
  { kind: 'place', text: '집에서 홈트만 해요', want: { place: 'home' } },
  { kind: 'place', text: '헬스장 다니는데 주 3회 가요. 살 빼는 중이에요', want: { place: 'gym', days: 3, goal: 'fatloss' } },
  { kind: 'place', text: '맨몸운동 위주로 하려고요', want: { place: 'body' } },
  { kind: 'pain', text: '허리랑 무릎이 자주 아파요', want: { pain: ['lowback', 'knee'] } },
  { kind: 'pain', text: '손목이 좀 안 좋아요', want: { pain: ['wrist'] } },
  { kind: 'trap', text: '집중해서 오래 하고 싶어요', want: {} }, // 집 inside 집중
  { kind: 'trap', text: '3개월 안에 10킬로 감량하고 싶어요', want: { goal: 'fatloss' } }, // numbers are not weekly count
  { kind: 'trap', text: '짐이 많아서 이사 가요', want: {} }, // 짐 as luggage, not gym
  { kind: 'trap', text: '30분씩 4세트 해요', want: {} }, // 4 is sets, not days
  // Hand-written for the 짐 fix (not part of the blind round): gym talk keeps the gym, clear luggage wording does not
  { kind: 'place', text: '짐 많이 다녀요', want: { place: 'gym' } },
  { kind: 'place', text: '짐에 꾸준히 다녀요', want: { place: 'gym' } },
  { kind: 'place', text: '짐 싸게 다니는 중이에요', want: { place: 'gym' } },
  { kind: 'trap', text: '짐 싸느라 운동을 못 했어요', want: {} },
  { kind: 'trap', text: '짐 옮기다가 허리가 아파요', want: { pain: ['lowback'] } },
  { kind: 'trap', text: '짐은 무거워요', want: {} },
  { kind: 'place', text: '짐에서 무거운 거 들어요', want: { place: 'gym' } },
  { kind: 'place', text: '짐에서 많은 운동해요', want: { place: 'gym' } },
  { kind: 'place', text: '짐에서 챙겨 먹어요', want: { place: 'gym' } },
  { kind: 'place', text: '짐에서 무겁게 들어요', want: { place: 'gym' } },
  // Hand-written after the final whole-branch review (2026-12-06), not part of the blind round: negation, 빼고 as leaving out,
  // counting words, two weekly counts, going home
  { kind: 'trap', text: '뱃살 빼고 싶지 않아요', want: {}, unread: 1 },
  { kind: 'trap', text: '살 빼고 싶지 않아요', want: {}, unread: 0 },
  { kind: 'trap', text: '다이어트 안 해요', want: {}, unread: 0 },
  { kind: 'trap', text: '다이어트 말고 근력 위주로', want: {}, unread: 0 },
  { kind: 'trap', text: '가슴은 키우고 싶지 않아요', want: {}, unread: 1 },
  { kind: 'trap', text: '헬스장 못 가요', want: {}, unread: 0 },
  { kind: 'trap', text: '헬스장은 안 다녀요', want: {}, unread: 0 },
  { kind: 'trap', text: '복부 빼고 싶지는 않아요', want: {}, unread: 1 },
  { kind: 'trap', text: '어깨는 키우고 싶진 않아요', want: {}, unread: 1 },
  { kind: 'area', text: '어깨 빼고 다 키우고 싶어요', want: {}, unread: 1 }, // 빼고 then not 싶: leaving out
  { kind: 'area', text: '팔은 빼고 가슴이랑 등 키우고 싶어요', want: { grow: ['chest', 'back'] }, unread: 1 },
  { kind: 'area', text: '가슴, 어깨 등을 키우고 싶어요', want: { grow: ['chest', 'shoulders'] }, unread: 0 }, // 등 right after an area word: "etc."
  { kind: 'trap', text: '근육량 2배로 늘리고 싶어요', want: {}, unread: 0 },
  { kind: 'trap', text: '1등 몸매 만들고 싶어요', want: {}, unread: 0 },
  { kind: 'days', text: '주 3회 하다가 주 5회로 늘리고 싶어요', want: {}, unread: 2 }, // two different counts: neither
  { kind: 'trap', text: '퇴근하고 집 가기 전에 운동해요', want: {} },
  { kind: 'trap', text: '집에 가서 쉬고 싶어요', want: {} },
  // what the rules above must leave alone
  { kind: 'area', text: '가슴, 어깨, 등을 키우고 싶어요', want: { grow: ['chest', 'shoulders', 'back'] } },
  { kind: 'area', text: '종아리는 빼고 싶어요', want: { slim: ['calves'] } },
  { kind: 'area', text: '가슴은 키우고 싶지 않고 등만 키우고 싶어요', want: { grow: ['back'] }, unread: 1 },
  { kind: 'area', text: '유산소는 싫고 가슴 키우고 싶어요', want: { grow: ['chest'] } },
  { kind: 'area', text: '남들 못지않게 어깨 키우고 싶어요', want: { grow: ['shoulders'] } }, // 못지않게 is not a negation
  { kind: 'area', text: '안쪽 허벅지 키우고 싶어요', want: { grow: ['thighs'] } },              // 안쪽 is not 안 + verb
  { kind: 'trap', text: '다이어트 안해요', want: {}, unread: 0 },
  { kind: 'trap', text: '헬스장 못가요', want: {}, unread: 0 },
  { kind: 'trap', text: '근육량 두 배로 늘리고 싶어요', want: {}, unread: 0 },
  { kind: 'days', text: '주 3회 가요. 다음 달에도 주 3회 갈 거예요', want: { days: 3 } },
  { kind: 'place', text: '집에서 가볍게 운동해요', want: { place: 'home' } },
  // Second fix after the whole-branch review (2026-12-06), hand-written, not part of a blind round: lists left out with
  // 빼고, a negation about something else near a place, negated going after a reason, negated goal words and counts, 건 아니
  { kind: 'area', text: '어깨, 팔 빼고 다 키우고 싶어요', want: {}, unread: 2 },
  { kind: 'area', text: '하체, 엉덩이 빼고 상체만 키우고 싶어요', want: {}, unread: 2 },
  { kind: 'area', text: '어깨랑 팔은 빼고 가슴 키우고 싶어요', want: { grow: ['chest'] }, unread: 2 },
  { kind: 'area', text: '가슴이랑 팔 빼고 다 키우고 싶어요', want: {}, unread: 2 },
  { kind: 'place', text: '헬스장이 멀지 않아서 주 3회 가고 집에서는 스트레칭만 해요', want: { days: 3 }, unread: 2 },
  { kind: 'place', text: '헬스장 다닌 지 얼마 안 됐고 집에서는 스트레칭만 해요', want: {}, unread: 2 },
  { kind: 'place', text: '헬스장은 사람이 안 많아서 좋고 집에서는 스트레칭만 해요', want: {}, unread: 2 },
  { kind: 'place', text: '헬스장이 멀지 않아서 주 3회 가요', want: { days: 3 }, unread: 1 },
  { kind: 'trap', text: '헬스장은 시간이 없어서 못 가요', want: {} },
  { kind: 'trap', text: '헬스장은 멀어서 못 가요', want: {} },
  { kind: 'trap', text: '헬스장은 비싸서 못 다녀요', want: {} },
  { kind: 'trap', text: '다이어트는 하고 싶지만 헬스장은 멀어서 못 가요', want: { goal: 'fatloss' } },
  { kind: 'trap', text: '헬스장 다니는 건 아니에요', want: {} },
  { kind: 'trap', text: '근육 키우고 싶지 않아요', want: {} },
  { kind: 'trap', text: '힘 키우고 싶진 않아요', want: {} },
  { kind: 'trap', text: '체력 키우고 싶지는 않아요', want: {} },
  { kind: 'trap', text: '주 3회는 못 가요', want: {} },
  { kind: 'trap', text: '주 5회는 시간이 없어서 못 가요', want: {} },
  { kind: 'trap', text: '뱃살 빼려는 건 아니에요', want: {}, unread: 1 },
  { kind: 'trap', text: '다이어트 하려는 건 아니에요', want: {} },
  { kind: 'area', text: '가슴 키우고 싶은 건 아니고 등 키우고 싶어요', want: { grow: ['back'] }, unread: 1 },
  // what these rules must leave alone
  { kind: 'place', text: '헬스장은 못 가지만 집에서 해요', want: { place: 'home' } },
  { kind: 'place', text: '헬스장 안 가고 집에서 해요', want: { place: 'home' } },
  { kind: 'place', text: '헬스장 말고 집에서 해요', want: { place: 'home' } },
  { kind: 'place', text: '헬스장 다니는데 집에서는 안 해요', want: { place: 'gym' } },
  { kind: 'days', text: '주 2회밖에 못 가요', want: { days: 2 } },
  { kind: 'place', text: '헬스장 주 3회 다니는데 살이 안 빠져요', want: { days: 3, place: 'gym' } },
  { kind: 'pain', text: '무릎이 안 좋아서 헬스장에서 주 2회만 해요', want: { pain: ['knee'], days: 2, place: 'gym' } },
  { kind: 'days', text: '살이 안 빠져서 주 5회 가요', want: { days: 5 } },
  { kind: 'goal', text: '근육 키우고 싶은데 시간이 없어서 못 하고 있어요', want: { goal: 'hypertrophy' } },
  { kind: 'area', text: '뱃살이랑 팔뚝살 빼고 가슴 키우고 싶어요', want: { slim: ['abs', 'arms'], grow: ['chest'] } },
  { kind: 'area', text: '뱃살, 팔 빼고 다 키우고 싶어요', want: { slim: ['abs'] }, unread: 1 },
  { kind: 'area', text: '등이랑 어깨 빼고 싶어요', want: { slim: ['back', 'shoulders'] } },
  // Third fix (2026-12-06), hand-written, not blind: a negation never chooses between two places or counts, someone else's plan fills nothing, and what that must leave alone
  { kind: 'trap', text: '집에서 헬스장까지 멀어서 못 다녀요', want: {}, unread: 2 },
  { kind: 'trap', text: '집에서 가까운 헬스장이 없어서 못 가요', want: {}, unread: 2 },
  { kind: 'trap', text: '집에서 헬스장이 멀어서 못 가요', want: {}, unread: 2 },
  { kind: 'trap', text: '집에서 헬스장이 멀어서 다니지 않아요', want: {}, unread: 2 },
  { kind: 'trap', text: '주말엔 헬스장 가고 평일엔 집에서 하는데 요즘 바빠서 못 가요', want: {}, unread: 2 },
  { kind: 'trap', text: '집에서 안 하고 헬스장 가고 싶은데 너무 멀어요', want: {}, unread: 2 },
  { kind: 'trap', text: '무릎 안 아플 땐 주 4회, 아플 땐 주 2회 해요', want: {}, unread: 2 },
  { kind: 'trap', text: '바쁠 땐 주 2회, 안 바쁠 땐 주 4회 가요', want: {}, unread: 2 },
  { kind: 'trap', text: '주 3회 다니다가 요즘 안 가서 주 5회로 늘리고 싶어요', want: {}, unread: 2 },
  { kind: 'trap', text: '주 3회 운동해도 살이 안 빠져서 주 5회 하려고요', want: {}, unread: 2 },
  { kind: 'trap', text: '주 5회 가고 싶은데 못 가요 주 3회는 가요', want: {}, unread: 2 },
  { kind: 'trap', text: '남편은 주 5회 헬스장 가요', want: {}, unread: 2 },
  { kind: 'trap', text: '친구는 헬스장 다니는데 저는 못 가요', want: {}, unread: 1 },
  { kind: 'trap', text: '언니는 다이어트 중이에요', want: {}, unread: 1 },
  { kind: 'trap', text: '엄마는 뱃살 빼고 싶어 하세요', want: {}, unread: 1 },
  { kind: 'days', text: '친구랑 주 3회 헬스장 가요', want: { days: 3, place: 'gym' } },
  { kind: 'days', text: '친구들이랑 주 2회 헬스장 다녀요', want: { days: 2, place: 'gym' } },
  { kind: 'place', text: '남편하고 같이 집에서 해요', want: { place: 'home' } },
  { kind: 'days', text: '엄마가 운동하래서 주 3회 헬스장 가요', want: { days: 3, place: 'gym' } },
  { kind: 'place', text: '집에서 맨몸으로 해요', want: { place: 'body' } },
  // Blind round 2 (2026-12-06), measured once as holdout on a9c3051: 2 wrong, 5 of 21 missed (docs/DESIGN.md), then moved here
  { kind: 'area', text: '요즘 어깨 넓히고 싶고 허벅지는 좀 얇게 하고싶음', want: { grow: ['shoulders'], slim: ['thighs'] } },
  { kind: 'area', text: '등이랑 가슴 키우고 싶어요. 팔은 말고요', want: { grow: ['back', 'chest'] } }, // negation
  { kind: 'area', text: '옆구리살 진짜 스트레스ㅠㅠ', want: { slim: ['abs'] } },
  { kind: 'area', text: '종아리는 얇게 하고 싶고 힙은 크게 키우고 싶어요', want: { grow: ['glutes'], slim: ['calves'] } },
  { kind: 'goal', text: '체력이 너무 없어서 계단만 올라가도 숨차요ㅠㅠ 체력 좀 길렀으면', want: { goal: 'endurance' } },
  { kind: 'goal', text: '다이어트 하려고요. 근육 늘리는 건 생각 없어요', want: { goal: 'fatloss' } }, // negation
  { kind: 'goal', text: '3대 중량 올리고 싶어서 힘 기르려고 해요', want: { goal: 'strength' } },
  { kind: 'days', text: '일주일에 세 번 정도 갈 수 있을 것 같아요', want: { days: 3 } },
  { kind: 'days', text: '주 7일은 못하고 주5로 할게요', want: { days: 5 } }, // negation
  { kind: 'days', text: '매일은 무리고 주 2회 정도만 하고싶어요', want: { days: 2 } }, // negation
  { kind: 'days', text: '일주일에 4번 운동해요 ㅋㅋ', want: { days: 4 } },
  { kind: 'place', text: '헬스장은 못 가요 집에서 할래요', want: { place: 'home' } }, // negation
  { kind: 'place', text: '맨몸운동만 하고 싶어요 기구 없이', want: { place: 'body' } },
  { kind: 'place', text: '퇴근하고 짐 가서 해요', want: { place: 'gym' } },
  { kind: 'pain', text: '허리가 자주 아파요 ㅠㅠ', want: { pain: ['lowback'] } },
  { kind: 'pain', text: '무릎 나갔어서 스쿼트할때 아파요. 손목은 이제 괜찮아요', want: { pain: ['knee'] } }, // negation
  { kind: 'pain', text: '어깨 아프고 목이 뻐근해요 허리는 괜찮아요', want: { pain: ['shoulder', 'neck'] } }, // negation
  { kind: 'trap', text: '점심시간에 30분씩 하고 싶어요', want: {} }, // 30 is minutes, not weekly count
  { kind: 'trap', text: '친구는 주 5회 헬스장 다니는데 저는 아직 못 정했어요', want: {} }, // someone else's plan
  { kind: 'trap', text: '등산 좋아하는데 집중력 키우고 싶어요', want: {} }, // 등/집 inside other words
];
export const PLAN_HOLDOUT: PlanCase[] = [];
