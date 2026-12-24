// node build.mjs            the whole site in dist/
// node build.mjs preview    one HTML file with three flights inside, to look at from a folder
import { build } from 'esbuild';
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { finalTableHtml, readFinal, readResults, tableHtml } from './results.mjs';

const web = fileURLToPath(new URL('.', import.meta.url)), dist = web + 'dist/', packed = web + '../data/packed/';
const preview = process.argv[2] === 'preview';
const flights = preview ? [27, 11, 21] : readdirSync(packed).filter(f => existsSync(`${packed}${f}/expected.json`)).map(Number).sort((a, b) => a - b);
const ANSWERS = ['NOT SURE', 'NO', 'YES'];

const { flights: rows, words: first } = readResults(web + '../docs/results/step2-round1.md'), last = readFinal(web + '../docs/results/final.md');
const words = { ...first, ...last.words };
let html = readFileSync(web + 'index.html', 'utf8').replace('<!--TABLE-->', tableHtml(rows)).replace('<!--FINAL-->', finalTableHtml(last.flights));
html = html.replace(/\{\{(\w+)\}\}/g, (_, k) => { if (!(k in words)) throw new Error(`no number called ${k}`); return words[k]; });

const bundle = async name => (await build({ entryPoints: [web + name], bundle: true, minify: true, write: false, target: 'es2022', define: { FLIGHTS: JSON.stringify(flights) } })).outputFiles[0].text;
const [main, worker] = await Promise.all([bundle('main.ts'), bundle('worker.ts')]);
const font = web + 'node_modules/@fontsource-variable/overpass/files/overpass-latin-wght-normal.woff2';
const savedOf = f => JSON.stringify(JSON.parse(readFileSync(`${packed}${f}/expected.json`)).rows.map(r => [+r.e.toFixed(2), +r.n.toFixed(2), +r.spread.toFixed(2), ANSWERS.indexOf(r.answer)]));
const FILES = ['meta.json', 'map.jpg', 'photos.bin', 'net.bin'];

mkdirSync(dist, { recursive: true });
if (!preview) {
  rmSync(dist, { recursive: true });
  for (const f of flights) {
    mkdirSync(`${dist}flights/${f}`, { recursive: true });
    for (const n of FILES) cpSync(`${packed}${f}/${n}`, `${dist}flights/${f}/${n}`);
    writeFileSync(`${dist}flights/${f}/saved.json`, savedOf(f));
  }
  writeFileSync(dist + 'index.html', html);
  writeFileSync(dist + 'main.js', main);
  writeFileSync(dist + 'worker.js', worker);
  cpSync(web + 'style.css', dist + 'style.css');
  cpSync(font, dist + 'overpass.woff2');
  cpSync(web + 'node_modules/@fontsource-variable/overpass/LICENSE', dist + 'overpass-license.txt');
  cpSync(web + 'core.wasm', dist + 'core.wasm');
  cpSync(web + 'pictures', dist + 'pictures', { recursive: true });
  console.log(`site with ${flights.length} flights in dist/`);
} else {
  const b64 = file => readFileSync(file).toString('base64'), files = { 'core.wasm': b64(web + 'core.wasm') };
  for (const f of flights) {
    for (const n of FILES) files[`flights/${f}/${n}`] = b64(`${packed}${f}/${n}`);
    files[`flights/${f}/saved.json`] = Buffer.from(savedOf(f)).toString('base64');
  }
  // Inside one file there's nothing to download, so fetch() reads from the page.
  const fake = 'self.fetch=async u=>{const b=self.FILES[u];return b?new Response(Uint8Array.from(atob(b),c=>c.charCodeAt(0))):new Response(null,{status:404})};';
  const safe = s => s.replaceAll('</script', '<\\/script');
  html = html.replace(/<link rel="preload"[^>]*>\n/, '')
    .replace('<link rel="stylesheet" href="style.css">', () => `<style>${readFileSync(web + 'style.css', 'utf8').replace('url(overpass.woff2)', `url(data:font/woff2;base64,${b64(font)})`)}</style>`)
    .replace(/src="(pictures\/[^"]+)"/g, (_, p) => `src="data:image/webp;base64,${b64(web + p)}"`)
    .replace('<script src="main.js"></script>', () => `<script>self.FILES=${JSON.stringify(files)};${fake}
const W=${safe(JSON.stringify(worker))},Old=self.Worker;self.Worker=class extends Old{constructor(){super(URL.createObjectURL(new Blob(['self.FILES='+JSON.stringify(self.FILES)+';${fake.replaceAll("'", "\\'")}'+W],{type:'text/javascript'})))}};</script><script>${safe(main)}</script>`);
  writeFileSync(dist + 'preview.html', html);
  console.log(`preview.html, ${(html.length / 1e6).toFixed(1)} MB`);
}
