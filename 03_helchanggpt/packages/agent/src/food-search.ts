// Food search over the public food DB (packages/core/data/foods.json) with the adult serving table (food-table.ts).
// Values on a Candidate are for one serving: DB value per 100g × serving g / 100. Order rules: docs/DATA.md 7절.
import core from '@helchang/core';
import { createRequire } from 'node:module';
import { CAT_SERVING, EXTRA_SERVING, NOT_FOOD, ORIGIN_ORDER, SYNONYMS } from './food-table.ts';
import type { FoodItem, Nutri } from './state.ts';

export type Candidate = Omit<FoodItem, 'qty' | 'src'> & { src: 'db' | 'hand' };

const KEYS = ['kcal', 'carb', 'protein', 'fat', 'sugar', 'sodium', 'satFat'] as const;
const sp = (s: string) => s.replace(/\s+/g, '');
export const canon = (s: string) => { const t = sp(s).replace(/찌게/g, '찌개'); return SYNONYMS[t] ?? t; }; // 찌게: the usual misspelling

type Row = { id: string; name: string; brand: string | null; cat: string | null; origin: string; unit: 'g' | 'ml'; size: number | null } & Record<string, any>;
type Ix = Row & { cn: string; base: string; vkey?: string; last: string; raw: boolean; ord: number };

const db = createRequire(import.meta.url)('@helchang/core/data/foods.json');
const all: Ix[] = db.rows.map((r: any[]) => Object.fromEntries(db.columns.map((c: string, i: number) => [c, r[i]])))
  .filter((r: Row) => r.kcal !== null)
  .map((r: Row) => {
    const parts = r.name.split('_').map(sp), [b, v] = parts;
    // "짬뽕_굴" is also 굴짬뽕; "만두_군만두" is 군만두. A variant alone ("두부" in "톳나물_두부") is not the dish.
    const vkey = parts.length === 2 ? (v.endsWith(b) ? v : v + b) : undefined;
    const ord = ORIGIN_ORDER.indexOf(r.origin);
    return { ...r, cn: sp(r.name), base: b, vkey, last: parts[parts.length - 1], raw: r.origin === 'raw', ord: ord < 0 ? 99 : ord };
  });
const byId = new Map(all.map(r => [r.id, r]));
const dish = all.filter(r => !r.brand && !r.name.includes('간편조리세트')); // those sets are several servings
const branded = all.filter(r => r.brand);
const brandRows = new Map<string, Ix[]>();
for (const r of branded) brandRows.set(r.brand!, [...(brandRows.get(r.brand!) ?? []), r]);
const brands = [...brandRows.keys()].sort((a, b) => sp(b).length - sp(a).length);
const HAND: any[] = core.diet.FOODS;
const handByKey = new Map<string, any>();
for (const h of HAND) if (!handByKey.has(canon(h.name))) handByKey.set(canon(h.name), h);

const r1 = (v: number) => Math.round(v * 10) / 10;
const per = (row: Ix, g: number) => Object.fromEntries(KEYS.map(k => [k, row[k] == null ? null : k === 'kcal' ? Math.round(row[k] * g / 100) : r1(row[k] * g / 100)])) as Nutri;

function serving(r: Ix): { g: number; serving: string } {
  const cat = CAT_SERVING[String(r.cat)] ?? CAT_SERVING.null;
  // Chicken chains and others report values per 100g (size 100): that is not one serving.
  if (r.brand) return { g: r.size ?? cat.g, serving: r.size === 100 ? `100${r.unit}` : `1${cat.unit}` };
  for (const k of [r.cn, r.vkey, r.base]) {
    if (!k) continue;
    const h = handByKey.get(k); if (h) return { g: h.g, serving: h.serving };
  }
  for (const k of [r.cn, r.vkey, r.base]) {
    const e = k && EXTRA_SERVING[k]; if (e) return { g: e.g, serving: `1${e.unit}` };
  }
  return { g: cat.g, serving: `1${cat.unit}` };
}

const fromRow = (r: Ix): Candidate => {
  const s = serving(r);
  return { src: 'db', id: r.id, ...(r.brand ? { brand: r.brand } : {}), name: r.name, serving: s.serving, g: s.g, unit: r.unit,
    ...per(r, s.g), ...(r.brand ? { tag: r.brand } : r.raw ? { tag: '원재료 기준' } : {}) };
};
const fromHand = (h: any): Candidate => ({ src: 'hand', name: h.name, serving: h.serving, g: h.g, unit: 'g',
  ...Object.fromEntries(KEYS.map(k => [k, h[k] ?? null])) as Nutri, tag: '어림값' });

export const foodById = (id: string) => { const r = byId.get(id); return r ? fromRow(r) : null; };
export const handFood = (name: string) => { const h = HAND.find(h => h.name === name); return h ? fromHand(h) : null; };

const shortFirst = (a: Ix, b: Ix) => a.ord - b.ord || a.cn.length - b.cn.length;
// fruit · vegetable · dairy are eaten raw; anything else only in a cooked state.
const eatenAsIs = (r: Ix) => /^(fruit|vegetable|dairy)$/.test(String(r.cat)) ? r.last.startsWith('생것') : /^(삶은것|구운것|찐것|볶은것)/.test(r.last);

export function findFoods(q: string, limit = 6): Candidate[] {
  const flat = sp(q);
  const brand = brands.find(b => flat.startsWith(sp(b)));
  const s = canon(brand ? flat.slice(sp(brand).length) : flat);
  if (!s && !brand) return [];
  const out: Candidate[] = [], seen = new Set<string>();
  const push = (c: Candidate) => { const k = (c.brand ?? '') + '\n' + c.name; if (!seen.has(k)) { seen.add(k); out.push(c); } };
  // Menu words are matched as said too: 스타벅스 아메리카노 is 카페 아메리카노 there, not the synonym's 커피_아메리카노.
  const said = sp(brand ? flat.slice(sp(brand).length) : flat);
  if (brand) {
    // The brand alone (교촌치킨, 7번가피자): its own food word first, then the rest of its menu.
    const own = said ? '' : [...words].filter(w => w.length >= 2 && sp(brand).endsWith(w)).sort((a, b) => b.length - a.length)[0] ?? '';
    const rows = brandRows.get(brand)!.filter(r => r.cn.includes(s) || r.cn.includes(said)).sort(shortFirst);
    const mine = own ? rows.filter(r => r.cn.includes(own) || r.cn.includes(canon(own))) : [];
    [...mine, ...rows].forEach(r => push(fromRow(r)));
  }
  if (s) {
    const generic = [
      // 볶음밥_김치 is 김치볶음밥 itself, so variant+base counts as the exact name; 김치 볶음밥_모듬 is a variant of it.
      ...dish.filter(r => r.cn === s || (!r.raw && r.vkey === s)).sort(shortFirst),
      ...dish.filter(r => !r.raw && r.cn !== s && r.vkey !== s && r.base === s).sort(shortFirst),
    ];
    const exact = HAND.filter(h => canon(h.name) === s);
    const hand = exact.length ? exact : HAND.filter(h => canon(h.name).includes(s));
    const raw = dish.filter(r => r.raw && r.base === s).sort(shortFirst);
    const brandHits = branded.filter(r => r.cn === s || r.base === s || r.last.endsWith(s)).sort(shortFirst);
    const order = generic.length
      ? [...generic.map(fromRow), ...hand.map(fromHand), ...raw.map(fromRow), ...brandHits.map(fromRow)]
      : [...raw.filter(eatenAsIs).map(fromRow), ...hand.map(fromHand), ...brandHits.map(fromRow), ...raw.map(fromRow)];
    order.forEach(push);
  }
  return out.slice(0, limit);
}

// Names a sentence can contain: DB dish names (base, variant+base), raw base names, hand list names, synonyms. No '_' names.
const words = new Set<string>();
for (const r of dish) for (const k of [r.base, r.vkey, r.raw ? undefined : r.cn]) if (k && !k.includes('_')) words.add(k);
for (const h of HAND) words.add(sp(h.name));
for (const k of Object.keys(SYNONYMS)) words.add(k);
for (const w of [...words]) if (w.includes('찌개')) words.add(w.replace(/찌개/g, '찌게'));
for (const w of NOT_FOOD) words.delete(w);
const MAXW = Math.max(...[...words].map(w => w.length));
const brandIsFood = new Set(brands.filter(b => [...words].some(w => w.length >= 2 && sp(b).endsWith(w))));
const HANGUL = /[가-힣A-Za-z0-9]/;
const PARTICLE = /[이가을를은는도랑와과만에로의하\s\d.,!?~]/;

// Known food names in text order, longest first, no overlaps. A brand followed by one of its menu words is one name.
export function scanFoods(text: string): { start: number; end: number; name: string }[] {
  const out: { start: number; end: number; name: string }[] = [];
  let i = 0;
  while (i < text.length) {
    const hit = brandAt(text, i) ?? wordAt(text, i);
    if (hit) { out.push(hit); i = hit.end; } else i++;
  }
  return out;
}

function brandAt(text: string, i: number) {
  if (i > 0 && HANGUL.test(text[i - 1])) return null;
  const b = brands.find(b => text.startsWith(b, i));
  if (!b) return null;
  const alone = brandIsFood.has(b) ? { start: i, end: i + b.length, name: b } : null; // 7번가피자, 교촌치킨
  const m = /^\s+([가-힣A-Za-z0-9]+)/.exec(text.slice(i + b.length));
  if (!m) return alone;
  const rows = brandRows.get(b)!;
  for (let k = m[1].length; k >= 2; k--) {
    const w = m[1].slice(0, k);
    if (rows.some(r => r.cn.includes(w) || r.cn.includes(canon(w)))) { const end = i + b.length + m[0].length - m[1].length + k; return { start: i, end, name: text.slice(i, end) }; }
  }
  return alone;
}

function wordAt(text: string, i: number) {
  for (let n = Math.min(MAXW + 1, text.length - i); n >= 1; n--) {
    const s = text.slice(i, i + n);
    // One space inside a name is the same name: 김치 볶음밥, 닭가슴살 샐러드.
    const w = /^\S+ \S+$/.test(s) ? s.replace(' ', '') : s;
    if (/\s/.test(w) || !words.has(w)) continue;
    const next = text[i + n];
    if (next === '약' || next === '제') continue; // 혈압약, 영양제: medicine and supplements are not food
    if (next === '했' || next === '해') continue; // 사과했어 is an apology
    // One syllable ("배", "감", "차") only as a whole word: 배불러서 is not 배.
    if (w.length === 1 &&((i > 0 && HANGUL.test(text[i - 1])) || (next !== undefined && !PARTICLE.test(next)))) continue;
    return { start: i, end: i + n, name: w };
  }
  return null;
}
