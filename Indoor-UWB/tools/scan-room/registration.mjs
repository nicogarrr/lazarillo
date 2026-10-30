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
