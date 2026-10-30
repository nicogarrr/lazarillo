// test_ui_behavior.mjs - EJECUTA el <script> real de INDEX_HTML (extraido del sketch) en node
// con un DOM minimo. Verifica: sin fix -> el punto no salta a (0,0); fix viejo/invalido ->
// clase 'stale'; ancla sin respuesta -> '--' y circulo oculto. SIMULADO (sin navegador ni hardware).
import fs from 'fs'; import vm from 'vm'; import path from 'path'; import { fileURLToPath } from 'url';
const here = path.dirname(fileURLToPath(import.meta.url));
const sketch = process.argv[2] || path.join(here, '../../../firmware/tag/uwb_tag/uwb_tag.ino');
const src = fs.readFileSync(sketch, 'utf8');
const html = src.match(/R"rawliteral\(([\s\S]*?)\)rawliteral"/)[1];
const script = html.match(/<script>([\s\S]*)<\/script>/)[1];
const els = {};
const mk = (id) => els[id] ||= { id, style: {}, children: [], textContent: '', innerHTML: '', className: '',
  _cls: new Set(), classList: { toggle(c, on) { on ? this._s.add(c) : this._s.delete(c); }, add(c) { this._s.add(c); }, _s: null },
  appendChild(c) { this.children.push(c); }, setAttribute() {}, addEventListener() {},
  get clientWidth() { return 600; }, querySelector(sel) { return (this._q ||= {})[sel] ||= { textContent: '' }; } };
const document = { createElementNS: (ns, t) => { const e = mk("ns" + Math.random()); e.classList._s = new Set(); return e; }, getElementById: (id) => { const e = mk(id); e.classList._s ||= new Set(); return e; },
  createElement: (t) => { const e = mk('el' + Math.random()); e.classList._s = new Set(); return e; }, querySelector: () => mk('q') };
const ctx = { document, window: { location: { host: 'x' }, addEventListener() {} }, console, Math, JSON, Date, setTimeout: () => 0, setInterval: () => 0,
  requestAnimationFrame: () => 0, fetch: () => new Promise(() => {}), WebSocket: class { constructor() { this.readyState = 0; } addEventListener() {} close() {} } };
ctx.window.requestAnimationFrame = ctx.requestAnimationFrame; ctx.WebSocket.OPEN = 1;
vm.createContext(ctx);
try { vm.runInContext(script + '\n;globalThis.__t={updateUI,tagTarget:()=>tagTarget,vizElements:()=>vizElements,anchorListItems:()=>anchorListItems};', ctx); }
catch (e) { console.log('FAIL carga del script:', e.message); process.exit(2); }
const T = ctx.__t; let fails = 0;
const check = (n, ok) => { console.log(`TEST ${n.padEnd(58)} ${ok ? 'PASS' : 'FAIL'}`); if (!ok) fails++; };
const mkData = (o) => Object.assign({ anchors: [1, 2, 3, 4].map(i => ({ id: i, dist: 300, rssi: -80, resp: true, nlos: false })),
  position: { x: 4, y: 2, z: 1 }, fix_valid: true, fix_age_ms: 60, units: { position: 'm', dist: 'cm' } }, o);
ctx.window.currentTagPositionFromESP = null;
const cfgAnchors = [1, 2, 3, 4];
T.updateUI(mkData({})); const t0 = { ...T.tagTarget() };
const apply = (d) => { ctx.window.currentTagPositionFromESP = d.position; ctx.window.currentAnchorsData = d.anchors; T.updateUI(d); };
apply(mkData({}));
const tNormal = { ...T.tagTarget() };
check("posicion normal mueve el objetivo", tNormal.x !== t0.x || tNormal.y !== t0.y);
apply(mkData({ position: { x: null, y: null, z: null }, fix_valid: false, fix_age_ms: null }));
const tNull = { ...T.tagTarget() };
check("sin fix (null): el objetivo NO salta a (0,0)", tNull.x === tNormal.x && tNull.y === tNormal.y);
check("sin fix: texto 'sin fix'", ctx.document.getElementById('tag-position').textContent === 'sin fix');
const tp = T.vizElements().tagPoint;
if (tp) {
  apply(mkData({ fix_valid: false }));
  check("fix_valid=false -> clase stale", tp.classList._s.has('stale'));
  apply(mkData({ fix_age_ms: 5000 }));
  check("fix_age_ms > 500 -> clase stale", tp.classList._s.has('stale'));
  apply(mkData({}));
  check("fix fresco -> sin stale", !tp.classList._s.has('stale'));
} else console.log("(punto del tag no creado en este DOM minimo: checks stale omitidos -> FAIL)"), fails++;
const d = mkData({}); d.anchors[0] = { id: 1, dist: null, rssi: null, resp: false, nlos: false }; apply(d);
const li = T.anchorListItems()[1];
check("ancla sin respuesta: distancia '--'", li && li.querySelector('.anchor-dist').textContent === '--');
const circ = T.vizElements().distanceCircles[1];
check("ancla sin respuesta: circulo oculto (scale 0)", !!circ && /scale\(0\)/.test(circ.style.transform || ''));
check("ancla con respuesta: distancia 3.00", T.anchorListItems()[2].querySelector('.anchor-dist').textContent === '3.00');
console.log('UI BEHAVIOR:', fails ? 'HAY FALLOS' : 'TODO PASS'); process.exit(fails ? 1 : 0);
