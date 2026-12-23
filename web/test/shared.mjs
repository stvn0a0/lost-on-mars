import { build } from 'esbuild';
import { existsSync, readFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';

const web = fileURLToPath(new URL('..', import.meta.url));
export const packed = new URL('../../data/packed/', import.meta.url);
export const havePacked = existsSync(new URL('27/expected.json', packed)) && existsSync(web + 'core.wasm');

export async function loadTs(name) {
  const out = await build({ entryPoints: [web + name], bundle: true, format: 'esm', write: false, target: 'es2022' });
  return import('data:text/javascript;base64,' + Buffer.from(out.outputFiles[0].text).toString('base64'));
}
export const bytes = path => { const b = readFileSync(new URL(path, packed)); return new Uint8Array(b.buffer, b.byteOffset, b.length).slice(); };
export const floats = path => new Float32Array(bytes(path).buffer);
export const json = path => JSON.parse(readFileSync(new URL(path, packed), 'utf8'));

/** A flight ready to fly: the program and its decoded photos. */
export async function open(number) {
  const { Core } = await loadTs('core.ts');
  const meta = json(`${number}/meta.json`), raw = bytes(`${number}/raw.bin`), area = meta.map.w * meta.map.h;
  const module = await WebAssembly.compile(readFileSync(web + 'core.wasm'));
  const core = await Core.load(module, meta, raw.subarray(0, area), bytes(`${number}/net.bin`).buffer);
  return { core, meta, photo: i => raw.subarray(area + i * 307200, area + (i + 1) * 307200) };
}
