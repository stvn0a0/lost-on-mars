// The design's pass line: same position within one map pixel, and the same answer, on 99% of photos.
// node test/parity.mjs             every packed flight, three at a time
// WORKERS=6 node test/parity.mjs   more at a time, for when the PC has nothing else to do (about 400 MB each)
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { availableParallelism } from 'node:os';
import { fileURLToPath } from 'node:url';
import { json, open, packed } from './shared.mjs';

const PIXEL_M = 0.25;
if (process.argv[2]) {
  const number = +process.argv[2], { core, meta, photo } = await open(number), want = json(`${number}/expected.json`);
  const total = { photos: 0, place: 0, answer: 0, worst: 0, ms: 0, flown: 0, flownPlace: 0, flownAnswer: 0, chance: 0 }, snapshots = new Map(want.pushes.map(p => [p.at, null]));
  const compare = (s, r) => {
    const off = Math.hypot(s.e - r.e, s.n - r.n);
    total.photos++; total.place += off <= PIXEL_M; total.answer += s.answer === r.answer; total.worst = Math.max(total.worst, off);
    if (r.p === null) return;  // below 4 m there's nothing to match
    total.flown++; total.flownPlace += off <= PIXEL_M; total.flownAnswer += s.answer === r.answer;
    total.chance += Math.abs(s.p - r.p) > 0.01;
  };
  const start = performance.now();
  for (const r of want.rows) {
    if (snapshots.has(r.photo)) snapshots.set(r.photo, core.clone());
    compare(core.step(photo(r.photo), meta.photos[r.photo]), r);
  }
  total.ms = (performance.now() - start) / want.rows.length;
  for (const p of want.pushes) {
    const run = snapshots.get(p.at).clone();
    run.push(p.de, p.dn);
    for (const r of p.rows) compare(run.step(photo(r.photo), meta.photos[r.photo]), r);
    run.free();
  }
  console.log(JSON.stringify({ number, ...total }));
} else {
  const { readdirSync } = await import('node:fs');
  const workers = Number(process.env.WORKERS ?? 3), most = availableParallelism();
  if (!Number.isInteger(workers) || workers < 1 || workers > most) throw new Error(`WORKERS must be a whole number from 1 to ${most}`);
  const flights = readdirSync(packed).filter(f => existsSync(new URL(`${f}/expected.json`, packed))).sort((a, b) => a - b), todo = [...flights], done = [];
  const lines = new Map();
  const show = () => { for (; lines.has(flights[0]); flights.shift()) console.log(lines.get(flights[0])); };  // always in the same order
  const worker = async () => {
    for (let f; (f = todo.shift());) {
      const text = await new Promise((ok, bad) => {
        const p = spawn(process.execPath, [fileURLToPath(import.meta.url), f]); let out = '', err = '';
        p.stdout.on('data', d => out += d); p.stderr.on('data', d => err += d); p.on('close', c => c ? bad(new Error(err)) : ok(out));
      });
      const r = JSON.parse(text); done.push(r);
      lines.set(f, `flight ${r.number}: place ${(100 * r.place / r.photos).toFixed(2)}%, answer ${(100 * r.answer / r.photos).toFixed(2)}% of ${r.photos}, worst ${r.worst.toFixed(2)} m, network off by over 0.01 on ${r.chance}, ${r.ms.toFixed(0)} ms per photo`);
      show();
    }
  };
  await Promise.all(Array.from({ length: workers }, worker));
  const sum = k => done.reduce((a, r) => a + r[k], 0), place = sum('flownPlace') / sum('flown'), answer = sum('flownAnswer') / sum('flown');
  const ok = place >= 0.99 && answer >= 0.99;
  console.log(`all ${sum('photos')} photos, ${sum('flown')} of them above 4 m: place ${(100 * place).toFixed(2)}%, answer ${(100 * answer).toFixed(2)}%: ${ok ? 'pass' : 'FAIL'}`);
  process.exit(ok ? 0 : 1);
}
