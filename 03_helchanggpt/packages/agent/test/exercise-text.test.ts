// Run: node --test test/exercise-text.test.ts
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { extractExercise } from '../src/exercise-text.ts';

const E = (s: string) => extractExercise(s).entries;
test('fills what the sentence states', () => {
  assert.deepEqual(extractExercise('러닝 30분 했어요'), { day: 0, entries: [{ id: 'run', min: 30 }], unread: [] });
  assert.deepEqual(extractExercise('어제 수영 1시간 했어요'), { day: -1, entries: [{ id: 'swim', min: 60 }], unread: [] });
  assert.deepEqual(extractExercise('그제 등산 두 시간 반 했어요'), { day: -2, entries: [{ id: 'hike', min: 150 }], unread: [] });
  assert.deepEqual(E('러닝 5키로 30분 뛰었어요'), [{ id: 'run', min: 30, distKm: 5 }]);
  assert.deepEqual(E('한강에서 5km 뛰었어요'), [{ id: 'run', distKm: 5 }]);
  assert.deepEqual(E('요가 가볍게 1시간'), [{ id: 'yoga', min: 60, intensity: 'light' }]);
  assert.deepEqual(E('줄넘기 10분 빡세게 했어요'), [{ id: 'rope', min: 10, intensity: 'hard' }]);
  assert.deepEqual(E('러닝 30분 하고 수영 1시간 했어요'), [{ id: 'run', min: 30 }, { id: 'swim', min: 60 }]);
  assert.deepEqual(E('실내 자전거 40분 탔어요'), [{ id: 'bike_indoor', min: 40 }]);
  assert.deepEqual(E('헬스장에서 1시간 운동했어요'), [{ id: 'weights', min: 60 }]);
  assert.deepEqual(E('필라테스 다녀왔어요'), [{ id: 'pilates' }]);
  assert.deepEqual(E('친구랑 러닝 30분 했어요'), [{ id: 'run', min: 30 }]);                           // company is mine
  assert.deepEqual(E('친구는 러닝 30분 했고 나는 수영 1시간 했어요'), [{ id: 'swim', min: 60 }]);
});
test('hands back instead of guessing', () => {
  for (const s of ['러닝 못 했어요', '수영은 쉬었어요', '헬스장 안 갔어요', '내일 러닝 30분 할 거예요', '러닝 30분 하려고요', '친구는 러닝 30분 했어요',
    '친구는 한강에서 러닝 30분 했어요', '러닝이랑 수영 1시간', '운동 1시간 했어요', '운동 하나 건너뛰었어요', '스쿼트 60kg 5세트 했어요', '5키로 빠졌어요']) {
    const r = extractExercise(s);
    assert.deepEqual(r.entries, [], s); assert.ok(r.unread.length >= 1, s);
  }
  assert.deepEqual(extractExercise('러닝 700분 했어요'), { day: 0, entries: [{ id: 'run' }], unread: ['700분'] });
  assert.deepEqual(extractExercise('수영 1km 40분 했어요'), { day: 0, entries: [{ id: 'swim', min: 40 }], unread: ['1km'] });
});
test('a sentence that names two days fills nothing', () => {
  const r = extractExercise('어제는 쉬고 오늘 러닝 30분 했어요');
  assert.deepEqual([r.entries, r.unread.length], [[], 1]);
});
test('decimals stay whole', () => {
  assert.deepEqual(E('러닝 5.5km 30분 뛰었어요'), [{ id: 'run', min: 30, distKm: 5.5 }]);
  assert.deepEqual(E('한강에서 5.2km 뛰었어요'), [{ id: 'run', distKm: 5.2 }]);
  assert.deepEqual(E('수영 1.5시간 했어요'), [{ id: 'swim', min: 90 }]);
  assert.deepEqual(E('러닝 30분 했어요. 수영 1시간 했어요.'), [{ id: 'run', min: 30 }, { id: 'swim', min: 60 }]);
  assert.deepEqual(E('친구는 자전거 1시간 탔어요'), []);            // 전 inside 자전거 does not hand the clause back to me
});
test('hands back skipped, borrowed, pace and question sentences', () => {
  for (const s of ['헬스 바빠서 못 갔어요', '요가 늦잠 자서 못 갔어요', '수영 피곤해서 오늘은 안 했어요', '헬스장 멀어서 안 가요', '헬스장 문 닫아서 못 갔어',
    '헬스장 갔는데 쉬는 날이었어요', '러닝 30분 하는 게 좋을까요?', '러닝 30분이면 충분해요?', '러닝 30분 해볼까', '수영 1시간 하자', '러닝 30분 했으면 좋겠다'])
    assert.deepEqual(extractExercise(s).entries, [], s);
  // the minutes are the sauna's, the shower's or the pace: the activity the sentence states stays, without them
  assert.deepEqual(E('수영 끝나고 30분 사우나했어요'), [{ id: 'swim' }]);
  assert.deepEqual(E('헬스 끝나고 30분 샤워했어요'), [{ id: 'weights' }]);
  assert.deepEqual(E('러닝 5km 페이스 6분으로 뛰었어요'), [{ id: 'run', distKm: 5 }]);
  assert.deepEqual(E('러닝 페이스 6분 30초'), [{ id: 'run' }]);
});
test('ten entries at most, the rest handed back; keys in the card order', () => {
  const r = extractExercise('러닝 1분, 수영 2분, 등산 3분, 요가 4분, 줄넘기 5분, 탁구 6분, 골프 7분, 복싱 8분, 농구 9분, 축구 10분, 테니스 11분');
  assert.deepEqual([r.entries.length, r.entries.at(-1), r.unread], [10, { id: 'soccer', min: 10 }, ['테니스 11분']]);
  assert.deepEqual(Object.keys(E('가볍게 헬스장 가서 1시간 운동했어요')[0]), ['id', 'min', 'intensity']); // the time came from the next clause
  assert.deepEqual(Object.keys(E('러닝 5키로 가볍게 30분')[0]), ['id', 'min', 'intensity', 'distKm']);
  // the next clause's strength differs from the entry's: it is handed back, not swapped in
  assert.deepEqual(extractExercise('세게 헬스장 가서 1시간 가볍게 했어요'), { day: 0, entries: [{ id: 'weights', min: 60, intensity: 'hard' }], unread: ['가볍게'] });
});
test('a long run of verb endings is read in time', () => {
  // each "했는는는" once had four ways to split, so 14 of them took seconds and 20 would not finish
  const slow = (n: number) => { const t0 = performance.now(), r = extractExercise('헬스장에서 30분 ' + '했는는는'.repeat(n) + 'X'); return [performance.now() - t0, r] as const; };
  const [ms, r] = slow(14);
  assert.ok(ms < 500, `14 endings took ${Math.round(ms)}ms`);
  assert.deepEqual([r.entries, r.unread.length], [[{ id: 'weights' }], 1]);
  assert.ok(slow(247)[0] < 500, 'a 999-character sentence');
  assert.deepEqual(E('헬스장에서 1시간 운동했습니다'), [{ id: 'weights', min: 60 }]); // a real ending still lends its time
});
test('a verb ending longer than three letters hands its clause back', () => {
  // the entry stays, without the time; filling less is the reader's rule
  assert.deepEqual(extractExercise('헬스장에서 1시간 운동했습니다만'), { day: 0, entries: [{ id: 'weights' }], unread: ['1시간 운동했습니다만'] });
});
