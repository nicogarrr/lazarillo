// test_browser.mjs - Chrome headless REAL (tiempo real, via CDP) ejecuta INDEX_HTML del sketch con un WebSocket simulado.
// Mide (tiempo real) la latencia visible del punto del tag ante un salto
// de 3 m (95 %) y comprueba stale / sin fix / ancla sin respuesta. SIMULADO: sin hardware ni red.
// Uso: node test_browser.mjs [sketch.ino] [salida.png]
import { readFileSync, writeFileSync, mkdtempSync } from 'fs'; import { tmpdir } from 'os'; import path from 'path';
const sketch = process.argv[2] || '../../../firmware/tag/uwb_tag/uwb_tag.ino';
const png = process.argv[3];
const html = readFileSync(sketch, 'utf8').match(/R"rawliteral\(([\s\S]*?)\)rawliteral"/)[1];
const pre = `<script>
window.WebSocket = class { constructor(){ window.__ws=this; this.readyState=1; this.l={}; } addEventListener(t,f){ this.l[t]=f; } close(){} };
window.WebSocket.OPEN = 1; window.__errs = []; window.addEventListener('error', e => window.__errs.push(String(e.message)));
</script>`;
const driver = `<pre id="res" style="display:none"></pre><script>
const R = {}; const A = (ids, over) => [1,2,3,4,5,6].map(id => Object.assign({id, dist: 300+id, rssi: -60-id, resp: true, nlos: false}, over && over(id)));
const send = (o) => { try { window.__ws.l.message({data: JSON.stringify(o)}); } catch(e) { window.__errs.push('send:'+e.message); } };
const mk = (x, extra) => Object.assign({position:{x, y:3.2, z:1.2}, anchors: A(), fix_valid:true, fix_age_ms:60, units:{position:'m',dist:'cm'}}, extra||{});
const px = () => tagPosition.x;
setTimeout(() => send(mk(2)), 300);
setTimeout(() => { send(mk(5)); const t0 = performance.now(); const d0 = tagTarget.x - px(); R.jump_px = Math.round(d0);
  (function poll(){ if (Math.abs(tagTarget.x - px()) < 0.05*Math.abs(d0)) R.latency95_ms = Math.round(performance.now()-t0); else if (performance.now()-t0 < 2000) requestAnimationFrame(poll); })(); }, 1500);
setTimeout(() => send(mk(5, {fix_valid:false})), 3000);
setTimeout(() => { R.stale_on_invalid = !!(vizElements.tagPoint && vizElements.tagPoint.classList.contains('stale')); send(mk(5)); }, 3300);
setTimeout(() => { R.stale_after_fresh = !!(vizElements.tagPoint && vizElements.tagPoint.classList.contains('stale')); R.tx_before_null = tagTarget.x; send(mk(0, {position:{x:null,y:null,z:null}, fix_valid:false, fix_age_ms:null})); }, 3800);
setTimeout(() => { R.target_moved_on_null = Math.round(tagTarget.x - R.tx_before_null); R.pos_text = document.getElementById('tag-position').textContent; send(mk(5, {anchors: A(null, id => id===1 ? {resp:false, dist:null, rssi:null} : {})})); }, 4300);
setTimeout(() => { const li = document.querySelector('#anchor-list-item-1 .anchor-dist'); R.anchor1_text = li && li.textContent; const vz = document.getElementById('visualization').getBoundingClientRect(), tp = vizElements.tagPoint.getBoundingClientRect(), vw = document.getElementById('viz-wrap');
  R.innerW = window.innerWidth; R.vizLeft = Math.round(vz.left); R.vizRight = Math.round(vz.right); R.scrollW = document.scrollingElement.scrollWidth;
  R.tagInView = tp.left >= 0 && tp.right <= window.innerWidth; R.errors = window.__errs; document.getElementById('res').textContent = JSON.stringify(R); }, 5500);
</script>`;
const dir = mkdtempSync(path.join(tmpdir(), 'ui-'));
const page = html.replace('<script>', pre + '<script>').replace('</body>', driver + '</body>');
const f = path.join(dir, 'index.html'); writeFileSync(f, page);
// CDP minimo (sin puppeteer): Chrome headless en TIEMPO REAL (rAF a 60 Hz de verdad).
// Arranque determinista: puerto 0 (Chrome elige uno libre y lo publica en
// <perfil>/DevToolsActivePort; sin colisiones entre las dos pasadas de este
// script ni con otros procesos del runner), espera acotada con salida
// anticipada si Chrome muere, stderr capturado para diagnostico y cierre del
// arbol de procesos completo (un kill al lider deja zygotes/crashpad huerf-
// fanos que en CI se veian como "Terminate orphan process").
import { spawn } from 'child_process';
import { openSync, existsSync } from 'fs';
const errFd = openSync(path.join(dir, 'chrome.err'), 'w');
const chrome = spawn(process.env.CHROME_BIN || 'google-chrome', ['--headless=new', '--disable-gpu', '--no-sandbox', '--window-size=700,500',
  '--remote-debugging-port=0', `--user-data-dir=${dir}/prof`, 'about:blank'],
  { stdio: ['ignore', 'ignore', errFd], detached: true });
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
let chromeExit = null;
chrome.on('exit', (code, signal) => { chromeExit = { code, signal }; });
const killTree = () => {
  try { process.kill(-chrome.pid, 'SIGKILL'); } catch { try { chrome.kill('SIGKILL'); } catch {} }
};
const failChrome = (msg) => {
  killTree();
  let tail = '';
  try { tail = readFileSync(path.join(dir, 'chrome.err'), 'utf8').slice(-2000); } catch {}
  console.log(`FAIL: Chrome no arranco (${msg}; exit=${JSON.stringify(chromeExit)})`);
  if (tail.trim()) console.log('--- stderr de Chrome (cola) ---\n' + tail);
  process.exit(2);
};
// DevToolsActivePort aparece cuando el servidor CDP ya escucha; 60 s de
// margen para runners cargados (el presupuesto anterior de 10 s era la
// mitad del fallo intermitente en CI).
const deadline = Date.now() + 60000;
let port = 0;
while (Date.now() < deadline && !port) {
  if (chromeExit) failChrome('proceso terminado antes de abrir CDP');
  const f = path.join(dir, 'prof', 'DevToolsActivePort');
  if (existsSync(f)) {
    const first = readFileSync(f, 'utf8').split('\n')[0].trim();
    if (/^\d+$/.test(first)) port = +first;
  }
  if (!port) await sleep(250);
}
if (!port) failChrome('sin DevToolsActivePort en 60 s');
let target;
while (Date.now() < deadline && !target) {
  if (chromeExit) failChrome('proceso terminado tras abrir CDP');
  try { target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === 'page'); } catch {}
  if (!target) await sleep(200);
}
if (!target) failChrome('CDP sin target pagina en 60 s');
const ws = new WebSocket(target.webSocketDebuggerUrl); await new Promise(r => ws.addEventListener('open', r));
let id = 0; const pend = new Map();
ws.addEventListener('message', (e) => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m.result); pend.delete(m.id); } });
const cdp = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const VW = +(process.env.VW || 700), VH = +(process.env.VH || 500), MOBILE = process.env.MOBILE === '1';
await cdp('Page.enable');
await cdp('Emulation.setDeviceMetricsOverride', { width: VW, height: VH, deviceScaleFactor: MOBILE ? 2 : 1, mobile: MOBILE });
await cdp('Page.navigate', { url: 'file://' + f });
await sleep(7000);
const ev = await cdp('Runtime.evaluate', { expression: "document.getElementById('res').textContent", returnByValue: true });
if (png) { await cdp('Runtime.evaluate', {expression: "document.getElementById('viz-wrap').scrollIntoView({block:'center'})"}); await sleep(100); const shot = await cdp('Page.captureScreenshot', { format: 'png' }); writeFileSync(png, Buffer.from(shot.data, 'base64')); }
ws.close(); killTree(); await Promise.race([new Promise(r => chrome.once('exit', r)), sleep(5000)]);
const txt = ev.result && ev.result.value;
if (!txt) { console.log('FAIL: sin resultado del driver'); process.exit(2); }
const R = JSON.parse(txt);
console.log(JSON.stringify(R));
let fails = 0; const check = (n, ok) => { console.log(`TEST ${n.padEnd(52)} ${ok ? 'PASS' : 'FAIL'}`); if (!ok) fails++; };
check('latencia visible 95% <= 300 ms (salto 3 m)', R.latency95_ms !== undefined && R.latency95_ms <= 300);
check('stale con fix_valid=false', R.stale_on_invalid === true);
check('sin stale con fix fresco', R.stale_after_fresh === false);
check('position null no mueve el objetivo (no salta a 0,0)', R.target_moved_on_null === 0);
check("texto 'sin fix' con position null", R.pos_text === 'sin fix');
check("ancla sin respuesta muestra '--'", R.anchor1_text === '--');
check(`UI cabe en el ancho del dispositivo (${VW}px; innerWidth ${R.innerW}): viz ${R.vizLeft}..${R.vizRight}, scrollW ${R.scrollW}`, R.vizRight <= VW && R.vizLeft >= 0 && R.scrollW <= VW);
check('punto del tag dentro del viewport', R.tagInView === true && R.innerW <= VW);
check('sin errores JS', Array.isArray(R.errors) && R.errors.length === 0);
console.log(`viewport ${VW}x${VH}${MOBILE ? ' movil' : ''}:`, JSON.stringify({vizLeft: R.vizLeft, vizRight: R.vizRight, scrollW: R.scrollW}));
console.log('BROWSER TEST:', fails ? 'HAY FALLOS' : 'TODO PASS'); process.exit(fails ? 1 : 0);
