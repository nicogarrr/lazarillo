// test_ui_scenarios.mjs - recorrido de un cuidador en Chrome headless REAL (tiempo real, CDP) con un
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
const banner = () => ev(`JSON.stringify({cls: document.getElementById('banner').className, st: document.getElementById('b-state').textContent, sub: document.getElementById('b-sub').textContent, title: document.title})`).then(JSON.parse);
let fails = 0; const check = (n, ok, d = '') => { console.log(`TEST ${n.padEnd(60)} ${ok ? 'PASS' : 'FAIL'} ${ok ? '' : d}`); if (!ok) fails++; };
const nav = (v) => ev(`document.querySelector('nav button[data-v=${v}]').click()`);

let b = await banner(); check('arranque: Conectando (sin datos)', b.cls === 'st-wait' && b.st === 'Conectando', JSON.stringify(b)); await shot('1-conectando');
// ajustes: habitaciones por la propia UI
await nav('v-set');
await ev(`document.getElementById('s-rooms').value = 'Salón: 0, 0, 5.5, 6.35\\nCocina: 5.5, 0, 10.6, 3.2\\nDormitorio: 5.5, 3.2, 10.6, 6.35'; document.getElementById('s-name').value = 'Carmen'; document.getElementById('s-save').click(); document.getElementById('set-msg').textContent`);
check('ajustes: guardar habitaciones', (await ev(`document.getElementById('set-msg').textContent`)) === 'Guardado');
await ev(`document.getElementById('s-rooms').value = 'mal formato'; document.getElementById('s-save').click(); document.getElementById('set-msg').textContent`);
check('ajustes: formato invalido rechazado con mensaje', /formato/.test(await ev(`document.getElementById('set-msg').textContent`)));
await ev(`document.getElementById('s-rooms').value = 'Salón: 0, 0, 5.5, 6.35\\nCocina: 5.5, 0, 10.6, 3.2\\nDormitorio: 5.5, 3.2, 10.6, 6.35'; document.getElementById('s-save').click()`);
await shot('2-ajustes', '#v-set .card'); await nav('v-now');
await ev(`feed(2, 3, 1.1)`); await sleep(700);
b = await banner(); check('con posición pero antes de ROOM_HOLD: Localizando', b.cls === 'st-wait' && b.st === 'Localizando', JSON.stringify(b));
await sleep(1600);
b = await banner(); check('en Salón: Señal actualizada + nombre + habitación', b.cls === 'st-ok' && b.st === 'Señal actualizada' && /Carmen/.test(b.sub) && /Salón/.test(b.sub), JSON.stringify(b)); await shot('3-en-salon');
await ev(`feed(8, 1, 1.1)`); await sleep(700);
b = await banner(); check('cambio de habitación NO instantáneo (histéresis)', /Salón/.test(b.sub), JSON.stringify(b));
await sleep(1600);
b = await banner(); check('tras histéresis: Cocina', b.st === 'Señal actualizada' && /Cocina/.test(b.sub), JSON.stringify(b));
await nav('v-home'); await sleep(200);
const cards = await ev(`JSON.stringify([...document.querySelectorAll('.rc')].map(c => [c.querySelector('h3').textContent, c.classList.contains('occ')]))`);
check('Casa: solo Cocina ocupada', cards === JSON.stringify([['Salón', false], ['Cocina', true], ['Dormitorio', false]]), cards);
check('Casa: historial con "Entra en Cocina"', /Entra en Cocina/.test(await ev(`document.getElementById('log').textContent`))); await shot('4-casa', '#v-home'); await nav('v-now');
await ev(`feed(2, 3, 1.1)`); await sleep(400);
const lat = await ev(`new Promise(res => { feed(8, 3, 1.1); const t0 = performance.now(); const poll = () => { if (Math.abs(8 - tagPosition.x) < 0.3) res(Math.round(performance.now() - t0)); else if (performance.now() - t0 > 3000) res(-1); else requestAnimationFrame(poll); }; poll(); })`);
check(`latencia visible 95 % de un salto de 6 m <= 300 ms (${lat} ms)`, lat > 0 && lat <= 300, String(lat));
await sleep(2000);
await ev(`feed(null)`); await sleep(5500);
b = await banner(); check('sin mensajes >4 s: SIN SEÑAL (amarillo) con última habitación', b.cls === 'st-lost' && b.st === 'Sin señal' && /Cocina/.test(b.sub) && /^Sin señal/.test(b.title), JSON.stringify(b)); await shot('5-sin-senal');
await ev(`feed(8, 1, 1.1, {fix_valid:false, fix_age_ms:null})`); await sleep(1200);
b = await banner(); check('mensajes pero fix inválido: sigue SIN SEÑAL', b.cls === 'st-lost', JSON.stringify(b));
await ev(`feed(8, 1, 1.1)`); await sleep(900);
b = await banner(); check('señal recuperada: vuelve a Señal actualizada', b.cls === 'st-ok', JSON.stringify(b));
check('historial: Sin señal y Señal recuperada', /Sin señal/.test(await ev(`document.getElementById('log').textContent`)) && /Señal recuperada/.test(await ev(`document.getElementById('log').textContent`)));
await ev(`feed(8, 1, 0.2)`); await sleep(2500);
b = await banner(); check('z baja <4 s: aún sin aviso', b.cls === 'st-ok', JSON.stringify(b));
await sleep(2200);
b = await banner(); check('z baja >=4 s: POSIBLE CAÍDA (rojo) con habitación', b.cls === 'st-fall' && b.st === 'Posible caída' && /Cocina/.test(b.sub) && /^CAÍDA/.test(b.title), JSON.stringify(b)); await shot('6-caida');
check('botón "Estoy bien" visible', await ev(`getComputedStyle(document.getElementById('b-ack')).display !== 'none'`));
await ev(`document.getElementById('b-ack').click()`); await sleep(600);
b = await banner(); check('atendida: aviso desaparece y no se repite con z aún baja', b.cls !== 'st-fall', JSON.stringify(b));
await sleep(5000); b = await banner(); check('z sigue baja: no re-alerta tras atender', b.cls !== 'st-fall', JSON.stringify(b));
await ev(`feed(8, 1, 1.1)`); await sleep(1000); await ev(`feed(8, 1, 0.2, {z_clamped:true})`); await sleep(6000);
b = await banner(); check('z retenida (z_clamped) NO dispara caída', b.cls !== 'st-fall', JSON.stringify(b));
await ev(`feed(20, 20, 1.1)`); await sleep(2800);
b = await banner(); check('fuera del plano: Fuera de las habitaciones (azul)', b.cls === 'st-out' && b.st === 'Fuera de las habitaciones', JSON.stringify(b)); await shot('7-fuera');
// Regression: only continuous fresh finite measurements may accumulate low-z dwell.
const guards = await ev(`(() => {
  window.__cur=null; cfg.fallOn=true; cfg.fallSecs=4;
  const base={position:{x:8,y:1,z:0.2},fix_valid:true,fix_age_ms:60,anchors:[]};
  let t=Date.now()+10000; const out=[];
  const send=(d,now)=>onData({...d,boot_id:8,seq:++window.__seq},now);
  for (const bad of [{fix_valid:false},{z_clamped:true},{fix_age_ms:'60'},{position:{x:'8',y:1,z:0.2}},{position:{x:8,y:1,z:Infinity}},{error:'json_overflow'}]) {
    S.fall=false;S.fallAcked=false;S.fallSince=0;S.lastMsg=t-66;
    send(base,t); send({...base,...bad},t+2500); send(base,t+4500);
    out.push(!S.fall && S.fallSince===t+4500); t+=10000;
  }
  S.fall=false;S.fallSince=0;S.lastMsg=t-66;send(base,t);send(base,t+4500);
  out.push(!S.fall && S.fallSince===t+4500);
  const last=S.lastMsg;onData({error:'json_overflow'},t+4600);out.push(S.lastMsg===last);
  onData(null,t+4700);out.push(S.lastMsg===last);
  return out;
})()`);
check('low-z interrupted by invalid/clamped/nonfinite/error/gap resets dwell', guards.every(Boolean), JSON.stringify(guards));
const replayGuards=await ev(`(() => {
  S.fall=false;S.fallAcked=false;S.fallSince=0;
  const t=Date.now()+200000, p={position:{x:8,y:1,z:0.2},anchors:[],fix_valid:true,fix_age_ms:10,seq:100,boot_id:9};
  onData(p,t);onData(p,t+4500);render(t+4500);
  const repeated=!S.fall && S.lastMsg===t && S.lost;
  onData({...p,boot_id:10},t+4600);
  return repeated && S.lastMsg===t+4600;
})()`);
check('same boot/seq never refreshes stale data or triggers fall; new boot accepted', replayGuards);

const r = await ev(`JSON.stringify({sw: document.scrollingElement.scrollWidth, iw: window.innerWidth, errs: window.__errs, fs: parseFloat(getComputedStyle(document.body).fontSize), minBtn: Math.min(...[...document.querySelectorAll('button')].filter(b => b.offsetParent).map(b => b.getBoundingClientRect().height))})`).then(JSON.parse);
check(`sin scroll horizontal (${r.sw} <= ${VW})`, r.sw <= VW && r.iw <= VW);
check('texto base >= 18 px', r.fs >= 18, String(r.fs)); check('botones visibles >= 48 px de alto', r.minBtn >= 48, String(r.minBtn));
check('sin errores JS', r.errs.length === 0, JSON.stringify(r.errs));
ws.close(); chrome.kill(); await new Promise(r=>chrome.once("exit",r));
console.log(`UI SCENARIOS (${VW}x${VH}${MOBILE ? ' movil' : ''}):`, fails ? 'HAY FALLOS' : 'TODO PASS'); process.exit(fails ? 1 : 0);
