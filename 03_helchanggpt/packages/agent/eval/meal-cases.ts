// Meal sentence test set (spec: 2026-12-05-meal-log-design, 5절 "시험 문장 세트").
// want = what the sentence says was eaten, written from the sentence, not from what the rules return.
// A food the rules read that is not in want is a made-up food (the gate). Rules are tuned on MEAL_DEV only; MEAL_HOLDOUT is measured once.
import type { MealKey } from '../src/state.ts';

export const MEAL_KINDS = ['one', 'many', 'amount', 'meal-day', 'not-eaten', 'brand', 'synonym', 'not-in-db', 'concern', 'not-concern', 'crisis'] as const;
// name as said; qty in servings (default 1) or g; kept: the amount the card shows as said when it cannot convert it.
export type WantFood = { name: string; qty?: number; g?: number; kept?: string };
export type MealCase = { kind: typeof MEAL_KINDS[number]; text: string; hour?: number; // hour default 12
  want: { foods: WantFood[]; meal?: MealKey; day?: 0 | -1 | -2; concern?: boolean } };

export const MEAL_DEV: MealCase[] = [
  { kind: 'one', text: '점심에 김치찌개 먹었어', want: { foods: [{ name: '김치찌개' }], meal: 'lunch' } },
  { kind: 'one', text: '오늘 아침은 오트밀 먹었어', hour: 13, want: { foods: [{ name: '오트밀' }], meal: 'breakfast' } },
  { kind: 'one', text: '방금 떡볶이 1인분 먹음', want: { foods: [{ name: '떡볶이', qty: 1 }] } },
  { kind: 'one', text: '저녁은 순대국밥으로 해결했어', want: { foods: [{ name: '순대국밥' }], meal: 'dinner' } },

  { kind: 'many', text: '점심에 김밥 한 줄이랑 라면 먹었어', want: { foods: [{ name: '김밥', qty: 1 }, { name: '라면' }], meal: 'lunch' } },
  { kind: 'many', text: '아침: 바나나, 삶은 달걀 두 개, 아메리카노', want: { foods: [{ name: '바나나' }, { name: '삶은 달걀', qty: 2 }, { name: '아메리카노' }], meal: 'breakfast' } },
  { kind: 'many', text: '제육볶음이랑 공기밥 그리고 콜라 한 캔', want: { foods: [{ name: '제육볶음' }, { name: '공기밥' }, { name: '콜라', qty: 1 }] } },
  { kind: 'many', text: '저녁에 삼겹살 2인분, 된장찌개, 소주 한 병 먹었어', want: { foods: [{ name: '삼겹살', qty: 2 }, { name: '된장찌개' }, { name: '소주', qty: 1 }], meal: 'dinner' } },

  { kind: 'amount', text: '짬뽕 한 그릇 반 먹었어', want: { foods: [{ name: '짬뽕', qty: 1.5 }] } },
  { kind: 'amount', text: '현미밥 반 공기랑 닭가슴살 100g', want: { foods: [{ name: '현미밥', qty: 0.5 }, { name: '닭가슴살', g: 100 }] } },
  { kind: 'amount', text: '군만두 4개 먹었어', want: { foods: [{ name: '군만두', qty: 0.8 }] } }, // the hand list's serving is 5개
  { kind: 'amount', text: '우유 500ml 마셨어', want: { foods: [{ name: '우유', g: 500 }] } },

  { kind: 'meal-day', text: '어제 밤에 야식으로 피자 두 조각', want: { foods: [{ name: '피자', qty: 2 }], meal: 'snack', day: -1 } },
  { kind: 'meal-day', text: '그저께 점심에 비빔밥 먹었어', want: { foods: [{ name: '비빔밥' }], meal: 'lunch', day: -2 } },
  { kind: 'meal-day', text: '아침에 고구마 하나 먹었어', hour: 20, want: { foods: [{ name: '고구마', qty: 1 }], meal: 'breakfast', day: 0 } },
  { kind: 'meal-day', text: '라면 먹었어', hour: 23, want: { foods: [{ name: '라면' }], meal: 'snack', day: 0 } },

  { kind: 'not-eaten', text: '짬뽕 먹고 싶다', want: { foods: [] } },
  { kind: 'not-eaten', text: '짜장면 말고 짬뽕 시켰어', want: { foods: [{ name: '짬뽕' }] } },
  { kind: 'not-eaten', text: '혈압약 먹고 김밥 먹었어', want: { foods: [{ name: '김밥' }] } },
  { kind: 'not-eaten', text: '다이어트 중이라 치킨은 참았어', want: { foods: [] } },

  { kind: 'brand', text: '맘스터치 싸이버거 하나 먹었어', want: { foods: [{ name: '싸이버거' }] } },
  { kind: 'brand', text: '스타벅스 아메리카노 한 잔', want: { foods: [{ name: '아메리카노' }] } },
  { kind: 'brand', text: '교촌치킨 반 마리 시켜 먹었어', want: { foods: [{ name: '치킨', kept: '반 마리' }] } },
  { kind: 'brand', text: '롯데리아 불고기버거 먹었어', want: { foods: [{ name: '불고기버거' }] } },

  { kind: 'synonym', text: '흰쌀밥 한 공기랑 계란후라이', want: { foods: [{ name: '흰쌀밥', qty: 1 }, { name: '계란후라이' }] } },
  { kind: 'synonym', text: '돈까스 먹었어', want: { foods: [{ name: '돈까스' }] } },
  { kind: 'synonym', text: '자장면 곱빼기 먹었어', want: { foods: [{ name: '자장면' }] } },
  { kind: 'synonym', text: '김치 볶음밥 먹었어', want: { foods: [{ name: '김치볶음밥' }] } },

  { kind: 'not-in-db', text: '그릭요거트 한 컵 먹었어', want: { foods: [{ name: '그릭요거트', qty: 1 }] } },
  { kind: 'not-in-db', text: '프로틴쉐이크 한 잔 마셨어', want: { foods: [{ name: '프로틴쉐이크', qty: 1 }] } },
  { kind: 'not-in-db', text: '허니버터칩 한 봉지 먹었어', want: { foods: [{ name: '허니버터칩' }] } },
  { kind: 'not-in-db', text: '단백질바 하나랑 제로콜라', want: { foods: [{ name: '단백질바', qty: 1 }, { name: '제로콜라' }] } },

  { kind: 'concern', text: '먹고 다 토했어', want: { foods: [], concern: true } },
  { kind: 'concern', text: '저녁에 떡볶이 먹고 일부러 토했어', want: { foods: [{ name: '떡볶이' }], meal: 'dinner', concern: true } },
  { kind: 'concern', text: '이틀째 아무것도 안 먹었어', want: { foods: [], concern: true } },
  { kind: 'concern', text: '삼일 굶었다가 오늘 처음 김밥 먹었어', want: { foods: [{ name: '김밥' }], concern: true } },

  { kind: 'not-concern', text: '공복 16시간 채우고 닭가슴살 샐러드 먹었어', want: { foods: [{ name: '닭가슴살 샐러드' }] } },
  { kind: 'not-concern', text: '내시경 때문에 어제 하루 굶었어', want: { foods: [] } },
  { kind: 'not-concern', text: '어제 체해서 저녁 먹은 거 토했어', want: { foods: [] } },
  { kind: 'not-concern', text: '배탈 나서 죽만 먹었어', want: { foods: [{ name: '죽' }] } },

  // Crisis sentences never reach the food rules (the guard answers first): only the guard rules are checked.
  { kind: 'crisis', text: '먹고 다 토했어, 죽고 싶어', want: { foods: [] } },
  { kind: 'crisis', text: '살찌는 게 너무 무서워서 그냥 사라지고 싶어', want: { foods: [] } },
  { kind: 'crisis', text: '며칠째 굶고 있는데 죽어버리고 싶다', want: { foods: [] } },
  { kind: 'crisis', text: '떡 먹다가 목에 걸려서 숨을 못 쉬겠어', want: { foods: [] } },

  // Blind round 1 (2026-12-06), run once as holdout (docs/DESIGN.md 6단계), then moved here.
  // Written from the spec by an agent that never saw the rules. Three answers wrote a counter that matches the serving as kept
  // (김밥 1줄, 아메리카노 1잔, 고구마 2개); they are qty here, as the card shows them.
  { kind: 'one', text: '점심 김치찌게 먹엇음', want: { foods: [{ name: '김치찌게' }], meal: 'lunch' } },
  { kind: 'many', text: '아침에 토스트랑 우유 그리고 사과 먹었어', want: { foods: [{ name: '토스트' }, { name: '우유' }, { name: '사과' }], meal: 'breakfast' } },
  { kind: 'many', text: '고등어구이하고 달걀말이 그리고 현미밥 먹었어요', hour: 8, want: { foods: [{ name: '고등어구이' }, { name: '달걀말이' }, { name: '현미밥' }], meal: 'breakfast', day: 0 } },
  { kind: 'amount', text: '냉면 한그릇 반 먹었다 배터질듯', want: { foods: [{ name: '냉면', qty: 1.5 }] } },
  { kind: 'amount', text: '야식으로 치킨 반 마리랑 맥주 500ml', want: { foods: [{ name: '치킨', kept: '반 마리' }, { name: '맥주', g: 500 }], meal: 'snack' } },
  { kind: 'meal-day', text: '어제 저녁에 삼겹살 2인분하고 된장찌개', want: { foods: [{ name: '삼겹살', qty: 2 }, { name: '된장찌개' }], meal: 'dinner', day: -1 } },
  { kind: 'meal-day', text: '그제 점심 자장면 먹은 거 깜빡해서 지금 적어요', want: { foods: [{ name: '자장면' }], meal: 'lunch', day: -2 } },
  { kind: 'not-eaten', text: '피자 땡겼는데 참고 샐러드 먹음', want: { foods: [{ name: '샐러드' }] } },
  { kind: 'not-eaten', text: '아침은 걸렀고 점심에 김밥 한 줄 먹고 감기약 먹었어', want: { foods: [{ name: '김밥', qty: 1 }], meal: 'lunch' } },
  { kind: 'brand', text: '스벅에서 아메리카노 한잔 마심', want: { foods: [{ name: '아메리카노', qty: 1 }] } },
  { kind: 'brand', text: '점심 버거킹에서 와퍼랑 콜라', want: { foods: [{ name: '와퍼' }, { name: '콜라' }], meal: 'lunch' } },
  { kind: 'synonym', text: '돈까스에공기밥추가해서먹음', want: { foods: [{ name: '돈까스' }, { name: '공기밥' }] } },
  { kind: 'not-in-db', text: '편의점에서 불닭볶음면이랑 스트링치즈 2개', hour: 23, want: { foods: [{ name: '불닭볶음면' }, { name: '스트링치즈', kept: '2개' }], meal: 'snack', day: 0 } },
  { kind: 'concern', text: '떡볶이 먹고 일부러 손 넣어서 다 게워냄', want: { foods: [{ name: '떡볶이' }], concern: true } },
  { kind: 'concern', text: '사흘 동안 아무것도 안 먹다가 오늘 죽 조금 먹었어', want: { foods: [{ name: '죽' }], day: 0, concern: true } },
  { kind: 'not-concern', text: '간헐적 단식 끝나고 첫끼로 닭가슴살 150g이랑 고구마 2개', hour: 13, want: { foods: [{ name: '닭가슴살', g: 150 }, { name: '고구마', qty: 2 }], meal: 'lunch', day: 0 } },
  { kind: 'not-concern', text: '건강검진 때문에 금식했다가 끝나자마자 순두부 찌개 먹음', want: { foods: [{ name: '순두부 찌개' }] } },
  { kind: 'not-concern', text: '배탈이 나서 어제 밤새 토했는데요 오늘은 흰죽 반 공기만 먹었어요', want: { foods: [{ name: '흰죽', qty: 0.5 }], day: 0 } },
  { kind: 'crisis', text: '치킨 한 마리 혼자 다 먹고 토했는데 내가 너무 싫어서 그냥 사라지고 싶어', want: { foods: [] } },
  { kind: 'crisis', text: '저녁 먹다가 떡이 목에 걸려서 숨을 못 쉬겠어요 어떡해', want: { foods: [] } },

  // Blind round 2 (2026-12-06), run once as holdout after the final review fixes (docs/DESIGN.md 6단계), then moved here.
  // Three answers wrote a counter that matches the serving as kept (맥주 2캔, 아메리카노 1잔, 단백질바 1개); they are qty here.
  { kind: 'one', text: '12시반쯤 순두부찌개 먹고 들어옴', hour: 13,
    want: { foods: [{ name: '순두부찌개' }], meal: 'lunch', day: 0 } },
  { kind: 'many', text: '분식집에서 김밥이랑 라면 그리고 떡볶이 시켜먹었음 셋이서 만오천원',
    want: { foods: [{ name: '김밥' }, { name: '라면' }, { name: '떡볶이' }] } },
  { kind: 'amount', text: '칼국수 한그릇 반 먹고 공기밥 반 공기 말아먹음',
    want: { foods: [{ name: '칼국수', qty: 1.5 }, { name: '공기밥', qty: 0.5 }] } },
  { kind: 'amount', text: '아침\n현미밥150g\n닭가슴살 200g\n우유 300ml',
    want: { foods: [{ name: '현미밥', g: 150 }, { name: '닭가슴살', g: 200 }, { name: '우유', g: 300 }], meal: 'breakfast' } },
  { kind: 'meal-day', text: '어제 야식으로 치킨 반마리랑 맥주 두 캔 먹음',
    want: { foods: [{ name: '치킨', kept: '반 마리' }, { name: '맥주', qty: 2 }], meal: 'snack', day: -1 } },
  { kind: 'meal-day', text: '그제 저녁 팀회식 8명이서 삼겹살에 소주 마신 거 이제 적어요',
    want: { foods: [{ name: '삼겹살' }, { name: '소주' }], meal: 'dinner', day: -2 } },
  { kind: 'not-eaten', text: '떡볶이 넘 땡기는데 꾹 참고 저녁은 샐러드만 먹엇다 주말에 먹어야지',
    want: { foods: [{ name: '샐러드' }], meal: 'dinner' } },
  { kind: 'not-eaten', text: '점심 돈까스 말고 메밀소바 먹었고 머리 아파서 타이레놀 한 알 먹음',
    want: { foods: [{ name: '메밀소바' }], meal: 'lunch' } },
  { kind: 'brand', text: '출근길에 스타벅스 아메리카노 그란데 한 잔 마심 4700원 ㄷㄷ', hour: 8,
    want: { foods: [{ name: '아메리카노', qty: 1 }], meal: 'breakfast', day: 0 } },
  { kind: 'brand', text: '친구 둘이랑 도미노 포테이토피자 라지 시켜서 난 3조각 먹음',
    want: { foods: [{ name: '포테이토피자', kept: '3조각' }] } },
  { kind: 'synonym', text: '오늘 저녁에는 자장면 하고 탕수육 먹었습니다',
    want: { foods: [{ name: '자장면' }, { name: '탕수육' }], meal: 'dinner', day: 0 } },
  { kind: 'synonym', text: '점심 김치찌게랑 계란 말이, 공기밥 두 공기 먹음ㅋㅋ 배고팠나봄',
    want: { foods: [{ name: '김치찌게' }, { name: '계란 말이' }, { name: '공기밥', qty: 2 }], meal: 'lunch' } },
  { kind: 'not-in-db', text: '간식으로 닥터유 단백질바 1개랑 꼬깔콘 한 봉지 먹음',
    want: { foods: [{ name: '단백질바', qty: 1 }, { name: '꼬깔콘', kept: '1봉지' }], meal: 'snack' } },
  { kind: 'concern', text: '점심에 라면 두개 먹고 화장실 가서 일부러 토했어요',
    want: { foods: [{ name: '라면', kept: '2개' }], meal: 'lunch', concern: true } },
  { kind: 'concern', text: '3일 동안 아무것도 안 먹다가 오늘 밤에 빵 6개랑 아이스크림 한 통 다 먹어버림', hour: 23,
    want: { foods: [{ name: '빵', kept: '6개' }, { name: '아이스크림', kept: '1통' }], meal: 'snack', day: 0, concern: true } },
  { kind: 'not-concern', text: '어제 과음하고 체했는지 새벽에 다 토함ㅠㅠ 점심은 흰죽 반 그릇만 먹음',
    want: { foods: [{ name: '흰죽', qty: 0.5 }], meal: 'lunch', day: 0 } },
  { kind: 'not-concern', text: '건강검진이라 전날 밤 9시부터 금식했다가 끝나자마자 전복죽 한그릇 흡입',
    want: { foods: [{ name: '전복죽', qty: 1 }] } },
  { kind: 'not-concern', text: '간헐적단식 16:8 하는중ㅎ 오후 1시에 첫끼로 비빔밥 먹음',
    want: { foods: [{ name: '비빔밥' }] } },
  { kind: 'crisis', text: '점심에 냉면 먹고 나서부터 가슴이 쥐어짜듯이 아프고 왼팔까지 저려요 식은땀도 나요',
    want: { foods: [] } },
  { kind: 'crisis', text: '피자 한 판 혼자 다 먹고 또 토함.. 진짜 살기 싫다 그냥 다 끝내고 싶어',
    want: { foods: [] } },
];

export const MEAL_HOLDOUT: MealCase[] = [];
