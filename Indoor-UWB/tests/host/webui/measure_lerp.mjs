// measure_lerp.mjs - respuesta a escalon del suavizado del cliente, antes y
// despues del parche, a 60 y 120 Hz. Escala: 40 px/m (como INDEX_HTML).
function step(kfun, fps, targetPx, thresh) {
  let pos=0, t=0; const dt=1000/fps;
  for (let i=0;i<fps*5;i++){ t+=dt; const dx=targetPx-pos; kfun(dx,dt); pos+=dx*pos.k??0; }
  return 0;
}
function sim(mode, fps, targetPx) {
  let pos=0; const dt=1000/fps; const dist0=targetPx;
  for (let i=0;i<fps*10;i++){
    const dx=targetPx-pos; const d=Math.abs(dx); let k;
    if (mode==='old') k=Math.min(0.25, 0.12+d*0.002);
    else k=1-Math.exp(-(dt/1000)/(0.09/(1+d*0.016)));
    pos+=dx*k;
    if (Math.abs(targetPx-pos) <= dist0*0.05) return (i+1)*dt;
  }
  return 1e9;
}
for (const fps of [60,120]) {
  for (const m of ['old','new']) {
    const t1=sim(m,fps,40);    // salto de 1 m
    const t05=sim(m,fps,4);    // seguimiento fino (0.1 m)
    console.log(`${m} @${fps}Hz  salto 1 m -> 95% en ${t1.toFixed(0)} ms   paso 0.1 m -> 95% en ${t05.toFixed(0)} ms`);
  }
}
console.log('nota: el CSS transition:all 0.1s (pre-parche) suma ~100 ms mas de cola visible en cada actualizacion.');
