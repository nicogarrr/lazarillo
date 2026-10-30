// Manual registration helpers. No automatic anchor detection or physical accuracy claim.
export function scaleFromBaseline(a,b,knownMeters,currentScale=1){
 if(![...a,...b,knownMeters,currentScale].every(Number.isFinite)||knownMeters<=0||currentScale<=0)throw Error('Valores finitos positivos requeridos');
 const seen=Math.hypot(a[0]-b[0],a[1]-b[1]);if(seen<.05)throw Error('Referencia demasiado corta');return currentScale*knownMeters/seen;
}
export function anchor(id,p,height){
 if(!Number.isInteger(id)||id<1||id>6||p.length!==2||![...p,height].every(Number.isFinite)||height<0||height>10)throw Error('ID1..6, punto finito y altura0..10m requeridos');
 return {id,x:p[0],y:p[1],z:height,evidence:'MANUAL_INPUT_UNVERIFIED'};
}
export function checkedAnchors(items){
 if(items.length!==6||new Set(items.map(x=>x.id)).size!==6)throw Error('Se requieren6IDs distintos');
 return [...items].sort((a,b)=>a.id-b.id).map(a=>anchor(a.id,[a.x,a.y],a.z));
}
export function quality(items){
 const a=checkedAnchors(items);let min=Infinity,maxArea=0;
 for(let i=0;i<6;i++)for(let j=i+1;j<6;j++){
  min=Math.min(min,Math.hypot(a[i].x-a[j].x,a[i].y-a[j].y,a[i].z-a[j].z));
  for(let k=j+1;k<6;k++)maxArea=Math.max(maxArea,Math.abs((a[j].x-a[i].x)*(a[k].y-a[i].y)-(a[j].y-a[i].y)*(a[k].x-a[i].x))/2);
 }
 const heightSpan=Math.max(...a.map(p=>p.z))-Math.min(...a.map(p=>p.z));
 const warnings=[];if(min<.1)warnings.push('Anclas casi coincidentes (<0.1m, umbral de prototipo)');if(maxArea<.05)warnings.push('Proyección casi colineal (<0.05m² triángulo, umbral de prototipo)');if(heightSpan<.2)warnings.push('Poca diversidad de alturas (<0.2m); z puede ser débil');
 return {label:'HEURISTIC CHECKS ONLY, NOT ACCURACY VALIDATION',min_pair_m:min,max_xy_triangle_m2:maxArea,height_span_m:heightSpan,warnings};
}
