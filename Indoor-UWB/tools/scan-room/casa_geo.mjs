// Geometría pura de la casa tipo (sin DOM ni three): puntos de muros con
// vanos y segmentos de planta con huecos. Los vanos se aplican a TODOS los
// muros que contienen el punto de la puerta: el layout del túnel tiene
// muros colineales duplicados (p. ej. w8 sobre w3/w7) y un vano tallado en
// uno NO puede quedar rellenado por su duplicado (auditoría PR #232).

/** ¿Está 'at' sobre el segmento a->b (colineal y dentro)? */
export function pointOnSeg(w, at) {
  const dx = w.b[0] - w.a[0], dy = w.b[1] - w.a[1];
  const len = Math.hypot(dx, dy);
  if (!len) return false;
  const cross = (at[0] - w.a[0]) * dy - (at[1] - w.a[1]) * dx;
  if (Math.abs(cross) > 1e-6 * len) return false;
  const t = ((at[0] - w.a[0]) * dx + (at[1] - w.a[1]) * dy) / (len * len);
  return t >= -1e-9 && t <= 1 + 1e-9;
}

/** Distancia desde w.a a la proyección de 'at' sobre el muro. */
export function distMuro(w, at) {
  const dx = w.b[0] - w.a[0], dy = w.b[1] - w.a[1];
  const len = Math.hypot(dx, dy) || 1;
  return ((at[0] - w.a[0]) * dx + (at[1] - w.a[1]) * dy) / len;
}

/** Puertas cuyo punto cae en ESTE muro (no solo las que lo nombran). */
export function doorsOfWall(casa, w) {
  return casa.doors.filter(d => pointOnSeg(w, d.at));
}

/** Puntos [x, h, y] de las superficies de muro, con vanos tallados. */
export function buildWallPoints(casa, step = 0.12) {
  const pts = [];
  for (const w of casa.walls) {
    const dx = w.b[0] - w.a[0], dy = w.b[1] - w.a[1];
    const len = Math.hypot(dx, dy);
    if (!len) continue;
    const doors = doorsOfWall(casa, w);
    for (let s = 0; s <= len; s += step) {
      const x = w.a[0] + dx * s / len, y = w.a[1] + dy * s / len;
      for (let h = 0; h <= w.h; h += step) {
        if (doors.some(d => Math.abs(s - distMuro(w, d.at)) < d.w / 2 && h < d.h)) continue;
        pts.push([x, h, y]);
      }
    }
  }
  for (const f of casa.furniture || []) {
    const p = f.polygon;
    for (let i = 0; i < p.length; i++) {
      const a = p[i], b = p[(i + 1) % p.length], len = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
      for (let s = 0; s <= len; s += step)
        for (let h = 0; h <= f.h; h += step)
          pts.push([a[0] + (b[0] - a[0]) * s / len, h, a[1] + (b[1] - a[1]) * s / len]);
    }
  }
  return pts;
}

/** Segmentos de planta [[a,b],...] con los huecos de las puertas recortados. */
export function buildSegments(casa) {
  const out = [];
  for (const w of casa.walls) {
    const dx = w.b[0] - w.a[0], dy = w.b[1] - w.a[1];
    const len = Math.hypot(dx, dy);
    if (!len) continue;
    // intervalos de vano ordenados, recortados al muro
    const gaps = doorsOfWall(casa, w)
      .map(d => {
        const c = distMuro(w, d.at);
        return [Math.max(0, c - d.w / 2), Math.min(len, c + d.w / 2)];
      })
      .sort((a, b) => a[0] - b[0]);
    let s0 = 0;
    const emit = (u0, u1) => {
      if (u1 - u0 < 1e-6) return;
      out.push([
        [w.a[0] + dx * u0 / len, w.a[1] + dy * u0 / len],
        [w.a[0] + dx * u1 / len, w.a[1] + dy * u1 / len]]);
    };
    for (const [g0, g1] of gaps) { emit(s0, g0); s0 = Math.max(s0, g1); }
    emit(s0, len);
  }
  return out;
}
