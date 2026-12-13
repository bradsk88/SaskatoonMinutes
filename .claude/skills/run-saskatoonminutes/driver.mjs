// Headless-Chrome driver for the static site in .scratch/preview.
//
// Serves .scratch/preview itself (no separate server to start or kill),
// launches Playwright's cached Chromium, and talks to it over the
// DevTools protocol with Node's built-in WebSocket -- no npm packages.
//
//   node .claude/skills/run-saskatoonminutes/driver.mjs PAGE [STEP ...]
//
// PAGE is a path under .scratch/preview, e.g. index.html or
// meeting/<id>.html. Steps run in order:
//   size=WxH            viewport (default 1280x900; under 600 wide = phone)
//   scheme=dark|light   colour scheme for the whole run
//   wait=MS             sleep
//   click=SELECTOR      element.click() on the first match
//   eval=JS             print the JSON of an expression (await-able)
//   scroll=bottom|top|SELECTOR
//   wheel=SELECTOR      real mouse-wheel tick (down 300px) over the element's
//                       centre, then prints the page's scrollY
//   hover=SELECTOR      move the real mouse to the element's centre (:hover,
//                       tooltips)
//   shot=NAME           viewport screenshot -> .scratch/preview/shots/NAME.png
//   shot=NAME@SELECTOR  screenshot of one element (2x scale)
//   full=NAME           whole-page screenshot
// After the steps it prints script errors and console errors.

import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { readFile, mkdir, writeFile, rm } from 'node:fs/promises';
import { existsSync, readdirSync } from 'node:fs';
import { join, extname, dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { homedir, tmpdir } from 'node:os';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '../../..');
const SITE = join(ROOT, '.scratch/preview');
const SHOTS = join(SITE, 'shots');
const [page, ...steps] = process.argv.slice(2);
if (!page) { console.error('usage: driver.mjs PAGE [STEP ...]'); process.exit(2); }

function findChrome() {
  if (process.env.CHROME) return process.env.CHROME;
  const base = join(homedir(), '.cache/ms-playwright');
  const dir = existsSync(base) && readdirSync(base).filter(d => /^chromium-\d+$/.test(d)).sort().pop();
  const bin = dir && join(base, dir, 'chrome-linux64/chrome');
  if (!bin || !existsSync(bin)) throw new Error(`no Chromium under ${base}; set CHROME=/path/to/chrome`);
  return bin;
}

const TYPES = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript',
  '.json': 'application/json', '.xml': 'application/xml', '.png': 'image/png', '.svg': 'image/svg+xml' };
const server = createServer(async (req, res) => {
  const p = join(SITE, decodeURIComponent(new URL(req.url, 'http://x').pathname));
  try {
    const body = await readFile(p.endsWith('/') ? join(p, 'index.html') : p);
    res.writeHead(200, { 'content-type': TYPES[extname(p)] || 'application/octet-stream' }).end(body);
  } catch { res.writeHead(404).end('not found'); }
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const port = server.address().port;

const profile = join(tmpdir(), `yxe-cdp-${process.pid}`);
const chrome = spawn(findChrome(), ['--headless=new', '--no-sandbox', '--disable-gpu',
  '--remote-debugging-port=0', `--user-data-dir=${profile}`, 'about:blank'],
  { stdio: ['ignore', 'ignore', 'pipe'] });
const wsUrl = await new Promise((ok, fail) => {
  let buf = '';
  chrome.stderr.on('data', d => { buf += d; const m = buf.match(/ws:\/\/\S+/); if (m) ok(m[0]); });
  chrome.on('exit', c => fail(new Error(`chrome exited ${c}: ${buf}`)));
});
const browserPort = new URL(wsUrl).port;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const targets = await (await fetch(`http://127.0.0.1:${browserPort}/json`)).json();
const ws = new WebSocket(targets.find(t => t.type === 'page').webSocketDebuggerUrl);
await new Promise(r => { ws.onopen = r; });

let seq = 0; const pending = {}; const problems = [];
ws.onmessage = e => {
  const m = JSON.parse(e.data);
  if (m.id && pending[m.id]) { pending[m.id](m); delete pending[m.id]; }
  if (m.method === 'Runtime.exceptionThrown') {
    const d = m.params.exceptionDetails;
    problems.push(`exception: ${d.exception?.description || d.text}`);
  }
  if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error')
    problems.push(`console.error: ${m.params.args.map(a => a.value ?? a.description).join(' ')}`);
  if (m.method === 'Network.loadingFailed' && !m.params.canceled)
    problems.push(`load failed: ${m.params.errorText} (${m.params.requestId})`);
};
const send = (method, params = {}) => new Promise(r => {
  const id = ++seq; pending[id] = r; ws.send(JSON.stringify({ id, method, params }));
});
async function ev(expr) {
  const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.result.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description);
  return r.result.result.value;
}
let [w, h] = [1280, 900];
const viewport = () => send('Emulation.setDeviceMetricsOverride',
  { width: w, height: h, deviceScaleFactor: 1, mobile: w < 600 });
const rectOf = sel => ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)});
  if (!e) throw new Error('no element: ' + ${JSON.stringify(sel)});
  const r = e.getBoundingClientRect();
  return { x: r.x + scrollX, y: r.y + scrollY, width: r.width, height: r.height }; })()`);
async function shot(name, params) {
  await mkdir(SHOTS, { recursive: true });
  const r = await send('Page.captureScreenshot', params);
  const file = join(SHOTS, `${name}.png`);
  await writeFile(file, Buffer.from(r.result.data, 'base64'));
  console.log(`shot ${file}`);
}

try {
  // size= before the first navigation, so the page lays out once.
  for (const s of steps.filter(s => s.startsWith('size='))) [w, h] = s.slice(5).split('x').map(Number);
  await viewport();
  // scheme=dark|light, like size=, applies to the whole run.
  const scheme = steps.find(s => s.startsWith('scheme='));
  if (scheme) await send('Emulation.setEmulatedMedia',
    { features: [{ name: 'prefers-color-scheme', value: scheme.slice(7) }] });
  await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable');
  await send('Page.navigate', { url: `http://127.0.0.1:${port}/${page}` });
  await sleep(2500); // the index renders hundreds of cards after load
  for (const step of steps) {
    const i = step.indexOf('=');
    const [cmd, arg] = [step.slice(0, i), step.slice(i + 1)];
    if (cmd === 'size' || cmd === 'scheme') continue;
    else if (cmd === 'wait') await sleep(Number(arg));
    else if (cmd === 'click') {
      await ev(`(() => { const e = document.querySelector(${JSON.stringify(arg)});
        if (!e) throw new Error('no element: ' + ${JSON.stringify(arg)}); e.click(); })()`);
      await sleep(1000);
    } else if (cmd === 'eval') console.log(JSON.stringify(await ev(arg), null, 1));
    else if (cmd === 'scroll') {
      await ev(arg === 'bottom' ? 'scrollTo(0, document.body.scrollHeight)'
        : arg === 'top' ? 'scrollTo(0, 0)'
        : `document.querySelector(${JSON.stringify(arg)}).scrollIntoView()`);
      await sleep(500);
    } else if (cmd === 'wheel') {
      const r = await ev(`(() => { const e = document.querySelector(${JSON.stringify(arg)});
        if (!e) throw new Error('no element: ' + ${JSON.stringify(arg)});
        const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()`);
      const before = await ev('scrollY');
      await send('Input.dispatchMouseEvent', { type: 'mouseWheel', x: r[0], y: r[1], deltaX: 0, deltaY: 300 });
      await sleep(800);
      console.log(`wheel over ${arg}: page scrollY ${before} -> ${await ev('scrollY')}`);
    } else if (cmd === 'hover') {
      const r = await ev(`(() => { const e = document.querySelector(${JSON.stringify(arg)});
        if (!e) throw new Error('no element: ' + ${JSON.stringify(arg)});
        e.scrollIntoView({ block: 'center' });
        const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()`);
      await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: r[0], y: r[1] });
      await sleep(300);
    } else if (cmd === 'shot') {
      const [name, sel] = arg.split('@');
      await shot(name, sel ? { clip: { ...(await rectOf(sel)), scale: 2 }, captureBeyondViewport: true } : {});
    } else if (cmd === 'full') {
      const { cssContentSize: c } = (await send('Page.getLayoutMetrics')).result;
      await shot(arg, { clip: { x: 0, y: 0, width: c.width, height: c.height, scale: 1 }, captureBeyondViewport: true });
    } else throw new Error(`unknown step: ${step}`);
  }
  console.log(problems.length ? problems.join('\n') : 'no script errors');
} finally {
  ws.close(); chrome.kill(); server.close();
  await sleep(300);
  await rm(profile, { recursive: true, force: true });
}
