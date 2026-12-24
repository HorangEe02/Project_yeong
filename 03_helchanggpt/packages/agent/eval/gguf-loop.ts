// Writes a copy of a GGUF file in which blocks [start, start+length) appear twice in a row (same weights,
// so the forward pass runs that range of layers twice). Used by loop-sweep.eval.ts. Never loads tensor data:
// the header is read through a growing buffer and tensor bytes are copied in chunks.
import { closeSync, fstatSync, openSync, readSync, unlinkSync, writeSync } from 'node:fs';

export type GgufTensor = { name: string; dims: number[]; type: number; offset: number; size: number }; // offset is relative to dataStart; size = bytes up to the next tensor (padding included)
export type Gguf = { version: number; kvs: { key: string; type: number; raw: Buffer }[]; tensors: GgufTensor[]; dataStart: number; align: number };
export type LoopInfo = { arch: string; blocks: number; tensors: number; perLayerKeys: string[] };

const SCALAR: Record<number, number> = { 0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8 }; // value type -> bytes
const CHUNK = 16 << 20;

class Head {
  buf = Buffer.alloc(0);
  pos = 0;
  fd: number;
  constructor(fd: number) { this.fd = fd; }
  need(n: number) {
    const end = this.pos + n;
    if (end <= this.buf.length) return;
    const want = Math.max(end, this.buf.length * 2, 1 << 20);
    const next = Buffer.alloc(want);
    this.buf.copy(next);
    const got = readSync(this.fd, next, this.buf.length, want - this.buf.length, this.buf.length);
    if (this.buf.length + got < end) throw new Error('GGUF header is truncated');
    this.buf = next.subarray(0, this.buf.length + got);
  }
  u32() { this.need(4); const v = this.buf.readUInt32LE(this.pos); this.pos += 4; return v; }
  u64() {
    this.need(8);
    const v = this.buf.readBigUInt64LE(this.pos);
    if (v > BigInt(Number.MAX_SAFE_INTEGER)) throw new Error(`u64 value ${v} is too large`);
    this.pos += 8;
    return Number(v);
  }
  str() { const n = this.u64(); this.need(n); const s = this.buf.toString('utf8', this.pos, this.pos + n); this.pos += n; return s; }
  skip(type: number) {
    if (type in SCALAR) { this.need(SCALAR[type]); this.pos += SCALAR[type]; }
    else if (type === 8) { const n = this.u64(); this.need(n); this.pos += n; }
    else if (type === 9) {
      const et = this.u32(), n = this.u64();
      if (et in SCALAR) { this.need(SCALAR[et] * n); this.pos += SCALAR[et] * n; }
      else for (let i = 0; i < n; i++) this.skip(et);
    } else throw new Error(`unknown GGUF value type ${type}`);
  }
}

function parse(fd: number): Gguf {
  const fileSize = fstatSync(fd).size;
  const h = new Head(fd);
  h.need(4);
  if (h.buf.toString('latin1', 0, 4) !== 'GGUF') throw new Error('not a GGUF file');
  h.pos = 4;
  const version = h.u32(), nTensors = h.u64(), nKv = h.u64();
  const kvs: Gguf['kvs'] = [];
  for (let i = 0; i < nKv; i++) {
    const key = h.str(), type = h.u32(), a = h.pos;
    h.skip(type);
    kvs.push({ key, type, raw: Buffer.from(h.buf.subarray(a, h.pos)) });
  }
  const infos: Omit<GgufTensor, 'size'>[] = [];
  for (let i = 0; i < nTensors; i++) {
    const name = h.str();
    const dims = Array.from({ length: h.u32() }, () => h.u64());
    infos.push({ name, dims, type: h.u32(), offset: h.u64() });
  }
  const al = kvs.find(k => k.key === 'general.alignment');
  const align = al ? al.raw.readUInt32LE(0) : 32;
  const dataStart = Math.ceil(h.pos / align) * align;
  infos.forEach((t, i) => {
    if (i === 0 ? t.offset !== 0 : t.offset < infos[i - 1].offset) throw new Error('tensor data is not laid out in header order');
  });
  const tensors = infos.map((t, i) => ({ ...t, size: (i + 1 < infos.length ? infos[i + 1].offset : fileSize - dataStart) - t.offset }));
  return { version, kvs, tensors, dataStart, align };
}

export function readGguf(path: string): Gguf {
  const fd = openSync(path, 'r');
  try { return parse(fd); } finally { closeSync(fd); }
}

const u32le = (n: number) => { const b = Buffer.alloc(4); b.writeUInt32LE(n); return b; };
const u64le = (n: number) => { const b = Buffer.alloc(8); b.writeBigUInt64LE(BigInt(n)); return b; };
const pstr = (s: string) => { const b = Buffer.from(s, 'utf8'); return Buffer.concat([u64le(b.length), b]); };
const looped = <T>(items: T[], start: number, length: number) => [...items.slice(0, start + length), ...items.slice(start, start + length), ...items.slice(start + length)];

export function loopGguf(src: string, dst: string, start: number, length: number): LoopInfo {
  const sfd = openSync(src, 'r');
  try {
    const g = parse(sfd);
    const archKv = g.kvs.find(k => k.key === 'general.architecture');
    if (!archKv) throw new Error('general.architecture is missing');
    const arch = archKv.raw.subarray(8).toString('utf8');
    const bc = g.kvs.find(k => k.key === `${arch}.block_count`);
    if (!bc || bc.type !== 4) throw new Error(`${arch}.block_count is not a u32`);
    const blocks = bc.raw.readUInt32LE(0);
    if (!Number.isInteger(start) || !Number.isInteger(length)) throw new Error(`start and length must be integers, got ${start} and ${length}`);
    if (start < 0 || length < 0 || start + length > blocks) throw new Error(`range ${start}+${length} is outside the model (${blocks} blocks)`);

    const perLayerKeys: string[] = [];
    const kvs = g.kvs.map(kv => {
      if (kv.key === bc.key) return { ...kv, raw: u32le(blocks + length) };
      if (kv.type !== 9 || !kv.key.startsWith(`${arch}.`)) return kv;
      const et = kv.raw.readUInt32LE(0), n = Number(kv.raw.readBigUInt64LE(4));
      if (n !== blocks) return kv;
      if (!(et in SCALAR)) throw new Error(`${kv.key}: per-layer array of a type this tool does not copy`);
      const w = SCALAR[et];
      const items = Array.from({ length: n }, (_, i) => kv.raw.subarray(12 + i * w, 12 + (i + 1) * w));
      perLayerKeys.push(kv.key);
      const out = looped(items, start, length);
      return { ...kv, raw: Buffer.concat([u32le(et), u64le(out.length), ...out]) };
    });

    type Out = GgufTensor & { newOffset: number };
    const blockOf = (t: GgufTensor) => /^blk\.(\d+)\.(.+)$/.exec(t.name);
    const rename = (m: RegExpExecArray, b: number) => `blk.${b}.${m[2]}`;
    const out: Out[] = [];
    for (const t of g.tensors) {
      const m = blockOf(t);
      const b = m ? Number(m[1]) : -1;
      out.push({ ...t, name: m && b >= start + length ? rename(m, b + length) : t.name, newOffset: 0 });
    }
    for (const t of g.tensors) {
      const m = blockOf(t);
      if (m && Number(m[1]) >= start && Number(m[1]) < start + length) out.push({ ...t, name: rename(m, Number(m[1]) + length), newOffset: 0 });
    }
    if (new Set(out.map(t => t.name)).size !== out.length) throw new Error('duplicate tensor name in the output');

    const align = g.align;
    let pos = 0;
    const infos = out.map(t => {
      pos = Math.ceil(pos / align) * align;
      t.newOffset = pos;
      pos += t.size;
      return Buffer.concat([pstr(t.name), u32le(t.dims.length), ...t.dims.map(u64le), u32le(t.type), u64le(t.newOffset)]);
    });
    const head = Buffer.concat([Buffer.from('GGUF'), u32le(g.version), u64le(out.length), u64le(kvs.length),
      ...kvs.map(k => Buffer.concat([pstr(k.key), u32le(k.type), k.raw])), ...infos]);
    const data0 = Math.ceil(head.length / align) * align;

    const dfd = openSync(dst, 'wx'); // wx: never overwrite an existing file
    let done = false;
    try {
      let at = 0;
      const put = (b: Buffer) => { writeSync(dfd, b, 0, b.length, at); at += b.length; };
      put(head);
      put(Buffer.alloc(data0 - at));
      const buf = Buffer.alloc(CHUNK);
      for (const t of out) {
        if (data0 + t.newOffset > at) put(Buffer.alloc(data0 + t.newOffset - at));
        for (let left = t.size, from = g.dataStart + t.offset; left > 0;) {
          const got = readSync(sfd, buf, 0, Math.min(CHUNK, left), from);
          if (!got) throw new Error('source file ended early');
          put(buf.subarray(0, got));
          left -= got;
          from += got;
        }
      }
      done = true;
    } finally {
      closeSync(dfd);
      if (!done) unlinkSync(dst);
    }
    return { arch, blocks: blocks + length, tensors: out.length, perLayerKeys };
  } finally {
    closeSync(sfd);
  }
}
