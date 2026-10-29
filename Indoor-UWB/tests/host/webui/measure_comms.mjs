// measure_comms.mjs - simula el bucle de TaskComms (tick 1 ms) con fixes a
// 15.15 Hz (TDMA 66 ms) durante 60 s y compara las 3 politicas de /ws:
//   old     pre-ronda-1: build String + textAll cada 20 ms (si hay clientes)
//   current main actual: getDataJson cacheado + textAll cada 20 ms
//   patched event-driven: textAll solo cuando llega un seq nuevo (cap 20 ms)
// Uso: node measure_comms.mjs
const TICK_MS = 1, THROTTLE_MS = 20, FIX_MS = 66, DUR_S = 60;
function run(policy) {
  let sends=0, dups=0, serials=0, lastSend=-1e9, lastSeqSent=-1, seq=-1, nextFix=0;
  let latSum=0, latN=0;
  for (let t=0; t<DUR_S*1000; t+=TICK_MS) {
    if (t>=nextFix) { seq++; nextFix+=FIX_MS; if (policy==='old') {} }
    const clients = 1;
    if (policy==='old' || policy==='current') {
      if (t-lastSend>THROTTLE_MS) { lastSend=t; serials++;          // old: String build; current: cache lookup (memcpy si hit)
        if (clients>0) { sends++; if (seq===lastSeqSent) dups++; else { lastSeqSent=seq; latSum += t-(nextFix-FIX_MS); latN++; } }
      }
    } else {
      if (clients>0 && seq!==lastSeqSent && t-lastSend>THROTTLE_MS) {
        lastSend=t; lastSeqSent=seq; sends++; serials++; latSum += t-(nextFix-FIX_MS); latN++;
      }
    }
  }
  return {sends:sends/DUR_S, dups:dups/DUR_S, serials:serials/DUR_S, avgLat: latN? latSum/latN : 0};
}
for (const p of ['old','current','patched']) {
  const r=run(p);
  console.log(`${p.padEnd(8)} envios/s=${r.sends.toFixed(1)} duplicados/s=${r.dups.toFixed(1)} serializaciones/s=${r.serials.toFixed(1)} latencia fix->envio avg=${r.avgLat.toFixed(1)} ms`);
}
