// Run: node --test eval/gguf-loop.test.ts
// Builds tiny GGUF files in a temp folder and checks that loopGguf repeats a block range correctly.
import assert from 'node:assert/strict';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import { loopGguf, readGguf } from './gguf-loop.ts';

const dir = mkdtempSync(join(tmpdir(), 'gguf-loop-'));
after(() => rmSync(dir, { recursive: true, force: true }));

const u16 = (n: number) => { const b = Buffer.alloc(2); b.writeUInt16LE(n); return b; };
const u32 = (n: number) => { const b = Buffer.alloc(4); b.writeUInt32LE(n); return b; };
const u64 = (n: number) => { const b = Buffer.alloc(8); b.writeBigUInt64LE(BigInt(n)); return b; };
const str = (s: string) => Buffer.concat([u64(Buffer.byteLength(s)), Buffer.from(s)]);
const kv = (key: string, type: number, value: Buffer) => Buffer.concat([str(key), u32(type), value]);
const arr = (et: number, items: Buffer[]) => Buffer.concat([u32(et), u64(items.length), ...items]);
const looped = <T>(a: T[], start: number, length: number) => [...a.slice(0, start + length), ...a.slice(start, start + length), ...a.slice(start + length)];

type Opts = { blocks: number; align: number; alignKey: boolean; extraKvs: Buffer[]; offsets?: Record<number, number> };

// F32 tensors with distinct bytes; element counts 3, 5, 7, ... so sizes are never multiples of 32; the last tensor ends the file
function build(path: string, o: Opts) {
  const names = ['token_embd.weight', ...Array.from({ length: o.blocks }, (_, n) => [`blk.${n}.a.weight`, `blk.${n}.b.weight`]).flat(), 'output_norm.weight'];
  const counts = names.map((_, i) => 3 + 2 * i);
  const bytesOf = (i: number) => Buffer.concat(Array.from({ length: counts[i] }, (_, j) => { const b = Buffer.alloc(4); b.writeFloatLE(i * 100 + j + 0.5); return b; }));
  const kvs = [
    kv('general.architecture', 8, str('toy')),
    ...(o.alignKey ? [kv('general.alignment', 4, u32(o.align))] : []),
    kv('toy.block_count', 4, u32(o.blocks)),
    ...o.extraKvs,
  ];
  let off = 0;
  const infos = names.map((name, i) => {
    off = Math.ceil(off / o.align) * o.align;
    const info = Buffer.concat([str(name), u32(1), u64(counts[i]), u32(0), u64(o.offsets?.[i] ?? off)]);
    off += counts[i] * 4;
    return info;
  });
  const head = Buffer.concat([Buffer.from('GGUF'), u32(3), u64(names.length), u64(kvs.length), ...kvs, ...infos]);
  const parts = [head, Buffer.alloc(Math.ceil(head.length / o.align) * o.align - head.length)];
  let at = 0;
  names.forEach((_, i) => {
    const gap = Math.ceil(at / o.align) * o.align - at;
    parts.push(Buffer.alloc(gap), bytesOf(i));
    at += gap + counts[i] * 4;
  });
  writeFileSync(path, Buffer.concat(parts));
}

const dataOf = (path: string, name: string) => {
  const g = readGguf(path);
  const t = g.tensors.find(x => x.name === name)!;
  assert.ok(t, name);
  return readFileSync(path).subarray(g.dataStart + t.offset, g.dataStart + t.offset + t.dims.reduce((a, b) => a * b, 1) * 4);
};
const rawOf = (path: string, key: string) => readGguf(path).kvs.find(k => k.key === key)!.raw;
const same = (dst: string, src: string, newName: string, oldName: string) => assert.ok(dataOf(dst, newName).equals(dataOf(src, oldName)), `${newName} <- ${oldName}`);
const items = (raw: Buffer, w: number) => Array.from({ length: Number(raw.readBigUInt64LE(4)) }, (_, i) => raw.subarray(12 + i * w, 12 + (i + 1) * w));

// fixture 1: 4 blocks, default alignment
const src = join(dir, 'toy.gguf');
build(src, {
  blocks: 4, align: 32, alignKey: false,
  extraKvs: [
    kv('toy.attention.head_count_kv', 9, arr(4, [10, 11, 12, 13].map(u32))),
    kv('toy.flags', 9, arr(7, [1, 0, 0, 1].map(v => Buffer.from([v])))),
    kv('toy.other', 9, arr(4, [1, 2, 3].map(u32))),
    kv('tokenizer.list', 9, arr(8, ['a', 'b', 'c', 'd'].map(str))),
  ],
});

// fixture 2: 12 blocks, alignment 64, u64 and u16 per-layer arrays, a header above 1 MiB so the buffer has to grow
const src2 = join(dir, 'toy2.gguf');
const U64 = Array.from({ length: 12 }, (_, i) => 1000 + i), U16 = Array.from({ length: 12 }, (_, i) => 7 + 3 * i);
build(src2, {
  blocks: 12, align: 64, alignKey: true,
  extraKvs: [
    kv('toy.pl_u64', 9, arr(10, U64.map(u64))),
    kv('toy.pl_u16', 9, arr(2, U16.map(u16))),
    kv('toy.pad', 8, str('x'.repeat(1_200_000))),
  ],
});

test('length 0 gives a byte-identical copy', () => {
  for (const [from, name] of [[src, 'plain'], [src2, 'plain2']] as const) {
    const dst = join(dir, `${name}.gguf`);
    loopGguf(from, dst, 1, 0);
    assert.ok(readFileSync(dst).equals(readFileSync(from)), name);
  }
});

test('loop blocks 1-2', () => {
  const dst = join(dir, 's1-l2.gguf');
  const info = loopGguf(src, dst, 1, 2);
  assert.deepEqual(info, { arch: 'toy', blocks: 6, tensors: 14, perLayerKeys: ['toy.attention.head_count_kv', 'toy.flags'] });
  const g = readGguf(dst);
  assert.equal(rawOf(dst, 'toy.block_count').readUInt32LE(0), 6);
  const a = rawOf(dst, 'toy.attention.head_count_kv');
  assert.equal(a.readUInt32LE(0), 4);
  assert.deepEqual(items(a, 4).map(b => b.readUInt32LE(0)), [10, 11, 12, 11, 12, 13]);
  assert.deepEqual([...rawOf(dst, 'toy.flags').subarray(12)], [1, 0, 0, 0, 0, 1]);
  const orig = readGguf(src);
  for (const key of ['toy.other', 'tokenizer.list']) assert.ok(rawOf(dst, key).equals(orig.kvs.find(k => k.key === key)!.raw), key);

  const blk = (n: number) => [`blk.${n}.a.weight`, `blk.${n}.b.weight`];
  assert.deepEqual(g.tensors.map(t => t.name), ['token_embd.weight', ...blk(0), ...blk(1), ...blk(2), ...blk(5), 'output_norm.weight', ...blk(3), ...blk(4)]);
  g.tensors.forEach((t, i) => {
    assert.equal(t.offset % 32, 0);
    if (i) assert.ok(t.offset > g.tensors[i - 1].offset);
  });
  for (const x of ['a', 'b']) {
    same(dst, src, `blk.3.${x}.weight`, `blk.1.${x}.weight`);
    same(dst, src, `blk.4.${x}.weight`, `blk.2.${x}.weight`);
    same(dst, src, `blk.5.${x}.weight`, `blk.3.${x}.weight`);
    for (const n of [0, 1, 2]) same(dst, src, `blk.${n}.${x}.weight`, `blk.${n}.${x}.weight`);
  }
  same(dst, src, 'token_embd.weight', 'token_embd.weight');
  same(dst, src, 'output_norm.weight', 'output_norm.weight');
});

test('alignment 64, u64 and u16 arrays, header above 1 MiB, loop blocks 9-10 of 12', () => {
  assert.ok(readFileSync(src2).length > 1 << 20);
  const dst = join(dir, 's9-l2.gguf');
  const info = loopGguf(src2, dst, 9, 2);
  assert.deepEqual(info, { arch: 'toy', blocks: 14, tensors: 1 + 2 * 14 + 1, perLayerKeys: ['toy.pl_u64', 'toy.pl_u16'] });
  const g = readGguf(dst);
  assert.equal(g.align, 64);
  assert.equal(rawOf(dst, 'toy.block_count').readUInt32LE(0), 14);
  assert.ok(rawOf(dst, 'toy.pad').equals(readGguf(src2).kvs.find(k => k.key === 'toy.pad')!.raw));
  assert.deepEqual(items(rawOf(dst, 'toy.pl_u64'), 8).map(b => Number(b.readBigUInt64LE(0))), looped(U64, 9, 2));
  assert.deepEqual(items(rawOf(dst, 'toy.pl_u16'), 2).map(b => b.readUInt16LE(0)), looped(U16, 9, 2));
  g.tensors.forEach((t, i) => {
    assert.equal(t.offset % 64, 0);
    if (i) assert.ok(t.offset > g.tensors[i - 1].offset);
  });
  for (const x of ['a', 'b']) {
    same(dst, src2, `blk.13.${x}.weight`, `blk.11.${x}.weight`); // moved up by 2
    same(dst, src2, `blk.11.${x}.weight`, `blk.9.${x}.weight`); // copies
    same(dst, src2, `blk.12.${x}.weight`, `blk.10.${x}.weight`);
    for (const n of [0, 8, 9, 10]) same(dst, src2, `blk.${n}.${x}.weight`, `blk.${n}.${x}.weight`);
  }
  same(dst, src2, 'output_norm.weight', 'output_norm.weight');
});

test('errors', () => {
  assert.throws(() => loopGguf(src, join(dir, 'x1.gguf'), 3, 2), /outside the model/);
  assert.throws(() => loopGguf(src, join(dir, 'x2.gguf'), -1, 1), /outside the model/);
  for (const [s, l] of [[1.5, 1], [1, 1.5], [NaN, 1], [1, NaN]]) {
    const dst = join(dir, `frac-${s}-${l}.gguf`);
    assert.throws(() => loopGguf(src, dst, s, l), /integers/);
    assert.equal(existsSync(dst), false);
  }
  assert.equal(existsSync(join(dir, 'x1.gguf')), false);

  const before = readFileSync(src);
  assert.throws(() => loopGguf(src, src, 0, 1));
  assert.ok(readFileSync(src).equals(before), 'existing dst is left untouched');

  const bad = join(dir, 'bad.gguf');
  writeFileSync(bad, Buffer.from('NOPE' + 'x'.repeat(64)));
  assert.throws(() => loopGguf(bad, join(dir, 'x3.gguf'), 0, 0), /not a GGUF file/);
  assert.throws(() => readGguf(bad), /not a GGUF file/);

  const unordered = join(dir, 'unordered.gguf');
  build(unordered, { blocks: 1, align: 32, alignKey: false, extraKvs: [], offsets: { 1: 4096, 2: 64 } });
  const dst = join(dir, 'x4.gguf');
  assert.throws(() => loopGguf(unordered, dst, 0, 1), /header order/);
  assert.equal(existsSync(dst), false);
});
