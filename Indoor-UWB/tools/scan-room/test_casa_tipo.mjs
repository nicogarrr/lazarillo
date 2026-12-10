// Regresión espacial de la casa tipo (node, sin navegador).
// Auditoría PR #232: un vano tallado en un muro NO puede quedar rellenado
// por otro muro colineal duplicado, ni en la nube de puntos ni en la planta.
import {CASA} from './casa_tipo.mjs';
import {buildWallPoints, buildSegments, pointOnSeg, distMuro} from './casa_geo.mjs';

let fails = 0;
const check = (ok, name) => { console.log(ok ? 'PASS' : 'FAIL', name); if (!ok) fails++; };

const pts = buildWallPoints(CASA);
const segs = buildSegments(CASA);

check(pts.length > 5000, `nube generada (${pts.length} puntos)`);
check(segs.length > CASA.walls.length, `planta con huecos (${segs.length} segmentos de ${CASA.walls.length} muros)`);

// 1. Ningún punto de NINGÚN muro rellena un vano (margen 1 cm al ancho).
for (const d of CASA.doors) {
  let dentro = 0;
  for (const w of CASA.walls) {
    if (!pointOnSeg(w, d.at)) continue;
    const c = distMuro(w, d.at);
    const dx = w.b[0] - w.a[0], dy = w.b[1] - w.a[1], len = Math.hypot(dx, dy);
    for (const [x, h, y] of pts) {
      // ¿el punto pertenece a este muro y cae dentro del vano?
      const s = ((x - w.a[0]) * dx + (y - w.a[1]) * dy) / (len * len) * len;
      const off = Math.abs((x - w.a[0]) * dy - (y - w.a[1]) * dx) / len;
      if (off < 0.01 && s >= -0.01 && s <= len + 0.01
          && Math.abs(s - c) < d.w / 2 - 0.01 && h < d.h - 0.01) dentro++;
    }
  }
  check(dentro === 0, `vano libre en la nube: ${d.id} (${dentro} puntos dentro)`);
}

// 2. Ningún segmento de planta atraviesa un vano (margen 1 cm).
for (const d of CASA.doors) {
  let cruzan = 0;
  for (const [a, b] of segs) {
    const w = {a, b};
    if (!pointOnSeg(w, d.at)) continue;
    const c = distMuro(w, d.at), len = Math.hypot(b[0] - a[0], b[1] - a[1]);
    // el segmento cubre [0,len]; ¿intersecta el intervalo abierto del vano?
    const g0 = c - d.w / 2 + 0.01, g1 = c + d.w / 2 - 0.01;
    if (0 < g1 && len > g0) cruzan++;
  }
  check(cruzan === 0, `vano libre en la planta: ${d.id} (${cruzan} segmentos cruzan)`);
}

// 3. Las 6 anclas de diseño siguen dentro de los límites del piso.
const [x0, y0, x1, y1] = CASA.bounds;
check(CASA.anchors.length === 6 && CASA.anchors.every(a =>
  a.pos[0] > x0 && a.pos[0] < x1 && a.pos[1] > y0 && a.pos[1] < y1
  && a.pos[2] > 0 && a.pos[2] <= CASA.ceiling_m), 'anclas de diseño dentro del piso');

process.exit(fails ? 1 : 0);
