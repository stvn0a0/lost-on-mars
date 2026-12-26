import assert from 'node:assert/strict';
import test from 'node:test';
import { loadTs } from './shared.mjs';

const { Player, savedStep } = await loadTs('state.ts');
const row = (more = {}) => ({ e: 0, n: 0, spread: 1, p: 0.9, answer: 'NO', half: 60, weight: 1, ...more });

test('an answer from the flight before is dropped', () => {
  const p = new Player(), old = p.begin(10);
  assert.equal(p.ask(), 0);
  const now = p.begin(10);
  assert.equal(p.answer(old, 0, row(), 50), false);
  assert.equal(p.rows.length, 0);
  assert.equal(p.ask(), 0);
  assert.equal(p.answer(now, 0, row(), 50), true);
});
test('only one photo at a time, and none while paused', () => {
  const p = new Player(); p.begin(3);
  assert.equal(p.ask(), 0); assert.equal(p.ask(), null);
  p.answer(p.run, 0, row(), 5); p.playing = false;
  assert.equal(p.ask(), null);
  p.playing = true; assert.equal(p.ask(), 1);
});
test('a push during a photo lands after it', () => {
  const p = new Player(); p.begin(5); p.ask();
  assert.equal(p.push(), true); assert.deepEqual(p.pushedAt, [1]);
  p.answer(p.run, 0, row(), 5);
  assert.equal(p.push(), true); assert.deepEqual(p.pushedAt, [1, 1]);
});
test('no push while the last photo is worked on, because nothing comes after it', () => {
  const p = new Player(); p.begin(2); p.ask();
  assert.equal(p.canSteer, true); assert.equal(p.push(), true);
  p.answer(p.run, 0, row(), 5);
  assert.equal(p.canSteer, true);
  p.ask();
  assert.equal(p.canSteer, false); assert.equal(p.push(), false); assert.deepEqual(p.pushedAt, [1]);
});
test('a restart forgets pushes and turns photos on', () => {
  const p = new Player(); p.begin(5); p.push(); p.photosOn = false; p.begin(5);
  assert.deepEqual([p.pushedAt.length, p.photosOn, p.next], [0, true, 0]);
});
test('five slow photos in a row are too slow, a slow wide search is not', () => {
  const p = new Player(); p.begin(50);
  const go = (ms, more) => { const i = p.ask(); p.answer(p.run, i, row(more), ms); };
  for (let i = 0; i < 8; i++) go(1500, { half: 150 });
  assert.equal(p.tooSlow, false);
  for (let i = 0; i < 4; i++) go(1200);
  go(300); assert.equal(p.tooSlow, false);
  for (let i = 0; i < 5; i++) go(1200);
  assert.equal(p.tooSlow, true);
});
test('saved results cannot be steered', () => {
  const p = new Player(); p.mode = 'saved'; p.begin(5);
  assert.equal(p.push(), false); assert.equal(p.canSteer, false);
  assert.equal(savedStep([1, 2, 3, 2]).answer, 'YES');
});
test('nothing more after the last photo', () => {
  const p = new Player(); p.begin(1); p.ask(); p.answer(p.run, 0, row(), 1);
  assert.equal(p.done, true); assert.equal(p.ask(), null); assert.equal(p.push(), false);
});
