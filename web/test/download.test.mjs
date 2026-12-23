import assert from 'node:assert/strict';
import http from 'node:http';
import test from 'node:test';
import { loadTs } from './shared.mjs';

const { download } = await loadTs('download.ts');
async function serve(answer, use) {
  const server = http.createServer(answer);
  await new Promise(ok => server.listen(0, '127.0.0.1', ok));
  try { await use(`http://127.0.0.1:${server.address().port}/`); } finally { server.closeAllConnections(); server.close(); }
}

test('a download that goes silent gives up', () => serve((q, r) => { r.writeHead(200, { 'content-length': 10 }); r.write('abc'); },
  async url => assert.rejects(download(url, 200))));
test('a slow download that keeps moving is fine, without AbortSignal.timeout', async () => {
  const kept = AbortSignal.timeout;
  delete AbortSignal.timeout;  // older browsers don't have it
  try {
    await serve(async (q, r) => { for (const c of 'abcdef') { r.write(c); await new Promise(ok => setTimeout(ok, 80)); } r.end(); },
      async url => assert.equal(await (await download(url, 250)).text(), 'abcdef'));
  } finally { AbortSignal.timeout = kept; }
});
test('a missing file is an error', () => serve((q, r) => { r.writeHead(404); r.end(); }, async url => assert.rejects(download(url, 200))));
