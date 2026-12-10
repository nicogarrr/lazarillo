import * as T from 'three';
import {scaleFromBaseline,anchor,checkedAnchors,quality} from './registration.mjs';
import {parsePlyHeader} from './ply_header.mjs';
import {PLYLoader} from './vendor/PLYLoader.js';
import {CASA} from './casa_tipo.mjs';
import {buildWallPoints,buildSegments} from './casa_geo.mjs';
import {OrbitControls} from './vendor/OrbitControls.js';
const el=document.getElementById('view'), status=document.getElementById('status');
const scene=new T.Scene();scene.background=new T.Color('#101820');
const camera=new T.PerspectiveCamera(50,1,.01,1000);camera.position.set(10,10,12);
const renderer=new T.WebGLRenderer({antialias:true});el.append(renderer.domElement);
const controls=new OrbitControls(camera,renderer.domElement);controls.target.set(3,0,2);
scene.add(new T.GridHelper(20,20,0x5d8698,0x27404d));
const group=new T.Group();scene.add(group);const lines=new T.Group();scene.add(lines);
let topView=false;let mode='wall',registered=[],baselinePoint=null;const anchorVisuals=new T.Group();scene.add(anchorVisuals);
let raw=null,cloud=null,segments=[],pending=null,marking=false,source='SIMULADO demo';
const anchors=[[0,0],[6,0],[6,4],[0,4]],tag=[2,2];
// Marcadores de la demo sintética y de la casa tipo, en grupos conmutables.
const demoMarkers=new T.Group();scene.add(demoMarkers);
const casaGroup=new T.Group();casaGroup.visible=false;scene.add(casaGroup);
for(const [x,z] of anchors){const m=new T.Mesh(new T.SphereGeometry(.1),new T.MeshBasicMaterial({color:0x65baff}));m.position.set(x,.2,z);demoMarkers.add(m);}
const tm=new T.Mesh(new T.SphereGeometry(.13),new T.MeshBasicMaterial({color:0xffcf64}));tm.position.set(...[tag[0],.2,tag[1]]);demoMarkers.add(tm);
function draw(){for(const c of [...lines.children]){lines.remove(c);c.geometry.dispose();c.material.dispose();}for(const [a,b] of segments){const g=new T.BufferGeometry().setFromPoints([new T.Vector3(a[0],.03,a[1]),new T.Vector3(b[0],.03,b[1])]);lines.add(new T.Line(g,new T.LineBasicMaterial({color:0x88efbb})));}status.textContent=`${source}\n${raw?.length||0} puntos · ${segments.length} ${casaGroup.visible?'segmentos de tipología (solo visual)':'segmentos manuales'}\n${marking?'Toca/clic corto para marcar; arrastrar mueve la vista, no marca.':'Vista libre. Giro/zoom con ratón o gestos.'}`;}
function apply(){const s=Number(document.getElementById('scale').value);if(!Number.isFinite(s)||s<=0)throw Error('Escala positiva requerida');const floor=Number(document.getElementById('floor').value);if(!Number.isFinite(floor))throw Error('Suelo finito requerido');const zup=document.getElementById('up').value==='Z';const top=Number(document.getElementById('clip').value);if(!Number.isFinite(top)||top<=0)throw Error('Altura positiva requerida');if(!raw||!raw.length)throw Error('Carga un PLY local o pulsa Demo sintética antes de aplicar ejes/escala');const values=[];for(const p of raw){const v=zup?[p[0]*s,(p[2]-floor)*s,-p[1]*s]:[p[0]*s,(p[1]-floor)*s,p[2]*s];if(v[1]<=top)values.push(...v);}if(!values.length)throw Error('Recorte sin puntos dentro de la altura visible');const arr=new Float32Array(values);const g=new T.BufferGeometry();g.setAttribute('position',new T.BufferAttribute(arr,3));g.computeBoundingSphere();const b=g.boundingSphere;if(!Number.isFinite(b.radius))throw Error('Coordenadas no finitas tras la transformación');if(b.radius>500){g.dispose();throw Error('Escala fuera de alcance de sala');}
let warn='';const span=2*b.radius;if(span<0.5)warn=`\nAviso: extensión muy pequeña (${span.toFixed(2)} m). ¿Unidades correctas? Confirma una distancia conocida.`;else if(span>60)warn=`\nAviso: extensión de ${span.toFixed(0)} m, grande para una sala/pista. Confirma metros/unidad con una distancia conocida.`;
topView=false;camera.up.set(0,1,0);controls.enableRotate=!marking;if(cloud){group.remove(cloud);cloud.geometry.dispose();cloud.material.dispose();}cloud=new T.Points(g,new T.PointsMaterial({size:.025,color:0xb5c8d8}));group.add(cloud);controls.target.copy(b.center);camera.position.copy(b.center).add(new T.Vector3(1,1,1).multiplyScalar(Math.max(3,b.radius*1.5)));segments=[];pending=null;registered=[];while(anchorVisuals.children.length){const o=anchorVisuals.children[0];anchorVisuals.remove(o);o.geometry.dispose();o.material.dispose();}document.getElementById('registered').textContent='Sin anclas registradas';draw();if(warn)status.textContent+=warn;}
function demo(){casaGroup.visible=false;demoMarkers.visible=true;setCasaMode(false);raw=[];for(let x=0;x<=6;x+=.12)for(let h=0;h<2.6;h+=.12){raw.push([x,h,0],[x,h,4]);}for(let z=0;z<=4;z+=.12)for(let h=0;h<2.6;h+=.12){raw.push([0,h,z],[6,h,z]);}source='SIMULADO: sala sintética 6 × 4 m';document.getElementById('up').value='Y';document.getElementById('scale').value=1;document.getElementById('floor').value=0;apply();segments=[[[0,0],[6,0]],[[6,0],[6,4]],[[6,4],[0,4]],[[0,4],[0,0]]];draw();}
// Casa tipo: tipología española CC0 del túnel de viento (es_t3_88). La
// geometría del plano (muros, puertas, zonas) viene del layout del repo;
// las anclas son la colocación de DISEÑO del túnel, no posiciones medidas;
// no hay ninguna medición real detrás de esta escena.
// Modo casa tipo: SOLO VISUAL (recomendación de la reauditoría de PR #232).
// La tipología es geometría sintética CC0 sin mediciones detrás: no tiene
// sentido calibrarla, escalarla ni marcarla. Se bloquean esos controles y la
// procedencia vive en una placa fija (#casaLabel), fuera de los mensajes de
// estado, para que ningún aviso la pise.
const casaLockIds=['up','scale','floor','clip','apply','known','baseline','anchorid','height','anchor','exportanchors','quality','walls','undo'];
function setCasaMode(on){
  for(const id of casaLockIds){const el=document.getElementById(id);if(el)el.disabled=on;}
  const label=document.getElementById('casaLabel');
  if(on){label.textContent=`TIPOLOGÍA CC0 ${CASA.id} · NO una vivienda real · Solo visual: escala, calibración y marcado desactivados.`;label.style.display='block';marking=false;controls.enableRotate=true;pending=null;}
  else label.style.display='none';
}
// Capas de la casa tipo (zonas, anclas de diseño, tag) siempre en
// coordenadas originales del layout: en modo solo-visual no hay transformación.
function renderCasaLayers(){
  for(const c of [...casaGroup.children]){casaGroup.remove(c);c.geometry?.dispose();c.material?.dispose();}
  const colores={living:0x2e6f9e,bedroom:0x3a7a5e,kitchen:0x9e7a2e,bathroom:0x7a3a8e,hall:0x5d6d75};
  for(const z of CASA.zones){
    const shape=new T.Shape(z.polygon.map(p=>new T.Vector2(p[0],p[1])));
    const m=new T.Mesh(new T.ShapeGeometry(shape),new T.MeshBasicMaterial({color:colores[z.kind]||0x556066,transparent:true,opacity:.22,side:T.DoubleSide,depthWrite:false}));
    m.rotation.x=Math.PI/2;m.position.y=.015;casaGroup.add(m);
  }
  for(const a of CASA.anchors){
    const m=new T.Mesh(new T.SphereGeometry(.14),new T.MeshBasicMaterial({color:0x65baff}));
    m.position.set(a.pos[0],a.pos[2],a.pos[1]);casaGroup.add(m);
  }
  const entrada=CASA.doors.find(d=>d.id==='entrance')||CASA.doors[0];
  const t=new T.Mesh(new T.SphereGeometry(.13),new T.MeshBasicMaterial({color:0xffcf64}));
  t.position.set(entrada.at[0],.25,entrada.at[1]);casaGroup.add(t);
}
function casaTipo(){
  raw=buildWallPoints(CASA);
  source=`TIPOLOGÍA CC0 ${CASA.id} (${CASA.area_m2} m²): piso español del túnel, NO una vivienda real · ${CASA.anchors.length} anclas de DISEÑO · mediciones simuladas`;
  document.getElementById('up').value='Y';document.getElementById('scale').value=1;document.getElementById('floor').value=0;document.getElementById('clip').value=3;
  apply();
  segments=buildSegments(CASA);  // planta con huecos de puerta recortados
  renderCasaLayers();
  demoMarkers.visible=false;casaGroup.visible=true;
  setCasaMode(true);
  draw();
}
window.__casaVisible=()=>casaGroup.visible;
document.getElementById('casa').onclick=casaTipo;
document.getElementById('file').onchange=async e=>{try{const f=e.target.files[0];if(!f)return;if(f.size>30*1024*1024)throw Error('Máximo 30 MB');
const info=parsePlyHeader(await f.slice(0,65536).text());if(info.vertices>500000)throw Error(`Demasiados vértices (${info.vertices}); máximo 500000`);
let g;try{g=new PLYLoader().parse(await f.arrayBuffer());}catch(err){throw Error('PLY no legible por el visor ('+info.format+'): '+err.message);}
const p=g.getAttribute('position');if(!p||!p.count||p.count>500000)throw Error('Requiere 1..500000 puntos');raw=[];for(let i=0;i<p.count;i++){const v=[p.getX(i),p.getY(i),p.getZ(i)];if(!v.every(Number.isFinite))throw Error('Coordenada no finita');raw.push(v);}g.dispose();source='ARCHIVO LOCAL: '+f.name+' ('+info.format+')';casaGroup.visible=false;demoMarkers.visible=true;setCasaMode(false);apply();}catch(e){status.textContent='ERROR: '+e.message;}};
document.getElementById('apply').onclick=()=>{try{if(casaGroup.visible){status.textContent='Tipología solo visual: ejes/escala no aplicables en este modo. Carga un PLY o pulsa Demo sintética para calibrar.';return;}apply();}catch(e){status.textContent='ERROR: '+e.message;}};
document.getElementById('demo').onclick=demo;
document.getElementById('walls').onclick=()=>{mode='wall';marking=!marking;controls.enableRotate=!marking;pending=null;draw();};
document.getElementById('undo').onclick=()=>{if(casaGroup.visible)return;pending=null;segments.pop();draw();};
// Marcado por toque/clic corto. Un arrastre (rotar o desplazar la vista) no marca:
// se ignora si el puntero se movió >10 px o la pulsación duró >800 ms.
let downAt=null;
renderer.domElement.addEventListener('pointerdown',e=>{downAt={x:e.clientX,y:e.clientY,t:performance.now()};});
renderer.domElement.addEventListener('pointerup',e=>{if(!marking||!downAt)return;const moved=Math.hypot(e.clientX-downAt.x,e.clientY-downAt.y),dt=performance.now()-downAt.t;downAt=null;if(moved>10||dt>800)return;pick(e);});
function pick(e){const r=renderer.domElement.getBoundingClientRect(),ray=new T.Raycaster();ray.setFromCamera(new T.Vector2((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1),camera);const p=ray.ray.intersectPlane(new T.Plane(new T.Vector3(0,1,0),0),new T.Vector3());if(!p)return;const a=[+p.x.toFixed(3),+p.z.toFixed(3)];if(mode==='anchor'){try{const item=anchor(Number(document.getElementById('anchorid').value),a,Number(document.getElementById('height').value));registered=registered.filter(v=>v.id!==item.id);registered.push(item);while(anchorVisuals.children.length){const o=anchorVisuals.children[0];anchorVisuals.remove(o);o.geometry.dispose();o.material.dispose();}for(const v of registered){const dot=new T.Mesh(new T.SphereGeometry(.12),new T.MeshBasicMaterial({color:0xffab69}));dot.position.set(v.x,v.z,v.y);anchorVisuals.add(dot);}document.getElementById('registered').textContent=registered.map(v=>`A${v.id}: (${v.x.toFixed(2)}, ${v.y.toFixed(2)}, ${v.z.toFixed(2)}) m`).join(' · ');status.textContent='Ancla marcada manualmente. Altura y centro de antena por comprobar.';}catch(err){status.textContent=err.message;}return;}
if(mode==='baseline'){if(!baselinePoint){baselinePoint=a;status.textContent='Referencia: marca el segundo punto.';}else{try{const newScale=scaleFromBaseline(baselinePoint,a,Number(document.getElementById('known').value),Number(document.getElementById('scale').value));document.getElementById('scale').value=newScale;baselinePoint=null;apply();status.textContent='Escala ajustada con distancia declarada. Anclas/paredes previas borradas. Contrasta otra distancia independiente.';}catch(err){status.textContent=err.message;}}return;}
if(pending){if(Math.hypot(a[0]-pending[0],a[1]-pending[1])<.05)return;segments.push([pending,a]);pending=null;draw();}else{pending=a;status.textContent='Primer extremo marcado; elige el segundo.';}}
function download(name,data){const u=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
function wallRole(){if(casaGroup.visible)return 'SYNTHETIC_LAYOUT_NOT_RF_WALL';return source.includes('pista rectangular')?'COURT_BOUNDARY_NOT_RF_WALL':'MANUAL_SEGMENT_UNCONFIRMED';}
function transformState(){return {up:document.getElementById('up').value,meters_per_unit:Number(document.getElementById('scale').value),floor_input:Number(document.getElementById('floor').value),visible_height:Number(document.getElementById('clip').value)};}
document.getElementById('export').onclick=()=>{if(casaGroup.visible){download('casa-tipo-walls.json',{version:1,units:'m',geometry_role:wallRole(),frame:'viewer X,Z -> simulator x,y; vertical Y',label:`SINTÉTICA: tipología CC0 ${CASA.id} del túnel de viento; NO una vivienda real; solo visual, no material RF`,source,transform:{note:'sin transformación: geometría original del layout, en metros',scale:1,floor:0,up:'Y'},walls:buildSegments(CASA),anchors_design:CASA.anchors.map(a=>({id:a.id,pos:a.pos,mount:a.mount,role:'DESIGN_NOT_MEASURED'}))});status.textContent='Exportada como SINTÉTICA (tipología CC0, no vivienda real, geometría original sin transformar). Anclas de diseño en clave aparte (anchors_design), no medidas.';return;}download('room-walls.json',{version:1,units:'m',geometry_role:wallRole(),frame:'viewer X,Z -> simulator x,y; vertical Y',label:'SIMULADO/SUPUESTO: paredes manuales; no material RF',source,transform:transformState(),walls:segments,anchors_demo:anchors,tag_demo:tag});};
// Exportación de revisión: un solo JSON con todo lo marcado, su procedencia y la
// lista de verificaciones pendientes. SOLO revisión humana; no alimenta firmware.
document.getElementById('review').onclick=()=>{try{const now=new Date();const stamp=now.toISOString().replace(/[:T]/g,'-').slice(0,16);download('scan-review-'+stamp+'.json',{version:1,kind:'scan-room-review',generated_at:now.toISOString(),label:'SOLO REVISION HUMANA: prototipo local, entradas MANUALES/SIMULADAS. No es levantamiento topográfico, no valida RF, no alimenta firmware ni MQTT.',tool:'lazarillo Indoor-UWB/tools/scan-room (prototipo local sin backend)',source,transform:transformState(),points_loaded:raw?.length||0,walls:{role:wallRole(),segments},anchors:registered.length?{evidence:'MANUAL_INPUT_UNVERIFIED',points:[...registered].sort((a,b)=>a.id-b.id)}:'PENDIENTE: sin anclas registradas',geometry_quality:registered.length===6?quality(registered):'PENDIENTE: requiere 6 anclas registradas',pending_verifications:['Confirmar la escala con una distancia conocida independiente','Validar el registro con un punto de control independiente','Medir físicamente las alturas de centro de antena','Escanear el espacio real para validar ejes, escala, huecos y deriva','Nada de este JSON entra en firmware, simulador ni MQTT sin revisión']});status.textContent='Revisión exportada (JSON local). Para revisión humana; no cambia firmware.';}catch(e){status.textContent=e.message;};};
new ResizeObserver(()=>{renderer.setSize(el.clientWidth,el.clientHeight);camera.aspect=el.clientWidth/el.clientHeight;camera.updateProjectionMatrix();}).observe(el);
renderer.setAnimationLoop(()=>{controls.update();renderer.render(scene,camera);});demo();window.__scanReady=true;

function selectMode(m){if(casaGroup.visible){status.textContent='Tipología solo visual: marcado y calibración desactivados en este modo. Carga un PLY o pulsa Demo sintética para marcar.';return;}mode=m;marking=true;controls.enableRotate=false;pending=null;baselinePoint=null;status.textContent=m==='anchor'?'Clic/toque corto en la proyección al suelo del centro de antena; altura declarada arriba. Zoom y desplazamiento siguen activos.':'Marca dos puntos del suelo con distancia horizontal conocida. Borra registro previo al aplicar. Zoom y desplazamiento siguen activos.';}
document.getElementById('anchor').onclick=()=>selectMode('anchor');
document.getElementById('baseline').onclick=()=>selectMode('baseline');
document.getElementById('exportanchors').onclick=()=>{try{const points=checkedAnchors(registered);const payload={version:1,units:'m',label:'MANUAL REGISTRATION, NOT SURVEYED/NOT FIRMWARE READY',frame:'x=viewerX,y=viewerZ,z=height above declared floor',source,transform:transformState(),anchors:points,geometry_quality:quality(points),review_only_anchorsPos:points.map(a=>[a.x,a.y,a.z])};download('anchors-review-only.json',payload);status.textContent='Exportado para revisión. No se ha cambiado firmware ni configuración.';}catch(err){status.textContent=err.message;}};

document.getElementById('quality').onclick=()=>{try{const q=quality(registered);status.textContent=`Control heurístico, no precisión: separación mínima ${q.min_pair_m.toFixed(2)} m; mayor triánguloXY ${q.max_xy_triangle_m2.toFixed(2)} m²; alturas ${q.height_span_m.toFixed(2)} m.\n`+(q.warnings.join('\n')||'Sin avisos de estos controles. No certifica instalación.');}catch(e){status.textContent=e.message;}};
document.getElementById('top').onclick=()=>{topView=!topView;const b=cloud?.geometry.boundingSphere;const center=b?b.center:new T.Vector3(3,0,2);controls.target.set(center.x,0,center.z);if(topView){camera.position.set(center.x,Math.max(8,(b?.radius||5)*2.3),center.z+.0001);camera.up.set(0,0,-1);controls.enableRotate=false;}else{camera.up.set(0,1,0);camera.position.copy(center).add(new T.Vector3(10,10,10));controls.enableRotate=!marking;}camera.lookAt(controls.target);draw();status.textContent+=topView?(casaGroup.visible?'\nPlano cenital de la tipología (solo visual). Perspectiva, no ortofoto métrica validada.':'\nPlano cenital interactivo: marcar paredes/anclas sobre suelo. Perspectiva, no ortofoto métrica validada.'):'\nVista 3D';};
document.getElementById('court').onclick=()=>{try{const l=Number(document.getElementById('courtL').value),w=Number(document.getElementById('courtW').value);if(![l,w].every(v=>Number.isFinite(v)&&v>1&&v<200))throw Error('Dimensiones1..200m requeridas');source='SUPUESTO: pista rectangular por dimensiones declaradas, no escaneo';raw=[[0,0,0],[l,0,0],[l,0,w],[0,0,w]];document.getElementById('up').value='Y';document.getElementById('floor').value=0;document.getElementById('scale').value=1;apply();segments=[[[0,0],[l,0]],[[l,0],[l,w]],[[l,w],[0,w]],[[0,w],[0,0]]];draw();status.textContent+='\nLíneas de terreno, NO paredes RF. Anclas requieren registro manual.';casaGroup.visible=false;demoMarkers.visible=true;setCasaMode(false);}catch(e){status.textContent=e.message;}};
