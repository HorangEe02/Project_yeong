// App mode for floating-coach.html (?app=1). Loaded after the mockup script, so it reuses its globals
// (BODY, PAGES, HELP, bot, me, qr, av, set, render, ov, tab, page, $) and only swaps sample content for live data.
// Server: packages/agent/src/server.ts. Phone features come from window.Native (apps/android WebBridge.java).
const N = window.Native ?? null;
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const fmtKm = m => (m / 1000).toFixed(1) + 'km';
const fmtDur = sec => { const h = Math.floor(sec / 3600), m = Math.round(sec % 3600 / 60); return h ? `${h}시간 ${m}분` : `${m}분`; };
const ymd = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const kr = v => Math.round(v).toLocaleString('ko-KR');

// Who this phone is: a random id kept in the WebView. shortcut: losing app data starts a new user; accounts come with sync.
const DEVICE = (() => {
  try { return localStorage.getItem('device') || (localStorage.setItem('device', crypto.randomUUID()), localStorage.getItem('device')); }
  catch { return crypto.randomUUID(); }
})();
// In the Android app the call goes through Native.api, which seals it with the pairing key; in a browser (desktop
// development with INSECURE_DEV, or the demo) it is a plain fetch.
const LINK_MSG = {
  unpaired: 'PC와 짝 맞추기가 필요해요. PC에서 npm run pair 를 실행해 주세요',
  unreachable: 'PC 서버에 연결하지 못했어요. 서버와 USB 연결(adb reverse)을 확인해 주세요',
  unverified: '서버 응답을 확인하지 못했어요. 다른 프로그램이 8787 포트를 쓰고 있을 수 있어요',
};
const pending = new Map();
let seq = 0;
window.__nativeApi = (id, status, text) => {
  const p = pending.get(id);
  if (!p) return;
  pending.delete(id);
  if (status === 0) return p.reject(Object.assign(new Error(LINK_MSG[text] ?? text), { link: text }));
  const j = JSON.parse(text);
  status === 200 ? p.resolve(j) : p.reject(new Error(j?.error ?? `HTTP ${status}`));
};
const api = async (path, body) => {
  if (N?.api) return new Promise((resolve, reject) => {
    const id = ++seq;
    pending.set(id, { resolve, reject });
    N.api(id, body === undefined ? 'GET' : 'POST', '/api/' + path, DEVICE, body === undefined ? '' : JSON.stringify(body));
  });
  const r = await fetch('/api/' + path, body === undefined ? { headers: { 'x-device': DEVICE } }
    : { method: 'POST', headers: { 'x-device': DEVICE, 'content-type': 'application/json' }, body: JSON.stringify(body) });
  const j = await r.json();
  if (!r.ok) throw new Error(j.error);
  return j;
};

// ---------- home and pages: numbers from /api/today ----------
let T = null;
const sample = el => { if (el && !el.querySelector('.sample-tag')) el.insertAdjacentHTML('beforeend', '<span class="sample-tag">예시</span>'); };
const RAIL0 = document.querySelector('.rail')?.innerHTML; // the mockup's example rail, back when there is no plan to show
const PLATE = '<img class="hi" src="img/web/icons/ic-plate.png" alt="">';
function fillRail() {
  const rail = document.querySelector('.rail'), h2 = rail?.closest('.sec')?.querySelector('.sec-h h2'), cards = PV?.cards ?? [];
  if (!h2) return;
  if (!cards.length) {
    rail.innerHTML = RAIL0; h2.innerHTML = `오늘 저녁 뭐 먹지? ${PLATE}`;
    if (MV?.checkin) rail.querySelectorAll('.pval').forEach(e => e.remove()); // no kcal numbers under the check-in flag, not even example ones
    return sample(h2);
  }
  h2.innerHTML = `${MEAL_KO[cards[0].meal]} 뭐 먹지? ${PLATE}`;
  const shown = cards.filter(c => c.option);
  rail.innerHTML = shown.length ? shown.map(c => `<button type="button" class="prod" data-go="diet"><div class="thumb tint-m"><img class="icon" src="${ICO('ic-meal')}" alt=""></div><div class="tags"><span class="t1">${MEAL_KO[c.meal]}</span></div><div class="pname">${esc(c.option.dishes.join(' · '))}</div>${PV.showKcal ? `<div class="pval">${Math.round(c.option.kcal)}kcal</div>` : ''}</button>`).join('')
    : `<p class="pf-note">${esc(cards[0].notes[0] ?? '')}</p>`;
}
// The hero's goal line and sentence and the coach sheet's 오늘 요약: real numbers only, and nothing about kcal left (or the goal)
// while the check-in flag is on. No glucose records yet, so the summary has no glucose rows.
function fillSummary() {
  const goal = MV?.goal, eaten = MV?.days[ymd(new Date())]?.totals.kcal ?? 0;
  const left = goal && !MV.checkin ? Math.max(0, goal - eaten) : null;
  const loc = document.querySelector('.hero .loc'), p = document.querySelector('.hero p');
  if (loc) loc.textContent = left === null ? '' : `목표 ${kr(goal)}kcal ›`; // emptied, not removed: it holds the buttons to the right
  if (p) { p.hidden = left === null; p.textContent = left === null ? '' : `오늘 남은 열량 ${kr(left)}kcal`; }
  let gl = document.querySelector('.hero-goal');
  if (!gl && p) { gl = Object.assign(document.createElement('div'), { className: 'hero-goal', onclick: e => { const b = e.target.closest('[data-goal]'); if (b) openGoal(b); } }); p.after(gl); }
  if (gl) gl.innerHTML = MV?.checkin ? hiddenLine() : goalHtml(ymd(new Date()), false);
  // The mockup's other banner texts (a missing-lunch notice, a weekly-plan headline, a carousel count) are not app features:
  // the notice follows today's record (off under the check-in flag: no nudging), the headline follows the plan.
  const no = document.querySelector('.hero .notice'), h1 = document.querySelector('.hero h1'), pg = document.querySelector('.hero .pg');
  const m = mealNow(), miss = !!MV && !MV.checkin && m !== 'snack' && !MV.days[ymd(new Date())]?.meals[m];
  if (no) { no.style.display = miss ? '' : 'none'; no.textContent = miss ? `오늘 ${MEAL_KO[m]} 기록이 아직 없어요` : ''; } // style, not hidden: .notice sets display
  const c = PV?.cards.find(c => c.option), d = c?.option.dishes;
  if (h1) h1.innerHTML = c ? `오늘 ${MEAL_KO[c.meal]}은<br>${esc(d.slice(0, 2).join(' · '))}${d.length > 2 ? ` 외 ${d.length - 2}` : ''}`
    : PV && PV.goal == null ? '프로필을 확인하면<br>오늘 식단을 짜 드려요' : PV && !PV.cards.length ? '오늘 추천할 끼니가<br>남지 않았어요' : '오늘의 식단';
  if (pg) pg.hidden = true; // one banner, no carousel
  BODY.sum = (left !== null ? rc('남은 열량', `목표 ${kr(goal)}kcal 중 ${kr(eaten)}kcal 먹음`, 'ic-meal').replace('<b>남은 열량</b>', `<b>남은 열량 <span class="n">${kr(left)}kcal</span></b>`)
    : MV ? rc(`먹은 열량 ${kr(eaten)}kcal`, '오늘 기록 기준', 'ic-meal') : '')
    + (T ? rc(`걸음 ${kr(T.steps)}보`, `목표 ${kr(T.stepGoal)}보의 ${Math.min(100, Math.round(T.steps / T.stepGoal * 100))}%`, 'ic-walking') : '')
    + '<button class="pill-btn blue">코치에게 오늘 평가 받기</button>';
}
function fillHome() {
  const rows = document.querySelectorAll('.lrow');
  fillRail(); fillSummary();
  sample(rows[1]?.querySelector('.pname')); // water: not recorded yet
  const wk = document.querySelector('.s[data-go="walk"] > span:not(.art)'); // the mockup's "집 근처 4.2km" is not a course the app knows
  if (wk) wk.textContent = T?.walks.n ? `이번 주 ${fmtKm(T.walks.distM)}` : T ? '이번 주 기록이 아직 없어요' : '';
  if (!T) return;
  const pct = Math.min(100, Math.round(T.steps / T.stepGoal * 100));
  rows[0].querySelector('.pname').textContent = `오늘 ${T.steps.toLocaleString('ko-KR')}보`;
  rows[0].querySelector('.pval').innerHTML = `<em>${pct}%</em>${T.steps >= T.stepGoal ? '목표 달성!' : `${T.stepGoal.toLocaleString('ko-KR')}보까지 ${(T.stepGoal - T.steps).toLocaleString('ko-KR')}보`}`;
  const s = T.strength, left = Math.max(0, s.goal - s.n);
  document.querySelector('.strip b').textContent = s.n ? `이번 주 근력 ${s.n}회${left ? ` · ${left}회 남음` : ' 완료!'}` : '이번 주 근력 기록이 아직 없어요';
  document.querySelector('.strip span').textContent = T.tired.length ? `${T.tired.map(t => t.muscle).join('·')} 회복 중 · 다른 부위나 산책 추천` : '모든 근육이 회복된 상태예요';
  const rank = document.querySelector('.rank');
  rank.innerHTML = rankRow(1, 'tint-b', 'ic-walking', '유산소', '걷기', T.walks.n ? `${T.walks.n}회 · ${fmtKm(T.walks.distM)}` : '아직 없어요')
    + rankRow(2, 'tint-a', 'ic-barbell', '근력', '근력 운동', s.n ? `${s.n}회 · 목표 ${s.goal}회` : '아직 없어요');
}
const rankRow = (no, tint, icon, tag, name, val) => `<div class="r"><span class="no">${no}</span><div class="thumb ${tint}"><img class="icon" src="img/web/icons/${icon}.png" alt=""></div><div><div class="tags"><span class="t1">${tag}</span></div><div class="pname">${name}</div><div class="pval">${val}</div></div></div>`;

function fillPage() {
  const pg = $('page');
  // render() runs often; draw the strength page only when it was just (re)entered, so typing keeps its focus
  if (page === 'strength' && !pg.querySelector('[data-strength]')) drawStrength();
  if (page === 'diet' && !pg.querySelector('[data-diet]')) drawDiet();
  document.documentElement.classList.toggle('logging', page === 'strength' && !!live); // hide the coach button over the set rows
  if (page === 'walk') {
    if (T) {
      const v = pg.querySelectorAll('.stats4 b');
      if (v.length === 4) {
        v[0].textContent = `${T.walks.n}회`; v[1].textContent = fmtKm(T.walks.distM); v[2].textContent = fmtDur(T.walks.sec);
        v[3].textContent = T.walks.distM ? (s => `${Math.floor(s / 60)}'${String(Math.round(s % 60)).padStart(2, '0')}"/km`)(T.walks.sec / (T.walks.distM / 1000)) : '-';
      }
    }
    const btn = pg.querySelector('.go-btn');
    if (btn && !btn.dataset.wired) { btn.dataset.wired = '1'; btn.onclick = toggleWalk; }
    showWalk();
  }
}
let lastLink = null;
async function refresh() {
  const [t, s, p, m, x] = await Promise.allSettled([api('today'), api('strength'), api('profile'), api('meals'), api('exercise')]); // offline: keep what is shown
  if (t.status === 'fulfilled') T = t.value;
  if (s.status === 'fulfilled') SP = s.value;
  if (p.status === 'fulfilled') PF = p.value;
  if (m.status === 'fulfilled') MV = m.value;
  if (x.status === 'fulfilled') XV = x.value;
  const link = t.status === 'rejected' && t.reason.link;
  if (link && link !== lastLink) toast(LINK_MSG[link] ?? t.reason.message); // say once why the numbers are missing
  lastLink = link;
  fillHome(); fillPage(); fillProfileHint();
  if (!live) drawStrength();
  drawDiet();
  loadPlan(); // on its own: a failure leaves what is shown
}

// ---------- strength: today's plan, logging sets, recent records (egg-kim-coach) ----------
let SP = null; // GET /api/strength
let XV = null; // GET /api/exercise
let XC = null; // the open exercise card: { r (the parse answer), date, rows: [{ at, id, min, intensity?, distKm?, saved }] }
let xvText = ''; // the diary box's sentence, kept here so a redraw of the page does not empty it; sent to exercise/parse only
let xvMic = false; // the diary box is listening
let cancelArmed = false;
const LIVE_KEY = 'liveWorkout'; // the workout in progress survives closing the app, like egg-kim-coach's autosave
let live = (() => { try { return JSON.parse(localStorage.getItem(LIVE_KEY)); } catch { return null; } })();
const saveLive = () => { try { live ? localStorage.setItem(LIVE_KEY, JSON.stringify(live)) : localStorage.removeItem(LIVE_KEY); } catch { /* memory only */ } };
const exIcon = id => ICO(/^(bench|incline)/.test(id) ? 'ic-ex-bench' : /pulldown|pullup|chinup/.test(id) ? 'ic-ex-latpull' : 'ic-barbell');
const TAG = { weight: ['b', '증량'], reps: ['b', '+1회'], keep: ['ok', '유지'], first: ['warn', '첫 기록'] };
const mmdd = ms => { const d = new Date(ms); return `${d.getMonth() + 1}/${d.getDate()} (${'일월화수목금토'[d.getDay()]})`; };
const secText = sec => sec >= 60 && sec % 60 === 0 ? `${sec / 60}분` : `${sec}초`; // as the chat's plan answer words it
const timeText = it => it.sets === 1 ? secText(it.sec) : `${it.sets}세트 × ${secText(it.sec)}`; // a timed item (cardio, balance): sec, no reps
PAGES.strength = ptop('근력 운동') + '<p class="p-note">불러오는 중…</p>';

function planHtml() {
  const d = SP, mins = Math.round(d.items.reduce((a, it) => a + (it.sec ? it.sets * it.sec / 60 : it.sets * 2.5), 0));
  const tired = T?.tired?.length ? `${T.tired.map(t => t.muscle).join('·')} 회복 중` : '근육이 모두 회복된 상태예요';
  const rows = d.items.map(it => `<div class="ex"><img class="exi" src="${exIcon(it.exId)}" alt=""><div class="tx"><b>${esc(it.name)}</b>
    <span>${it.sec ? timeText(it) : `${it.sets}세트 × ${it.reps}회${it.kind === 'weight' ? (it.kg ? ` · ${it.kg}kg` : ' · 무게는 직접 입력') : ''}`}</span></div>${it.action ? `<span class="tg ${TAG[it.action][0]}">${TAG[it.action][1]}</span>` : ''}</div>`).join('');
  const week = d.week.map((w, i) => `<p class="pl-line"${w.today ? ' aria-current="true"' : ''}>${i + 1}일차 ${esc(w.name)} — ${w.items.map(it => esc(it.name) + (it.sec ? ` ${timeText(it)}` : '')).join(' · ')}</p>`).join('');
  const reasons = d.reasons.map(r => `<p class="pl-line">${esc(r.text)}${r.source ? `<small>${esc(r.source)}</small>` : ''}</p>`).join('');
  const musc = T?.tired?.length ? `<div class="musc">${T.tired.map(t => `<div class="low">${esc(t.muscle)}${bar(t.pct)}<span>${t.pct}%</span></div>`).join('')}</div>` : '<p class="p-note flat">모든 근육이 회복된 상태예요</p>';
  const recent = d.recent.length ? d.recent.map(w => `<div class="ex"><img class="exi" src="${ICO('ic-workout')}" alt=""><div class="tx"><b>${mmdd(w.start)} · ${esc(w.name)}</b>
    <span>${w.sets}세트 · 볼륨 ${w.volume.toLocaleString('ko-KR')}kg${w.prs.length ? ` · ${esc(w.prs[0])}` : ''}</span></div>${w.prs.length ? '<span class="tg b">신기록</span>' : ''}</div>`).join('')
    : '<p class="p-note">아직 기록이 없어요. 오늘 계획으로 시작해 보세요.</p>';
  return ptop('근력 운동') + `<div data-strength></div>
    <div class="banner dark"><img src="img/web/strength-banner.jpg" alt=""><div class="tx"><span>오늘 계획 · ${esc(d.split)}${d.days ? ` ${d.dayIndex + 1}/${d.days}일차` : ''}</span><b>${esc(d.dayName)}<br>${d.items.length}종목 · 약 ${mins}분</b><em>${esc(tired)}</em></div></div>
    <div class="p-sec"><h3>종목</h3>${rows}${d.items.length ? '<div style="margin-top:14px"><button class="btn-pill" data-act="start">운동 시작</button></div>'
      : '<p class="p-note">조건에 맞는 종목이 없어요. 계획 바꾸기에서 아픈 부위와 장소를 확인해 주세요.</p>'}</div>
    <div class="p-sec"><h3>이번 주 계획<span class="chips"><button type="button" data-act="plan">계획 바꾸기</button></span></h3>${week}</div>
    ${reasons ? `<div class="p-sec"><h3>이렇게 짠 이유</h3>${reasons}</div>` : ''}
    <div class="p-sec"><h3>근육 회복도</h3>${musc}</div>
    <div class="p-sec"><h3>운동일지</h3>${diaryHtml()}</div>
    <div class="p-sec"><h3>최근 기록</h3>${recent}</div>
    <p class="p-note">증량은 지난번 세트를 목표 횟수만큼 모두 채웠을 때만 제안해요 (상체 +2.5kg · 하체 +5kg). 회복도는 어림값이에요.</p>`;
}

const timed = it => it.kind === 'time' || it.kind === 'distance'; // the kinds the server reads sec for (server.ts parseWorkout)
function liveHtml() {
  const min = Math.max(0, Math.round((Date.now() - live.start) / 60000));
  const cards = live.items.map((it, i) => { const t = timed(it), m = it.sec >= 60, unit = m ? '분' : '초'; // planned 60 s or more: typed in minutes
    return `<div class="p-sec lw"><h3><img class="exi" src="${exIcon(it.exId)}" alt="">${esc(it.name)}</h3>
    ${t ? `<div class="lset head timed"><span>세트</span><span>${unit}</span><span>완료</span></div>` : `<div class="lset head"><span>세트</span><span>${it.kind === 'weight' ? 'kg' : ''}</span><span>횟수</span><span>완료</span></div>`}
    ${it.sets.map((s, j) => `<div class="lset${t ? ' timed' : ''}${s.done ? ' done' : ''}"><span>${j + 1}</span>
      ${t ? `<input type="number" inputmode="numeric" min="0" max="${m ? 120 : 7200}" value="${(s.sec ?? 0) / (m ? 60 : 1)}" data-i="${i}" data-j="${j}" data-f="${m ? 'min' : 'sec'}" aria-label="${esc(it.name)} ${j + 1}세트 시간(${unit})">`
      : `${it.kind === 'weight' ? `<input type="number" inputmode="decimal" step="0.5" min="0" max="500" value="${s.kg}" data-i="${i}" data-j="${j}" data-f="kg" aria-label="${esc(it.name)} ${j + 1}세트 무게(kg)">` : '<span>맨몸</span>'}
      <input type="number" inputmode="numeric" min="0" max="100" value="${s.reps}" data-i="${i}" data-j="${j}" data-f="reps" aria-label="${esc(it.name)} ${j + 1}세트 횟수">`}
      <button class="chk" data-act="done" data-i="${i}" data-j="${j}" aria-pressed="${s.done}" aria-label="${esc(it.name)} ${j + 1}세트 완료">✓</button></div>`).join('')}
    ${it.sets.length < 10 ? `<button class="add-set" data-act="add" data-i="${i}">+ 세트 추가</button>` : ''}</div>`; }).join('');
  return ptop(`${esc(live.name)} · <span id="liveMin">${min}</span>분`) + `<div data-strength></div>${cards}
    <div class="lw-foot"><button class="pill-btn blue" data-act="finish">운동 끝내기</button><button class="lw-cancel" data-act="cancel">${cancelArmed ? '정말 취소할까요? 한 번 더 누르면 지워져요' : '운동 취소'}</button></div>`;
}

function drawStrength() {
  if (page !== 'strength') { const pg = $('page'); if (!live && pg.dataset.p === 'strength') delete pg.dataset.p; return; } // as in drawDiet; a workout in progress is kept as it is
  document.documentElement.classList.toggle('logging', !!live);
  $('page').innerHTML = live ? liveHtml() : SP ? planHtml() : PAGES.strength.replace('불러오는 중…', '서버에 연결하면 오늘 계획을 보여 드려요') + '<div data-strength></div>';
}

$('page').addEventListener('input', e => {
  const f = e.target.dataset.f;
  if (!live || !f) return;
  const v = Number(e.target.value), n = Number.isFinite(v) ? v : 0, s = live.items[e.target.dataset.i].sets[e.target.dataset.j];
  if (f === 'kg' || f === 'reps') s[f] = Math.max(0, Math.min(f === 'kg' ? 500 : 100, n));
  else s.sec = Math.max(0, Math.min(7200, Math.round(f === 'min' ? n * 60 : n))); // a timed set keeps seconds
  saveLive();
});
$('page').addEventListener('click', async e => {
  const b = e.target.closest('[data-act]');
  if (!b || page !== 'strength') return;
  const act = b.dataset.act;
  if (act !== 'cancel') cancelArmed = false;
  if (act === 'start' && SP) {
    live = { start: Date.now(), name: SP.dayName, dayIndex: SP.dayIndex,
      items: SP.items.map(it => ({ exId: it.exId, name: it.name, kind: it.kind, ...(it.sec && { sec: it.sec }),
        sets: Array.from({ length: it.sets }, () => it.sec ? { kg: 0, reps: 0, sec: it.sec, done: false } : { kg: it.kg, reps: it.reps, done: false }) })) };
    saveLive(); drawStrength(); $('page').scrollTop = 0;
  } else if (act === 'done') {
    const s = live.items[b.dataset.i].sets[b.dataset.j];
    s.done = !s.done; saveLive();
    b.setAttribute('aria-pressed', s.done); b.closest('.lset').classList.toggle('done', s.done);
  } else if (act === 'add') {
    const sets = live.items[b.dataset.i].sets, last = sets[sets.length - 1];
    sets.push({ ...last, done: false }); saveLive(); drawStrength(); // kg, reps and a timed set's sec carry over
  } else if (act === 'cancel') {
    if (!cancelArmed) { cancelArmed = true; b.textContent = '정말 취소할까요? 한 번 더 누르면 지워져요'; return; }
    cancelArmed = false; live = null; saveLive(); drawStrength();
  } else if (act === 'finish') {
    if (!live.items.some(it => it.sets.some(s => s.done && (s.reps > 0 || s.sec > 0)))) return toast('완료(✓)한 세트가 없어요');
    b.disabled = true;
    try {
      const r = await api('workouts', { start: live.start, end: Date.now(), name: live.name, dayIndex: live.dayIndex,
        items: live.items.map(it => ({ exId: it.exId, sets: it.sets.map(({ kg, reps, sec, done }) => ({ kg: Number(kg) || 0, reps: Math.round(Number(reps) || 0),
          ...(timed(it) && { sec: Math.round(Number(sec) || 0) }), done })) })) }); // a set saved before timed logging has no sec: 0
      live = null; saveLive(); SP = r.strength;
      toast(r.prs.length ? `신기록! ${r.prs[0]}` : '운동을 저장했어요');
      refresh();
    } catch { toast('저장하지 못했어요. 기록은 남아 있으니 잠시 뒤 다시 눌러 주세요'); b.disabled = false; return; }
    drawStrength();
  } else if (act === 'plan') openPlan();
  else if (act === 'xread') readExercise();
  else if (act === 'xmic') listenDiary();
  else if (act === 'xdel') delDiary(b);
});
setInterval(() => { const m = $('liveMin'); if (m && live) m.textContent = Math.max(0, Math.round((Date.now() - live.start) / 60000)); }, 30000);

// the plan sheet (/api/strength/plan): the avoid sheet's frame; chips start from SP.opts, a sentence can fill them
let PS = null; // the open sheet: a copy of SP.opts. The typed sentence stays in its box only
const planWrap = Object.assign(document.createElement('div'), { id: 'planWrap', hidden: true });
planWrap.innerHTML = `<div class="scrim" data-pl="close"></div><div class="sheet" role="dialog" aria-modal="true" aria-labelledby="plTitle">
  <div class="grab"></div><div class="c-top"><div class="c-name"><b id="plTitle">운동 계획</b></div>
  <button class="c-icon" data-pl="close" aria-label="닫기">${u('i-x')}</button></div>
  <div class="s-body" id="plBody"></div><div class="pf-foot" id="plFoot"></div><div class="home-ind"></div></div>`;
document.querySelector('.phone').append(planWrap);
const closePlan = () => { planWrap.hidden = true; PS = null; $('plBody').innerHTML = ''; $('page').querySelector('[data-act="plan"]')?.focus(); };
function openPlan() {
  const o = SP.opts;
  PS = { ...o, grow: [...o.grow], slim: [...o.slim], pain: [...o.pain] }; // place null stays null until a chip is pressed: then no place is sent
  planWrap.hidden = false;
  $('plBody').innerHTML = `<div class="pf-row"><b>한 문장으로 적어도 돼요</b><textarea class="pf-text" id="plText" maxlength="1000" aria-label="한 문장으로 적어도 돼요"></textarea>
    <div class="chips"><button type="button" data-pl="fill">채우기</button></div></div><div id="plMsg"></div><div id="plChips"></div><p class="pf-note" id="plErr" role="alert" hidden></p>`;
  $('plFoot').innerHTML = '<button class="pill-btn blue" data-pl="save">저장</button>';
  drawPlanChips(); $('plText').focus();
}
const plRow = (f, title, pairs, extra = '') => `<div class="pf-row"><b>${title}</b><div class="chips" role="group" aria-label="${title}">${pairs.map(([v, label]) =>
  `<button type="button" data-pl="${f}" data-v="${esc(v)}" aria-pressed="${Array.isArray(PS[f]) ? PS[f].includes(v) : String(PS[f]) === String(v)}">${esc(label)}</button>`).join('')}</div>${extra}</div>`;
function drawPlanChips() {
  const ch = SP.choices, max = '<span class="pf-from">최대 3개</span>';
  $('plChips').innerHTML = plRow('goal', '목표', Object.entries(ch.goal), SP.suggest ? `<span class="pf-from">${esc(SP.suggest.text)}</span>` : '')
    + plRow('days', '주 횟수', [1, 2, 3, 4, 5, 6].map(n => [n, n])) + plRow('exp', '경력', Object.entries(ch.exp))
    + plRow('grow', '키울 부위', Object.entries(ch.areas), max) + plRow('slim', '줄이고 싶은 부위', Object.entries(ch.areas), max)
    + plRow('place', '장소', Object.entries(ch.place)) + plRow('pain', '아픈 부위', Object.entries(ch.joints));
}
async function fillPlan(b) {
  const text = $('plText').value.trim();
  if (!text) return $('plText').focus();
  b.disabled = true;
  try {
    const r = await api('strength/plan/parse', { text });
    if (r.blocked || r.notes.length) refresh(); // the sentence may have set the check-in, as in the profile and meal sheets
    if (r.blocked) { closePlan(); return showCrisis(text, r); }
    if (!PS) return; // closed while waiting
    Object.assign(PS, r.found, r.found.pain && { pain: [...new Set([...PS.pain, ...r.found.pain])] }); // only what the sentence said; pain only adds, never drops a sore spot
    for (const [k, o] of [['grow', 'slim'], ['slim', 'grow']]) if (r.found[k]) PS[o] = PS[o].filter(a => !r.found[k].includes(a)); // as a chip press does
    const pn = n => `<p class="pf-note">${esc(n)}</p>`;
    $('plMsg').innerHTML = r.notes.map(pn).join('') + (r.askHide ? hideBtns('plan') : '') + (r.unread.length ? pn(`어느 쪽인지 못 알아들었어요: ${r.unread.join(', ')}`) : ''); // the card question is the last note: its buttons follow it
    drawPlanChips();
  } catch (e) { toast(linkMsg(e, '문장을 읽지 못했어요. 잠시 뒤 다시 눌러 주세요')); }
  finally { b.disabled = false; }
}
async function savePlan(b) {
  const { goal, days, exp, grow, slim, pain, place } = PS;
  b.disabled = true;
  try {
    SP = await api('strength/plan', { goal, days, exp, grow, slim, pain, ...(place && { place }) });
    closePlan(); toast('계획을 바꿨어요'); drawStrength();
    refresh().then(() => $('page').querySelector('[data-act="plan"]')?.focus()); // both redraws dropped the keyboard's place
  } catch (e) { if (PS) { $('plErr').hidden = false; $('plErr').textContent = linkMsg(e, '저장하지 못했어요. 고른 것을 확인하고 다시 눌러 주세요'); b.disabled = false; } }
}
planWrap.addEventListener('click', e => {
  const b = e.target.closest('[data-pl]'); if (!b || !PS) return;
  const f = b.dataset.pl, v = b.dataset.v;
  if (f === 'close') return closePlan();
  if (f === 'fill') return fillPlan(b);
  if (f === 'save') return savePlan(b);
  if (Array.isArray(PS[f])) { // grow and slim: up to 3 each, and an area picked on one side leaves the other; pain: any
    const on = !PS[f].includes(v), other = { grow: 'slim', slim: 'grow' }[f];
    if (on && other && PS[f].length >= 3) return; // a fourth area does nothing
    PS[f] = on ? [...PS[f], v] : PS[f].filter(x => x !== v);
    if (on && other) PS[other] = PS[other].filter(x => x !== v);
  } else PS[f] = f === 'days' ? Number(v) : v;
  drawPlanChips();
  planWrap.querySelector(`[data-pl="${f}"][data-v="${CSS.escape(v)}"]`)?.focus(); // keep the keyboard where it was
});
planWrap.addEventListener('keydown', e => { if (e.key === 'Escape') closePlan(); });

// ---------- exercise diary (/api/exercise): a sentence → a card to confirm → the day's list; kcal come from the server ----------
// core-copy:start
// shortcut: copies of core/shared.js (the page does not load it; a server test compares them), load the file when a third function is needed
const speedMet = kmh => kmh < 3.2 ? 2.5 : kmh < 4.8 ? 3.3 : kmh < 5.6 ? 3.8 : kmh < 6.5 ? 5 : kmh < 8 ? 7 : kmh < 9.7 ? 9 : 10.5;
const netKcal = (met, kg, minutes) => Math.round((met - 1) * 3.5 * kg / 200 * minutes);
// core-copy:end
const okMin = m => Number.isInteger(m) && m >= 1 && m <= 600;
const actName = id => XV?.activities.find(a => a.id === id)?.name ?? id;
// the card's preview, counted as exercise-energy.ts entryNet counts it; null without a weight (unconfirmed profile, check-in flag)
function rowKcal(r) {
  const a = XV?.activities.find(x => x.id === r.id);
  if (!XV?.kg || !a || !okMin(r.min)) return null;
  return a.dist && r.distKm ? netKcal(speedMet(r.distKm / (r.min / 60)), XV.kg, r.min) : Math.round(netKcal(a.met, XV.kg, r.min) * ({ light: 0.8, hard: 1.25 }[r.intensity] ?? 1));
}
const kText = r => { const k = rowKcal(r); return k === null ? '' : `약 ${kr(k)}kcal`; };
const micLabel = () => xvMic ? '듣고 있어요 · 멈추기' : '말로 하기';
// 지우기 only on the days a save may change (today −6 … today)
function diaryHtml() {
  const t = ymd(new Date()), word = d => d === t ? '오늘' : d === addDay(t, -1) ? '어제' : md(d), open = d => d >= addDay(t, -6) && d <= t;
  const box = `<div class="chips ml-search"><input id="xvText" maxlength="1000" enterkeyhint="go" placeholder="오늘 한 운동을 적어 주세요   예: 러닝 30분 했어요" value="${esc(xvText)}">${voice
    ? `<button type="button" data-act="xmic" aria-pressed="${xvMic}">${micLabel()}</button>` : ''}<button type="button" data-act="xread">읽기</button></div>`;
  const list = (XV?.days ?? []).map(d => `<div class="ex"><b>${word(d.date)}${d.kcal === null ? '' : ` · ${kr(d.kcal)}kcal`}</b></div>` + d.items.map(x =>
    `<div class="ex"><div class="tx">${esc(x.name)} · ${esc(x.desc)}</div>${x.kcal === null ? '' : `<span>${kr(x.kcal)}kcal</span>`}${x.src === 'diary' && open(d.date)
      ? `<span class="chips"><button type="button" data-act="xdel" data-date="${esc(d.date)}" data-at="${esc(x.entry.at)}" aria-label="${esc(x.name)} 지우기">지우기</button></span>` : ''}</div>`).join('')).join('');
  return box + list + (XV?.days.some(d => d.kcal !== null) ? '<p class="p-note flat">가만히 있어도 쓰는 열량은 뺀 값이에요</p>' : '');
}
$('page').addEventListener('input', e => { if (e.target.id === 'xvText') xvText = e.target.value; });
$('page').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing && e.target.id === 'xvText') { e.preventDefault(); readExercise(); } });
const micBtn = () => { const b = $('page').querySelector('[data-act="xmic"]'); if (b) { b.setAttribute('aria-pressed', xvMic); b.textContent = micLabel(); } };
function listenDiary() {
  if (xvMic) { N.stopListening(); xvMic = false; return micBtn(); }
  N.speak(''); // stop a reply that is still being read out
  const r = N.listen();
  if (r !== 'ok') return toast(r === 'permission' ? '마이크 권한을 허용한 뒤 다시 눌러 주세요' : '이 기기에서는 기기 안 음성 인식을 쓸 수 없어요');
  xvMic = true; micBtn();
}
async function readExercise() {
  const text = xvText.trim(), b = $('page').querySelector('[data-act="xread"]');
  if (b?.disabled) return; // a read is on its way (Enter does not go through the button)
  if (!text) return $('xvText')?.focus();
  if (b) b.disabled = true;
  try { // the saved rows are fetched again after it: a save replaces the whole day, so the card must start from what is stored
    const r = await api('exercise/parse', { text, today: ymd(new Date()) });
    if (r.blocked || r.notes.length) refresh(); // the sentence may have set the check-in flag, as in the other sheets
    if (r.blocked) return showCrisis(text, r); // the crisis screen does not wait on the diary view
    XV = await api('exercise'); openCard(r); // asked after the parse, so a flag it set hides the kcal; a failed view throws: never a card from an older view
  } catch (e) { toast(linkMsg(e, '문장을 읽지 못했어요. 잠시 뒤 다시 눌러 주세요')); }
  finally { if (b) b.disabled = false; }
}
async function delDiary(b) {
  const d = XV?.days.find(x => x.date === b.dataset.date), at = +b.dataset.at, back = () => ($('page').querySelector('[data-act="xdel"]') ?? $('xvText'))?.focus();
  if (!d) return;
  b.disabled = true;
  try {
    XV = await api('exercise', { today: ymd(new Date()), date: d.date, entries: d.items.filter(x => x.src === 'diary' && x.entry.at !== at).map(x => x.entry) });
    drawStrength(); back(); refresh().then(back);
  } catch (e) { toast(linkMsg(e, '저장하지 못했어요. 다시 눌러 주세요')); b.disabled = false; }
}

// the card: the day's saved diary rows plus the rows just read, since a save replaces that day's whole list
const xcWrap = Object.assign(document.createElement('div'), { id: 'xcWrap', hidden: true });
xcWrap.innerHTML = `<div class="scrim" data-xc="close"></div><div class="sheet" role="dialog" aria-modal="true" aria-labelledby="xcTitle">
  <div class="grab"></div><div class="c-top"><div class="c-name"><b id="xcTitle">운동 기록 확인</b></div>
  <button class="c-icon" data-xc="close" aria-label="닫기">${u('i-x')}</button></div>
  <div class="s-body" id="xcBody"></div><div class="pf-foot" id="xcFoot"></div><div class="home-ind"></div></div>`;
document.querySelector('.phone').append(xcWrap);
const closeCard = () => { xcWrap.hidden = true; XC = null; $('xcBody').innerHTML = ''; $('page').querySelector('[data-act="xread"]')?.focus(); };
const savedRows = date => (XV?.days.find(d => d.date === date)?.items ?? []).filter(x => x.src === 'diary').map(x => ({ ...x.entry, saved: true }));
// a new row's at comes after every row on the card: the server keeps one entry per at in a day
const withNew = (rows, fresh) => fresh.reduce((all, f) => [...all, { ...f, saved: false, at: Math.max(Date.now(), ...all.map(x => x.at + 1)) }], rows);
function openCard(r) {
  XC = { r, date: r.date, rows: withNew(savedRows(r.date), r.entries) };
  xcWrap.hidden = false; drawXc();
  ($('xcBody').querySelector('input[value=""]') ?? $('xcBody').querySelector('button'))?.focus();
}
function drawXc() {
  const today = ymd(new Date()), acts = XV?.activities ?? [], r = XC.r;
  const already = (XC.date === r.date ? r.already : XV?.days.find(d => d.date === XC.date)?.items ?? []).filter(x => x.src !== 'diary');
  $('xcBody').innerHTML = `<div class="chips" role="group" aria-label="날짜">${[['오늘', 0], ['어제', -1], ['그제', -2]].map(([l, n]) => { const d = addDay(today, n);
      return `<button type="button" data-xc="date" data-v="${d}" aria-pressed="${XC.date === d}">${l}</button>`; }).join('')}</div>`
    + XC.rows.map((x, i) => { const n = esc(actName(x.id));
      return `<div class="pf-row" role="group" aria-labelledby="xcN${i}"><div class="ml-line"><b id="xcN${i}">${n}</b><span class="ml-k" id="xcK${i}">${kText(x)}</span>
        <span class="chips"><button type="button" data-xc="drop" data-i="${i}" aria-label="${n} 빼기">×</button></span></div>
        <div class="chips"><span class="pf-num"><input type="number" inputmode="numeric" min="1" max="600" data-xc="min" data-i="${i}" aria-label="${n} 분" value="${esc(x.min ?? '')}">분</span>
        ${x.distKm ? `<span class="pf-from">${esc(x.distKm)}km</span>` : [['light', '가볍게'], ['', '보통'], ['hard', '세게']].map(([v, l]) =>
          `<button type="button" data-xc="int" data-i="${i}" data-v="${v}" aria-pressed="${(x.intensity ?? '') === v}">${l}</button>`).join('')}</div></div>`; }).join('')
    + (XC.rows.length < 10 && acts.length ? `<select data-xc="add" aria-label="+ 종목 더하기"><option value="">+ 종목 더하기</option>${acts.map(a => `<option value="${esc(a.id)}">${esc(a.name)}</option>`).join('')}</select>` : '')
    + (r.unread.length ? `<p class="p-note flat">못 알아들은 말: ${r.unread.map(w => `"${esc(w)}"`).join(', ')}</p>` : '')
    + (already.length ? `<p class="p-note flat">이 날 이미 있는 기록: ${already.map(x => `${esc(x.name)} · ${esc(x.desc)}`).join(', ')}</p>` : '')
    + r.notes.map(n => `<p class="pf-note">${esc(n)}</p>`).join('') + (r.askHide ? hideBtns('xc') : '') + '<p class="pf-note" id="xcErr" role="alert" hidden></p>';
  $('xcFoot').innerHTML = '<button class="pill-btn blue" data-xc="save">저장</button>';
  xcCanSave();
}
// an empty card saves only to clear rows that were stored for that day
const xcCanSave = () => { xcWrap.querySelector('[data-xc="save"]').disabled = !XC.rows.every(x => okMin(x.min)) || !XC.rows.length && !savedRows(XC.date).length; };
async function saveDiary(b) {
  b.disabled = true;
  try {
    XV = await api('exercise', { today: ymd(new Date()), date: XC.date,
      entries: XC.rows.map(({ at, id, min, intensity, distKm }) => ({ at, id, min, ...(distKm ? { distKm } : intensity && { intensity }) })) });
    xvText = ''; drawStrength(); closeCard(); toast('운동을 기록했어요');
    refresh().then(() => $('page').querySelector('[data-act="xread"]')?.focus()); // the redraw dropped the keyboard's place
  } catch (e) { if (XC) { $('xcErr').hidden = false; $('xcErr').textContent = linkMsg(e, '저장하지 못했어요. 다시 눌러 주세요'); b.disabled = false; } }
}
xcWrap.addEventListener('click', e => {
  const b = e.target.closest('[data-xc]'); if (!b || !XC) return;
  const a = b.dataset.xc, i = +b.dataset.i, v = b.dataset.v;
  if (a === 'close') return closeCard();
  if (a === 'save') return saveDiary(b);
  if (a === 'date') { if (v === XC.date) return; XC.date = v; XC.rows = withNew(savedRows(v), XC.rows.filter(x => !x.saved)); }
  else if (a === 'int') XC.rows[i].intensity = v || undefined;
  else if (a === 'drop') XC.rows.splice(i, 1);
  else return;
  drawXc();
  xcWrap.querySelector(a === 'drop' ? '[data-xc="add"], [data-xc="save"]' : `[data-xc="${a}"][data-v="${v}"]${a === 'int' ? `[data-i="${i}"]` : ''}`)?.focus(); // keep the keyboard where it was
});
xcWrap.addEventListener('input', e => {
  if (e.target.dataset?.xc !== 'min' || !XC) return;
  const i = +e.target.dataset.i, x = XC.rows[i];
  x.min = e.target.value === '' ? undefined : Number(e.target.value);
  $(`xcK${i}`).textContent = kText(x); xcCanSave();
});
xcWrap.addEventListener('change', e => {
  if (e.target.dataset?.xc !== 'add' || !XC || !e.target.value) return;
  XC.rows = withNew(XC.rows, [{ id: e.target.value }]); drawXc();
  xcWrap.querySelectorAll('[data-xc="min"]')[XC.rows.length - 1]?.focus();
});
xcWrap.addEventListener('keydown', e => { if (e.key === 'Escape') closeCard(); });

// ---------- walk recording (native GPS service) ----------
let walkTimer = null;
const walkState = () => { try { return JSON.parse(N.walkStatus()); } catch { return { recording: false }; } };
function showWalk() {
  const btn = $('page').querySelector('.go-btn');
  if (!btn) return;
  if (!N) { btn.innerHTML = '앱에서<br>기록'; btn.disabled = true; return; }
  const w = walkState();
  btn.innerHTML = w.recording ? `${fmtKm(w.distM)}<br><small>${Math.floor(w.activeSec / 60)}분 · 끝내기</small>` : '기록<br>시작';
  btn.setAttribute('aria-pressed', w.recording);
  if (w.recording && !walkTimer) walkTimer = setInterval(showWalk, 2000);
  if (!w.recording && walkTimer) { clearInterval(walkTimer); walkTimer = null; }
}
async function toggleWalk() {
  if (!walkState().recording) {
    const r = N.startWalk(); // "ok" | "permission" (asked, tap again) | "gps-off"
    if (r === 'gps-off') toast('위치(GPS)를 켜 주세요');
    if (r === 'permission') toast('위치 권한을 허용한 뒤 다시 눌러 주세요');
    return showWalk();
  }
  const w = JSON.parse(N.stopWalk());
  showWalk();
  if (w.distM < 50) return toast('50m보다 짧은 기록은 저장하지 않았어요');
  try { T = await api('walks', { start: w.start, distM: Math.round(w.distM), activeSec: Math.round(w.activeSec) }); toast(`${fmtKm(w.distM)} 저장했어요`); refresh(); } // the walk moves the goal, the meal plan and the diary
  catch { N.keepUnsent?.(JSON.stringify(w)); toast('서버에 저장하지 못했어요. 다음에 앱을 열 때 다시 보낼게요'); }
  fillHome(); fillPage();
}
async function sendUnsent() {
  if (!N?.takeUnsent) return;
  for (const w of JSON.parse(N.takeUnsent() || '[]')) {
    try { await api('walks', { start: w.start, distM: Math.round(w.distM), activeSec: Math.round(w.activeSec) }); }
    catch { N.keepUnsent(JSON.stringify(w)); }
  }
}

// ---------- steps (native step sensor) ----------
async function sendSteps() {
  if (!N) return;
  const n = N.stepsToday(); // -1: no sensor or no permission
  if (n >= 0) try { T = await api('steps', { date: ymd(new Date()), steps: n }); fillHome(); } catch { /* next tick */ }
}

function toast(text) {
  const t = Object.assign(document.createElement('div'), { className: 'toast', role: 'status', textContent: text });
  document.querySelector('.phone').append(t);
  setTimeout(() => t.remove(), 2600);
}

// ---------- the eating check-in card: two buttons under the card question, and the line shown while the numbers are hidden ----------
// at: where the buttons sit ('chat:<n>', 'prof', 'plan', 'xc', 'meal'). The server writes the question and the eating line; the screen only draws the buttons.
const hideBtns = at => `<div class="chips ask-btns" role="group" aria-label="숫자 숨기기" data-hide-at="${at}"><button type="button" data-hide="on">숨기기</button><button type="button" data-hide="no">그대로 보기</button></div>`;
// the off button sits in a .chips div: the plain pf-from button has no box. The two direct children of .hero-goal are this p and this div (the shadow is the banner's, not for a button)
const hiddenLine = () => '<p class="p-note flat"><i class="ic-m ic-eye-off" aria-hidden="true"></i>남은 칼로리와 목표 숫자를 숨기고 있어요.</p><div class="chips hide-off"><button type="button" data-hide="off"><i class="ic-m ic-eye" aria-hidden="true"></i>다시 보기</button></div>';
let hideSeq = 0, hideBusy = false;
// the answer the pressed card belongs to, taken when the button is pressed: after the request the sheet may be closed or another one open
const hideTarget = at => at === 'prof' ? C?.r : at === 'xc' ? XC?.r : at === 'meal' ? MC : null;
// the pressed card must not come back on a redraw: change what the redraw draws from (the chat's log, the stored answer), not only the DOM
function settleHide(at, note, el, obj) {
  if (at.startsWith('chat:')) { log = log.replace(hideBtns(at), () => note ? `<div class="ask-note">${esc(note).replaceAll('1577-0199', '<b>1577-0199</b>')}</div>` : ''); BODY.chat = busy ? log + typingRow : log; render(); if (note) speak(note); }
  else if (at === 'plan') { if (!el.isConnected) return; if (note) el.insertAdjacentHTML('afterend', `<p class="pf-note">${esc(note)}</p>`); el.remove(); } // plMsg is written only by the next answer, never by a redraw
  else if (obj) { // prof, xc: the answer; meal: MC itself
    obj.askHide = false; if (note) obj.notes = [...obj.notes, note];
    if (hideTarget(at) === obj) at === 'prof' ? drawCard() : at === 'xc' ? drawXc() : drawMeal(); // redraw only if it is still the open one
  }
}
document.addEventListener('click', async e => {
  const b = e.target.closest('[data-hide]');
  if (!b || hideBusy) return;
  const kind = b.dataset.hide, grp = b.closest('[data-hide-at]'), at = grp?.dataset.hideAt, obj = hideTarget(at);
  if (kind === 'no') return settleHide(at, null, grp, obj);
  const wrap = grp ?? b.parentElement; // 다시 보기 has no data-hide-at: its wrapper dims instead
  hideBusy = true; wrap.setAttribute('aria-busy', 'true');
  let j;
  try { j = await api('checkin', { on: kind === 'on' }); }
  catch (err) { return toast(linkMsg(err, '저장하지 못했어요. 잠시 뒤 다시 눌러 주세요')); } // only a failed request says so
  finally { hideBusy = false; wrap.removeAttribute('aria-busy'); }
  const fresh = refresh(); // the server has the answer: the screens follow it first, whatever happened to the card meanwhile
  if (kind === 'on') settleHide(at, j.note, grp, obj);
  // the open diary card was drawn from the old view (with a weight): once the new one is in, update its kcal in place (typed minutes live in XC.rows; no redraw, no lost focus)
  if (kind === 'on' && at === 'xc') fresh.then(() => { if (hideTarget('xc') === obj) XC.rows.forEach((x, i) => { const k = $(`xcK${i}`); if (k) k.textContent = kText(x); }); });
});

// ---------- one-sentence profile (/api/profile): a sentence → a card to confirm → save ----------
let PF = null; // GET /api/profile: { profile, plan, choices }
let C = null;  // the card being confirmed
let crisisTel = '109'; // the crisis screen's call button: 119 for an emergency said in the profile sentence
const NAMES = { sex: '성별', age: '나이', height: '키', weight: '몸무게', activity: '활동량', direction: '체중 목표', target: '목표 체중', goal: '운동 목표', days: '운동 주 횟수', exp: '운동 경력', pain: '아픈 부위', chronic: '질환', dx: '당뇨 유형', pregnant: '임신', pregWeeks: '임신 주수(선택)', kcalOverride: '의사가 정해 준 하루 칼로리(선택)', pbf: '체지방률(선택)', smm: '인바디 골격근량(선택)' };
const LABEL = { sex: { m: '남', f: '여' }, direction: { lose: '감량', keep: '유지', gain: '증량' }, goal: { fatloss: '다이어트', strength: '힘', hypertrophy: '근육', endurance: '체력' }, exp: { beginner: '처음', intermediate: '1~2년', advanced: '3년 이상' }, smm: { low: '표준 이하', mid: '표준', high: '표준 이상' } };
const NUMS = { age: [19, 100, '세'], height: [120, 230, 'cm'], weight: [30, 250, 'kg'], target: [30, 250, 'kg'], days: [0, 7, '회'], pregWeeks: [1, 42, '주'], kcalOverride: [800, 5000, 'kcal'], pbf: [3, 60, '%'] };
const inRange = f => typeof C[f] === 'number' && C[f] >= NUMS[f][0] && C[f] <= NUMS[f][1];

const profWrap = Object.assign(document.createElement('div'), { id: 'profWrap', hidden: true });
profWrap.innerHTML = `<div class="scrim" data-pf="close"></div><div class="sheet" role="dialog" aria-modal="true" aria-labelledby="pfTitle">
  <div class="grab"></div><div class="c-top"><div class="c-name"><b id="pfTitle">내 프로필</b><span>한 문장으로 알려 주시면 확인 카드로 정리해요</span></div>
  <button class="c-icon" data-pf="close" aria-label="닫기">${u('i-x')}</button></div>
  <div class="s-body" id="pfBody"></div><div class="pf-foot" id="pfFoot"></div><div class="home-ind"></div></div>`;
document.querySelector('.phone').append(profWrap);
const closeProfile = () => { profWrap.hidden = true; C = null; };

function openProfile() {
  profWrap.hidden = false;
  if (!PF?.profile.confirmed) return drawInput();
  C = fromProfile(); drawCard(); $('pfBody').querySelector('input, button')?.focus();
}
function drawInput() {
  C = null;
  $('pfBody').innerHTML = `<label class="pf-row"><b>나에 대해 한 문장으로 알려 주세요</b>
    <textarea class="pf-text" id="pfText" maxlength="1000" placeholder="예: 34살 여자고 162cm에 58kg이에요. 주 3번 운동하고 혈압약 먹어요. 살 빼고 싶어요."></textarea></label>
    <p class="pf-note">문장은 값을 찾는 데만 쓰고 저장하지 않아요. 찾은 값은 저장하기 전에 확인해 주세요.</p>`;
  $('pfFoot').innerHTML = '<button class="ghost" data-pf="close">나중에</button><button class="pill-btn blue" id="pfGo">확인</button>';
  $('pfText').focus();
}

// a sentence the guard blocked (profile or meal sheet): its fixed reply on the chat's crisis screen; nothing is saved
function showCrisis(text, r) {
  crisisTel = r.flag === 'emergency' ? '119' : '109';
  BODY.crisis = `${me(esc(text))}<div class="alert" role="alert"><h4>${r.flag === 'emergency' ? '지금 바로 도움을 받으세요' : '지금 이야기를 들어 줄 곳이 있어요'}</h4><p>${esc(r.reply).replace(/\n/g, '<br>')}</p></div>${HELP}`;
  set('crisis');
}

async function parseSentence() {
  const text = $('pfText').value.trim(), go = $('pfGo');
  if (!text) return $('pfText').focus();
  go.disabled = true;
  try {
    const r = await api('profile/parse', { text });
    if (r.blocked || r.notes?.length) refresh(); // the sentence may have set the check-in, saved or not
    if (r.blocked) { closeProfile(); return showCrisis(text, r); }
    PF ??= await api('profile');
    C = fromParse(r); drawCard(); $('pfBody').querySelector('input, .chips button:not([data-hide])')?.focus();
  } catch (e) { toast(e.link ? LINK_MSG[e.link] ?? e.message : '문장을 읽지 못했어요. 잠시 뒤 다시 눌러 주세요'); go.disabled = false; }
}

function fromParse(r) {
  const f = r.found, v = k => f[k]?.value, P = PF.plan;
  return {
    edit: false, r, sex: v('sex'), age: v('age'), height: v('height'), weight: v('weight'), activity: v('activity'),
    direction: v('direction') ?? 'keep', target: v('target'), goal: v('goal') ?? P.goal, days: v('days'), exp: v('exp') ?? P.exp,
    pain: (f.pain ?? P.pain.map(value => ({ value }))).map(h => h.value), chronic: (f.chronic ?? []).map(h => h.value),
    none: !!f.denied?.some(h => h.value === 'all'), other: null, dx: v('dx'), pregnant: v('pregnant'), pregWeeks: v('pregWeeks'), kcalOverride: v('kcalOverride'),
    pbf: v('pbf'), smm: v('smm'),
  };
}
function fromProfile() {
  const p = PF.profile, P = PF.plan, chronic = p.chronic ?? [];
  return {
    edit: true, r: null, sex: p.sex, age: p.age, height: p.height, weight: p.weight, activity: p.activity,
    direction: p.target < p.weight ? 'lose' : p.target > p.weight ? 'gain' : 'keep', target: p.target === p.weight ? undefined : p.target,
    goal: P.goal, days: P.days, exp: P.exp, pain: [...P.pain], chronic: [...chronic], none: !chronic.length && !p.chronicOther, other: p.chronicOther ?? null,
    dx: p.dx === 'none' ? undefined : p.dx, pregnant: p.pregnant, pregWeeks: p.pregWeeks, kcalOverride: p.kcalOverride, pbf: p.pbf, smm: p.smm,
  };
}

// a value the sentence gave is shown with its words until [고칠게요]; everything else is a control
const fixed = f => !C.edit && !!C.r?.found[f];
const fromWords = f => { const h = C.r.found[f]; return `<span class="pf-from">← '${esc((Array.isArray(h) ? h.map(x => x.from) : [h.from]).join("', '"))}'</span>`; };
function shown(f) {
  const ch = PF.choices, x = C[f];
  if (f === 'activity') return ch.activity[String(x)];
  if (LABEL[f]) return LABEL[f][x];
  if (f === 'pain') return x.map(j => ch.joints[j]).join(', ');
  if (f === 'chronic') return x.map(id => ch.chronic.find(c => c.id === id)?.label ?? id).join(', ');
  if (f === 'dx') return ch.dx[x];
  if (f === 'pregnant') return x ? '예' : '아니요';
  return `${x}${NUMS[f][2]}`;
}
const chips = (f, pairs, multi = false) => `<div class="chips" role="group" aria-label="${NAMES[f]}">${pairs.map(([v, label]) =>
  `<button type="button" data-f="${f}" data-v="${esc(v)}"${multi ? ' data-multi="1"' : ''} aria-pressed="${multi ? C[f].includes(v) : String(C[f]) === String(v)}">${esc(label)}</button>`).join('')}</div>`;
const numIn = f => `<span class="pf-num"><input type="number" inputmode="decimal" min="${NUMS[f][0]}" max="${NUMS[f][1]}" step="${['height', 'weight', 'target', 'pbf'].includes(f) ? '0.1' : '1'}" data-f="${f}" aria-label="${NAMES[f]}" value="${C[f] ?? ''}">${NUMS[f][2]}</span>`;
// what the sentence said the person does not have, shown whether or not the row is being edited
const deniedNote = () => {
  const ch = PF.choices, d = C.r?.found.denied;
  return d ? `<span class="pf-from">없다고 하신 것: ${esc(d.map(h => h.value === 'all' ? '지병' : ch.chronic.find(c => c.id === h.value)?.label ?? h.value).join(', '))} ${fromWords('denied')}</span>` : '';
};
function chronicIn() {
  const ch = PF.choices;
  return `<div class="chips" role="group" aria-label="질환"><button type="button" data-f="none" aria-pressed="${C.none}">없어요</button>`
    + ch.chronic.map(c => `<button type="button" data-f="chronic" data-v="${c.id}" data-multi="1" aria-pressed="${C.chronic.includes(c.id)}">${esc(c.label)}</button>`).join('')
    + `<button type="button" data-f="other" aria-pressed="${C.other !== null}">기타…</button></div>`
    + (C.other !== null ? `<input data-f="chronicOther" maxlength="40" placeholder="예: 갑상선 질환" aria-label="기타 질환" value="${esc(C.other)}">` : '');
}

function drawCard() {
  const ch = PF.choices, r = C.r, rows = [];
  if (r) {
    rows.push(...r.notes.map(n => `<p class="pf-note">${esc(n)}</p>`));
    if (r.askHide) rows.push(hideBtns('prof'));
    if (r.underage) rows.push('<p class="pf-note">이 앱의 계산은 성인 기준이에요</p>');
    rows.push(...r.conflicts.map(c => `<p class="pf-note">${c.fields.map(f => NAMES[f]).join('·')}: 서로 다른 말이 있어요 (${c.from.map(s => `'${esc(s)}'`).join(' / ')}). 맞는 값을 골라 주세요</p>`));
  }
  const row = (f, control, extra = '') => rows.push(`<div class="pf-row"><b>${NAMES[f]}</b>${fixed(f) ? `<span class="pf-val">${esc(shown(f))}${fromWords(f)}</span>` : control()}${extra}</div>`);
  row('sex', () => chips('sex', Object.entries(LABEL.sex)));
  for (const f of ['age', 'height', 'weight', 'pbf']) row(f, () => numIn(f));
  row('smm', () => chips('smm', Object.entries(LABEL.smm)));
  row('activity', () => chips('activity', Object.entries(ch.activity)));
  row('direction', () => chips('direction', Object.entries(LABEL.direction)));
  if (C.direction !== 'keep') row('target', () => numIn('target'));
  row('goal', () => chips('goal', Object.entries(LABEL.goal)));
  row('days', () => numIn('days'));
  row('exp', () => chips('exp', Object.entries(LABEL.exp)));
  row('pain', () => chips('pain', Object.entries(ch.joints), true));
  row('chronic', chronicIn, deniedNote());
  if (C.chronic.includes('dm')) row('dx', () => chips('dx', [...['pre', 't1', 't2', 'gdm'].map(k => [k, ch.dx[k]]), ['other', '모름']]));
  if (C.sex === 'f') { row('pregnant', () => chips('pregnant', [['false', '아니요'], ['true', '예']])); if (C.pregnant) row('pregWeeks', () => numIn('pregWeeks')); }
  row('kcalOverride', () => numIn('kcalOverride'));
  $('pfBody').innerHTML = rows.join('');
  $('pfFoot').innerHTML = `${!r ? '<button class="ghost" data-pf="text">문장으로 입력</button>' : !C.edit ? '<button class="ghost" data-pf="fix">고칠게요</button>' : ''}<button class="pill-btn blue" id="pfSave">저장</button>`;
  canSave();
}

// the condition row counts as answered once a chip is chosen, or when the sentence named, denied or typed a condition
const answered = () => C.none || C.chronic.length > 0 || !!C.other?.trim() || !!(C.r && (C.r.found.chronic || C.r.found.denied || C.r.found.dx));
const sendsWeeks = () => C.sex === 'f' && C.pregnant === true && C.pregWeeks !== undefined;
function canSave() {
  const ok = !!C.sex && inRange('age') && Number.isInteger(C.age) && inRange('height') && inRange('weight') && !!C.activity
    && (C.direction === 'keep' || inRange('target') && (C.direction === 'lose' ? C.target < C.weight : C.target > C.weight))
    && answered() && (!C.chronic.includes('dm') || !!C.dx) && (C.sex !== 'f' || C.pregnant !== undefined)
    && (C.days === undefined || inRange('days') && Number.isInteger(C.days)) && (C.kcalOverride === undefined || inRange('kcalOverride'))
    && (!sendsWeeks() || inRange('pregWeeks') && Number.isInteger(C.pregWeeks)) && (C.pbf === undefined || inRange('pbf'));
  const b = $('pfSave'); if (b) b.disabled = !ok;
}
const cardBody = () => ({
  sex: C.sex, age: C.age, height: C.height, weight: C.weight, activity: C.activity, direction: C.direction,
  ...(C.direction !== 'keep' && { target: C.target }), goal: C.goal, days: C.days, exp: C.exp, pain: C.pain,
  chronic: C.chronic, ...(C.other?.trim() && { chronicOther: C.other.trim() }), dx: C.chronic.includes('dm') ? C.dx : 'none',
  ...(C.sex === 'f' && { pregnant: C.pregnant }), ...(sendsWeeks() && { pregWeeks: C.pregWeeks }), kcalOverride: C.kcalOverride, pbf: C.pbf, smm: C.smm,
});
async function saveProfile() {
  const b = $('pfSave'); b.disabled = true;
  try { PF = await api('profile', cardBody()); closeProfile(); toast('프로필을 저장했어요'); refresh(); }
  catch (e) { toast(e.link ? LINK_MSG[e.link] ?? e.message : '저장하지 못했어요. 값을 확인해 주세요'); b.disabled = false; }
}

profWrap.addEventListener('click', e => {
  const b = e.target.closest('[data-pf], button'); if (!b) return;
  if (b.dataset.pf === 'close') return closeProfile();
  if (b.dataset.pf === 'fix') { C.edit = true; return drawCard(); }
  if (b.dataset.pf === 'text') return drawInput(); // a confirmed profile can still be retold in one sentence
  if (b.id === 'pfGo') return parseSentence();
  if (b.id === 'pfSave') return saveProfile();
  const f = b.dataset.f, v = b.dataset.v; if (!f || !C) return;
  if (f === 'none') { C.none = !C.none; if (C.none) { C.chronic = []; C.other = null; } }
  else if (f === 'other') { C.other = C.other === null ? '' : null; if (C.other !== null) C.none = false; }
  else if (b.dataset.multi) { C[f] = C[f].includes(v) ? C[f].filter(x => x !== v) : [...C[f], v]; if (f === 'chronic') C.none = false; }
  else C[f] = f === 'activity' ? Number(v) : f === 'pregnant' ? v === 'true' : f === 'smm' && C.smm === v ? undefined : v; // the muscle bar is optional: a second press clears it
  drawCard();
  profWrap.querySelector(`[data-f="${f}"]${v === undefined ? '' : `[data-v="${CSS.escape(v)}"]`}`)?.focus(); // keep the keyboard where it was
});
profWrap.addEventListener('input', e => {
  const f = e.target.dataset?.f; if (!f || !C) return;
  if (f === 'chronicOther') C.other = e.target.value; else C[f] = e.target.value === '' ? undefined : Number(e.target.value);
  canSave();
});
profWrap.addEventListener('keydown', e => { if (e.key === 'Escape') closeProfile(); });
const me4 = document.querySelectorAll('nav.bn button')[3]; // the person icon ("마이")
me4.setAttribute('aria-label', '내 프로필');
me4.onclick = openProfile;

// before the profile is confirmed, home says the numbers use placeholders; the sheet opens by itself once
function fillProfileHint() {
  let h = document.querySelector('.prof-hint');
  if (!PF || PF.profile.confirmed) return h?.remove();
  if (!h) { h = Object.assign(document.createElement('button'), { className: 'prof-hint', type: 'button', onclick: openProfile }); document.querySelector('.scroll').prepend(h); }
  h.textContent = `임시값(${PF.profile.height}cm · ${PF.profile.weight}kg)으로 계산 중이에요 · 프로필 채우기`;
  let asked = true;
  try { asked = !!localStorage.getItem('profileAsked'); if (!asked) localStorage.setItem('profileAsked', '1'); } catch { /* no storage: never open by itself */ }
  if (!asked && profWrap.hidden && ov !== 'crisis') openProfile();
}

// ---------- meal log (/api/meals): a sentence or a search → a card to confirm → save; the diet screen shows the days ----------
let MV = null; // GET /api/meals: { goal, days }
let MC = null; // the open meal sheet
let dietDay = null; // the day picked in the diet screen's strip; null = today
const MEAL_KO = { breakfast: '아침', lunch: '점심', dinner: '저녁', snack: '간식' };
const MEAL_KEYS = Object.keys(MEAL_KO);
const mealNow = (h = new Date().getHours()) => h >= 5 && h <= 9 ? 'breakfast' : h >= 10 && h <= 14 ? 'lunch' : h >= 17 && h <= 20 ? 'dinner' : 'snack'; // meal-text.ts mealAt
const addDay = (s, n) => { const d = new Date(s + 'T00:00:00'); d.setDate(d.getDate() + n); return ymd(d); };
const md = s => `${+s.slice(5, 7)}/${+s.slice(8)}`;
const foodName = n => n.replace(/_/g, ' ');
const clampQty = q => Math.min(10, Math.max(0.1, Math.round(q * 100) / 100));
const kcalOf = it => Math.round((it.c.kcal ?? 0) * it.qty);
const titleSample = h3 => { const t = h3?.firstChild; if (!t) return; const s = document.createElement('span'); s.textContent = t.textContent.trim(); t.replaceWith(s); sample(s); };

// ---------- meal plan (/api/plan): a card under each open meal; the avoid sheet (/api/avoid) narrows what is offered ----------
let PV = null; // POST /api/plan: { goal, checkin, showKcal, cards, past, notes }
let PK = {};   // { meal: { n } } the "다른 메뉴" count per meal; the server remembers a style, not this
let planSeq = 0;
const linkMsg = (e, fallback) => e.link ? LINK_MSG[e.link] ?? e.message : fallback;
async function loadPlan(picks = {}) { // today = the phone's date, hour = the phone's hour
  const body = { ...PK }, my = ++planSeq;
  for (const m in picks) body[m] = { ...body[m], ...picks[m] };
  try {
    const v = await api('plan', { today: ymd(new Date()), hour: new Date().getHours(), picks: body });
    if (my !== planSeq) return; // a newer request is on its way
    PV = v; PK = Object.fromEntries(v.cards.map(c => [c.meal, { n: c.n }])); // the server answers n % count: keep it, so the next press never passes 99
  } catch (e) { if (Object.keys(picks).length) toast(linkMsg(e, '추천을 바꾸지 못했어요. 잠시 뒤 다시 눌러 주세요')); return false; }
  drawDiet(); fillHome();
}
const reloadPlan = () => loadPlan().then(ok => { if (ok === false) toast('추천을 새로 만들지 못했어요. 잠시 뒤 다시 열어 주세요'); }); // after a save the cards were dropped: say why they are missing
async function planAct(picks, again) { // redraws the page, so give the focus back to the same button
  await loadPlan(picks);
  $('page').querySelector(again)?.focus();
}
function planCard(c, showKcal) {
  const o = c.option, k = c.meal;
  const toggle = c.style ? `<div class="chips" role="group" aria-label="${MEAL_KO[k]} 방식">${[['home', '집밥'], ['out', '밖에서']].map(([v, l]) =>
    `<button type="button" data-plan-style="${v}" data-m="${k}" aria-pressed="${c.style === v}">${l}</button>`).join('')}</div>` : '';
  const dishes = o ? `<ul>${o.dishes.map((d, i) => `<li>${esc(d)}${i === 0 && o.portion ? `<span class="pf-from">${esc(o.portion)}</span>` : ''}</li>`).join('')}</ul>
    <span class="plan-n">${showKcal ? `${Math.round(o.kcal)}kcal · ` : ''}나트륨 ${Math.round(o.sodium)}mg</span>${o.tips.map(t => `<p class="plan-tip">${esc(t)}</p>`).join('')}` : '';
  const notes = [...(o?.notes ?? []), ...c.notes].map(n => `<p class="pf-note">${esc(n)}</p>`).join('');
  const acts = [c.count > 1 ? `<button type="button" data-plan-next data-m="${k}">다른 메뉴</button>` : '', o ? `<button type="button" data-plan-eat data-m="${k}">이걸로 먹었어요</button>` : ''].join('');
  return `<div class="pf-row plan"><b>${MEAL_KO[k]} 추천</b>${toggle}${dishes}${notes}${acts ? `<div class="chips">${acts}</div>` : ''}</div>`;
}

// the avoid sheet: 10 allergens and 6 dislikes as toggles, the rarer allergens found by name, free words as chips
let AV = null; // the open sheet: the GET /api/avoid view + { q, err }
const avWrap = Object.assign(document.createElement('div'), { id: 'avWrap', hidden: true });
avWrap.innerHTML = `<div class="scrim" data-av="close"></div><div class="sheet" role="dialog" aria-modal="true" aria-labelledby="avTitle">
  <div class="grab"></div><div class="c-top"><div class="c-name"><b id="avTitle">못 먹는 음식</b><span>고른 것은 추천에서 빼요</span></div>
  <button class="c-icon" data-av="close" aria-label="닫기">${u('i-x')}</button></div>
  <div class="s-body" id="avBody"></div><div class="pf-foot" id="avFoot"></div><div class="home-ind"></div></div>`;
document.querySelector('.phone').append(avWrap);
const closeAvoid = () => { avWrap.hidden = true; AV = null; document.querySelector('[data-diet="avoid"]')?.focus(); };
const avToggle = (kind, c) => `<button type="button" data-av="${kind}" data-id="${esc(c.id)}" aria-pressed="${AV.avoid[kind].includes(c.id)}">${esc(c.label)}</button>`;
function avFound() { // the searchable allergens: the ones that match the typed name, and the ones already picked
  const q = AV.q.trim();
  const list = AV.searchable.filter(c => AV.avoid.allergens.includes(c.id) || q && c.label.includes(q));
  $('avFound').innerHTML = list.length ? list.map(c => avToggle('allergens', c)).join('') : q ? '<span class="pf-from">그런 이름은 목록에 없어요. 아래에 직접 적어 주세요</span>' : '';
}
const avOther = () => { $('avOther').innerHTML = AV.avoid.other.map((w, i) => `<button type="button" data-av="rm" data-i="${i}" aria-label="${esc(w)} 빼기">${esc(w)} ×</button>`).join(''); };
function drawAvoid() {
  $('avBody').innerHTML = `<div class="pf-row"><b>알레르기</b><div class="chips" role="group" aria-label="알레르기">${AV.allergens.map(c => avToggle('allergens', c)).join('')}</div></div>
    <div class="pf-row"><b>안 먹는 음식</b><div class="chips" role="group" aria-label="안 먹는 음식">${AV.dislikes.map(c => avToggle('dislikes', c)).join('')}</div></div>
    <div class="pf-row"><b>다른 알레르기 이름으로 찾기</b><div class="chips"><input type="search" id="avQ" data-av="q" maxlength="20" placeholder="예: 메밀, 새우, 토마토" aria-label="알레르기 이름" value="${esc(AV.q)}"></div><div class="chips" id="avFound" role="group" aria-label="찾은 알레르기"></div></div>
    <div class="pf-row"><b>직접 적기 (최대 10개)</b><div class="chips"><input id="avW" data-av="w" maxlength="20" enterkeyhint="done" placeholder="예: 키위" aria-label="못 먹는 음식 이름"><button type="button" data-av="add">더하기</button></div><div class="chips" id="avOther" role="group" aria-label="적은 음식"></div></div>
    <p class="pf-note">적은 이름은 재료 표나 메뉴 이름에서만 찾아요. 포장 식품의 알레르기 표시는 직접 확인해 주세요.</p><p class="pf-note" id="avErr" role="alert" hidden></p>`;
  $('avFoot').innerHTML = '<button class="ghost" data-av="close">나중에</button><button class="pill-btn blue" data-av="save">저장</button>';
  avFound(); avOther();
}
const avErr = t => { $('avErr').hidden = !t; $('avErr').textContent = t; };
async function openAvoid() {
  try { AV = { ...(await api('avoid')), q: '' }; } catch (e) { return toast(linkMsg(e, '목록을 불러오지 못했어요. 잠시 뒤 다시 눌러 주세요')); }
  AV.avoid = { allergens: [...AV.avoid.allergens], dislikes: [...AV.avoid.dislikes], other: [...AV.avoid.other] };
  avWrap.hidden = false; drawAvoid(); $('avBody').querySelector('button').focus();
}
function avAdd() {
  const w = $('avW').value.trim().replace(/\s+/g, ' '), key = s => s.replace(/\s+/g, '');
  if (!w) return $('avW').focus();
  if (AV.avoid.other.some(o => key(o) === key(w))) { $('avW').value = ''; return; }
  if (AV.avoid.other.length >= 10) return avErr('직접 적는 음식은 10개까지예요');
  AV.avoid.other.push(w); $('avW').value = ''; avErr(''); avOther(); $('avW').focus();
}
async function saveAvoid() {
  const b = avWrap.querySelector('[data-av="save"]'); b.disabled = true;
  try { await api('avoid', AV.avoid); closeAvoid(); toast('저장했어요');
    PV = null; PK = {}; drawDiet(); fillHome(); // no card built under the old list may stay on screen
    reloadPlan().then(() => document.querySelector('[data-diet="avoid"]')?.focus()); }
  catch (e) { avErr(linkMsg(e, '저장하지 못했어요. 고른 것을 확인하고 다시 눌러 주세요')); b.disabled = false; }
}
avWrap.addEventListener('click', e => {
  const b = e.target.closest('[data-av]'); if (!b || !AV) return;
  const a = b.dataset.av;
  if (a === 'close') return closeAvoid();
  if (a === 'save') return saveAvoid();
  if (a === 'add') return avAdd();
  if (a === 'rm') { AV.avoid.other.splice(+b.dataset.i, 1); avOther(); return avErr(''); }
  if (a === 'allergens' || a === 'dislikes') { // flip in place so the keyboard and scroll stay put
    const l = AV.avoid[a], on = !l.includes(b.dataset.id);
    if (on) l.push(b.dataset.id); else l.splice(l.indexOf(b.dataset.id), 1);
    avWrap.querySelectorAll(`[data-av="${a}"][data-id="${b.dataset.id}"]`).forEach(x => x.setAttribute('aria-pressed', on));
  }
});
avWrap.addEventListener('input', e => { if (AV && e.target.dataset?.av === 'q') { AV.q = e.target.value; avFound(); } });
avWrap.addEventListener('keydown', e => {
  if (e.key === 'Escape') return closeAvoid();
  if (e.key === 'Enter' && !e.isComposing && e.target.dataset?.av === 'w') { e.preventDefault(); avAdd(); }
});

// the mockup's diet page with its day strip, ring, meal rows and record button made live; categories and body records stay examples
function drawDiet() {
  const pg = $('page');
  if (page !== 'diet') { if (pg.dataset.p === 'diet') delete pg.dataset.p; return; } // a hidden diet drawing is now out of date: render() rebuilds it on the next entry
  pg.innerHTML = PAGES.diet + '<div data-diet hidden></div>';
  const secs = pg.querySelectorAll('.p-sec'); // ring, meals, categories, body records, photo button
  titleSample(secs[2].querySelector('h3')); titleSample(secs[3].querySelector('h3'));
  if (!MV) { titleSample(secs[1].querySelector('h3')); sample(secs[0].querySelector('.ring div')); return; }
  pg.querySelector(':scope > .p-note').textContent = '영양 값은 식약처 식품영양성분 DB · 농진청 국가표준식품성분표 기준, 1인분은 어림 기준이에요';
  const today = ymd(new Date()), day = dietDay ?? today, D = MV.days[day], eaten = Math.round(D?.totals.kcal ?? 0), goal = MV.goals?.[day]?.goal ?? MV.goal; // the day's own goal: its exercise is in it
  pg.querySelector('.dstrip').outerHTML = `<div class="dstrip" role="group" aria-label="날짜">${[6, 5, 4, 3, 2, 1, 0].map(i => {
    const d = addDay(today, -i), w = new Date(d + 'T00:00:00');
    return `<button type="button" data-day="${d}" class="${d === day ? 'on' : MV.days[d] ? 'dot' : ''}" aria-pressed="${d === day}" aria-label="${md(d)}">${'일월화수목금토'[w.getDay()]}<b>${w.getDate()}</b></button>`;
  }).join('')}</div>`;
  const grams = k => D?.partial.includes(k) ? '—' : `${Math.round(D?.totals[k] ?? 0)}g`;
  secs[0].innerHTML = `<div class="kcal"><div class="ring"><svg viewBox="0 0 36 36"><circle cx="18" cy="18" r="15.5" fill="none" stroke="var(--line)" stroke-width="3.4"/>${goal && !MV.checkin
    ? `<circle cx="18" cy="18" r="15.5" fill="none" stroke="var(--pri)" stroke-width="3.4" stroke-linecap="round" stroke-dasharray="${(Math.min(1, eaten / goal) * 97.4).toFixed(1)} 97.4"/>` : ''}</svg>
      <div>${goal && !MV.checkin ? `<b>${Math.max(0, goal - eaten)}</b>남은 kcal` : `<b>${eaten}</b>먹은 kcal`}</div></div>
    <div class="macros">${[['carb', '탄수화물'], ['protein', '단백질'], ['fat', '지방']].map(([k, l]) => `<div class="macro-r"><div><span>${l}</span><span>${grams(k)}</span></div></div>`).join('')}
      ${D?.partial.length ? '<span class="pf-from">일부 값 없음</span>' : ''}</div></div>
    ${MV.checkin ? hiddenLine() : goal ? `<p class="p-note flat">먹은 ${kr(eaten)} / 목표 ${kr(goal)} kcal</p>` : '<button type="button" class="pf-from" data-diet="profile">프로필을 확인하면 목표가 보여요 ›</button>'}${goalHtml(day, true)}`;
  const plan = day === today && PV?.goal != null ? PV : null; // cards for today only, and only once there is a goal to plan from
  secs[1].innerHTML = `<h3>${day === today ? '오늘' : md(day)} 끼니</h3>` + (plan?.notes ?? []).map(n => `<p class="p-note flat">${esc(n)}</p>`).join('') + MEAL_KEYS.map(k => {
    const items = D?.meals[k] ?? [], card = plan?.cards.find(c => c.meal === k);
    return `<button type="button" class="meal${items.length ? '' : ' empty'}" data-meal-k="${k}"><span class="ph">${items.length ? `<img class="icon" src="${ICO('ic-meal')}" alt="">` : '+'}</span>
      <div class="tx"><b>${MEAL_KO[k]}</b><span>${items.length ? esc(items.map(f => foodName(f.name)).join(' · ')) : '아직 기록이 없어요'}</span></div>
      <span class="k">${items.length ? Math.round(D.kcal[k]) : '기록 ›'}</span></button>${card ? planCard(card, plan.showKcal) : ''}`;
  }).join('');
  secs[4].innerHTML = `<button type="button" class="btn-pill" data-diet="log"><img src="${ICO('ic-meal')}" alt="">먹은 것 기록하기</button>
    <button type="button" class="btn-pill soft" data-diet="avoid">못 먹는 음식</button>`;
}
$('page').addEventListener('click', e => {
  if (page !== 'diet' || !MV) return;
  const b = e.target.closest('[data-day], [data-meal-k], [data-diet], [data-plan-style], [data-plan-next], [data-plan-eat], [data-goal]'); if (!b) return;
  const today = ymd(new Date()), m = b.dataset.m, card = PV?.cards.find(c => c.meal === m);
  if (b.dataset.goal) return openGoal(b);
  if (b.dataset.planStyle) return planAct({ [m]: { style: b.dataset.planStyle, n: 0 } }, `[data-plan-style="${b.dataset.planStyle}"][data-m="${m}"]`);
  if (b.dataset.planNext !== undefined) return planAct({ [m]: { n: card.n + 1 } }, `[data-plan-next][data-m="${m}"]`);
  if (b.dataset.planEat !== undefined) return openMeal({ date: today, meal: m, items: card.option.items.map(c => ({ c, qty: c.qty })) });
  if (b.dataset.diet === 'avoid') return openAvoid();
  if (b.dataset.day) { dietDay = b.dataset.day === today ? null : b.dataset.day; return drawDiet(); }
  if (b.dataset.mealK) return openMeal({ date: dietDay ?? today, meal: b.dataset.mealK });
  if (b.dataset.diet === 'profile') return openProfile();
  if (b.dataset.diet === 'log') openMeal({ date: dietDay ?? today });
});

// under the diet screen's goal and the home kcal-left line: what exercise did to the day's goal (a button to the sheet that
// explains it) and today's weight outlook. A goal a doctor set never moves with exercise. Nothing under the check-in flag.
function goalHtml(day, diet) {
  if (!MV || MV.checkin) return '';
  const g = MV.goals?.[day], o = day === ymd(new Date()) && MV.outlook;
  const line = !g ? '' : g.fixed ? (g.exercise > 0 ? `<p class="p-note flat">정해 주신 열량 ${kr(g.goal)}kcal는 운동으로 바꾸지 않아요. 이 날 운동은 약 ${kr(g.exercise)}kcal예요</p>` : '')
    : g.exercise > 0 ? `<button type="button" class="pf-from" data-goal="${day}">운동 +${kr(g.exercise)}kcal 반영 ›</button>`
    : g.minus > 0 ? `<button type="button" class="pf-from" data-goal="${day}">운동 몫 −${kr(g.minus)}kcal ›</button>` : '';
  return line + (o ? `<p class="pl-line">${esc(o.line)}<small>${esc(o.basis)}</small></p>`
    + (diet ? '<p class="p-note flat">7,700kcal를 1kg으로 본 어림이에요. 실제 몸무게는 수분과 염분으로 날마다 달라져요</p>' : '') : '');
}
let glFrom = null; // [the button that opened the goal sheet, the box it sits in]: a redraw replaces the button, not the box
const glWrap = Object.assign(document.createElement('div'), { id: 'glWrap', hidden: true });
glWrap.innerHTML = `<div class="scrim" data-gl="close"></div><div class="sheet" role="dialog" aria-modal="true" aria-labelledby="glTitle">
  <div class="grab"></div><div class="c-top"><div class="c-name"><b id="glTitle"></b></div>
  <button class="c-icon" data-gl="close" aria-label="닫기">${u('i-x')}</button></div>
  <div class="s-body" id="glBody"></div><div class="home-ind"></div></div>`;
document.querySelector('.phone').append(glWrap);
function openGoal(b) {
  const day = b.dataset.goal, g = MV?.goals?.[day], row = (t, s) => `<p class="pl-line">${t}${s ? `<small>${s}</small>` : ''}</p>`;
  if (!g) return;
  glFrom = [b, b.closest('#page, .hero-goal')];
  $('glTitle').textContent = `${day === ymd(new Date()) ? '오늘' : md(day)} 목표 ${kr(g.goal)}kcal`;
  $('glBody').innerHTML = `<div class="pf-row">${row(`기본 목표 ${kr(g.base)}kcal`)}`
    + (g.minus > 0 ? row(`이미 들어 있는 운동 몫 −${kr(g.minus)}kcal`, `주 ${MV.planDays}회 계획 운동이 기본 목표에 들어 있어요. 매일 조금씩 빼 두고 운동한 날에 돌려줘요`) : '')
    + (g.exercise > 0 ? row(`이 날 한 운동 +${kr(g.exercise)}kcal`, `탄수화물 약 ${kr(g.carb)}g · 단백질 약 ${kr(g.protein)}g이 함께 늘어요`) : '')
    + (g.floored ? row(`기초대사량(${kr(MV.bmr)}kcal) 아래로는 내리지 않아요`) : '') + '</div>';
  glWrap.hidden = false; glWrap.querySelector('.c-icon').focus();
}
function closeGoal() {
  const [b, box] = glFrom;
  glWrap.hidden = true;
  (b.isConnected ? b : box?.querySelector(`[data-goal="${b.dataset.goal}"]`))?.focus();
}
glWrap.addEventListener('click', e => { if (e.target.closest('[data-gl="close"]')) closeGoal(); });
glWrap.addEventListener('keydown', e => { if (e.key === 'Escape') closeGoal(); });

const mealWrap = Object.assign(document.createElement('div'), { id: 'mealWrap', hidden: true });
mealWrap.innerHTML = `<div class="scrim" data-ml="close"></div><div class="sheet" role="dialog" aria-modal="true" aria-labelledby="mlTitle">
  <div class="grab"></div><div class="c-top"><div class="c-name"><b id="mlTitle">식사 기록</b><span>문장이나 이름으로 찾아 확인 카드로 정리해요</span></div>
  <button class="c-icon" data-ml="close" aria-label="닫기">${u('i-x')}</button></div>
  <div class="s-body" id="mlBody"></div><div class="pf-foot" id="mlFoot"></div><div class="home-ind"></div></div>`;
document.querySelector('.phone').append(mealWrap);
const closeMeal = () => { if (MC?.listening) N.stopListening(); mealWrap.hidden = true; MC = null; };
const savedItems = (date, meal) => (MV?.days[date]?.meals[meal] ?? []).map(c => ({ c, qty: c.qty, saved: true }));
// the card is the whole meal: the saved items of that day and meal, then what is being added
function setTarget(date, meal) {
  if (MC.at === `${date} ${meal}`) return;
  MC.at = `${date} ${meal}`; MC.date = date; MC.meal = meal;
  MC.items = [...savedItems(date, meal), ...MC.items.filter(i => !i.saved)];
}

async function openMeal({ date, meal, text = '', items = [] }) { // items: [{ c, qty }] a plan card hands over; they open straight on the card
  try { MV = await api('meals'); } catch { /* offline: saving fails too, so stale saved items cannot overwrite a meal */ }
  MC = { day0: date, date, meal: meal ?? null, mealFixed: !!meal, dateFixed: false, at: null, edit: false, text, items: items.map(({ c, qty }) => ({ c, qty })), notes: [], step: 'input', search: null, open: -1, manual: null, listening: false };
  if (meal) { setTarget(date, meal); MC.edit = MC.items.some(i => i.saved); if (MC.edit || MC.items.length) MC.step = 'card'; }
  mealWrap.hidden = false; drawMeal();
  if (text) confirmMeal();
}

function drawMeal() {
  if (MC.step === 'card') return drawMealCard();
  if (MC.step === 'notes') { // an eating concern with no food named: only the gentle check-in line
    $('mlBody').innerHTML = MC.notes.map(n => `<p class="pf-note">${esc(n)}</p>`).join('') + (MC.askHide ? hideBtns('meal') : '');
    $('mlFoot').innerHTML = '<button class="pill-btn blue" data-ml="close">닫기</button>';
    return;
  }
  $('mlBody').innerHTML = `<label class="pf-row"><b>무엇을 드셨나요?</b>
    <textarea class="pf-text" id="mlText" data-ml="text" maxlength="1000" placeholder="예: 점심에 짬뽕 한 그릇이랑 군만두 반 접시">${esc(MC.text)}</textarea></label>
    ${voice ? `<div class="chips"><button type="button" data-ml="mic" aria-pressed="${MC.listening}">${MC.listening ? '듣고 있어요 · 멈추기' : '말로 하기'}</button></div>` : ''}
    <p class="pf-note">문장은 음식을 찾는 데만 쓰고 저장하지 않아요. 기록하기 전에 확인해 주세요.</p>
    <div class="pf-row"><b>음식 이름으로 찾기</b>${searchHtml(null)}</div>`;
  $('mlFoot').innerHTML = `<button class="ghost" data-ml="${MC.items.length ? 'card' : 'close'}">${MC.items.length ? '카드로' : '나중에'}</button><button class="pill-btn blue" id="mlGo">확인</button>`;
  if (!MC.search) $('mlText').focus();
}
function searchHtml(t) {
  const s = MC.search?.target === t ? MC.search : null, dt = t ?? '';
  return `<div class="chips ml-search"><input type="search" data-ml="q" data-t="${dt}" maxlength="40" enterkeyhint="search" placeholder="예: 짬뽕, 스타벅스 라떼" aria-label="음식 이름" value="${esc(s?.q ?? '')}"><button type="button" data-ml="search" data-t="${dt}">찾기</button></div>`
    + (!s?.results ? '' : s.results.length ? `<div class="chips">${s.results.map((c, j) => `<button type="button" data-ml="add" data-j="${j}">${esc(foodName(c.name))}${c.tag ? ` · ${esc(c.tag)}` : ''} · ${esc(c.serving)} ${c.kcal ?? '—'}kcal</button>`).join('')}</div>`
      : '<span class="pf-from">찾지 못했어요. 다른 이름으로 찾아 주세요</span>');
}
const foundRow = (it, i) => {
  const c = it.c, name = esc(foodName(c.name));
  return `<div class="pf-row"><div class="ml-line"><b>${name}</b>${c.tag ? `<span class="sample-tag">${esc(c.tag)}</span>` : ''}<span class="ml-k">${kcalOf(it)}kcal</span></div>
    <span class="pf-from">${esc(c.serving)}${c.g && c.serving !== `${c.g}${c.unit}` ? ` (${c.g}${c.unit})` : ''} × ${it.qty}</span>${it.qtySaid ? `<span class="pf-from">${esc(it.qtySaid)}라고 하셨어요</span>` : ''}
    <div class="chips" role="group" aria-label="${name} 양">${[0.5, 1, 1.5, 2].map(q => `<button type="button" data-ml="qty" data-i="${i}" data-v="${q}" aria-pressed="${it.qty === q}">${q}</button>`).join('')}
      ${c.src === 'manual' ? '' : `<span class="pf-num"><input type="number" inputmode="decimal" min="1" max="5000" data-ml="g" data-i="${i}" aria-label="${name} ${c.unit}" value="${Math.round(it.qty * c.g)}">${c.unit}</span>`}</div>
    <div class="chips">${it.alts?.length > 1 ? `<button type="button" data-ml="alts" data-i="${i}" aria-expanded="${MC.open === i}">다른 후보 ›</button>` : ''}<button type="button" data-ml="drop" data-i="${i}">빼기</button></div>
    ${MC.open === i ? `<div class="chips">${it.alts.slice(0, 6).map((a, j) => `<button type="button" data-ml="pick" data-i="${i}" data-j="${j}" aria-pressed="${a === c}">${esc(foodName(a.name))}${a.tag ? ` · ${esc(a.tag)}` : ''} · ${esc(a.serving)} ${a.kcal ?? '—'}kcal</button>`).join('')}</div>` : ''}</div>`;
};
const missingRow = (it, i) => `<div class="pf-row"><b>${esc(it.said)} · 찾지 못했어요</b>${it.qtySaid ? `<span class="pf-from">${esc(it.qtySaid)}라고 하셨어요</span>` : ''}
  <div class="chips"><button type="button" data-ml="find" data-i="${i}">검색</button><button type="button" data-ml="manual" data-i="${i}">직접 입력</button><button type="button" data-ml="drop" data-i="${i}">빼기</button></div>
  ${MC.search?.target === i ? searchHtml(i) : ''}
  ${MC.manual?.i === i ? `<input data-ml="mname" maxlength="30" aria-label="음식 이름" value="${esc(MC.manual.name)}"><span class="pf-num"><input type="number" inputmode="numeric" min="0" max="5000" data-ml="mkcal" aria-label="1회 kcal" value="${esc(MC.manual.kcal)}">kcal (1회)</span>
    <div class="chips"><button type="button" data-ml="madd" data-i="${i}">더하기</button></div>` : ''}</div>`;
function drawMealCard() {
  const rows = MC.notes.map(n => `<p class="pf-note">${esc(n)}</p>`);
  if (MC.askHide) rows.push(hideBtns('meal'));
  rows.push(`<div class="pf-row"><b>${MEAL_KO[MC.meal]} · ${md(MC.date)}</b><div class="chips" role="group" aria-label="끼니">${MEAL_KEYS.map(k =>
    `<button type="button" data-ml="meal" data-v="${k}" aria-pressed="${MC.meal === k}">${MEAL_KO[k]}</button>`).join('')}</div>${MC.edit ? '' : // the day can be wrong ("오늘 아침에 어제 남은 피자"): the 7 days the server accepts
    `<div class="chips" role="group" aria-label="날짜">${[6, 5, 4, 3, 2, 1, 0].map(n => { const d = addDay(ymd(new Date()), -n);
      return `<button type="button" data-ml="date" data-v="${d}" aria-pressed="${MC.date === d}">${n === 0 ? '오늘' : n === 1 ? '어제' : md(d)}</button>`; }).join('')}</div>`}</div>`);
  MC.items.forEach((it, i) => rows.push(it.c ? foundRow(it, i) : missingRow(it, i)));
  if (!MC.items.length) rows.push('<p class="pf-note">이 끼니에 남은 음식이 없어요. [기록]을 누르면 이 끼니 기록을 지워요</p>');
  const has = MC.items.filter(i => i.c);
  const sum = k => has.some(i => i.c[k] == null) ? null : Math.round(has.reduce((s, i) => s + i.c[k] * i.qty, 0));
  const [carb, protein, fat] = ['carb', 'protein', 'fat'].map(sum), g = v => v === null ? '—' : `${v}g`;
  rows.push(`<p class="pf-note">이 끼니 ${Math.round(has.reduce((s, i) => s + (i.c.kcal ?? 0) * i.qty, 0))} kcal · 탄수화물 ${g(carb)} · 단백질 ${g(protein)} · 지방 ${g(fat)}${[carb, protein, fat].includes(null) ? ' (일부 값 없음)' : ''}</p>`);
  $('mlBody').innerHTML = rows.join('');
  $('mlFoot').innerHTML = `<button class="ghost" data-ml="${MC.edit ? 'more' : 'fix'}">${MC.edit ? '음식 더하기' : '고칠게요'}</button><button class="pill-btn blue" id="mlSave">기록</button>`;
  $('mlSave').disabled = !MC.items.every(i => i.c) || !MC.items.length && !MC.edit; // a not-found row must be searched, typed in or dropped first
}

async function confirmMeal() {
  const text = ($('mlText')?.value ?? MC.text).trim(), go = $('mlGo'), today = ymd(new Date());
  if (!text) return $('mlText')?.focus();
  MC.text = text; if (go) go.disabled = true;
  try {
    const r = await api('meals/parse', { text, today, hour: new Date().getHours() });
    if (r.blocked || r.notes?.length) refresh(); // the sentence may have set the check-in (blocked ones too): the banner, the summary, the ring and the cards follow it
    if (!MC) return; // closed while waiting
    if (r.blocked) { closeMeal(); return showCrisis(text, r); }
    const found = r.items.map(it => ({ said: it.said, c: it.candidates[0] ?? null, qty: it.qty, qtySaid: it.qtySaid, alts: it.candidates, fromText: true }));
    if (!found.length && !r.notes.length) { toast('먹은 음식을 찾지 못했어요. 음식 이름으로 찾아 주세요'); if (go) go.disabled = false; return; }
    MC.notes = r.notes; MC.askHide = !!r.askHide;
    if (!found.length && !MC.items.length) { MC.step = 'notes'; return drawMeal(); }
    // a day the sentence names ("어제") wins over the day picked on the screen; a meal row tapped or chosen wins over the sentence's
    if (!MC.edit) setTarget(MC.dateFixed ? MC.date : r.date !== today ? r.date : MC.day0, MC.mealFixed ? MC.meal : r.meal);
    MC.items = [...MC.items.filter(i => !i.fromText), ...found]; // a retold sentence replaces what the last one found
    MC.step = 'card'; MC.open = -1; MC.search = null; MC.manual = null; drawMeal();
    mealWrap.querySelector('#mlBody button:not([data-hide])')?.focus();
  } catch (e) { toast(e.link ? LINK_MSG[e.link] ?? e.message : '문장을 읽지 못했어요. 잠시 뒤 다시 눌러 주세요'); if ($('mlGo')) $('mlGo').disabled = false; }
}
async function doSearch(t, q) {
  q = q.trim(); if (!q) return;
  MC.search = { target: t, q, results: null }; MC.manual = null;
  try { const r = await api('foods/search', { q }); if (MC) { MC.search = { target: t, q, results: r.candidates }; drawMeal(); } }
  catch (e) { toast(e.link ? LINK_MSG[e.link] ?? e.message : '찾지 못했어요. 잠시 뒤 다시 눌러 주세요'); }
}
function addFound(j) {
  const s = MC.search, c = s.results[j];
  if (s.target === null) { setTarget(MC.date, MC.meal ?? mealNow()); MC.items.push({ c, qty: 1, alts: s.results }); MC.step = 'card'; }
  else MC.items[s.target] = { ...MC.items[s.target], c, alts: s.results };
  MC.search = null; drawMeal();
}
function addManual(i) {
  const name = MC.manual.name.trim(), kcal = Number(MC.manual.kcal);
  if (!name || name.length > 30 || MC.manual.kcal === '' || !(kcal >= 0 && kcal <= 5000)) return toast('이름과 1회 kcal(0~5000)을 적어 주세요');
  MC.items[i] = { ...MC.items[i], c: { src: 'manual', name, serving: '1회', g: 0, unit: 'g', kcal: Math.round(kcal), carb: null, protein: null, fat: null, sugar: null, sodium: null, satFat: null, tag: '직접 입력' } };
  MC.manual = null;
}
function listenMeal() {
  if (MC.listening) { N.stopListening(); MC.listening = false; return drawMeal(); }
  N.speak(''); // stop a reply that is still being read out
  const r = N.listen();
  if (r !== 'ok') return toast(r === 'permission' ? '마이크 권한을 허용한 뒤 다시 눌러 주세요' : '이 기기에서는 기기 안 음성 인식을 쓸 수 없어요');
  MC.listening = true; drawMeal();
}
async function saveMealCard() {
  const b = $('mlSave'); b.disabled = true;
  const items = MC.items.map(({ c, qty }) => c.src === 'db' ? { src: 'db', id: c.id, qty } : c.src === 'hand' ? { src: 'hand', name: c.name, qty } : { src: 'manual', name: c.name, kcal: c.kcal, qty });
  try {
    MV = await api('meals', { today: ymd(new Date()), date: MC.date, meal: MC.meal, items });
    dietDay = MC.date === ymd(new Date()) ? null : MC.date;
    PV = null; fillHome(); closeMeal(); drawDiet(); toast('기록했어요'); reloadPlan(); // no card stays clickable (it would log the meal twice) until the new plan arrives
  } catch (e) { toast(e.link ? LINK_MSG[e.link] ?? e.message : '기록하지 못했어요. 잠시 뒤 다시 눌러 주세요'); b.disabled = false; }
}

mealWrap.addEventListener('click', e => {
  const b = e.target.closest('[data-ml], #mlGo, #mlSave'); if (!b || !MC) return;
  if (b.id === 'mlGo') return confirmMeal();
  if (b.id === 'mlSave') return saveMealCard();
  const a = b.dataset.ml, i = +b.dataset.i, it = MC.items[i];
  if (a === 'close') return closeMeal();
  if (a === 'mic') return listenMeal();
  if (a === 'search') return doSearch(b.dataset.t === '' ? null : +b.dataset.t, b.previousElementSibling.value);
  if (a === 'add') return addFound(+b.dataset.j);
  if (a === 'find') return doSearch(i, it.said);
  if (a === 'fix' || a === 'more') { MC.step = 'input'; MC.search = null; }
  else if (a === 'card') MC.step = 'card';
  else if (a === 'meal') { MC.mealFixed = true; setTarget(MC.date, b.dataset.v); }
  else if (a === 'date') { MC.dateFixed = true; setTarget(b.dataset.v, MC.meal); }
  else if (a === 'qty') it.qty = +b.dataset.v;
  else if (a === 'alts') MC.open = MC.open === i ? -1 : i;
  else if (a === 'pick') { it.c = it.alts[+b.dataset.j]; MC.open = -1; }
  else if (a === 'drop') { MC.items.splice(i, 1); MC.open = -1; MC.search = null; MC.manual = null; }
  else if (a === 'manual') { MC.search = null; MC.manual = { i, name: it.said, kcal: '' }; }
  else if (a === 'madd') addManual(i);
  else return;
  drawMeal();
});
mealWrap.addEventListener('input', e => {
  const a = e.target.dataset?.ml; if (!MC || !a) return;
  if (a === 'text') MC.text = e.target.value;
  else if (a === 'q') MC.search = { ...MC.search, target: e.target.dataset.t === '' ? null : +e.target.dataset.t, q: e.target.value };
  else if (a === 'mname') MC.manual.name = e.target.value;
  else if (a === 'mkcal') MC.manual.kcal = e.target.value;
});
mealWrap.addEventListener('change', e => { // grams: redraw once typing is done, so the keyboard stays put
  if (e.target.dataset?.ml !== 'g' || !MC) return;
  const it = MC.items[+e.target.dataset.i], g = Number(e.target.value);
  if (g > 0) it.qty = clampQty(g / it.c.g);
  drawMeal();
});
mealWrap.addEventListener('keydown', e => {
  if (e.key === 'Escape') return closeMeal();
  if (e.key === 'Enter' && !e.isComposing && e.target.dataset?.ml === 'q') { e.preventDefault(); doSearch(e.target.dataset.t === '' ? null : +e.target.dataset.t, e.target.value); }
});

// ---------- coach chat (/api/chat) and voice (on-device STT/TTS) ----------
const typingRow = `<div class="mrow">${av}<div class="typing"><i></i><i></i><i></i></div></div>`;
let log = bot('안녕하세요! 기록을 보고 답해 드릴게요. 무엇을 도와드릴까요?') + qr('이번 주 운동 어땠어?') + qr('회복 덜 된 근육 있어?') + qr('이번 주 산책 얼마나 했어?');
let busy = false;
BODY.chat = log;
BODY.voice = `<div class="listen"><span class="big">${u('i-mic')}</span><div class="wave"><i></i><i></i><i></i><i></i><i></i></div>
  <div class="stt" id="sttText">말씀해 주세요</div>기기 안에서 알아들어요 · 말을 마치면 자동으로 보내요</div>`;
const speak = text => { if (N && $('ttsBtn').dataset.on === '1') N.speak(text); };

async function askCoach(text) {
  text = text.trim();
  if (!text || busy) return;
  busy = true; log += me(esc(text)); BODY.chat = log + typingRow; render();
  let html, plain, meal = false, ask = 0;
  try {
    const j = await api('chat', { text });
    if (j.checkin || j.flag) refresh(); // the reply may have set the check-in: no kcal-left line stays on the banner or the summary
    plain = j.reply; html = esc(j.reply).replace(/\n/g, '<br>'); meal = !!j.meal; ask = j.askHide ? ++hideSeq : 0;
    if (j.flag === 'selfharm' && !j.checkin) {
      // crisis: the guard's fixed reply plus the contact cards, never a model answer
      BODY.crisis = `${me(esc(text))}<div class="alert" role="alert"><h4>지금 이야기를 들어 줄 곳이 있어요</h4><p>${html}</p></div>${HELP}`;
      log += bot(html); BODY.chat = log; busy = false; crisisTel = '109'; set('crisis'); speak(plain); return;
    }
  } catch (e) { html = plain = e.link ? LINK_MSG[e.link] ?? e.message : '서버에 연결하지 못했어요. 잠시 뒤 다시 보내 주세요.'; }
  if (meal) mealTexts.set(String(++mealSeq), text); // a sentence about a meal gets a button that opens the meal card with it
  log += bot(html) + (ask ? hideBtns(`chat:${ask}`) : '') + (meal ? `<button class="pill-btn blue" data-meal="${mealSeq}">식사 기록하기</button>` : ''); BODY.chat = log; busy = false; render(); speak(plain);
}
const mealTexts = new Map(); // chat button id → its sentence
let mealSeq = 0;
// speech started from the meal sheet or the exercise diary fills its sentence and reads it; otherwise it goes to the chat
window.onNativeSpeech = text => {
  if (MC?.listening) { MC.listening = false; MC.text = text; drawMeal(); return confirmMeal(); }
  if (xvMic) { xvMic = false; xvText = text; const t = $('xvText'); if (t) t.value = text; micBtn(); return readExercise(); }
  if (ov === 'voice') set('chat'); askCoach(text);
};
window.onNativeSpeechPartial = text => { if (MC?.listening || xvMic) { const t = $(MC?.listening ? 'mlText' : 'xvText'); if (t) t.value = text; return; } const el = $('sttText'); if (el) el.textContent = text; };
window.onNativeSpeechError = msg => {
  if (MC?.listening) { MC.listening = false; drawMeal(); return toast(msg); }
  if (xvMic) { xvMic = false; micBtn(); return toast(msg); }
  if (ov === 'voice') set('chat'); log += bot(esc(msg)); BODY.chat = log; render();
};

const voice = !!N && N.voiceAvailable();
if (voice) document.documentElement.classList.add('voice');

const baseRender = render;
render = () => {
  baseRender();
  if (ov === 'crisis') $('foot').innerHTML = `<a class="pill-btn" href="tel:${crisisTel}">지금 ${crisisTel}에 연락하기</a>`;
  const f = document.querySelector('#foot .field');
  if (f && ov === 'chat' && tab === 'chat') {
    f.outerHTML = '<input class="field" id="q" placeholder="메시지를 입력하세요" enterkeyhint="send" maxlength="1000" aria-label="메시지">';
    const q = $('q'), go = () => { const v = q.value; q.value = ''; askCoach(v); };
    q.onkeydown = e => { if (e.key === 'Enter' && !e.isComposing) go(); };
    document.querySelector('#foot .send').onclick = go;
  }
  const mic = $('mic');
  if (mic && voice) mic.onclick = () => {
    if (ov === 'voice') { N.stopListening(); set('chat'); return; }
    N.speak(''); // stop a reply that is still being read out
    const r = N.listen(); // "ok" | "permission" | "unavailable"
    if (r === 'ok') set('voice');
    else toast(r === 'permission' ? '마이크 권한을 허용한 뒤 다시 눌러 주세요' : '이 기기에서는 기기 안 음성 인식을 쓸 수 없어요');
  };
  $('msgs').scrollTop = $('msgs').scrollHeight;
  if (ov === 'none') fillPage();
};
$('msgs').addEventListener('click', e => {
  const m = e.target.closest('[data-meal]'); if (m) return openMeal({ date: ymd(new Date()), text: mealTexts.get(m.dataset.meal) });
  const b = e.target.closest('.qr button'); if (b) askCoach(b.textContent);
});
if (!voice) $('ttsBtn').hidden = true;

render();
fillHome(); // replace the mockup's sample numbers before the first answer arrives
sendUnsent().then(refresh);
sendSteps();
setInterval(sendSteps, 60000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) { sendSteps(); refresh(); } });
