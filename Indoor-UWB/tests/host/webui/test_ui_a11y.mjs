// test_ui_a11y.mjs - accesibilidad y movil sobre la UI (contraste por estado, reflow 320 px, vertical/horizontal, etiquetas, teclado, movimiento reducido). SIMULADO.
// (harness copiado de test_ui_scenarios.mjs) recorrido de un cuidador en Chrome headless REAL (tiempo real, CDP) con un
// WebSocket simulado a ~15 Hz: conectando -> en casa (habitacion) -> cambio de habitacion -> sin senal ->
// recuperada -> posible caida -> atendida -> fuera del plano. SIMULADO: sin hardware.
// Uso: [VW=390 VH=844 MOBILE=1] node test_ui_scenarios.mjs [sketch.ino] [prefijo-capturas]
import { readFileSync, writeFileSync, mkdtempSync } from 'fs'; import { spawn } from 'child_process'; import { tmpdir } from 'os'; import path from 'path';
const here = path.dirname(new URL(import.meta.url).pathname);
const sketch = process.argv[2] || path.join(here, '../../../firmware/tag/uwb_tag/uwb_tag.ino'), shots = process.argv[3];
const VW = +(process.env.VW || 1000), VH = +(process.env.VH || 800), MOBILE = process.env.MOBILE === '1';
const html0 = readFileSync(sketch, 'utf8').match(/R"rawliteral\(([\s\S]*?)\)rawliteral"/)[1];
const pre = `<script>
window.WebSocket = class { constructor(){ window.__ws=this; this.readyState=1; this.l={}; } addEventListener(t,f){ this.l[t]=f; } close(){} };
window.WebSocket.OPEN = 1; window.__errs = []; window.addEventListener('error', e => window.__errs.push(String(e.message)));
window.__cur = null; window.__seq = 0;
const A = () => [1,2,3,4,5,6].map(id => ({id, dist: 300+id, rssi: -60-id, resp: true, nlos: false}));
window.feed = (x, y, z, extra) => { window.__cur = x === null ? null : Object.assign({position:{x,y,z}, anchors:A(), boot_id:7, fix_valid:true, fix_age_ms:60, z_clamped:false, units:{position:'m',dist:'cm'}}, extra||{}); };
setInterval(() => { if (window.__cur && window.__ws) { window.__cur.seq = ++window.__seq; try { window.__ws.l.message({data: JSON.stringify(window.__cur)}); } catch(e) { window.__errs.push('send:'+e.message); } } }, 66);
</script>`;
const dir = mkdtempSync(path.join(tmpdir(), 'ui-')); const f = path.join(dir, 'index.html');
writeFileSync(f, html0.replace('<script>', pre + '<script>'));
const port = 9300 + Math.floor(Math.random() * 500);
const chrome = spawn(process.env.CHROME_BIN || 'google-chrome', ['--headless=new', '--disable-gpu', '--no-sandbox', `--remote-debugging-port=${port}`, `--user-data-dir=${dir}/prof`, 'about:blank'], { stdio: 'ignore' });
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
let target; for (let i = 0; i < 50 && !target; i++) { await sleep(200); try { target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === 'page'); } catch {} }
if (!target) { chrome.kill(); console.log('FAIL: Chrome no arranco'); process.exit(2); }
const ws = new WebSocket(target.webSocketDebuggerUrl); await new Promise(r => ws.addEventListener('open', r));
let id = 0; const pend = new Map();
ws.addEventListener('message', (e) => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m.result); pend.delete(m.id); } });
const cdp = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async (expr) => (await cdp('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true })).result.value;
await cdp('Page.enable'); await cdp('Emulation.setDeviceMetricsOverride', { width: VW, height: VH, deviceScaleFactor: MOBILE ? 2 : 1, mobile: MOBILE });
await cdp('Page.navigate', { url: 'file://' + f }); await sleep(800);
const shot = async (name, sel) => { if (!shots) return; await ev(`document.querySelector('${sel || '#banner'}').scrollIntoView({block:'start'})`); await sleep(120);
  const r = await cdp('Page.captureScreenshot', { format: 'png' }); writeFileSync(`${shots}-${name}.png`, Buffer.from(r.data, 'base64')); };
const banner0 = () => ev(`JSON.stringify({cls: document.getElementById('banner').className, st: document.getElementById('b-state').textContent, sub: document.getElementById('b-sub').textContent, title: document.title})`).then(JSON.parse);
let fails = 0; const check = (n, ok, d = '') => { console.log(`TEST ${n.padEnd(60)} ${ok ? 'PASS' : 'FAIL'} ${ok ? '' : d}`); if (!ok) fails++; };
const nav = (v) => ev(`document.querySelector('nav button[data-v=${v}]').click()`);

const CONTR = `(() => {
  const parse = (c) => { const m = c.match(/rgba?\\(([^)]+)\\)/); if (!m) return null; const p = m[1].split(',').map(Number); return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; };
  const lum = (c) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  const over = (top, bot) => ({ r: top.r * top.a + bot.r * (1 - top.a), g: top.g * top.a + bot.g * (1 - top.a), b: top.b * top.a + bot.b * (1 - top.a), a: 1 });
  const bgOf = (el) => { const chain = []; for (let e = el; e; e = e.parentElement) chain.push(e); let bg = { r: 255, g: 255, b: 255, a: 1 };
    for (const e of chain.reverse()) { const c = parse(getComputedStyle(e).backgroundColor); if (c && c.a > 0) bg = over(c, bg); } return bg; };
  const out = []; const els = document.querySelectorAll('body *');
  for (const el of els) {
    const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden' || el.closest('[hidden]')) continue;
    const r = el.getBoundingClientRect(); if (r.width === 0 || r.height === 0) continue;
    const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (!own) continue;
    if (el instanceof SVGElement) continue; // texto SVG en unidades de usuario: se comprueba aparte (rotulos de anclas)
    if (el.closest('.view') && getComputedStyle(el.closest('.view')).display === 'none') continue;
    let fg = parse(el instanceof SVGElement ? cs.fill : cs.color); if (!fg) continue;
    const bgc = el instanceof SVGElement ? bgOf(el.ownerSVGElement) : bgOf(el); fg = over(fg, bgc);
    const L1 = lum(fg), L2 = lum(bgc), ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    out.push({ t: (el.id || el.tagName) + ':' + el.textContent.trim().slice(0, 18), ratio: +ratio.toFixed(2), px: parseFloat(cs.fontSize) });
  } return out; })()`;
const states = [
  ['wait', null, ''],
  ['ok', 'feed(2, 3, 1.1)', ''],
  ['out', 'feed(20, 20, 1.1)', ''],
  ['fall', 'feed(2, 3, 0.1)', ''],
  ['lost', 'feed(null)', ''],
];
await nav('v-set');
await ev(`document.getElementById('s-rooms').value = 'Salón: 0, 0, 5.5, 6.35\\nCocina: 5.5, 0, 10.6, 3.2\\nDormitorio: 5.5, 3.2, 10.6, 6.35'; document.getElementById('s-save').click()`);
await nav('v-now');
const rep = [];
async function contrastNow(tag) {
  for (const v of ['v-now', 'v-home', 'v-set']) { await nav(v); await sleep(80);
    const rows = await ev(CONTR); const bad = rows.filter(r => r.ratio < 4.5); const min = Math.min(...rows.map(r => r.ratio));
    check(`contraste >= 4.5 (${tag}, ${v}, min ${min})`, bad.length === 0, JSON.stringify(bad.slice(0, 4)));
    rep.push([tag, v, min, rows.length]);
  } await nav('v-now'); }
await contrastNow('conectando');
await ev('feed(2, 3, 1.1)'); await sleep(1800); await contrastNow('en casa');
await ev('feed(20, 20, 1.1)'); await sleep(2500); await contrastNow('fuera del plano');
await ev('feed(2, 3, 0.1)'); await sleep(6500); const bf = await ev(`document.getElementById('banner').className`); check('estado caida alcanzado para el test (' + bf + ')', /fall|caida/.test(bf), bf); await contrastNow('caida');
await ev(`(document.querySelector('#banner button')||{click(){}}).click()`);
await ev('feed(null)'); await sleep(5500); await contrastNow('sin senal');
check('rotulos de ancla: blanco sobre #222 >= 4.5', await ev(`(() => { const t = document.querySelector('.anchor-n'), r = document.querySelector('.anchor'); if (!t || !r) return false; const c = (x) => x.match(/\\d+/g).map(Number); const L = (a) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(a[0]) + 0.7152 * f(a[1]) + 0.0722 * f(a[2]); }; const a = L(c(getComputedStyle(t).fill)), b = L(c(getComputedStyle(r).fill)); return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) >= 4.5; })()`));
// no depender solo del color: cada estado tiene texto propio distinto
const texts = new Set(); for (const [n, fe, w] of states) { if (fe) { await ev(fe); } else await ev('feed(null)'); await sleep(n === 'fall' ? 6500 : n === 'lost' ? 5500 : 1800); texts.add(await ev(`document.getElementById('b-state').textContent`)); }
check(`estados distinguibles por texto, no solo color (${[...texts].join(' | ')})`, texts.size >= 4, [...texts].join('|'));
// semantica
check('viewport permite zoom (sin user-scalable=no ni maximum-scale<5)', await ev(`(() => { const c = document.querySelector('meta[name=viewport]').content; return !/user-scalable\\s*=\\s*(no|0)/.test(c) && !/maximum-scale\\s*=\\s*[1-4](\\.|,|$)/.test(c); })()`));
check('html lang definido', (await ev(`document.documentElement.lang`)) === 'es');
check('todos los campos con etiqueta accesible', await ev(`[...document.querySelectorAll('input,textarea,select')].every(e => (e.id && document.querySelector('label[for="'+e.id+'"]')) || e.closest('label') || e.getAttribute('aria-label'))`));
check('banner anuncia cambios (aria-live)', await ev(`document.getElementById('banner').getAttribute('aria-live') !== null`));
check('botones de pestaña con texto y estado aria-current', await ev(`[...document.querySelectorAll('nav button')].every(b => b.textContent.trim() && b.hasAttribute('aria-current'))`));
// teclado: foco visible
await nav('v-now');
await cdp('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 }); await cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
const focusInfo = await ev(`(() => { const b = document.activeElement; const cs = getComputedStyle(b); return { el: b.id || b.tagName, ow: parseFloat(cs.outlineWidth), os: cs.outlineStyle, sh: cs.boxShadow }; })()`);
check('foco de teclado visible en botones (outline o sombra)', (focusInfo.os !== 'none' && focusInfo.ow >= 2) || focusInfo.sh !== 'none', JSON.stringify(focusInfo));
check('texto escala con la preferencia del navegador (html font-size no fijado en px)', await ev(`(() => { const css = [...document.styleSheets].flatMap(s => [...s.cssRules]).filter(r => r.selectorText === 'html' || r.selectorText === ':root' || r.selectorText === 'html, body' ).map(r => r.style.fontSize).filter(Boolean); return !css.some(v => /px$/.test(v)); })()`), 'font-size en px en :root/html');
// movimiento reducido
await cdp('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] }); await ev('feed(2, 3, 0.1)'); await sleep(6500);
const anim = await ev(`document.getAnimations().filter(a => a.playState === 'running' && a.effect && a.effect.getTiming().iterations === Infinity).length`);
check(`movimiento reducido: sin animaciones infinitas (${anim})`, anim === 0, String(anim));
await cdp('Emulation.setEmulatedMedia', { features: [] });
// reflow 320 px, 200 % equivalente y apaisado
async function viewport(w, h, label) { await cdp('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 2, mobile: true }); await sleep(400);
  for (const v of ['v-now', 'v-home', 'v-set']) { await nav(v); await sleep(100);
    const m = await ev(`({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, navh: document.querySelector('nav').getBoundingClientRect().height, bh: document.getElementById('banner').getBoundingClientRect().height })`);
    const off = m.sw > m.cw + 1 ? await ev(`[...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > document.documentElement.clientWidth + 1 && e.getBoundingClientRect().width > 0 && !e.closest('[hidden]') && getComputedStyle(e).display !== 'none').map(e => (e.id || e.tagName + '.' + e.className) + ':' + Math.round(e.getBoundingClientRect().right)).slice(0, 5)`) : [];
    check(`${label} ${v}: sin scroll horizontal (${m.sw}/${m.cw})`, m.sw <= m.cw + 1, JSON.stringify(off));
    if (v === 'v-now') check(`${label}: banner + nav <= 70 % de la altura (${Math.round(m.bh + m.navh)}/${h})`, m.bh + m.navh <= 0.7 * h, JSON.stringify(m)); }
  await nav('v-now'); const small = await ev(`[...document.querySelectorAll('button,input,textarea,nav button')].filter(e => e.getBoundingClientRect().width > 0).filter(e => e.getBoundingClientRect().height < 44).map(e => e.id || e.tagName).slice(0, 5)`);
  check(`${label}: objetivos tactiles >= 44 px`, small.length === 0, JSON.stringify(small)); if (shots) { const r = await cdp('Page.captureScreenshot', { format: 'png' }); writeFileSync(`${shots}-${label}.png`, Buffer.from(r.data, 'base64')); } }
await ev("document.getElementById('b-ack').click(); feed(2, 3, 1.1)"); await sleep(1500);
await viewport(320, 568, 'iPhoneSE-320x568'); await viewport(844, 390, 'apaisado-844x390'); await viewport(195, 700, 'zoom200-equiv-195px');
ws.close(); chrome.kill(); await new Promise(r=>chrome.once('exit',r));
console.log(`A11Y/MOVIL: ${fails ? 'HAY FALLOS (' + fails + ')' : 'TODO PASS'}`); process.exit(fails ? 1 : 0);
