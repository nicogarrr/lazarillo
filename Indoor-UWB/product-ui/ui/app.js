/* Panel de operación Lazarillo (prototipo móvil-first).
 * Consume un snapshot JSON (contrato lazarillo/operator-snapshot/1, ver
 * ha/snapshot.py). Fuente por defecto: ./demo_snapshot.json [SIMULADO].
 * ?src=<ruta relativa> para otra fuente; solo rutas relativas same-origin
 * (nada de URLs externas: prototipo offline, €0).
 * REGLA DURA: el banner de procedencia nunca se oculta.
 */
"use strict";

const banner = document.getElementById("provenance-banner");

const BANNER_POR_EVIDENCIA = {
  SIMULADO: ["banner-sim", "SIMULACIÓN — datos de demostración, NO reales"],
  MEDIDO: ["banner-medido", "DATOS MEDIDOS — hardware/captura real"],
  MIXTO: ["banner-mixto", "DATOS MIXTOS — parte medido, parte simulado"],
};

function setBanner(evidence) {
  const [cls, txt] = BANNER_POR_EVIDENCIA[evidence] ||
    ["banner-error", "PROCEDENCIA DESCONOCIDA — no se puede fiar uno de estos datos"];
  banner.className = "banner " + cls;
  banner.textContent = txt;
}

function srcSnapshot() {
  const p = new URLSearchParams(location.search).get("src");
  if (!p) return "demo_snapshot.json";
  if (p.includes("://") || p.startsWith("//") || p.includes("..")) {
    throw new Error("src debe ser una ruta relativa same-origin");
  }
  return p;
}

function fmt(v, unidad) {
  return (typeof v === "number" && isFinite(v)) ? v.toFixed(2) + unidad : "—";
}

function chip(texto, cls) {
  const s = document.createElement("span");
  s.className = "chip " + cls;
  s.textContent = texto;
  return s;
}

function render(snap) {
  if (snap.schema !== "lazarillo/operator-snapshot/1") {
    throw new Error("schema de snapshot desconocido: " + snap.schema);
  }
  setBanner(snap.evidence);

  document.getElementById("sum-bridge").textContent =
    {online: "en línea", offline: "caído", unknown: "desconocido"}[snap.bridge.availability] || "desconocido";
  const frescos = snap.tags.filter(t => t.health !== "SIN_DATOS").length;
  document.getElementById("sum-tags").textContent = frescos + " / " + snap.tags.length;
  // Solo zonas con ocupación CONFIRMADA (tag con datos frescos) cuentan.
  document.getElementById("sum-zones").textContent =
    String(snap.zones.filter(z => z.occupied === true).length);

  const tags = document.getElementById("tags");
  tags.textContent = "";
  for (const t of snap.tags) {
    const d = document.createElement("div");
    d.className = "tag-card";
    const who = document.createElement("span");
    who.className = "who";
    who.textContent = "Tag " + t.id;
    d.appendChild(who);
    d.appendChild(chip(t.health.replace("_", " "), "chip-" + t.health.toLowerCase()));
    d.appendChild(chip("zona: " + t.zone, ""));
    const pos = document.createElement("span");
    pos.textContent = "x " + fmt(t.x, " m") + " · y " + fmt(t.y, " m") +
      " · z " + (t.z === null ? "no fiable" : fmt(t.z, " m")) +
      (t.age_s === null ? " · nunca visto" : " · hace " + Math.round(t.age_s) + " s");
    pos.style.width = "100%";
    d.appendChild(pos);
    if (!t.fix_valid) {
      const w = document.createElement("span");
      w.textContent = "sin fix válido: posición no fiable";
      w.style.width = "100%";
      w.style.color = "#e0a63f";
      d.appendChild(w);
    }
    tags.appendChild(d);
  }

  const zones = document.getElementById("zones");
  zones.textContent = "";
  for (const z of snap.zones) {
    const d = document.createElement("div");
    d.className = "zone";
    const n = document.createElement("div");
    n.textContent = z.name;
    const o = document.createElement("div");
    o.className = "occ";
    if (z.occupied === true) {
      o.textContent = "ocupada · " + z.count;
      o.style.color = "#7fd08a";
    } else if (z.occupied === null) {
      o.textContent = "ocupación sin confirmar · " + z.stale_count + " tag sin datos";
      o.style.color = "#e0a63f";
    } else {
      o.textContent = "libre";
      o.style.color = "#9fb0c0";
    }
    d.appendChild(n); d.appendChild(o);
    zones.appendChild(d);
  }

  const elder = document.getElementById("eldercare");
  elder.textContent = "";
  document.getElementById("elder-label").textContent =
    (snap.eldercare[0] && snap.eldercare[0].label) || "";
  for (const e of snap.eldercare) {
    const d = document.createElement("div");
    d.className = "elder";
    d.appendChild(chip("tag " + e.tag + ": " + e.state.replace("_", " "),
      "chip-" + e.state.toLowerCase()));
    const det = document.createElement("div");
    const partes = [];
    if (e.state === "NO_DATOS") {
      partes.push("sin datos del tag: el sistema no ve; NO es un aviso de persona");
    } else {
      if (typeof e.still_s === "number") partes.push("quieto " + Math.round(e.still_s) + " s (con datos)");
      if (typeof e.dwell_s === "number") partes.push("en " + e.zone + " desde hace " + Math.round(e.dwell_s) + " s");
      if (e.priority) partes.push("prioridad " + e.priority.replace("_", " "));
    }
    det.textContent = partes.join(" · ") || "—";
    d.appendChild(det);
    elder.appendChild(d);
  }

  const notes = document.getElementById("notes");
  notes.textContent = "";
  for (const n of snap.notes) {
    const li = document.createElement("li");
    li.textContent = n;
    notes.appendChild(li);
  }
}

async function load() {
  try {
    const r = await fetch(srcSnapshot(), {cache: "no-store"});
    if (!r.ok) throw new Error("HTTP " + r.status);
    render(await r.json());
  } catch (err) {
    banner.className = "banner banner-error";
    banner.textContent = "ERROR DE DATOS — " + err.message;
  }
}

document.getElementById("refresh").addEventListener("click", load);
let timer = null;
document.getElementById("auto").addEventListener("change", (ev) => {
  if (ev.target.checked) { timer = setInterval(load, 5000); }
  else if (timer) { clearInterval(timer); timer = null; }
});
load();
