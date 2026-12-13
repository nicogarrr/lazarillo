// measure_browser.mjs - ejecuta la INDEX_HTML real (vieja y parcheada) en
// Chrome headless con WebSocket mockeado a 15.15 Hz y mide: fps de rAF,
// coste de updateUI, y lag de suavizado ante saltos de 1 m.
import {readFileSync, writeFileSync, existsSync} from 'fs';
import {execFileSync} from 'child_process';

// Compara contra una copia del sketch ANTERIOR: no esta en el repo. Sin ella,
// se omite con un mensaje claro (antes: stack trace ENOENT).
const OLD = process.env.OLD_TAG_INO || '/tmp/old_tag.ino';
if (!existsSync(OLD)) { console.log(`OMITIDO measure_browser: falta ${OLD} (exporta OLD_TAG_INO=<sketch anterior>)`); process.exit(0); }
const sketchOld = readFileSync(OLD,'utf8');
const sketchNew = readFileSync(process.argv[2] || '../../../firmware/tag/uwb_tag/uwb_tag.ino','utf8');
const htmlOf = s => s.match(/R"rawliteral\(([\s\S]*?)\)rawliteral"/)[1];

const harness = html => html.replace(
  'const socket = new WebSocket(`ws://${window.location.host}/ws`);',
  `const __m = {raf:0, upd:[], steps:[], t0:performance.now()};
   const __raf = window.requestAnimationFrame.bind(window);
   window.requestAnimationFrame = f => { __m.raf++; return __raf(f); };
   const __upd = window.updateUI;
   window.__m = __m;
   class MockWS {
     constructor(){ this.readyState=1; this.listeners={}; setTimeout(()=>this.__feed(),500); }
     addEventListener(t,f){ this.listeners[t]=f; }
     __feed(){
       let i=0; const anchors=[1,2,3,4,5,6].map(id=>({id,dist:300+id,rssi:-60-id,nlos:false}));
       setInterval(()=>{ i++;
         const jump = Math.floor(i/30)%2 ? 2.0 : 5.0; // salta 3 m cada ~2 s
         const data={position:{x:jump,y:3.2,z:1.2},anchors,seq:i,boot_id:1};
         const t=performance.now();
         this.listeners.message({data:JSON.stringify(data)});
         __m.upd.push(performance.now()-t);
         if(i===31) __m.stepT=performance.now(); // inicio del primer salto grande
       },66);
     }
   }
   const socket = new MockWS();`
).replace(/<\/script>\s*<\/body>/, `
  setInterval(()=>{ // detecta convergencia al 5% tras cada salto
    if(window.__m.stepT && !window.__m.stepDone && Math.abs(tagTarget.x-tagPosition.x)<0.05*Math.abs(tagTarget.x||1) && Math.abs(tagTarget.y-tagPosition.y)<3){
      window.__m.stepDone=true; window.__m.steps.push(performance.now()-window.__m.stepT);
    }
  },8);
  setTimeout(()=>{
    const r={raf_fps:(__m.raf/((performance.now()-__m.t0)/1000)).toFixed(1),
      upd_ms_med: __m.upd.sort((a,b)=>a-b)[Math.floor(__m.upd.length/2)].toFixed(2),
      upd_ms_max: __m.upd[__m.upd.length-1].toFixed(2),
      n_msgs: __m.upd.length, steps_ms: __m.steps.map(x=>x.toFixed(0))};
    document.title='RESULT '+JSON.stringify(r);
    document.body.innerHTML='<pre id=R>'+JSON.stringify(r)+'</pre>';
  }, 7000);
</script></body>`);

for (const [name,sk] of [['old',sketchOld],['new',sketchNew]]) {
  writeFileSync(`/tmp/web_${name}.html`, harness(htmlOf(sk)));
  const {spawn} = await import('child_process');
  const port = 9223 + (name==='old'?0:1);
  const chrome = spawn(process.env.CHROME_BIN || 'google-chrome', ['--headless=new','--disable-gpu','--no-sandbox',`--remote-debugging-port=${port}`,'about:blank'], {stdio:'ignore'});
  const sleep = ms => new Promise(r=>setTimeout(r,ms));
  let ok=false;
  for (let i=0;i<40;i++){ try { await (await fetch(`http://127.0.0.1:${port}/json/version`)).json(); ok=true; break; } catch { await sleep(250); } }
  if(!ok){
    console.log(name,'SIN CHROME');
    if(process.env.ALLOW_SKIP_BROWSER==='1'){ console.log('AVISO: medicion omitida por ALLOW_SKIP_BROWSER=1'); continue; }
    console.log('FAIL: Chrome no arranco para',name,'(exporta ALLOW_SKIP_BROWSER=1 solo para omitir)');
    process.exit(2);
  }
  const target = await (await fetch(`http://127.0.0.1:${port}/json/new?${encodeURIComponent('file:///tmp/web_'+name+'.html')}`, {method:'PUT'})).json();
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  let id=0; const pend={};
  const send=(method,params={})=>{ const i2=++id; ws.send(JSON.stringify({id:i2,method,params})); return new Promise(r=>pend[i2]=r); };
  ws.onmessage = e => { const m=JSON.parse(e.data); if(m.id&&pend[m.id]) pend[m.id](m); };
  await new Promise(r=>ws.onopen=r);
  await sleep(9000);
  const r = await send('Runtime.evaluate',{expression:'document.getElementById("R")?document.getElementById("R").textContent:"NO-RESULT"'});
  console.log(name, r.result.result.value);
  chrome.kill();
}
process.exit(0);
