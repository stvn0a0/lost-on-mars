import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { finalTableHtml, readFinal, readResults, tableHtml } from '../results.mjs';

const file = fileURLToPath(new URL('../../docs/results/step2-round1.md', import.meta.url));
const { flights, words } = readResults(file);
const last = readFinal(fileURLToPath(new URL('../../docs/results/final.md', import.meta.url)));

test('the numbers in the text are the ones in the results file', () =>
  assert.deepEqual(words, { fine: '77%', wrong: '1.7%', noticed: '94%', wrongLost: '10%', lostFlights: 'three', back: '50%', auc: '0.97', simple: '0.90', gap: '1.2 m' }));
test('the table shows every flight, the bad ones too', () => {
  const html = tableHtml(flights);
  assert.equal(flights.length, 11);
  assert.match(html, /<td>25<\/td><td>61\.6 m<\/td><td class="bad">67\.9 m<\/td>/);
  assert.match(html, /<td class="bad">95 of 178<\/td>/);
});
test('every blank in the page has a number', () => {
  const page = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
  for (const [, k] of page.matchAll(/\{\{(\w+)\}\}/g)) assert.ok(k in words || k in last.words, k);
});
test('the final test is read from its own file', () => {
  const w = last.words;
  assert.deepEqual([w.finalPlaced, w.finalShown, w.finalNear, w.finalLogNear, w.finalFullNear], ['54', '60', '33 of 54 (61%)', '16 of 54 (30%)', '31 of 54 (57%)']);
  assert.deepEqual([w.finalFine, w.finalWrong, w.finalMatchFine, w.finalMatchWrong], ['28 of 37 (76%)', '3 of 31 (10%)', '9 of 34 (26%)', '0 of 9 (0%)']);
  assert.deepEqual([w.finalNoticed, w.finalClean, w.finalBack], ['80 of 80 (100%)', '47 of 47 (100%)', '29 of 80 (36%)']);
  assert.deepEqual([w.end21, w.log21, w.end28, w.log28], ['108 m', '53 m', '87 m', '68 m']);
});
test('the final table shows all four flights, the bad ends in red', () => {
  const html = finalTableHtml(last.flights);
  assert.equal(last.flights.length, 4);
  assert.match(html, /<td>21<\/td><td>3 of 14<\/td><td>4 of 14<\/td><td>53\.2 m<\/td><td class="bad">107\.9 m<\/td>/);
  assert.match(html, /<td>15<\/td>.*<td>3\.3 m<\/td>/);
});
