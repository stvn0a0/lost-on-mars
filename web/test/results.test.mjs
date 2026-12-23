import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { readResults, tableHtml } from '../results.mjs';

const file = fileURLToPath(new URL('../../docs/results/step2-round1.md', import.meta.url));
const { flights, words } = readResults(file);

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
  for (const [, k] of page.matchAll(/\{\{(\w+)\}\}/g)) assert.ok(k in words, k);
});
