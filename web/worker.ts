// Downloads a flight and does the heavy math, so the page itself never freezes.
import { Core, PHOTO_H, PHOTO_W, type Meta, type Step } from './core.ts';

export type Ask =
  | { type: 'load'; run: number; flight: number }
  | { type: 'step'; run: number; photo: number; on: boolean }
  | { type: 'push'; run: number; de: number; dn: number }
  | { type: 'reset'; run: number };
export type Tell =
  | { type: 'ready'; run: number; meta: Meta; map: ImageBitmap }
  | { type: 'step'; run: number; photo: number; row: Step; ms: number; picture: ImageBitmap; flat: ImageData | null }
  | { type: 'failed'; run: number; why: 'download' | 'device' };

const STALL_MS = 20000, SIZE = 144;
const tell = (m: Tell, move: Transferable[] = []) => (self as unknown as Worker).postMessage(m, move);
let flight: { number: number; meta: Meta; core: Core; photos: Stream } | null = null;
let newest = 0;

/** A file that can be used while it is still arriving. */
class Stream {
  private have = 0;
  private error = false;
  private wake: (() => void)[] = [];
  private data: Uint8Array;
  constructor(url: string, size: number, private stop = new AbortController()) {
    this.data = new Uint8Array(size);
    this.read(url).catch(() => { this.error = true; }).finally(() => this.ring());
  }
  private ring() { this.wake.splice(0).forEach(f => f()); }
  private async read(url: string) {
    let timer = 0;
    const patience = () => { clearTimeout(timer); timer = self.setTimeout(() => this.stop.abort(), STALL_MS); };
    patience();
    try {
      const reply = await fetch(url, { signal: this.stop.signal });
      if (!reply.ok || !reply.body) throw new Error(String(reply.status));
      const reader = reply.body.getReader();
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        patience();
        this.data.set(value, this.have);
        this.have += value.length;
        this.ring();
      }
      if (this.have !== this.data.length) throw new Error('cut off');
    } finally { clearTimeout(timer); }
  }
  async part(from: number, size: number): Promise<Uint8Array> {
    while (this.have < from + size) {
      if (this.error) throw new Error('download');
      await new Promise<void>(ok => this.wake.push(ok));
    }
    return this.data.slice(from, from + size);
  }
  cancel() { this.stop.abort(); }
}

async function get(url: string): Promise<Response> {
  const reply = await fetch(url, { signal: AbortSignal.timeout(60000) });
  if (!reply.ok) throw new Error(`${reply.status}`);
  return reply;
}

function grey(picture: ImageBitmap): Uint8Array {
  const g = new OffscreenCanvas(picture.width, picture.height).getContext('2d', { willReadFrequently: true })!;
  g.drawImage(picture, 0, 0);
  const all = g.getImageData(0, 0, picture.width, picture.height).data, out = new Uint8Array(all.length / 4);
  for (let i = 0; i < out.length; i++) out[i] = all[4 * i];
  return out;
}

const plain: ImageBitmapOptions = { colorSpaceConversion: 'none' };

async function load(run: number, number: number) {
  flight?.photos.cancel();
  flight?.core.free();
  flight = null;
  let map: ImageBitmap, meta: Meta, weights: ArrayBuffer, wasm: ArrayBuffer;
  const at = `flights/${number}/`;
  try {
    [meta, map, weights, wasm] = await Promise.all([
      get(at + 'meta.json').then(r => r.json()),
      get(at + 'map.jpg').then(r => r.blob()).then(b => createImageBitmap(b, plain)),
      get(at + 'net.bin').then(r => r.arrayBuffer()),
      get('core.wasm').then(r => r.arrayBuffer()),
    ]);
  } catch { return tell({ type: 'failed', run, why: 'download' }); }
  if (run !== newest) return;
  try {
    const core = await Core.load(await WebAssembly.compile(wasm), meta, grey(map), weights);
    if (run !== newest) return core.free();
    const last = meta.photos[meta.photos.length - 1];
    flight = { number, meta, core, photos: new Stream(at + 'photos.bin', last.offset + last.size) };
  } catch { return tell({ type: 'failed', run, why: 'device' }); }
  tell({ type: 'ready', run, meta, map }, [map]);
}

/** The photo as a flat piece of ground, for drawing on the map. */
function flatPicture(core: Core, pixels: Uint8Array, quat: number[], height: number): ImageData {
  const flat = new Float32Array(SIZE * SIZE), mask = flat.slice();
  core.part('lm_flatten', pixels, Float64Array.from(quat), height, flat, mask);
  let n = 0, sum = 0, squares = 0;
  flat.forEach((v, i) => { if (mask[i]) { n++; sum += v; squares += v * v; } });
  const mean = sum / (n || 1), spread = Math.sqrt(Math.max(squares / (n || 1) - mean * mean, 1));
  const out = new ImageData(SIZE, SIZE);
  flat.forEach((v, i) => {
    const c = 128 + (v - mean) / spread * 52;
    out.data[4 * i] = out.data[4 * i + 1] = out.data[4 * i + 2] = c;
    out.data[4 * i + 3] = mask[i] * 255;
  });
  return out;
}

async function step(run: number, photo: number, on: boolean) {
  const f = flight;
  if (!f || run !== newest) return;
  const info = f.meta.photos[photo];
  let picture: ImageBitmap;
  try {
    const jpeg = await f.photos.part(info.offset, info.size);
    picture = await createImageBitmap(new Blob([jpeg as BlobPart], { type: 'image/jpeg' }), plain);
  } catch { if (run === newest) tell({ type: 'failed', run, why: 'download' }); return; }
  if (run !== newest || f !== flight) return;
  try {
    const start = performance.now(), pixels = grey(picture);
    if (picture.width !== PHOTO_W || picture.height !== PHOTO_H) throw new Error('size');
    const row = f.core.step(on ? pixels : null, info), ms = performance.now() - start;
    const flat = on && info.height >= 2 ? flatPicture(f.core, pixels, info.quat, info.height) : null;
    tell({ type: 'step', run, photo, row, ms, picture, flat }, [picture]);
  } catch { tell({ type: 'failed', run, why: 'device' }); }
}

// One thing at a time, in order: a push sent during a photo waits until that photo is finished.
let line: Promise<unknown> = Promise.resolve();
self.onmessage = ({ data: m }: MessageEvent<Ask>) => {
  if (m.type === 'load' || m.type === 'reset') newest = m.run;
  if (m.type === 'load') flight?.photos.cancel();  // don't wait for photos nobody will see
  line = line.then(async () => {
    if (m.run !== newest) return;
    if (m.type === 'load') await load(m.run, m.flight);
    else if (m.type === 'step') await step(m.run, m.photo, m.on);
    else if (m.type === 'push') flight?.core.push(m.de, m.dn);
    else flight?.core.reset();
  });
};
