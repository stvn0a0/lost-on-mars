import test from 'node:test';
import assert from 'node:assert/strict';
import marker from '../marker/marker.js';

const { toMeters, nextOpen, tooSlow, exportText, snap } = marker;

test('no drag gives the shown starting point', () =>
  assert.deepEqual(toMeters({ e0: 12, n0: -7, sx: 0.237, sy: 0.25 }, { x: 0, y: 0 }), { e: 12, n: -7 }));

test('drag right and down is east and south', () => {
  const m = toMeters({ e0: 0, n0: 0, sx: 0.237, sy: 0.25 }, { x: 100, y: 40 });
  assert.ok(Math.abs(m.e - 23.7) < 1e-9 && Math.abs(m.n + 10) < 1e-9);
});

test('reopening continues at the first unmarked photo', () =>
  assert.equal(nextOpen([{ id: 'a' }, { id: 'b' }, { id: 'c' }], { a: {}, b: {} }), 2));

test('nothing left to mark', () => assert.equal(nextOpen([{ id: 'a' }], { a: {} }), -1));

test('says when marking is slower than planned, once 10 are done', () => {
  const marks = (n, s) => Object.fromEntries(Array.from({ length: n }, (_, i) => [i, { seconds: s }]));
  assert.equal(tooSlow(marks(9, 400)), false);
  assert.equal(tooSlow(marks(10, 149)), false);
  assert.equal(tooSlow(marks(10, 151)), true);
});

test('export keeps photo order and only finished marks', () => {
  const out = JSON.parse(exportText([{ id: 'a' }, { id: 'b' }, { id: 'c' }], {
    c: { e: 1, n: 2, yaw: 0, status: 'ok', seconds: 5 },
    a: { e: null, n: null, yaw: 0, status: 'cant_tell', seconds: 9 },
  }));
  assert.deepEqual(out.map(m => [m.id, m.status]), [['a', 'cant_tell'], ['c', 'ok']]);
});

test('two clicks put the same landmark on top of itself', () => {
  assert.deepEqual(snap({ x: 100, y: 40 }, { x: 30, y: -10 }, 0), { x: 70, y: 50 });
});

test('two clicks also work when the strip is turned', () => {
  const d = snap({ x: 0, y: 0 }, { x: 10, y: 0 }, 90);  // turned clockwise, a point to the right ends up below
  assert.ok(Math.abs(d.x) < 1e-9 && Math.abs(d.y + 10) < 1e-9);
});
