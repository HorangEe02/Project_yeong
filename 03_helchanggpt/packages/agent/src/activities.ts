// Exercise table for the diary. MET and code come from the 2024 Adult Compendium of Physical Activities, checked 2026-12-06.
// Each sport uses that table's "general" or ordinary-intensity row; the card's intensity chip handles effort.
// ids are stored in diary entries: never rename them.
export type Activity = { id: string; name: string; words: string[]; met: number; code: string; dist?: true };

export const SOURCE = '2024 Adult Compendium of Physical Activities (pacompendium.com)';

export const ACTIVITIES: Activity[] = [
  { id: 'walk', name: '걷기', words: ['걷기', '산책', '워킹'], met: 3.8, code: '17190', dist: true },
  { id: 'walk_brisk', name: '빠르게 걷기', words: ['빠르게 걷기', '빠른 걸음', '파워워킹'], met: 4.8, code: '17200', dist: true },
  { id: 'run', name: '러닝', words: ['러닝', '런닝', '달리기', '조깅'], met: 7.5, code: '12020', dist: true },
  { id: 'hike', name: '등산', words: ['등산', '산행', '하이킹', '트레킹'], met: 6.0, code: '17080' },
  { id: 'bike', name: '자전거', words: ['자전거', '사이클', '라이딩'], met: 7.0, code: '01014' },
  { id: 'bike_indoor', name: '실내 자전거', words: ['실내 자전거', '실내자전거', '스피닝'], met: 6.8, code: '01200' },
  { id: 'swim', name: '수영', words: ['수영', '헤엄'], met: 5.8, code: '18240' },
  { id: 'rope', name: '줄넘기', words: ['줄넘기'], met: 11.0, code: '02068' },
  { id: 'stairs', name: '계단 오르기', words: ['계단'], met: 6.8, code: '17131' },
  { id: 'elliptical', name: '일립티컬', words: ['일립티컬', '엘립티컬'], met: 5.0, code: '02048' },
  { id: 'rowing', name: '로잉머신', words: ['로잉'], met: 5.0, code: '02071' },
  { id: 'yoga', name: '요가', words: ['요가'], met: 2.3, code: '02150' },
  { id: 'pilates', name: '필라테스', words: ['필라테스'], met: 2.8, code: '02105' },
  { id: 'stretch', name: '스트레칭', words: ['스트레칭'], met: 2.3, code: '02101' },
  { id: 'weights', name: '근력 운동', words: ['헬스', '웨이트', '근력 운동', '근력운동'], met: 3.5, code: '02054' },
  { id: 'bodyweight', name: '맨몸 운동', words: ['맨몸 운동', '맨몸운동', '홈트'], met: 3.8, code: '02022' },
  { id: 'circuit', name: '크로스핏', words: ['크로스핏', '서킷'], met: 5.0, code: '02035' },
  { id: 'aerobics', name: '에어로빅', words: ['에어로빅'], met: 7.3, code: '02000' },
  { id: 'zumba', name: '줌바', words: ['줌바'], met: 6.5, code: '02310' },
  { id: 'soccer', name: '축구', words: ['축구', '풋살'], met: 7.0, code: '15610' },
  { id: 'basketball', name: '농구', words: ['농구'], met: 6.0, code: '15050' },
  { id: 'badminton', name: '배드민턴', words: ['배드민턴'], met: 5.5, code: '15030' },
  { id: 'tennis', name: '테니스', words: ['테니스'], met: 6.8, code: '15675' },
  { id: 'table_tennis', name: '탁구', words: ['탁구', '테이블 테니스'], met: 4.0, code: '15660' },
  { id: 'golf', name: '골프', words: ['골프'], met: 4.5, code: '15255' },
  { id: 'boxing', name: '복싱', words: ['복싱', '권투'], met: 5.8, code: '15110' },
  { id: 'climbing', name: '클라이밍', words: ['클라이밍', '암벽'], met: 5.8, code: '15537' },
];

export const activityById: Record<string, Activity> = Object.fromEntries(ACTIVITIES.map(a => [a.id, a]));
