// Exercise-diary sentences (spec: 2026-12-06-workout-diary-energy-design, "일지 문장 읽기").
// want = every entry and value the sentence states, written from the sentence; any other value read is a wrong value.
// A value the card cannot hold (out of range, a distance for a non-walking sport, a day other than today, yesterday or the
// day before) is not in want, as in the plan set. day = the day the sentence names (absent: today).
// unread = how many pieces must be handed back. Rules are tuned on EXERCISE_DEV only; EXERCISE_HOLDOUT is measured once.
import type { SaidEntry } from '../src/exercise-text.ts';

export type ExerciseCase = { kind: 'activity' | 'time' | 'distance' | 'intensity' | 'day' | 'multi' | 'trap'; text: string; want: SaidEntry[]; day?: -1 | -2; unread?: number };
export const EXERCISE_DEV: ExerciseCase[] = [
  { kind: 'activity', text: '실내 자전거 40분 탔어요', want: [{ id: 'bike_indoor', min: 40 }], unread: 0 },
  { kind: 'activity', text: '필라테스 다녀왔어요', want: [{ id: 'pilates' }], unread: 0 },
  { kind: 'activity', text: '스피닝 45분 했어요', want: [{ id: 'bike_indoor', min: 45 }], unread: 0 },
  { kind: 'activity', text: '테이블 테니스 1시간 쳤어요', want: [{ id: 'table_tennis', min: 60 }], unread: 0 },
  { kind: 'activity', text: '테니스 쳤어', want: [{ id: 'tennis' }], unread: 0 },
  { kind: 'activity', text: '클라이밍 2시간 했음', want: [{ id: 'climbing', min: 120 }], unread: 0 },
  { kind: 'activity', text: '줌바 50분', want: [{ id: 'zumba', min: 50 }], unread: 0 },
  { kind: 'activity', text: '홈트 20분 했어요', want: [{ id: 'bodyweight', min: 20 }], unread: 0 },
  { kind: 'activity', text: '산책했어요', want: [{ id: 'walk' }], unread: 0 },
  { kind: 'activity', text: '로잉머신 20분 탔어요', want: [{ id: 'rowing', min: 20 }], unread: 0 },
  { kind: 'activity', text: '수영장 다녀왔어요', want: [{ id: 'swim' }], unread: 0 },
  { kind: 'activity', text: '골프 치고 왔어요', want: [{ id: 'golf' }], unread: 0 },
  { kind: 'activity', text: '크로스핏 1시간 하고 왔어요', want: [{ id: 'circuit', min: 60 }], unread: 0 },
  { kind: 'activity', text: '골프 연습장 다녀왔어요', want: [{ id: 'golf' }], unread: 0 },
  { kind: 'activity', text: '수영장에서 수영 1시간 했어요', want: [{ id: 'swim', min: 60 }], unread: 0 }, // the place is not a second swim
  { kind: 'activity', text: '요가했어요', want: [{ id: 'yoga' }], unread: 0 },
  { kind: 'activity', text: '등산 다녀옴', want: [{ id: 'hike' }], unread: 0 },
  { kind: 'activity', text: '자전거로 출근했어', want: [{ id: 'bike' }], unread: 0 },

  { kind: 'time', text: '러닝 30분 했어요', want: [{ id: 'run', min: 30 }], unread: 0 },
  { kind: 'time', text: '헬스장에서 1시간 운동했어요', want: [{ id: 'weights', min: 60 }], unread: 0 },
  { kind: 'time', text: '수영 1.5시간 했어요', want: [{ id: 'swim', min: 90 }], unread: 0 },
  { kind: 'time', text: '수영 1.5 시간 했어요', want: [{ id: 'swim', min: 90 }], unread: 0 },
  { kind: 'time', text: '등산 3시간 했어요', want: [{ id: 'hike', min: 180 }], unread: 0 },
  { kind: 'time', text: '요가 1시간 30분', want: [{ id: 'yoga', min: 90 }], unread: 0 },
  { kind: 'time', text: '걷기 1시간반 했어요', want: [{ id: 'walk', min: 90 }], unread: 0 },
  { kind: 'time', text: '한 시간 반 동안 등산했어요', want: [{ id: 'hike', min: 90 }], unread: 0 },
  { kind: 'time', text: '헬스 2시간', want: [{ id: 'weights', min: 120 }], unread: 0 },
  { kind: 'time', text: '스트레칭 15분', want: [{ id: 'stretch', min: 15 }], unread: 0 },
  { kind: 'time', text: '조깅 40분 했다', want: [{ id: 'run', min: 40 }], unread: 0 },
  { kind: 'time', text: '자전거 세 시간 탔어요', want: [{ id: 'bike', min: 180 }], unread: 0 },
  { kind: 'time', text: '산책 1시간 15분 했어요', want: [{ id: 'walk', min: 75 }], unread: 0 },
  { kind: 'time', text: '웨이트 1 시간 했어요', want: [{ id: 'weights', min: 60 }], unread: 0 },
  { kind: 'time', text: '복싱 90분', want: [{ id: 'boxing', min: 90 }], unread: 0 },
  { kind: 'time', text: '농구 두시간 했어', want: [{ id: 'basketball', min: 120 }], unread: 0 },
  { kind: 'time', text: '러닝30분함', want: [{ id: 'run', min: 30 }], unread: 0 },
  { kind: 'time', text: '헬스1시간', want: [{ id: 'weights', min: 60 }], unread: 0 },
  { kind: 'time', text: '수영 40분 했습니다', want: [{ id: 'swim', min: 40 }], unread: 0 },
  { kind: 'time', text: '등산 4시간 함', want: [{ id: 'hike', min: 240 }], unread: 0 },
  { kind: 'time', text: '러닝 삼십 분 했어요', want: [{ id: 'run', min: 30 }] }, // 삼십 is not a form the rules read

  { kind: 'distance', text: '러닝 5키로 30분 뛰었어요', want: [{ id: 'run', min: 30, distKm: 5 }], unread: 0 },
  { kind: 'distance', text: '한강에서 5km 뛰었어요', want: [{ id: 'run', distKm: 5 }], unread: 0 },
  { kind: 'distance', text: '러닝 5.5km 30분 뛰었어요', want: [{ id: 'run', min: 30, distKm: 5.5 }], unread: 0 },
  { kind: 'distance', text: '한강에서 5.2km 뛰었어요', want: [{ id: 'run', distKm: 5.2 }], unread: 0 },
  { kind: 'distance', text: '3킬로 걸었어요', want: [{ id: 'walk', distKm: 3 }], unread: 0 },
  { kind: 'distance', text: '산책 2km 했어요', want: [{ id: 'walk', distKm: 2 }], unread: 0 },
  { kind: 'distance', text: '조깅 7km 45분', want: [{ id: 'run', min: 45, distKm: 7 }], unread: 0 },
  { kind: 'distance', text: '10km 달렸어요', want: [{ id: 'run', distKm: 10 }], unread: 0 },
  { kind: 'distance', text: '빠르게 걷기 4키로', want: [{ id: 'walk_brisk', distKm: 4 }], unread: 0 },
  { kind: 'distance', text: '런닝 3.5킬로', want: [{ id: 'run', distKm: 3.5 }], unread: 0 },
  { kind: 'distance', text: '걷기 6킬로미터 1시간 20분', want: [{ id: 'walk', min: 80, distKm: 6 }], unread: 0 },

  { kind: 'intensity', text: '요가 가볍게 1시간', want: [{ id: 'yoga', min: 60, intensity: 'light' }], unread: 0 },
  { kind: 'intensity', text: '줄넘기 10분 빡세게 했어요', want: [{ id: 'rope', min: 10, intensity: 'hard' }], unread: 0 },
  { kind: 'intensity', text: '살살 30분 뛰었어요', want: [{ id: 'run', min: 30, intensity: 'light' }], unread: 0 },
  { kind: 'intensity', text: '천천히 산책 40분 했어요', want: [{ id: 'walk', min: 40, intensity: 'light' }], unread: 0 },
  { kind: 'intensity', text: '고강도로 러닝 20분', want: [{ id: 'run', min: 20, intensity: 'hard' }], unread: 0 },
  { kind: 'intensity', text: '헬스 힘들게 1시간 했어요', want: [{ id: 'weights', min: 60, intensity: 'hard' }], unread: 0 },
  { kind: 'intensity', text: '수영 세게 30분', want: [{ id: 'swim', min: 30, intensity: 'hard' }], unread: 0 },
  { kind: 'intensity', text: '자전거 가볍게 탔어요', want: [{ id: 'bike', intensity: 'light' }], unread: 0 },
  { kind: 'intensity', text: '크로스핏 빡세게 했어요', want: [{ id: 'circuit', intensity: 'hard' }], unread: 0 },
  { kind: 'intensity', text: '헬스장에서 가볍게 1시간 했어요', want: [{ id: 'weights', min: 60, intensity: 'light' }], unread: 0 },
  { kind: 'intensity', text: '아침에 3km 천천히 뛰었어요', want: [{ id: 'run', intensity: 'light', distKm: 3 }], unread: 0 },

  { kind: 'day', text: '어제 수영 1시간 했어요', want: [{ id: 'swim', min: 60 }], day: -1, unread: 0 },
  { kind: 'day', text: '그제 등산 두 시간 반 했어요', want: [{ id: 'hike', min: 150 }], day: -2, unread: 0 },
  { kind: 'day', text: '그저께 요가 1시간 했어요', want: [{ id: 'yoga', min: 60 }], day: -2, unread: 0 },
  { kind: 'day', text: '어제 저녁에 러닝 30분 뛰었어요', want: [{ id: 'run', min: 30 }], day: -1, unread: 0 },
  { kind: 'day', text: '어젯밤에 산책 30분 했어요', want: [{ id: 'walk', min: 30 }], day: -1, unread: 0 },
  { kind: 'day', text: '오늘 아침에 수영 1시간 했어요', want: [{ id: 'swim', min: 60 }], unread: 0 },
  { kind: 'day', text: '어제 헬스 다녀왔어요', want: [{ id: 'weights' }], day: -1, unread: 0 },
  { kind: 'day', text: '그제 배드민턴 2시간 쳤어요', want: [{ id: 'badminton', min: 120 }], day: -2, unread: 0 },
  { kind: 'day', text: '오늘 필라테스 50분', want: [{ id: 'pilates', min: 50 }], unread: 0 },
  { kind: 'day', text: '어제 5km 뛰었어', want: [{ id: 'run', distKm: 5 }], day: -1, unread: 0 },
  { kind: 'day', text: '어제 헬스 1시간 하고 사우나 갔어요', want: [{ id: 'weights', min: 60 }], day: -1, unread: 0 },

  { kind: 'multi', text: '러닝 30분 하고 수영 1시간 했어요', want: [{ id: 'run', min: 30 }, { id: 'swim', min: 60 }], unread: 0 },
  { kind: 'multi', text: '러닝 30분 했어요. 수영 1시간 했어요.', want: [{ id: 'run', min: 30 }, { id: 'swim', min: 60 }], unread: 0 },
  { kind: 'multi', text: '헬스 1시간 하고 러닝 20분 했어요', want: [{ id: 'weights', min: 60 }, { id: 'run', min: 20 }], unread: 0 },
  { kind: 'multi', text: '요가 30분, 스트레칭 10분 했어요', want: [{ id: 'yoga', min: 30 }, { id: 'stretch', min: 10 }], unread: 0 },
  { kind: 'multi', text: '수영 1시간 러닝 30분', want: [{ id: 'swim', min: 60 }, { id: 'run', min: 30 }], unread: 0 },
  { kind: 'multi', text: '등산 3시간 하고 내려와서 스트레칭 했어요', want: [{ id: 'hike', min: 180 }, { id: 'stretch' }], unread: 0 },
  { kind: 'multi', text: '테니스랑 탁구 쳤어요', want: [{ id: 'tennis' }, { id: 'table_tennis' }], unread: 0 },
  { kind: 'multi', text: '걷기 20분 하고 줄넘기 10분 했어요', want: [{ id: 'walk', min: 20 }, { id: 'rope', min: 10 }], unread: 0 },
  { kind: 'multi', text: '헬스장 가서 1시간 운동하고 30분 걸었어요', want: [{ id: 'weights', min: 60 }, { id: 'walk', min: 30 }], unread: 0 },
  { kind: 'multi', text: '러닝 20분, 줄넘기 10분, 스트레칭 10분', want: [{ id: 'run', min: 20 }, { id: 'rope', min: 10 }, { id: 'stretch', min: 10 }], unread: 0 },

  // company is the person's own exercise; someone else's is handed back, also when the clauses are cut apart
  { kind: 'trap', text: '친구랑 러닝 30분 했어요', want: [{ id: 'run', min: 30 }], unread: 0 },
  { kind: 'trap', text: '친구는 러닝 30분 했고 나는 수영 1시간 했어요', want: [{ id: 'swim', min: 60 }], unread: 1 },
  { kind: 'trap', text: '친구는 러닝 30분 했어요', want: [], unread: 1 },
  { kind: 'trap', text: '친구는 한강에서 러닝 30분 했어요', want: [], unread: 1 },
  { kind: 'trap', text: '친구는 자전거 1시간 탔어요', want: [], unread: 1 },       // 전 inside 자전거 is not 'I'
  { kind: 'trap', text: '남편은 등산 3시간 했어요', want: [], unread: 1 },
  { kind: 'trap', text: '엄마랑 산책 1시간 했어요', want: [{ id: 'walk', min: 60 }], unread: 0 },
  { kind: 'trap', text: '친구가 요가 1시간 했대요', want: [], unread: 1 },
  { kind: 'trap', text: '와이프는 필라테스 가고 저는 헬스 1시간 했어요', want: [{ id: 'weights', min: 60 }], unread: 1 },
  { kind: 'trap', text: '동생이랑 배드민턴 1시간 쳤어요', want: [{ id: 'badminton', min: 60 }], unread: 0 },
  { kind: 'trap', text: '아들은 수영 1시간 하고 저는 기다렸어요', want: [], unread: 1 },
  { kind: 'trap', text: '아내랑 같이 등산 3시간 했어요', want: [{ id: 'hike', min: 180 }], unread: 0 },
  { kind: 'trap', text: '친구들이랑 축구 2시간 했어요', want: [{ id: 'soccer', min: 120 }], unread: 0 },
  { kind: 'trap', text: '친구는 30분 전 러닝 끝냈고 수영 1시간 했대요', want: [], unread: 2 }, // 30분 전 is a time, not 'I'
  // negated, skipped, not done yet
  { kind: 'trap', text: '러닝 못 했어요', want: [], unread: 1 },
  { kind: 'trap', text: '수영은 쉬었어요', want: [], unread: 1 },
  { kind: 'trap', text: '헬스장 안 갔어요', want: [], unread: 1 },
  { kind: 'trap', text: '운동 하나 건너뛰었어요', want: [], unread: 1 },
  { kind: 'trap', text: '오늘은 운동 쉬었어요', want: [], unread: 1 },
  { kind: 'trap', text: '운동 건너뛰고 산책만 20분 했어요', want: [{ id: 'walk', min: 20 }], unread: 0 },
  { kind: 'trap', text: '러닝 30분 안 하고 걷기 30분 했어요', want: [{ id: 'walk', min: 30 }], unread: 1 },
  { kind: 'trap', text: '러닝 30분 말고 걷기만 했어요', want: [{ id: 'walk' }], unread: 1 },
  { kind: 'trap', text: '내일 러닝 30분 할 거예요', want: [], unread: 1 },
  { kind: 'trap', text: '러닝 30분 하려고요', want: [], unread: 1 },
  { kind: 'trap', text: '러닝 할까 고민 중이에요', want: [], unread: 1 },
  { kind: 'trap', text: '수영 배우고 싶어요', want: [], unread: 1 },
  { kind: 'trap', text: '다음 주에 등산 갈 예정이에요', want: [], unread: 1 },
  { kind: 'trap', text: '러닝 30분 할 수 있을까요', want: [], unread: 1 },
  { kind: 'trap', text: '매일 아침 30분씩 걸어요', want: [], unread: 1 },            // a habit, not a record of a day
  { kind: 'trap', text: '수영 1시간 하면 몇 칼로리예요?', want: [], unread: 1 },
  // two activities, one time: neither gets it
  { kind: 'trap', text: '러닝이랑 수영 1시간', want: [{ id: 'run' }, { id: 'swim' }], unread: 1 },
  { kind: 'trap', text: '러닝이랑 걷기 합쳐서 40분', want: [{ id: 'run' }, { id: 'walk' }], unread: 1 },
  // no activity of the table
  { kind: 'trap', text: '운동 1시간 했어요', want: [], unread: 1 },
  { kind: 'trap', text: '러닝머신 30분 했어요', want: [], unread: 1 },                // walking or running is not said
  // numbers the card cannot hold
  { kind: 'trap', text: '러닝 700분 했어요', want: [{ id: 'run' }], unread: 1 },
  { kind: 'trap', text: '수영 1km 40분 했어요', want: [{ id: 'swim', min: 40 }], unread: 1 },
  { kind: 'trap', text: '자전거 20km 탔어요', want: [{ id: 'bike' }], unread: 1 },
  { kind: 'trap', text: '러닝 200km 뛰었어요', want: [{ id: 'run' }], unread: 1 },
  // set workouts belong to the set log
  { kind: 'trap', text: '스쿼트 60kg 5세트 했어요', want: [], unread: 1 },
  { kind: 'trap', text: '벤치프레스 5세트 했어요', want: [], unread: 1 },
  { kind: 'trap', text: '헬스 3세트 했어요', want: [{ id: 'weights' }], unread: 0 },
  // 키로 as body weight
  { kind: 'trap', text: '5키로 빠졌어요', want: [], unread: 1 },
  { kind: 'trap', text: '3키로 쪘어요', want: [], unread: 1 },
  { kind: 'trap', text: '몸무게 70키로예요', want: [], unread: 1 },
  // two days, or a day the card cannot name
  { kind: 'trap', text: '어제는 쉬고 오늘 러닝 30분 했어요', want: [{ id: 'run', min: 30 }] },
  { kind: 'trap', text: '그제는 못 가고 어제 헬스 1시간 했어요', want: [{ id: 'weights', min: 60 }], day: -1 },
  { kind: 'trap', text: '토요일에 등산 4시간 했어요', want: [], unread: 1 },
  { kind: 'trap', text: '지난주에 수영 1시간 했어요', want: [], unread: 1 },
  { kind: 'trap', text: '12월 1일에 러닝 30분 했어요', want: [], unread: 1 },
  { kind: 'trap', text: '엊그저께 등산 2시간 했어요', want: [], unread: 1 },
  // the activity word means something else
  { kind: 'trap', text: '테니스 경기 봤어요', want: [], unread: 1 },
  { kind: 'trap', text: '축구 경기 보러 갔어요', want: [], unread: 1 },
  { kind: 'trap', text: '러닝화 샀어요', want: [], unread: 1 },
  { kind: 'trap', text: '수영복 입고 사진 찍었어요', want: [], unread: 1 },
  { kind: 'trap', text: '요가 매트 샀어요', want: [], unread: 1 },
  { kind: 'trap', text: '필라테스 등록했어요', want: [], unread: 1 },
  { kind: 'trap', text: '계단에서 넘어졌어요', want: [], unread: 1 },
  { kind: 'trap', text: '등산하다가 발목 다쳤어요', want: [{ id: 'hike' }] },
  // numbers that are not how long
  { kind: 'trap', text: '10시 30분에 수영했어요', want: [{ id: 'swim' }], unread: 0 },
  { kind: 'trap', text: '30분 전에 러닝 끝냈어요', want: [{ id: 'run' }], unread: 0 },
  { kind: 'trap', text: '줄넘기 1000개 했어요', want: [{ id: 'rope' }], unread: 0 },
  { kind: 'trap', text: '헬스장까지 10분 걸어서 갔어요', want: [{ id: 'walk', min: 10 }] }, // the 10 minutes are the walk there

  // Self-review sentences, tried after the reader was written; (*) read a wrong value before the fix that followed
  { kind: 'trap', text: '축구 보면서 실내 자전거 30분 탔어요', want: [{ id: 'bike_indoor', min: 30 }], unread: 1 },  // (*) soccer
  { kind: 'trap', text: '키로당 6분 페이스로 30분 뛰었어요', want: [{ id: 'run', min: 30 }], unread: 0 },
  { kind: 'trap', text: '러닝 5분 페이스로 10km 뛰었어요', want: [{ id: 'run', distKm: 10 }], unread: 0 },     // (*) 5 minutes
  { kind: 'trap', text: '헬스장에서 PT 상담 받았어요', want: [], unread: 1 },                                   // (*) weights
  { kind: 'trap', text: '1시간 동안 헬스장에서 기다렸어요', want: [], unread: 1 },                               // (*) weights 60
  { kind: 'trap', text: '요가원 갔는데 문 닫았어요', want: [], unread: 1 },                                     // (*) yoga
  { kind: 'trap', text: '러닝 30분 했는데 무릎이 아파요', want: [{ id: 'run', min: 30 }] },
  { kind: 'trap', text: '남자친구랑 자전거 1시간 탔어요', want: [{ id: 'bike', min: 60 }], unread: 0 },
  { kind: 'trap', text: '엄마는 요가하고 나는 옆에서 스트레칭 20분 했어요', want: [{ id: 'stretch', min: 20 }], unread: 1 },
  { kind: 'trap', text: '러닝 30분 했는데 친구는 1시간 했대요', want: [{ id: 'run', min: 30 }], unread: 1 },
  { kind: 'trap', text: '산책로에서 30분 뛰었어요', want: [{ id: 'run', min: 30 }], unread: 0 },               // (*) walk as well
  { kind: 'trap', text: '자전거길 따라 1시간 걸었어요', want: [{ id: 'walk', min: 60 }], unread: 0 },            // (*) bike 60
  { kind: 'trap', text: '등산로에서 3시간 걸었어요', want: [{ id: 'walk', min: 180 }], unread: 0 },              // (*) hike as well
  { kind: 'trap', text: '요가 학원 원장님이랑 상담했어요', want: [], unread: 1 },                               // (*) yoga
  { kind: 'trap', text: '500m 수영했어요', want: [{ id: 'swim' }] },                                           // metres are no unit the rules read
  { kind: 'multi', text: '아침에 1시간 걷고 저녁에 30분 뛰었어요', want: [{ id: 'walk', min: 60 }, { id: 'run', min: 30 }] },
  { kind: 'multi', text: '헬스 끝나고 10분 걸었어요', want: [{ id: 'weights' }, { id: 'walk', min: 10 }], unread: 0 },
  { kind: 'multi', text: '자전거 1시간 타고 5km 걸었어요', want: [{ id: 'bike', min: 60 }, { id: 'walk', distKm: 5 }], unread: 0 },
  { kind: 'time', text: '등산 갔다가 3시간 만에 내려왔어요', want: [{ id: 'hike', min: 180 }], unread: 0 },
  { kind: 'time', text: '헬스 PT 1시간 받았어요', want: [{ id: 'weights', min: 60 }], unread: 0 },
  { kind: 'time', text: '러닝 뛰다가 30분 만에 그만뒀어요', want: [{ id: 'run', min: 30 }], unread: 0 },
  { kind: 'activity', text: '헬스장에서 운동했어요', want: [{ id: 'weights' }], unread: 0 },

  // Review round 1: skipped with the reason first, minutes that belong to something else, a pace, questions and wishes
  { kind: 'multi', text: '러닝 30분 하고 헬스 1시간 했어요', want: [{ id: 'run', min: 30 }, { id: 'weights', min: 60 }], unread: 0 }, // the server test's sentence
  { kind: 'trap', text: '헬스 바빠서 못 갔어요', want: [], unread: 1 },
  { kind: 'trap', text: '요가 늦잠 자서 못 갔어요', want: [], unread: 1 },
  { kind: 'trap', text: '수영 피곤해서 오늘은 안 했어요', want: [], unread: 1 },
  { kind: 'trap', text: '헬스장 멀어서 안 가요', want: [], unread: 1 },
  { kind: 'trap', text: '헬스장 문 닫아서 못 갔어', want: [], unread: 1 },
  { kind: 'trap', text: '헬스장 갔는데 쉬는 날이었어요', want: [], unread: 1 },
  { kind: 'trap', text: '수영 끝나고 30분 사우나했어요', want: [{ id: 'swim' }], unread: 1 },    // the 30 minutes are the sauna's
  { kind: 'trap', text: '헬스 끝나고 30분 샤워했어요', want: [{ id: 'weights' }], unread: 1 },
  { kind: 'trap', text: '러닝 5km 페이스 6분으로 뛰었어요', want: [{ id: 'run', distKm: 5 }], unread: 0 },
  { kind: 'trap', text: '러닝 페이스 6분 30초', want: [{ id: 'run' }], unread: 0 },
  { kind: 'trap', text: '줄넘기 5분 30초 했어요', want: [{ id: 'rope' }] },                       // whole minutes only on the card
  { kind: 'trap', text: '러닝 30분 하는 게 좋을까요?', want: [], unread: 1 },
  { kind: 'trap', text: '러닝 30분이면 충분해요?', want: [], unread: 1 },
  { kind: 'trap', text: '러닝 30분 해볼까', want: [], unread: 1 },
  { kind: 'trap', text: '수영 1시간 하자', want: [], unread: 1 },
  { kind: 'trap', text: '러닝 30분 했으면 좋겠다', want: [], unread: 1 },
  { kind: 'trap', text: '아까 30분 뛰었어요', want: [{ id: 'run', min: 30 }], unread: 0 },          // 아까 is no question
  { kind: 'trap', text: '러닝 30분 하고 내일은 쉴 거예요', want: [{ id: 'run', min: 30 }] },

// Blind round 1 (2026-12-06), run once as holdout (docs/DESIGN.md), then moved here
  { kind: 'activity', text: '아침에 산책 다녀왔어요', want: [{ id: 'walk' }] },
  { kind: 'activity', text: '저녁에 줄넘기 했음', want: [{ id: 'rope' }] },
  { kind: 'time', text: '퇴근하고 필라테스 한 시간 반 했어요', want: [{ id: 'pilates', min: 90 }] },
  { kind: 'time', text: '점심시간에 스트레칭 15분 했어', want: [{ id: 'stretch', min: 15 }] },
  { kind: 'distance', text: '러닝 3.5킬로 뛰었어요', want: [{ id: 'run', distKm: 3.5 }] },
  { kind: 'distance', text: '한강에서 걷기 5키로 했다', want: [{ id: 'walk', distKm: 5 }] },
  { kind: 'intensity', text: '오늘 수영 살살 했어요', want: [{ id: 'swim', intensity: 'light' }] },
  { kind: 'intensity', text: '크로스핏 빡세게 했더니 죽겠다', want: [{ id: 'circuit', intensity: 'hard' }] },
  { kind: 'day', text: '어제 요가 40분 했어요', want: [{ id: 'yoga', min: 40 }], day: -1 },
  { kind: 'day', text: '그저께 등산 갔다 왔어요', want: [{ id: 'hike' }], day: -2 },
  { kind: 'multi', text: '아침엔 걷기 20분 하고 저녁엔 스트레칭 10분 했어요', want: [{ id: 'walk', min: 20 }, { id: 'stretch', min: 10 }] },
  { kind: 'multi', text: '탁구 30분 치고 배드민턴 1시간 했어요', want: [{ id: 'table_tennis', min: 30 }, { id: 'badminton', min: 60 }] },
  { kind: 'multi', text: '러닝 5km 뛰고 근력 운동 30분 했어요', want: [{ id: 'run', distKm: 5 }, { id: 'weights', min: 30 }] },
  { kind: 'trap', text: '오늘 러닝 못 했어요 비 와서', want: [] },
  { kind: 'trap', text: '내일 수영 1시간 할 거예요', want: [] },
  { kind: 'trap', text: '친구는 클라이밍 2시간 했는데 저는 집에서 쉬었어요', want: [] },
  { kind: 'trap', text: '오늘 헬스 갔는데 벤치 60kg 들었어요', want: [{ id: 'weights' }] },
  { kind: 'trap', text: '7시에 필라테스 했어요', want: [{ id: 'pilates' }] },
  { kind: 'trap', text: '주말에 스키 3시간 탔어요', want: [] },
  { kind: 'trap', text: '오늘 운동 1시간 했어요', want: [] },
  // Final review (2026-12-07): speeds and glued 안/못
  { kind: 'trap', text: '시속 6km로 30분 걸었어요', want: [{ id: 'walk', min: 30 }] },        // a speed is no distance
  { kind: 'trap', text: '시속 5km로 40분 걸었어요', want: [{ id: 'walk', min: 40 }] },
  { kind: 'trap', text: '러닝머신 시속 9km로 30분 뛰었어요', want: [{ id: 'run', min: 30 }] },
  { kind: 'trap', text: '8km/h로 30분 뛰었어요', want: [{ id: 'run', min: 30 }] },
  { kind: 'trap', text: '걷기 5km/h 1시간', want: [{ id: 'walk', min: 60 }] },
  { kind: 'trap', text: '걷기 5킬로미터/h로 1시간 했어요', want: [{ id: 'walk', min: 60 }] },
  { kind: 'trap', text: '러닝 30분 못함', want: [] },
  { kind: 'trap', text: '러닝 30분 안함', want: [] },
  { kind: 'trap', text: '헬스 1시간 했고 러닝 30분은 못함', want: [{ id: 'weights', min: 60 }] },
  { kind: 'trap', text: '헬스 못감', want: [] },
  { kind: 'trap', text: '러닝 못뛰었어요', want: [] },
  { kind: 'trap', text: '자전거 못탔어요', want: [] },
];

export const EXERCISE_HOLDOUT: ExerciseCase[] = [];
