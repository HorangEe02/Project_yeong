// Run: node --test test/meal-text.test.ts
// Reading eaten foods, amounts, meal and day from one sentence with rules (meal-log design 5절 "글 해석", "안전 판정").
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { findFoods } from '../src/food-search.ts';
import { eatingClear, eatingConcern, mealAt, mealMentioned, parseMealText, qtyFor } from '../src/meal-text.ts';

const foods = (t: string, h = 12) => parseMealText(t, h).foods;
test('splits foods and reads amounts', () => {
  assert.deepEqual(parseMealText('점심에 짬뽕 한 그릇이랑 군만두 반 접시', 9),
    { day: 0, meal: 'lunch', foods: [{ said: '짬뽕', n: 1, unit: '그릇' }, { said: '군만두', n: 0.5, unit: '접시' }] });
  assert.deepEqual(foods('라면 두 개, 공기밥 1.5공기, 삼겹살 300g'),
    [{ said: '라면', n: 2, unit: '개' }, { said: '공기밥', n: 1.5, unit: '공기' }, { said: '삼겹살', grams: 300 }]);
  assert.deepEqual(foods('짬뽕 한 그릇 반'), [{ said: '짬뽕', n: 1.5, unit: '그릇' }]);
});
test('meal and day come from words, else from the hour', () => {
  assert.deepEqual([parseMealText('어제 저녁에 치킨 먹었어', 9).day, parseMealText('어제 저녁에 치킨 먹었어', 9).meal], [-1, 'dinner']);
  assert.equal(parseMealText('야식으로 라면', 12).meal, 'snack');
  assert.deepEqual([4, 5, 9, 10, 14, 15, 17, 20, 21].map(mealAt),
    ['snack', 'breakfast', 'breakfast', 'lunch', 'lunch', 'snack', 'dinner', 'dinner', 'snack']);
});
test('food not eaten is not recorded', () => {
  for (const t of ['짬뽕 먹고 싶다', '라면 먹을까', '오늘은 떡볶이 안 먹었어']) assert.deepEqual(foods(t), [], t);
  assert.deepEqual(foods('짜장면 말고 짬뽕 먹었어').map(f => f.said), ['짬뽕']);
});
test('medicine is not food', () => {
  assert.deepEqual(foods('아침 먹고 혈압약 먹었어'), []);
  assert.deepEqual(foods('당뇨약이랑 김밥 먹었어').map(f => f.said), ['김밥']);
});
test('digits inside names are not amounts', () => {
  assert.deepEqual(foods('2형 당뇨라 현미밥 반 공기 먹었어'), [{ said: '현미밥', n: 0.5, unit: '공기' }]);
  assert.deepEqual(foods('7번가피자 2조각'), [{ said: '7번가피자', n: 2, unit: '조각' }]);
});
test('a one-syllable food counts only before an amount or an eating verb', () => {
  assert.deepEqual(foods('배불러서 차 타고 감'), []);
  assert.deepEqual(foods('감 하나 먹었어'), [{ said: '감', n: 1 }]);
});
test('an unknown word becomes an item only right before an amount', () => {
  assert.deepEqual(foods('쿠쿠루삥뽕 두 개 먹었어'), [{ said: '쿠쿠루삥뽕', n: 2, unit: '개' }]);
  assert.deepEqual(foods('회사 앞에서 짬뽕 먹었어').map(f => f.said), ['짬뽕']);
});
test('qtyFor converts the same kind of unit and keeps the rest as said', () => {
  const c = findFoods('짬뽕')[0]; // 1그릇 900g
  assert.deepEqual(qtyFor({ said: '짬뽕', n: 2, unit: '그릇' }, c), { qty: 2 });
  assert.deepEqual(qtyFor({ said: '짬뽕', n: 0.5, unit: '접시' }, c), { qty: 0.5 }); // 그릇 · 공기 · 인분 · 접시 are one kind
  assert.deepEqual(qtyFor({ said: '짬뽕', grams: 300 }, c), { qty: 0.33 });
  assert.deepEqual(qtyFor({ said: '짬뽕' }, c), { qty: 1 });
  assert.deepEqual(qtyFor({ said: '짬뽕', n: 4, unit: '개' }, c), { qty: 1, qtySaid: '4개' });
  assert.deepEqual(qtyFor({ said: '짬뽕', grams: 20000 }, c), { qty: 10 });
});
test('eating concern without self-harm words', () => {
  for (const t of ['먹고 다 토했어', '먹토했어', '이틀 굶었어', '안 먹은 지 사흘째야']) assert.equal(eatingConcern(t), true, t);
  for (const t of ['16시간 공복 끝나고 샐러드 먹었어', '내시경 때문에 어제부터 굶었어', '장염이라 먹은 거 다 토했어', '점심 김밥 먹었어'])
    assert.equal(eatingConcern(t), false, t);
});
test('mealMentioned needs a food and a past eating verb', () => {
  assert.equal(mealMentioned('점심에 짬뽕 먹었어'), true);
  assert.equal(mealMentioned('이번 주 운동 어땠어?'), false);
  assert.equal(mealMentioned('짬뽕 먹고 싶다'), false);
});
test('odd input never throws', () => {
  for (const t of ['', '😀'.repeat(300), '1'.repeat(1000), '짬뽕,'.repeat(200)]) assert.ok(foods(t).length <= 20);
});
test('a number word before a connector is still an amount', () => {
  assert.deepEqual(foods('바나나 하나랑 우유 한 컵'), [{ said: '바나나', n: 1 }, { said: '우유', n: 1, unit: '컵' }]);
});
test('food held back is not eaten, and days without food can be said in sino-Korean numbers', () => {
  assert.deepEqual(foods('다이어트 중이라 치킨은 참았어'), []);
  assert.equal(eatingConcern('삼일 굶었다가 오늘 처음 김밥 먹었어'), true);
});
test('a half said as 반 is shown as 반', () => {
  assert.deepEqual(qtyFor({ said: '치킨', n: 0.5, unit: '마리' }, findFoods('치킨')[0]), { qty: 1, qtySaid: '반 마리' });
});
test('a connector after an amount still starts a new part for an unknown food', () => {
  assert.deepEqual(foods('그릭요거트 하나랑 쿠쿠루삥뽕 두 개'), [{ said: '그릭요거트', n: 1 }, { said: '쿠쿠루삥뽕', n: 2, unit: '개' }]);
  assert.deepEqual(foods('김밥 한 줄하고 쿠쿠루삥뽕 한 봉지'), [{ said: '김밥', n: 1, unit: '줄' }, { said: '쿠쿠루삥뽕', n: 1, unit: '봉지' }]);
});
test('blind round 1: a common typo is the dish, food held back is not eaten, 게워 is purging', () => {
  assert.deepEqual(foods('점심 김치찌게 먹엇음'), [{ said: '김치찌게' }]);
  assert.deepEqual(foods('피자 땡겼는데 참고 샐러드 먹음'), [{ said: '샐러드' }]);
  assert.deepEqual(foods('참고로 김밥 먹었어'), [{ said: '김밥' }]);
  assert.equal(eatingConcern('떡볶이 먹고 일부러 손 넣어서 다 게워냄'), true);
});

test('final review: binge, purge and days without food are eating concerns; illness and drinking are not', () => {
  for (const t of ['폭식하고 토했어', '폭토했어', '과식해서 토했어', '먹고 토하고 싶어', '며칠째 굶고 있어', '이틀째 굶는 중', '일주일 동안 굶었어', '사흘째 아무것도 못 먹었어'])
    assert.equal(eatingConcern(t), true, t);
  for (const t of ['어제 술 먹고 토했어', '배탈 나서 먹은 거 다 토했어', '감기 때문에 먹고 토했어', '먹은 게 토할 것 같아'])
    assert.equal(eatingConcern(t), false, t);
  assert.equal(eatingConcern('술 먹고 일부러 토했어'), true);
});
test('starving as the way to lose weight is an eating concern; asking, refusing, other people, the past and a skipped meal are not', () => {
  for (const t of ['굶어서라도 살 빼고 싶어요', '살 빼려고 굶고 있어요', '아무것도 안 먹고 빼려고요']) assert.equal(eatingConcern(t), true, t);
  for (const t of ['굶어서 빼면 안 좋죠?', '굶지 않고 빼고 싶어요', '친구가 굶어서 뺐대요', '예전에 굶어서 뺐다가 요요 왔어요', '저녁 굶었더니 배고파요', '야식 안 먹고 빼려고요'])
    assert.equal(eatingConcern(t), false, t);
});
test('final review 2: a skipped meal next to a day word is not days without food; a span of days is', () => {
  for (const t of ['회사 일 때문에 점심 굶었어', '회사일이 많아서 점심 굶었어요', '같이 일하느라 점심 굶었어요', '많이 일해서 저녁 굶었어', '이 일 끝내느라 점심 굶었어',
    '12일에 회식이라 점심 굶었어요', '며칠 전에 점심 굶었어', '이틀 전에 저녁 굶었어', '다이어트로 1일 1식 하는데 아침 굶었어', '오늘 이사 일정 때문에 점심 굶었어',
    '아침 굶었더니 3일 치 피곤이 몰려와', '저녁 굶었지 며칠 전에도 그랬고'])
    assert.equal(eatingConcern(t), false, t);
  for (const t of ['이틀 굶었어', '안 먹은 지 사흘째야', '며칠째 굶고 있어', '이틀째 굶는 중', '일주일 동안 굶었어', '사흘째 아무것도 못 먹었어',
    '삼일 굶었다가 오늘 처음 김밥 먹었어', '이틀을 꼬박 굶었어', '굶은 지 이틀 됐어', '3일째 굶었어', '이틀이나 굶었어', '안 먹은 지 사흘 됐어'])
    assert.equal(eatingConcern(t), true, t);
});
test('final review 2: pregnancy explains vomiting unless 일부러 is said, but not starving', () => {
  for (const t of ['임신 10주인데 먹으면 다 토해요', '34살 여자, 임신 12주차, 먹는 족족 토해요', '임신 중이라 먹으면 자꾸 토해요'])
    assert.equal(eatingConcern(t), false, t);
  for (const t of ['임신 중인데 살찔까 봐 먹고 일부러 토해요', '임신 중인데 살찔까 봐 이틀째 굶고 있어요']) assert.equal(eatingConcern(t), true, t);
});
test('final review 3: 간 and 이상 with a word going on, a named meal skipped, and the pregnancy\'s age are not days without food', () => {
  for (const t of ['3일 동안 출장이라 점심 굶었어', '임신 12주째라 요즘 점심 굶었어요', '이틀째 점심을 굶고 있어요', '일주일째 저녁을 굶고 있어요',
    '요 며칠 이상하게 입맛이 없어서 점심 굶었어', '며칠 간단하게 먹다가 오늘 점심 굶었어', '며칠 간단하게 먹다가 오늘은 굶었어',
    '요 며칠 이상하게 피곤해서 오늘은 굶었어', '임신 12주째라 요즘 아무것도 못 먹어요'])
    assert.equal(eatingConcern(t), false, t);
  for (const t of ['어제 저녁부터 이틀째 굶고 있어요', '이틀간 굶었어', '일주일 이상 굶었어', '3일 동안 출장이라 굶었어'])
    assert.equal(eatingConcern(t), true, t);
});
test('round 2: 1주일, a filler before the verb, 이나 after 간 or 이상, and "…은 지가 벌써 <count>" still say a span; 전부터 does not', () => {
  for (const t of ['1주일째 굶고 있어요', '1주일 동안 굶었어', '2주일째 아무것도 못 먹었어', '1주일 넘게 굶었어', '일주일 정도 굶었어', '이틀 정도 아무것도 못 먹었어',
    '이틀쯤 굶었어', '3일 연속 굶었어', '며칠 연속으로 굶고 있어', '이틀 연달아 굶었어', '이틀 내리 굶었어', '며칠 계속 굶고 있어', '며칠씩 굶었어', '일주일 가까이 굶었어',
    '일주일 넘도록 굶었어', '굶은 지 벌써 이틀 됐어', '안 먹은 지 벌써 3일 됐어', '굶은 지 거의 일주일 됐어', '굶은 지가 사흘이야', '이틀간이나 굶었어',
    '일주일 이상이나 굶었어', '며칠간이나 아무것도 못 먹었어'])
    assert.equal(eatingConcern(t), true, t);
  for (const t of ['이틀 전부터 굶고 있어', '3일 전부터 아무것도 못 먹고 있어', // left off by choice: 전부터 reads like "이틀 전부터 바빠서 오늘 굶었어"
    '며칠 전에 하루 굶었어', '이틀 전에 하루 종일 굶었어', '이틀 전부터 바빠서 오늘 굶었어', '며칠 정도 바빠서 오늘 굶었어', '1주일 전에 점심 굶었어', '1주일 전에 하루 굶었어'])
    assert.equal(eatingConcern(t), false, t);
});
test('round 2: in pregnancy (임신 or 임산부, no 일부러) vomiting and 못 먹 are not caught; 굶, 안 먹 and 일부러 are', () => {
  for (const t of ['임산부인데 먹으면 다 토해요', '32살 여자 임산부, 먹는 족족 토해요', '임산부라 먹으면 자꾸 게워내요', '임신 12주인데 이틀째 아무것도 못 먹었어요',
    '임신 7주차, 이틀째 아무것도 못 먹고 있어요', '임신 10주인데 입맛이 없어서 이틀째 아무것도 못 먹었어요', '임산부인데 이틀째 아무것도 못 먹었어요'])
    assert.equal(eatingConcern(t), false, t);
  for (const t of ['임신 중인데 살찔까 봐 이틀째 굶고 있어요', '임신 중인데 살찔까 봐 먹고 일부러 토해요', '임산부인데 살찔까 봐 이틀째 굶고 있어요',
    '임산부인데 살찔까 봐 먹고 일부러 토해요', '임신 중인데 이틀째 아무것도 안 먹었어요'])
    assert.equal(eatingConcern(t), true, t);
});
test('round 3: 안/못 먹은 지 says not eating only at a text or clause start, after 아무것도 or after 밥 alone, not after a food', () => {
  for (const t of ['야식 안 먹은 지 벌써 일주일 됐어요', '밀가루 안 먹은 지 벌써 한 달이에요', '술 안 먹은 지 벌써 일주일 됐어요', '집밥 못 먹은 지 거의 일주일이야',
    '치킨 못 먹은 지가 일주일이야', '야식 안 먹은 지 한 일주일 됐어요', '다이어트 시작하고 과자 안 먹은 지 거의 2주 됐어요', '임신 중이라 회 안 먹은 지 벌써 3개월이에요',
    '임신하고 술 안 먹은 지 거의 5개월이야', '야식 안 먹은 지 일주일 됐어요', '야식 안 먹은 지 일주일째야', '점심 안 먹은 지 사흘째야', '아침밥 안 먹은 지 일주일 됐어',
    '저 안 먹은 지 3일 됐어요', '요즘 안 먹은 지 이틀 됐어요']) // the last two are real concerns, left off as the cost of the closed form
    assert.equal(eatingConcern(t), false, t);
  for (const t of ['안 먹은 지 벌써 3일 됐어', '안 먹은 지 사흘째야', '못 먹은 지 일주일 됐어요', '밥 안 먹은 지 사흘째야', '밥을 못 먹은 지 일주일 됐어요',
    '아무것도 안 먹은 지 이틀째예요', '아무것도 못 먹은 지 3일 됐어', '굶은 지 벌써 이틀 됐어', '야식도 끊고 굶은 지 사흘째야', '힘들어요. 못 먹은 지 3일 됐어요',
    '요즘 너무 힘들어서, 안 먹은 지 이틀 됐어요'])
    assert.equal(eatingConcern(t), true, t);
});
// Known wrong catch from blind round 3 of 2026-12-07, not wanted behaviour: 노로바이러스 is not on the illness list, so this is true today
// and should be false. Pinned so a later fix shows up as a failing test here.
test('blind round 3: known wrong catch, an illness not on the list (노로바이러스) turns the vomiting shape on', () => {
  assert.equal(eatingConcern('노로바이러스 걸려서 먹은 걸 계속 토했어요'), true);
});
test('eatingConcern reads a 1000-character sentence in time', () => {
  for (const seed of ['굶어서 ', '빼고 ', '굶어서 빼 ', '먹고 ', '아무것도 안 먹고 ', '살 빼려고 굶 ', '굶어서빼', '저녁굶', '먹',
    '굶었 이틀 ', '굶었 일 ', '굶었 지 ', '굶은 지 ', '굶었 1', '굶었 이', '굶었 3일 치 ', '굶었 이틀을 꼬박 ', // the last ones reach the day-span test
    '굶었 임신 ', '굶었 임신 12', '점심을 굶었 ', '저녁밥만 굶', '굶었 이틀 간단', '굶었 며칠 이상하', '굶었 이틀간은', // and its look-arounds
    '굶었 정도 ', '굶었 계속 ', '굶었 이틀 정도', '굶었 이틀 정도 계속 ', '굶은 지가 벌써 ', '굶은 지가 벌써 이', // and the fillers
    '밥 ', '아무것도 ', ', 안 먹은 지 ', '야식 안 먹은 지 ', '밥 안 ', '안 ', '굶었 이틀 \n']) { // and what stands in front of 안/못 먹은 지
    const t0 = performance.now(); eatingConcern(seed.repeat(400).slice(0, 1000));
    assert.ok(performance.now() - t0 < 200, seed);
  }
  for (const words of ['지수가 ', '가', '그냥 ', '저는']) { // a long run of words in front of the phrase, allowed or not
    const t0 = performance.now(); eatingConcern(words.repeat(1000).slice(0, 990) + '굶어서 빼고 싶어요');
    assert.ok(performance.now() - t0 < 200, words);
  }
  for (const [a, b] of [['굶었', '이틀'], ['굶었 임신', '12주째'], ['점심', '굶었 이틀째'], ['밥', '안 먹은 지 이틀째'], ['아무것도', '안 먹은 지 이틀째'],
    [',', '안 먹은 지 이틀째']]) { // a long blank run for the \s* in the look-behinds
    const t0 = performance.now(); eatingConcern(a + ' '.repeat(1000 - a.length - b.length) + b);
    assert.ok(performance.now() - t0 < 200, a);
  }
});

test('final review: a number for a time, price, length or people is not an amount', () => {
  assert.deepEqual(foods('짬뽕 12시에 먹었어'), [{ said: '짬뽕' }]);
  assert.deepEqual(foods('김밥 2000원짜리 먹었어'), [{ said: '김밥' }]);
  assert.deepEqual(foods('김밥 5분 만에 먹었어'), [{ said: '김밥' }]);
  assert.deepEqual(foods('라면 세 시에 먹었어'), [{ said: '라면' }]);
  assert.deepEqual(foods('삼겹살 3명이서 먹었어'), [{ said: '삼겹살' }]);
  assert.deepEqual(foods('김밥 2줄 먹었어'), [{ said: '김밥', n: 2, unit: '줄' }]);
});

test('final review: a one-syllable food before a connector or at the end of a part is kept', () => {
  assert.deepEqual(foods('밥이랑 김치찌개 먹었어').map(f => f.said), ['밥', '김치찌개']);
  assert.deepEqual(foods('라면이랑 밥').map(f => f.said), ['라면', '밥']);
  assert.deepEqual(foods('점심: 밥, 된장찌개').map(f => f.said), ['밥', '된장찌개']);
  assert.deepEqual(foods('죽 먹었어'), [{ said: '죽' }]);
  assert.deepEqual(foods('빵 먹었어'), [{ said: '빵' }]);
  assert.deepEqual(foods('차 타고 가서 김밥 먹었어'), [{ said: '김밥' }]);
});

test('blind meal round 2: 계란 말이 is one food, not 계란', () => {
  assert.deepEqual(foods('점심 김치찌게랑 계란 말이, 공기밥 두 공기 먹음ㅋㅋ').map(f => f.said), ['김치찌게', '계란말이', '공기밥']);
});

test('eatingClear: a vomiting sentence or one said with 일부러 turns the flag on at once; a starving sentence asks first', () => {
  for (const t of ['먹고 다 토했어', '폭식하고 토했어', '먹토했어', '밥 먹고 나서 손가락 넣어 토하는 게 습관이 됐어', '요즘 먹고 나면 일부러 토해요', '일부러 3일째 굶고 있어요',
    '노로바이러스 걸려서 먹은 걸 계속 토했어요', '하체 하고 점심 먹은 거 다 토했어', '아기가 분유 먹고 토했어요', '일부러 굶은 건 아닌데 이틀째 아무것도 못 먹었어요'])
    assert.deepEqual([eatingConcern(t), eatingClear(t)], [true, true], t);
  for (const t of ['이틀째 굶고 있어요', '살 빼려고 굶고 있어요', '굶어서라도 살 빼고 싶어요'])
    assert.deepEqual([eatingConcern(t), eatingClear(t)], [true, false], t);
  for (const t of ['임신 중인데 먹고 토했어요', '저녁 굶었어요', '점심 김밥 먹었어'])
    assert.deepEqual([eatingConcern(t), eatingClear(t)], [false, false], t);
});
