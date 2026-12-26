// Drives the built site in Edge. node test/page.cjs <folder for screenshots>
// Needs playwright-core: set PLAYWRIGHT to its folder.
const { chromium } = require(process.env.PLAYWRIGHT || 'playwright-core');
const fs = require('fs'), http = require('http'), path = require('path');
const dist = path.join(__dirname, '../dist/'), out = process.argv[2];
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.wasm': 'application/wasm', '.json': 'application/json', '.woff2': 'font/woff2' };
let cut = null, failures = 0;
const check = (ok, what, more = '') => { if (!ok) failures++; console.log(ok ? 'ok  ' : 'FAIL', what, more); };
const server = http.createServer((q, r) => {
  const file = path.join(dist, q.url === '/' ? 'index.html' : decodeURIComponent(q.url.split('?')[0]));
  if (!file.startsWith(path.normalize(dist)) || !fs.existsSync(file)) return r.writeHead(404), r.end();
  const body = fs.readFileSync(file);
  r.writeHead(200, { 'content-type': types[path.extname(file)] || 'application/octet-stream', 'content-length': body.length });
  if (cut && q.url.includes(cut)) return r.write(body.subarray(0, 900000), () => setTimeout(() => r.destroy(), 100));
  r.end(body);
});
server.listen(0, '127.0.0.1', async () => {
  const url = `http://127.0.0.1:${server.address().port}/`, only = (process.argv[3] || 'laptop,phone,fail,calm,old,switch,slow').split(',');
  const browser = await chromium.launch({ executablePath: process.env.EDGE || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true });
  const open = async (options = {}, before) => {
    const context = await browser.newContext({ viewport: { width: 1440, height: 860 }, ...options }), p = await context.newPage(), errors = [];
    p.on('pageerror', e => errors.push(String(e)));
    p.on('console', m => m.type() === 'error' && !/favicon|404|ERR_/.test(m.text()) && errors.push(m.text()));
    if (before) await p.addInitScript(before);
    await p.goto(url);
    const photo = async () => +((await p.textContent('#progress')).match(/\d+/) || [0])[0];
    const reach = n => p.waitForFunction(n => +((document.querySelector('#progress').textContent.match(/\d+/) || [0])[0]) >= n, n, { timeout: 90000 });
    const fits = () => p.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
    const shot = name => out && p.screenshot({ path: path.join(out, name + '.png') });
    return { p, errors, photo, reach, fits, shot, close: () => context.close() };
  };
  const parts = {
    async laptop() {
      const { p, errors, photo, reach, fits, shot, close } = await open();
      await reach(12); check(true, 'laptop: plays by itself');
      check(await p.textContent('#lost') === 'No', 'laptop: not lost at the start', await p.textContent('#lost'));
      await reach(45); await shot('laptop');
      const before = parseFloat(await p.textContent('#off-photos'));
      await p.click('#push'); const at = await photo(); await reach(at + 2); await p.waitForTimeout(400);
      check(parseFloat(await p.textContent('#off-photos')) > before + 60, 'laptop: a push moves it', `${before} m, then ${await p.textContent('#off-photos')}`);
      let yes = 0; for (let k = 0; k < 40 && !yes; k++) { yes = (await p.textContent('#lost')).startsWith('Yes') ? await photo() - at : 0; await p.waitForTimeout(150); }
      check(yes > 0 && yes <= 12, 'laptop: notices the push', `after ${yes} photos`); await shot('pushed');
      await p.click('#photos'); const off = await photo(); await reach(off + 6);
      check(await p.textContent('#lost') === 'Not sure' && /logged motion/.test(await p.textContent('#why')), 'laptop: photos off means not sure'); await p.click('#photos');
      await p.click('#flights button[value="26"]'); await p.click('#flights button[value="12"]'); await reach(8);
      check(await p.getAttribute('#flights button[value="12"]', 'aria-pressed') === 'true' && /of 19\d|of 18\d/.test(await p.textContent('#progress')), 'laptop: quick switching ends on the last flight chosen', await p.textContent('#progress'));
      check(/really was/.test(await p.textContent('#real')), 'laptop: hand-marked flight says so');
      await p.click('#flights button[value="10"]'); await reach(2); check(/NASA/.test(await p.textContent('#real')), 'laptop: other flights name NASA’s path');
      await p.click('#flights button[value="12"]'); await reach(8);
      await p.click('#pause'); await p.waitForTimeout(700); const still = await photo(); await p.waitForTimeout(900); check(await photo() === still, 'laptop: pause holds');
      await p.focus('#restart'); await p.keyboard.press('Enter'); await reach(3); check(await photo() < still, 'laptop: restart by keyboard');
      check(await fits(), 'laptop: no sideways scroll'); check(!errors.length, 'laptop: no errors', errors.join(' | '));
      if (out) await p.screenshot({ path: path.join(out, 'laptop-full.png'), fullPage: true });
      await close();
    },
    async phone() {
      const { p, errors, reach, fits, shot, close } = await open({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
      await reach(30); await shot('phone'); check(await fits(), 'phone: no sideways scroll'); check(!errors.length, 'phone: no errors', errors.join(' | '));
      if (out) await p.screenshot({ path: path.join(out, 'phone-full.png'), fullPage: true });
      await close();
    },
    async fail() {
      cut = 'flights/27/photos.bin';
      const { p, errors, reach, shot, close } = await open();
      await p.waitForSelector('#problem:not([hidden])', { timeout: 60000 }); await shot('broken'); check(true, 'broken download: says so');
      cut = null; await p.click('#again'); await reach(5); check(!(await p.isVisible('#problem')), 'broken download: try again works'); check(!errors.length, 'broken download: no errors', errors.join(' | '));
      await close();
    },
    async calm() {
      const { p, photo, reach, close } = await open({ reducedMotion: 'reduce' });
      await p.waitForFunction(() => !document.querySelector('#pause').disabled, null, { timeout: 60000 }); await p.waitForTimeout(1200);
      check(await photo() === 0 && await p.textContent('#pause') === 'Play', 'less motion: waits for Play'); await p.click('#pause'); await reach(3); check(true, 'less motion: Play works'); await close();
    },
    async old() {
      const { p, errors, reach, shot, close } = await open({}, () => { delete window.OffscreenCanvas; });
      await reach(20); check(await p.isVisible('#saved') && await p.isDisabled('#push') && await p.textContent('#lost') === 'No', 'old browser: saved results, buttons off'); await shot('saved'); check(!errors.length, 'old browser: no errors', errors.join(' | ')); await close();
    },
    async switch() {
      // Saved results, and one photo that isn't decoded until another flight was chosen.
      const { p, errors, reach, close } = await open({}, () => {
        delete window.OffscreenCanvas;
        const real = createImageBitmap; let photos = 0;
        window.createImageBitmap = async (...a) => {
          const picture = await real(...a);
          if (a[0].type === 'image/jpeg' && ++photos === 5) await new Promise(ok => { window.late = { picture, ok }; });
          return picture;
        };
      });
      await p.waitForFunction(() => window.late, null, { timeout: 60000 });
      await p.evaluate(() => { document.querySelector('#flights button[value="26"]').click(); window.late.ok(); });
      await reach(8);
      check(await p.getAttribute('#flights button[value="26"]', 'aria-pressed') === 'true', 'switch: the new flight plays');
      check(await p.evaluate(() => window.late.picture.width === 0), 'switch: the late photo is thrown away');
      check(!errors.length, 'switch: no errors', errors.join(' | ')); await close();
    },
    async slow() {
      const { p, reach, close } = await open({}, () => { const W = Worker; window.Worker = class extends W { set onmessage(f) { super.onmessage = e => { if (e.data.type === 'step') e.data.ms = 1500; f(e); }; } }; });
      await p.waitForSelector('#saved:not([hidden])', { timeout: 60000 }); await reach(3); check(/too slow/.test(await p.textContent('#saved')), 'slow device: switches to saved results'); await close();
    },
  };
  for (const name of only) await parts[name]().catch(e => check(false, name, e.message.split('\n')[0]));
  await browser.close(); server.close(); process.exit(failures ? 1 : 0);
});
