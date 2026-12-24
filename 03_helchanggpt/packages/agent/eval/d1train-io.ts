// Small file and server helpers shared by the d1train commands. Prints and throws ids and counts only, never a sentence or a response body.
import { createHash } from 'node:crypto';
import { createReadStream, existsSync, readFileSync, truncateSync, writeFileSync } from 'node:fs';

// the model file the server really loaded; sends no sentence
export async function modelPath(url: string): Promise<string> {
  const base = url.replace(/\/+$/, '');
  try {
    const res = await fetch(`${base}/props`, { signal: AbortSignal.timeout(10000) });
    const path = (await res.json())?.model_path;
    if (res.ok && typeof path === 'string' && path) return path;
  } catch { /* falls through to the one message */ }
  throw new Error(`${url}/props has no model_path`);
}

export async function sha256File(path: string): Promise<string> {
  const h = createHash('sha256');
  for await (const chunk of createReadStream(path)) h.update(chunk);
  return h.digest('hex');
}

// One JSON object per line. A last line with no trailing newline is a torn append: cut back to the last newline with repair, refused without.
export function readJsonl(file: string, repair: boolean): any[] {
  if (!existsSync(file)) return [];
  let text = readFileSync(file, 'utf8');
  if (text && !text.endsWith('\n')) {
    if (!repair) throw new Error(`${file} ends with a torn line`);
    text = text.slice(0, text.lastIndexOf('\n') + 1);
    truncateSync(file, Buffer.byteLength(text, 'utf8')); // a cut, not a rewrite: a crash here cannot lose the complete rows
    process.stderr.write(`${file}: cut a torn last line\n`);
  }
  let list: any[];
  try { list = text.split('\n').filter(Boolean).map(l => JSON.parse(l)); } catch (e) { if (e instanceof SyntaxError) throw new Error(`${file} is not valid JSONL`); throw e; }
  if (new Set(list.map(a => a.i)).size !== list.length) throw new Error(`${file} has a duplicate i`);
  return list;
}

// repo result files: an existing file throws (flag wx)
export const writeOnce = (path: string, value: unknown): void => writeFileSync(path, JSON.stringify(value, null, 2) + '\n', { flag: 'wx' });
