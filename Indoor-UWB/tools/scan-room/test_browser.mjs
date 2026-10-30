// Real Chrome smoke test with synthetic PLY only. No actual iPhone scan.
import {spawn} from 'node:child_process';import {writeFileSync,mkdtempSync,rmSync} from 'node:fs';import {tmpdir} from 'node:os';
const dir=mkdtempSync(tmpdir()+'/scan-test-');
const server=spawn('python3',['-m','http.server','8766'],{stdio:'ignore'});
const chrome=spawn('google-chrome',['--headless=new','--no-sandbox','--enable-unsafe-swiftshader','--remote-debugging-port=9437','--user-data-dir='+dir,'http://127.0.0.1:8766'],{stdio:'ignore'});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));let ws;let fails=0;
try{let target;for(let i=0;i<60&&!target;i++){await sleep(100);try{target=(await(await fetch('http://127.0.0.1:9437/json')).json()).find(x=>x.type==='page');}catch{}}
if(!target)throw Error('Chrome startup');ws=new WebSocket(target.webSocketDebuggerUrl);await new Promise(r=>ws.onopen=r);let seq=0;const pending=new Map();ws.onmessage=e=>{const m=JSON.parse(e.data);if(pending.has(m.id)){pending.get(m.id)(m);pending.delete(m.id);}};const cdp=(method,params={})=>new Promise(r=>{const id=++seq;pending.set(id,r);ws.send(JSON.stringify({id,method,params}));});const ev=async expression=>(await cdp('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true})).result.result.value;
await sleep(1800);function check(c,n){console.log(c?'PASS':'FAIL',n);if(!c)fails++;}
check(await ev('window.__scanReady===true'),'demo rendered');
writeFileSync(dir+'/test.ply','ply\nformat ascii 1.0\nelement vertex 3\nproperty float x\nproperty float y\nproperty float z\nend_header\n0 0 0\n1 0 0\n0 1 0\n');
const root=await cdp('DOM.getDocument');const node=await cdp('DOM.querySelector',{nodeId:root.result.root.nodeId,selector:'#file'});const setFile=f=>cdp('DOM.setFileInputFiles',{nodeId:node.result.nodeId,files:[dir+'/'+f]});
await setFile('test.ply');await sleep(400);
check((await ev('document.getElementById("status").textContent')).includes('3 puntos'),'synthetic ASCII PLY loaded');
writeFileSync(dir+'/garbage.ply','esto no es un ply\n1 2 3\n');
await setFile('garbage.ply');await sleep(300);
check((await ev('document.getElementById("status").textContent')).includes('No parece un PLY'),'non-PLY rejected with clear reason');
writeFileSync(dir+'/splat.ply','ply\nformat ascii 1.0\nelement vertex 2\nproperty float x\nproperty float y\nproperty float z\nproperty float f_dc_0\nproperty float opacity\nend_header\n0 0 0 0 0\n1 0 0 0 0\n');
await setFile('splat.ply');await sleep(300);
check((await ev('document.getElementById("status").textContent')).includes('splat'),'Gaussian splat PLY rejected with clear reason');
writeFileSync(dir+'/bigend.ply','ply\nformat binary_big_endian 1.0\nelement vertex 2\nproperty float x\nproperty float y\nproperty float z\nend_header\n');
await setFile('bigend.ply');await sleep(300);
check((await ev('document.getElementById("status").textContent')).includes('big-endian'),'big-endian PLY rejected with clear reason');
check((await ev('document.getElementById("status").textContent')).match(/ERROR/)!==null,'rejections surface as ERROR');
await ev('document.getElementById("demo").click()');await sleep(200);
check((await ev('document.getElementById("status").textContent')).includes('SIMULADO'),'demo recovers after rejections');
await ev('document.getElementById("scale").value=-1;document.getElementById("apply").click()');check((await ev('document.getElementById("status").textContent')).includes('ERROR'),'invalid scale rejected');
await ev('document.getElementById("demo").click(); window.__export=null; URL.createObjectURL=(b)=>{window.__blob=b;return "blob:test"}; HTMLAnchorElement.prototype.click=function(){};document.getElementById("export").click()');
const data=JSON.parse(await ev('window.__blob.text()'));check(data.units==='m'&&data.walls.length===4&&data.label.includes('SUPUESTO'),'wall JSON export');
await ev('document.getElementById("review").click()');
const rev=JSON.parse(await ev('window.__blob.text()'));
check(rev.kind==='scan-room-review'&&!!rev.generated_at&&rev.pending_verifications.length>=4&&rev.label.includes('REVISION'),'review bundle JSON export');
check(rev.walls.role==='MANUAL_SEGMENT_UNCONFIRMED'&&rev.anchors==='PENDIENTE: sin anclas registradas','review bundle honest pending states');
check((await ev('document.getElementById("status").textContent')).includes('Revisión exportada'),'review export status');
check(await ev('!!document.querySelector("details")'),'collapsible sections present');
}catch(e){console.error(e);fails++;}finally{ws?.close();chrome.kill();server.kill();await Promise.all([new Promise(r=>chrome.once('exit',r)),new Promise(r=>server.once('exit',r))]);let removed=false;for(let i=0;i<20&&!removed;i++){try{rmSync(dir,{recursive:true,force:true});removed=true;}catch{await sleep(500);}}if(!removed)console.warn('AVISO cleanup pending '+dir);}process.exit(fails?1:0);
