// A thin layer over core.wasm. The page and the tests both use it.

export interface PhotoInfo {
  offset: number; size: number; t: number; quat: number[]; height: number;
  logE: number; logN: number; trueE: number; trueN: number;
}
export interface Meta {
  flight: number; checkedBy: string; origin: [number, number]; sx: number; sy: number; heading: number;
  camera: number[][]; map: { w: number; h: number }; photos: PhotoInfo[];
}
export type Answer = 'NO' | 'YES' | 'NOT SURE';
export interface Step {
  e: number; n: number; spread: number; p: number | null; answer: Answer; half: number; weight: number;
}
const ANSWERS: Answer[] = ['NOT SURE', 'NO', 'YES'];
export const PHOTO_W = 640, PHOTO_H = 480;

type Fn = (...args: number[]) => number;

export class Core {
  private constructor(private wasm: Record<string, Fn> & { memory: WebAssembly.Memory }, private handle: number, private buffer: number) {}

  static async load(module: WebAssembly.Module, meta: Meta, map: Uint8Array, weights: ArrayBuffer): Promise<Core> {
    const stub = new Proxy({}, { get: () => () => 0 });  // the few system calls it never makes
    const { exports } = await WebAssembly.instantiate(module, { env: stub, wasi_snapshot_preview1: stub } as WebAssembly.Imports);
    const wasm = exports as unknown as Core['wasm'];
    wasm._initialize?.();
    const put = (bytes: Uint8Array) => {
      const at = wasm.malloc(bytes.length);
      if (!at) throw new Error('not enough memory');
      new Uint8Array(wasm.memory.buffer).set(bytes, at);
      return at;
    };
    const doubles = (v: number[]) => put(new Uint8Array(new Float64Array(v).buffer));
    const count = new DataView(weights).getUint32(0, true);
    const spots = [put(map), doubles([...meta.origin, meta.sx, meta.sy, meta.heading]), doubles(meta.camera.flat()), put(new Uint8Array(weights, 4))];
    const handle = wasm.lm_new(spots[0], meta.map.w, meta.map.h, spots[1], spots[2], spots[3], count);
    spots.forEach(s => wasm.free(s));
    if (!handle) throw new Error('the network file does not fit this version');
    return new Core(wasm, handle, wasm.malloc(PHOTO_W * PHOTO_H + 11 * 8 + 8));
  }

  /** photo: 640 x 480 grey pixels, or null when photos are off. */
  step(photo: Uint8Array | null, info: PhotoInfo): Step {
    const at = Math.ceil(this.buffer / 8) * 8, pixels = at + 11 * 8;
    new Float64Array(this.wasm.memory.buffer, at, 4).set(info.quat);
    if (photo) new Uint8Array(this.wasm.memory.buffer).set(photo, pixels);
    this.wasm.lm_step(this.handle, photo ? pixels : 0, at, info.height, info.logE, info.logN, at + 32);
    const [e, n, spread, p, answer, half, weight] = new Float64Array(this.wasm.memory.buffer, at + 32, 7);
    return { e, n, spread, p: p < 0 ? null : p, answer: ANSWERS[answer], half, weight };
  }

  push(de: number, dn: number): void { this.wasm.lm_push(this.handle, de, dn); }
  reset(): void { this.wasm.lm_reset(this.handle); }
  free(): void { this.wasm.lm_free(this.handle); this.wasm.free(this.buffer); }
  /** A copy that carries on by itself from here. */
  clone(): Core { return new Core(this.wasm, this.wasm.lm_clone(this.handle), this.wasm.malloc(PHOTO_W * PHOTO_H + 11 * 8 + 8)); }

  /** For the tests: call a part of the program with arrays. Arrays are copied in, and back out. */
  part(name: string, ...args: (number | Float32Array | Float64Array | Uint8Array)[]): number {
    const spots = args.map(a => {
      if (typeof a === 'number') return a;
      const at = this.wasm.malloc(a.byteLength);
      new Uint8Array(this.wasm.memory.buffer).set(new Uint8Array(a.buffer, a.byteOffset, a.byteLength), at);
      return at;
    });
    const result = this.wasm[name](...(name === 'lm_fft' ? [] : [this.handle]), ...spots);
    args.forEach((a, k) => {
      if (typeof a === 'number') return;
      new Uint8Array(a.buffer, a.byteOffset, a.byteLength).set(new Uint8Array(this.wasm.memory.buffer, spots[k], a.byteLength));
      this.wasm.free(spots[k]);
    });
    return result;
  }
}
