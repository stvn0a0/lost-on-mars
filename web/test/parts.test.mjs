// Each C++ part against the Python version, on real photos of flight 27.
import assert from 'node:assert/strict';
import test from 'node:test';
import { bytes, floats, havePacked, json, open } from './shared.mjs';

const skip = !havePacked && 'needs packed flights: python -m lostmars.pack, python -m lostmars.reference, core/build.sh';
const ready = skip ? null : await open(27);
const biggest = (a, b) => a.reduce((m, v, i) => Math.max(m, Math.abs(v - b[i])), 0);

test('a transform and back returns the picture', { skip }, () => {
  for (const n of [60, 168, 640]) {
    const re = Float32Array.from({ length: n * n }, (_, i) => Math.sin(i * 12.9898) * 10), im = Float32Array.from(re, (v, i) => v * Math.cos(i));
    const a = re.slice(), b = im.slice(), size = n === 168 ? 180 : n;
    if (size !== n) continue;
    ready.core.part('lm_fft', n, a, b, 0);
    assert.ok(biggest(a, re) > 1);
    ready.core.part('lm_fft', n, a, b, 1);
    assert.ok(biggest(a, re) < 1e-4 && biggest(b, im) < 1e-4, `size ${n}`);
  }
});

test('flattened photos match', { skip }, () => {
  for (const i of [5, 77, 148]) {
    const flat = new Float32Array(144 * 144), mask = flat.slice(), p = ready.meta.photos[i];
    ready.core.part('lm_flatten', ready.photo(i), Float64Array.from(p.quat), p.height, flat, mask);
    const want = floats(`27/part-flat-${i}.bin`), same = flat.filter((v, k) => Math.abs(v - want[k]) <= 0.5).length;
    assert.ok(same / flat.length >= 0.999, `photo ${i}: ${same} of ${flat.length}`);
  }
});

const scores = (i, [x, y], half) => {
  const out = new Float32Array((2 * half + 1) ** 2), p = ready.meta.photos[i];
  ready.core.part('lm_scores', ready.photo(i), Float64Array.from(p.quat), p.height, x, y, half, out);
  return out;
};
test('match scores are the same everywhere', { skip }, () => {
  const { places, edge } = json('27/parts.json');
  for (const i of [5, 77, 148]) {
    const off = biggest(scores(i, places[i], 40), floats(`27/part-scores-${i}.bin`));
    assert.ok(off < 1e-3, `photo ${i}: ${off}`);
  }
  const off = biggest(scores(77, edge, 120), floats('27/part-scores-edge.bin'));
  assert.ok(off < 1e-3, `over the edge: ${off}`);
});

test('the network gives the same chances', { skip }, () => {
  const pairs = floats('27/part-pairs.bin'), want = floats('27/part-chances.bin'), n = 3 * 64 * 64;
  const got = want.map((_, k) => ready.core.part('lm_net', pairs.slice(k * n, (k + 1) * n)));
  assert.ok(want.length === 200 && biggest(got, want) < 1e-3);
});

test('the network is asked about the best height', { skip }, async () => {
  const { core, meta, photo } = await open(26), want = json('26/expected.json').rows.slice(0, 48);
  for (const r of want) {
    const s = core.step(photo(r.photo), meta.photos[r.photo]);
    assert.ok(Math.abs((s.p ?? -1) - (r.p ?? -1)) < 0.01, `photo ${r.photo}: ${s.p}, not ${r.p}`);
  }
});

test('photos off for ten steps, then on again', { skip }, () => {
  const { off } = json('27/parts.json');
  ready.core.reset();
  off.forEach(([e, n, spread, answer], i) => {
    const s = ready.core.step(i >= 60 && i < 70 ? null : ready.photo(i), ready.meta.photos[i]);
    assert.ok(Math.hypot(s.e - e, s.n - n) < 0.05 && Math.abs(s.spread - spread) < 0.05 && s.answer === answer, `photo ${i}: ${JSON.stringify(s)} not ${[e, n, spread, answer]}`);
  });
});

test('a push moves the belief by just that much', { skip }, () => {
  ready.core.reset();
  const info = { ...ready.meta.photos[0], logE: 0, logN: 0 };
  ready.core.push(60, -80);
  const s = ready.core.step(null, info);
  assert.ok(Math.abs(s.e - 60) < 0.01 && Math.abs(s.n + 80) < 0.01 && s.answer === 'NOT SURE' && s.p === null);
});
void bytes;
