import type { Meta } from './core.ts';
import { download } from './download.ts';
import { MapView } from './map-view.ts';
import { Player, savedStep } from './state.ts';
import type { Ask, Tell } from './worker.ts';

declare const FLIGHTS: number[];  // filled in by build.mjs
const FIRST = 27, PACE_MS = 260, PUSH_M = 100, STAND_IN = 'flights/';
const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const player = new Player(), view = new MapView($<HTMLCanvasElement>('map'));
const calm = matchMedia('(prefers-reduced-motion: reduce)');
let worker: Worker | null = null, flight = FIRST, meta: Meta | null = null, timer = 0, asked = 0;
let saved: { rows: number[][]; photos: Blob } | null = null;

const send = (m: Ask) => worker?.postMessage(m);
const say = (text: string) => { $('status').textContent = text; };

function startWorker() {
  if (typeof OffscreenCanvas === 'undefined' || typeof WebAssembly === 'undefined') return false;
  try {
    worker = new Worker('worker.js');
    worker.onmessage = ({ data }: MessageEvent<Tell>) => hear(data);
    worker.onerror = () => useSaved('This browser can’t run the matching');
    return true;
  } catch { return false; }
}

function open(number: number) {
  clearTimeout(timer);
  flight = number; meta = null; saved = null;
  const run = player.begin(0);
  view.open(null, null);
  $('problem').hidden = true;
  $('loading').hidden = false;
  document.querySelectorAll<HTMLButtonElement>('#flights button').forEach(b => b.setAttribute('aria-pressed', String(+b.value === number)));
  $('better').hidden = number !== FIRST;
  if (player.mode === 'live') send({ type: 'load', run, flight: number });
  else void loadSaved(run);
  refresh();
}

function ready(m: Meta, map: ImageBitmap) {
  meta = m;
  player.photos = m.photos.length;
  $('loading').hidden = true;
  $('checked').textContent = m.checkedBy === 'corrected path' ? 'Compared with NASA’s path, corrected with positions marked by hand.' : 'Compared with NASA’s path. No positions were marked by hand on this flight.';
  $('real').textContent = m.checkedBy === 'corrected path' ? '✕ is where it really was' : '✕ is where NASA’s path puts it';
  view.open(m, map);
  tick();
}

function hear(m: Tell) {
  if (m.run !== player.run) return;
  if (m.type === 'ready') return ready(m.meta, m.map);
  if (m.type === 'failed') return m.why === 'device' ? useSaved('This device can’t run the matching') : fail();
  if (!player.answer(m.run, m.photo, m.row, m.ms)) return m.picture.close();
  showPhoto(m.picture);
  view.show(player.rows, player.pushedAt, m.flat);
  refresh();
  if (player.tooSlow) return useSaved('This device is too slow to match photos live');
  timer = window.setTimeout(tick, Math.max(0, PACE_MS - (performance.now() - asked)));
}

function tick() {
  clearTimeout(timer);
  const photo = player.ask();
  refresh();
  if (photo === null) return;
  asked = performance.now();
  if (player.mode === 'live') send({ type: 'step', run: player.run, photo, on: player.photosOn });
  else void playSaved(player.run, photo);
}

// ---- saved results, for devices that can't do the math
async function loadSaved(run: number) {
  const at = `${STAND_IN}${flight}/`, get = (f: string) => download(at + f);
  try {
    const [m, map, rows, photos] = await Promise.all([get('meta.json').then(r => r.json()), get('map.jpg').then(r => r.blob()).then(b => createImageBitmap(b)), get('saved.json').then(r => r.json()), get('photos.bin').then(r => r.blob())]);
    if (run !== player.run) return;
    saved = { rows, photos };
    ready(m, map);
  } catch { if (run === player.run) fail(); }
}
async function playSaved(run: number, photo: number) {
  const { rows, photos } = saved!, p = meta!.photos[photo];  // another flight may be chosen while the photo is decoded
  const picture = await createImageBitmap(photos.slice(p.offset, p.offset + p.size, 'image/jpeg')).catch(() => null);
  if (!player.answer(run, photo, savedStep(rows[photo]), 0)) return picture?.close();
  if (picture) showPhoto(picture);
  view.show(player.rows, player.pushedAt, null);
  refresh();
  timer = window.setTimeout(tick, PACE_MS);
}
function useSaved(why: string) {
  worker?.terminate();
  worker = null;
  player.mode = 'saved';
  $('saved').textContent = `${why}, so you’re watching saved results. The first two buttons need the live version.`;
  $('saved').hidden = false;
  open(flight);
}

function fail() {
  clearTimeout(timer);
  player.begin(0);
  $('loading').hidden = true;
  $('problem').hidden = false;
  refresh();
}

function showPhoto(picture: ImageBitmap) {
  const c = $<HTMLCanvasElement>('photo');
  c.getContext('2d')!.drawImage(picture, 0, 0, c.width, c.height);
  picture.close();
}

const WORDS = { NO: 'No', YES: 'Yes, lost', 'NOT SURE': 'Not sure' } as const;
function refresh() {
  const row = player.rows[player.rows.length - 1], p = meta?.photos[player.rows.length - 1];
  const off = (e: number, n: number) => `${Math.hypot(e - p!.trueE, n - p!.trueN).toFixed(1)} m`;
  $('off-log').textContent = p ? off(p.logE, p.logN) : '–';
  $('off-photos').textContent = p && row ? off(row.e, row.n) : '–';
  const answer = row?.answer ?? 'NOT SURE';
  $('lost').textContent = row ? WORDS[answer] : '–';
  $('answer').dataset.answer = row ? answer : '';
  $('why').textContent = !row ? '' : !player.photosOn ? 'No photos to check with, only logged motion.'
    : answer === 'YES' ? (player.mode === 'live' ? 'Recent photos don’t fit the map here, so it searches a wider area.' : 'Recent photos don’t fit the map here.')
      : answer === 'NO' ? 'Recent photos fit the map here.'
        : p!.height < 4 ? 'Too close to the ground to match a photo.' : 'The evidence is mixed.';
  $('progress').textContent = meta && player.photos ? `Photo ${player.rows.length} of ${player.photos}` : '';
  $<HTMLButtonElement>('push').disabled = $<HTMLButtonElement>('photos').disabled = !player.canSteer;
  $('photos').textContent = player.photosOn ? 'Turn photos off' : 'Turn photos on';
  $<HTMLButtonElement>('pause').disabled = $<HTMLButtonElement>('restart').disabled = !meta;
  $('pause').textContent = player.done ? 'Play again' : player.playing ? 'Pause' : 'Play';
}

function restart() {
  if (!meta) return;
  clearTimeout(timer);
  const run = player.begin(meta.photos.length);
  player.playing = true;
  send({ type: 'reset', run });
  view.show([], [], null);
  tick();
}

$('push').onclick = () => {
  if (!player.push()) return;
  const turn = Math.random() * 2 * Math.PI;
  send({ type: 'push', run: player.run, de: PUSH_M * Math.cos(turn), dn: PUSH_M * Math.sin(turn) });
  say('Pushed. The program now believes it’s 100 m away from where it was.');
  if (!player.playing) { player.playing = true; tick(); }
};
$('photos').onclick = () => { player.photosOn = !player.photosOn; say(player.photosOn ? 'Photos on' : 'Photos off'); refresh(); };
$('pause').onclick = () => { if (player.done) return restart(); player.playing = !player.playing; if (player.playing) tick(); else refresh(); };
$('restart').onclick = restart;
$('again').onclick = () => { $('problem').hidden = true; open(flight); };
for (const f of FLIGHTS) {
  const b = document.createElement('button');
  b.type = 'button'; b.value = b.textContent = String(f);
  b.onclick = () => { player.playing = true; open(f); };
  $('flights').append(b);
}
document.addEventListener('visibilitychange', () => { if (document.hidden) clearTimeout(timer); else if (!player.waiting) tick(); });
calm.onchange = () => { view.still = calm.matches; };
view.still = calm.matches;
player.playing = !calm.matches;
if (!startWorker()) { player.mode = 'saved'; useSaved('This browser can’t run the matching'); }
else open(FIRST);
