// test_ui_browser.mjs - Chrome headless REAL (CDP, sin puppeteer) sirviendo
// ui/ por HTTP loopback y cargando el panel a 390x844 (móvil).
// [MEDIDO navegador local] render y layout; datos del fixture [SIMULADO].
// Uso: node test_ui_browser.mjs [salida.png]
import { createServer } from 'http';
import { readFileSync, writeFileSync, mkdtempSync } from 'fs';
import { tmpdir } from 'os';
import path from 'path';
import { spawn } from 'child_process';
import { fileURLToPath } from 'url';

const UI = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../ui');
const png = process.argv[2];
const MIME = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.json': 'application/json' };
const server = createServer((req, res) => {
  const rel = req.url.split('?')[0] === '/' ? '/index.html' : req.url.split('?')[0];
  const f = path.join(UI, path.normalize(rel));
  if (!f.startsWith(UI)) { res.writeHead(403); res.end(); return; }
  let body; try { body = readFileSync(f); } catch { res.writeHead(404); res.end(); return; }
  res.writeHead(200, { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' }); res.end(body);
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const httpPort = server.address().port;

const dir = mkdtempSync(path.join(tmpdir(), 'laz-ui-'));
const port = 9300 + Math.floor(Math.random() * 500);
const chrome = spawn(process.env.CHROME_BIN || 'google-chrome', ['--headless=new', '--disable-gpu', '--no-sandbox', '--window-size=390,844',
  `--remote-debugging-port=${port}`, `--user-data-dir=${dir}/prof`, 'about:blank'], { stdio: 'ignore' });
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
let target;
for (let i = 0; i < 50 && !target; i++) { await sleep(200); try { target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === 'page'); } catch {} }
if (!target) { chrome.kill(); server.close(); console.log('FAIL: Chrome no arrancó'); process.exit(2); }
const ws = new WebSocket(target.webSocketDebuggerUrl); await new Promise(r => ws.addEventListener('open', r));
let id = 0; const pend = new Map(); const exceptions = [];
ws.addEventListener('message', (e) => { const m = JSON.parse(e.data);
  if (m.id && pend.has(m.id)) { pend.get(m.id)(m.result); pend.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') exceptions.push(String(m.params.exceptionDetails.text)); });
const cdp = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
await cdp('Runtime.enable');
await cdp('Page.enable');
await cdp('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
await cdp('Page.navigate', { url: `http://127.0.0.1:${httpPort}/index.html` });
await sleep(3500); // fetch del fixture + render
const expr = `JSON.stringify((() => {
  const b = document.getElementById('provenance-banner');
  const r = b.getBoundingClientRect();
  const cs = getComputedStyle(b);
  const cards = document.querySelectorAll('.tag-card');
  const zonesTxt = document.getElementById('zones').textContent;
  return {
    banner_text: b.textContent,
    banner_visible: r.height > 0 && cs.display !== 'none' && cs.visibility !== 'hidden',
    banner_sticky: cs.position === 'sticky',
    sum_zones: document.getElementById('sum-zones').textContent,
    sum_bridge: document.getElementById('sum-bridge').textContent,
    n_tag_cards: cards.length,
    tag2_txt: cards[1] ? cards[1].textContent : '',
    zones_txt: zonesTxt,
    elder_txt: document.getElementById('eldercare').textContent,
    scrollW: document.scrollingElement.scrollWidth,
    innerW: window.innerWidth
  }; })())`;
const ev = await cdp('Runtime.evaluate', { expression: expr, returnByValue: true });
if (png) { const shot = await cdp('Page.captureScreenshot', { format: 'png' }); writeFileSync(png, Buffer.from(shot.data, 'base64')); }
ws.close(); chrome.kill(); await new Promise(r => chrome.once('exit', r)); server.close();
const R = JSON.parse(ev.result.value);
console.log(JSON.stringify(R, null, 1));
let fails = 0; const check = (n, ok) => { console.log(`TEST ${n.padEnd(52)} ${ok ? 'PASS' : 'FAIL'}`); if (!ok) fails++; };
check('banner de procedencia visible', R.banner_visible === true);
check('banner sticky (siempre arriba)', R.banner_sticky === true);
check('banner declara SIMULACIÓN', /SIMULACI/.test(R.banner_text));
check('390px: sin scroll horizontal', R.scrollW <= R.innerW && R.innerW <= 390);
check('2 tarjetas de tag', R.n_tag_cards === 2);
check('tag 2 marcado SIN DATOS (no quietud)', /SIN DATOS/.test(R.tag2_txt));
check("resumen 'Zonas ocupadas' = 1 (cocina ciega NO cuenta)", R.sum_zones === '1');
check('cocina: ocupación sin confirmar visible', /ocupación sin confirmar/.test(R.zones_txt));
check('aviso eldercare visible (AVISO)', /AVISO/.test(R.elder_txt));
check('sin excepciones JS', exceptions.length === 0);
console.log('UI BROWSER TEST:', fails ? 'HAY FALLOS' : 'TODO PASS'); process.exit(fails ? 1 : 0);
