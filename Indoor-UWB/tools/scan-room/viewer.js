import * as T from 'three';
import {PLYLoader} from './vendor/PLYLoader.js';
import {OrbitControls} from './vendor/OrbitControls.js';
const el=document.getElementById('view'), status=document.getElementById('status');
const scene=new T.Scene();scene.background=new T.Color('#101820');
const camera=new T.PerspectiveCamera(50,1,.01,1000);camera.position.set(10,10,12);
const renderer=new T.WebGLRenderer({antialias:true});el.append(renderer.domElement);
const controls=new OrbitControls(camera,renderer.domElement);controls.target.set(3,0,2);
scene.add(new T.GridHelper(20,20,0x5d8698,0x27404d));
const group=new T.Group();scene.add(group);const lines=new T.Group();scene.add(lines);
let raw=null,cloud=null,segments=[],pending=null,marking=false,source='SIMULADO demo';
const anchors=[[0,0],[6,0],[6,4],[0,4]],tag=[2,2];
for(const [x,z] of anchors){const m=new T.Mesh(new T.SphereGeometry(.1),new T.MeshBasicMaterial({color:0x65baff}));m.position.set(x,.2,z);scene.add(m);}
const tm=new T.Mesh(new T.SphereGeometry(.13),new T.MeshBasicMaterial({color:0xffcf64}));tm.position.set(...[tag[0],.2,tag[1]]);scene.add(tm);
function draw(){for(const c of [...lines.children]){lines.remove(c);c.geometry.dispose();c.material.dispose();}for(const [a,b] of segments){const g=new T.BufferGeometry().setFromPoints([new T.Vector3(a[0],.03,a[1]),new T.Vector3(b[0],.03,b[1])]);lines.add(new T.Line(g,new T.LineBasicMaterial({color:0x88efbb})));}status.textContent=`${source}\n${raw?.length||0} puntos · ${segments.length} paredes manuales\n${marking?'Marca dos extremos en el suelo.':'Vista libre. Giro/zoom con ratón.'}`;}
function apply(){const s=Number(document.getElementById('scale').value);if(!Number.isFinite(s)||s<=0)throw Error('Escala positiva requerida');const zup=document.getElementById('up').value==='Z';const arr=new Float32Array(raw.length*3);raw.forEach((p,i)=>{arr.set(zup?[p[0]*s,p[2]*s,-p[1]*s]:p.map(v=>v*s),i*3);});const g=new T.BufferGeometry();g.setAttribute('position',new T.BufferAttribute(arr,3));if(cloud){group.remove(cloud);cloud.geometry.dispose();cloud.material.dispose();}cloud=new T.Points(g,new T.PointsMaterial({size:.025,color:0xb5c8d8}));group.add(cloud);g.computeBoundingSphere();const b=g.boundingSphere;if(b.radius>500||!Number.isFinite(b.radius))throw Error('Escala fuera de alcance de sala');controls.target.copy(b.center);camera.position.copy(b.center).add(new T.Vector3(1,1,1).multiplyScalar(Math.max(3,b.radius*1.5)));segments=[];pending=null;draw();}
function demo(){raw=[];for(let x=0;x<=6;x+=.12)for(let h=0;h<2.6;h+=.12){raw.push([x,h,0],[x,h,4]);}for(let z=0;z<=4;z+=.12)for(let h=0;h<2.6;h+=.12){raw.push([0,h,z],[6,h,z]);}source='SIMULADO: sala sintética 6 × 4 m';document.getElementById('up').value='Y';document.getElementById('scale').value=1;apply();segments=[[[0,0],[6,0]],[[6,0],[6,4]],[[6,4],[0,4]],[[0,4],[0,0]]];draw();}
document.getElementById('file').onchange=async e=>{try{const f=e.target.files[0];if(!f)return;if(f.size>30*1024*1024)throw Error('Máximo 30 MB');const g=new PLYLoader().parse(await f.arrayBuffer());const p=g.getAttribute('position');if(!p||!p.count||p.count>500000)throw Error('Requiere 1..500000 puntos');raw=[];for(let i=0;i<p.count;i++){const v=[p.getX(i),p.getY(i),p.getZ(i)];if(!v.every(Number.isFinite))throw Error('Coordenada no finita');raw.push(v);}g.dispose();source='ARCHIVO LOCAL: '+f.name;apply();}catch(e){status.textContent='ERROR: '+e.message;}};
document.getElementById('apply').onclick=()=>{try{apply();}catch(e){status.textContent='ERROR: '+e.message;}};
document.getElementById('demo').onclick=demo;
document.getElementById('walls').onclick=()=>{marking=!marking;controls.enabled=!marking;pending=null;draw();};
document.getElementById('undo').onclick=()=>{pending=null;segments.pop();draw();};
renderer.domElement.onclick=e=>{if(!marking)return;const r=renderer.domElement.getBoundingClientRect(),ray=new T.Raycaster();ray.setFromCamera(new T.Vector2((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1),camera);const p=ray.ray.intersectPlane(new T.Plane(new T.Vector3(0,1,0),0),new T.Vector3());if(!p)return;const a=[+p.x.toFixed(3),+p.z.toFixed(3)];if(pending){if(Math.hypot(a[0]-pending[0],a[1]-pending[1])<.05)return;segments.push([pending,a]);pending=null;draw();}else{pending=a;status.textContent='Primer extremo marcado; elige el segundo.';}};
document.getElementById('export').onclick=()=>{const data={version:1,units:'m',frame:'viewer X,Z -> simulator x,y; vertical Y',label:'SIMULADO/SUPUESTO: paredes manuales; no material RF',source,walls:segments,anchors_demo:anchors,tag_demo:tag};const u=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=u;a.download='room-walls.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);};
new ResizeObserver(()=>{renderer.setSize(el.clientWidth,el.clientHeight);camera.aspect=el.clientWidth/el.clientHeight;camera.updateProjectionMatrix();}).observe(el);
renderer.setAnimationLoop(()=>{controls.update();renderer.render(scene,camera);});demo();window.__scanReady=true;
