// The worker without a browser: made-up flights and a made-up program that breaks when told to.
import assert from 'node:assert/strict';
import test from 'node:test';
import { loadTs } from './shared.mjs';

const heard = [], breaks = new Set();
const meta = { origin: [0, 0], sx: 1, sy: 1, heading: 0, camera: [[0]], map: { w: 2, h: 2 }, photos: [{ offset: 0, size: 4 }] };
const memory = new WebAssembly.Memory({ initial: 32 });
const part = name => () => { if (breaks.has(name)) throw new WebAssembly.RuntimeError('unreachable'); return 8; };
const program = { memory, ...Object.fromEntries(['malloc', 'free', 'lm_new', 'lm_step', 'lm_push', 'lm_reset', 'lm_free'].map(n => [n, part(n)])) };

globalThis.self = { postMessage: m => heard.push(m), setTimeout };
globalThis.fetch = async url => new Response(url.endsWith('.json') ? JSON.stringify(meta) : new Uint8Array(4));
globalThis.createImageBitmap = async () => ({ width: 2, height: 2 });
globalThis.OffscreenCanvas = class { getContext() { return { drawImage() {}, getImageData: (x, y, w, h) => ({ data: new Uint8ClampedArray(4 * w * h) }) }; } };
WebAssembly.compile = async () => ({});
WebAssembly.instantiate = async () => ({ exports: program });
await loadTs('worker.ts');

const ask = data => self.onmessage({ data });
async function told(run, type) {
  for (let k = 0; k < 200; k++) {
    const m = heard.find(m => m.run === run && m.type === type);
    if (m) return m;
    await new Promise(ok => setTimeout(ok, 5));
  }
  assert.fail(`run ${run} never said ${type}, only ${JSON.stringify(heard.map(m => [m.run, m.type]))}`);
}

test('a push that breaks is reported, and the next flight still loads', async () => {
  ask({ type: 'load', run: 1, flight: 9 });
  await told(1, 'ready');
  breaks.add('lm_push');
  ask({ type: 'push', run: 1, de: 60, dn: 80 });
  assert.equal((await told(1, 'failed')).why, 'device');
  breaks.clear();
  ask({ type: 'load', run: 2, flight: 10 });
  await told(2, 'ready');
});
