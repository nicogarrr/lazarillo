// emtusa-bus — proxy de la API pública de EMTUSA (Gijón) para LazarilloOS.
//
// Por qué existe: las credenciales de la API (cuenta gratuita de usuario) no
// viajan en los APK. El kiosk del mayor y la app Familia llaman a esta función
// con su sesión de Supabase y la función consulta EMTUSA con las credenciales
// guardadas en secrets (`supabase secrets set`). 0 EUR: API municipal
// gratuita + free tier de Supabase Functions.
//
// Acciones (POST JSON):
//   {action:"arrivals", elder_id:"carmen"}
//     Lee las paradas de ESE mayor en elder_bus_stops con el JWT del llamante
//     (la RLS de la migración 012 decide qué ve cada quién; la función no
//     salta ninguna política) y devuelve los próximos buses por parada.
//   {action:"paradas", q:"humedal", lat?:43.53, lon?:-5.66}
//     Busca en el catálogo de paradas de EMTUSA (caché 1 h) por nombre, con
//     orden por distancia si llegan coordenadas. Lo usa la app Familia para
//     elegir las paradas.
//
// Seguridad (auditoría A2, F1 v2):
//   - verify_jwt (firma) NO basta: la clave anon es pública en los APK y pasa
//     verify_jwt. Por eso cada petición valida además el JWT contra
//     auth/v1/user: sin un usuario de Supabase Auth real detrás, 401.
//   - Las credenciales EMTUSA viajan en el BODY del login (form), nunca en la
//     URL, y los errores al cliente son genéricos: jamás llevan mensajes del
//     stack (que en Deno incluyen la URL pedida).
//   - Caché negativa de login (60 s): si el login falla no se reintenta en
//     cada llamada; la API de registro de EMTUSA lleva rota un tiempo y no
//     hay que freír la cuenta.
//   - Si una llamada de datos devuelve 401 con token cacheado, se renueva el
//     token y se reintenta UNA vez antes de rendirse.
//
// Cachés en memoria del aislado: llegadas 30 s por parada, catálogo 1 h, token
// OAuth hasta su caducidad menos 60 s. [sin verificar: dos instancias no
// comparten caché; el peor caso es alguna llamada extra a EMTUSA, aceptable].
//
// Modo SIMULADO: si no hay secrets EMTUSA_USER/EMTUSA_PASS (alta de la cuenta
// aún pendiente, 9 dic 2026: /usuarios/crear de la API devuelve HTTP 500), la
// función responde llegadas de mentira SIEMPRE marcadas "simulado":true, y el
// kiosk las etiqueta como SIMULADO. Nunca se hacen pasar por datos reales.

const EMTUSA_BASE = "https://emtusasiri.pub.gijon.es/emtusasiri/";
// Par client público de la app oficial de EMTUSA (va embebido en ella y en
// apps open-source). No es una cuenta: la cuenta es EMTUSA_USER/EMTUSA_PASS.
// Se puede sustituir por secret EMTUSA_CLIENT_BASIC si el Ayto. diera otro.
const CLIENT_BASIC = Deno.env.get("EMTUSA_CLIENT_BASIC") ?? "Basic YXBpOmFwaQ==";
const EMTUSA_USER = Deno.env.get("EMTUSA_USER") ?? "";
const EMTUSA_PASS = Deno.env.get("EMTUSA_PASS") ?? "";
const SUPABASE_URL = Deno.env.get("SUPABASE_URL") ?? "";
const SUPABASE_ANON_KEY = Deno.env.get("SUPABASE_ANON_KEY") ?? "";

const MAX_PARADAS = 4;               // diseño F: la migración 012 lo impone (position 0..3)
const ARRIVALS_TTL_MS = 30_000;      // caché de tiempos (30-60 s aprobado)
const CATALOG_TTL_MS = 3_600_000;    // catálogo de paradas: 1 h
const LOGIN_FAIL_TTL_MS = 60_000;    // caché negativa del login
const CATALOG_MAX = 8;               // resultados de búsqueda

const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
};

function jsonRes(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...cors, "Content-Type": "application/json" },
  });
}
function errRes(msg: string, status: number): Response {
  return jsonRes({ error: msg }, status);
}

// --- Auth del llamante: verify_jwt firma, esto comprueba que hay USUARIO -----
async function usuarioReal(callerJwt: string): Promise<boolean> {
  try {
    const res = await fetch(`${SUPABASE_URL}/auth/v1/user`, {
      headers: { apikey: SUPABASE_ANON_KEY, Authorization: `Bearer ${callerJwt}` },
    });
    if (!res.ok) return false;
    // Los sign-ins anónimos de Supabase (si el proyecto los tuviera activados)
    // dan un JWT de usuario real: se rechazan, la familia entra con email.
    const user = await res.json().catch(() => ({}));
    return user?.is_anonymous !== true;
  } catch (e) {
    console.error("auth/v1/user inalcanzable", e);
    return false; // lado seguro: si no puedo comprobar, no sirvo
  }
}

// --- OAuth2 EMTUSA (password grant; credenciales en el BODY, no en la URL) ---
let cachedToken = "";
let cachedTokenExpMs = 0;
let loginFailUntilMs = 0;

class EmtusaNoDisponible extends Error {}

async function emtusaLogin(): Promise<string> {
  const now = Date.now();
  if (cachedToken && now < cachedTokenExpMs) return cachedToken;
  if (now < loginFailUntilMs) throw new EmtusaNoDisponible("login en caché negativa");
  try {
    const form = new URLSearchParams();
    form.set("grant_type", "password");
    form.set("username", EMTUSA_USER);
    form.set("password", EMTUSA_PASS);
    const res = await fetch(`${EMTUSA_BASE}login`, {
      method: "POST",
      headers: {
        Authorization: CLIENT_BASIC,
        Accept: "application/json",
        "Content-Type": "application/x-www-form-urlencoded",
      },
      body: form.toString(),
    });
    if (!res.ok) throw new Error(`login HTTP ${res.status}`);
    const data = await res.json();
    cachedToken = data.access_token;
    const expiresIn = Number(data.expires_in ?? 3600);
    cachedTokenExpMs = now + Math.max(expiresIn - 60, 60) * 1000;
    return cachedToken;
  } catch (e) {
    loginFailUntilMs = now + LOGIN_FAIL_TTL_MS;
    cachedToken = "";
    cachedTokenExpMs = 0;
    console.error("login EMTUSA falló (caché negativa 60 s)", e);
    throw new EmtusaNoDisponible("login EMTUSA falló");
  }
}

/** Token válido; con 401 de datos renueva y reintenta una vez (ver fetchEmtusa). */
function resetToken() {
  cachedToken = "";
  cachedTokenExpMs = 0;
}

// EMTUSA sirve a veces bytes no-UTF-8 (latin-1 con tildes) [leído del cliente
// open-source busgijon]: intenta UTF-8 estricto y cae a latin-1.
async function resJson(res: Response): Promise<unknown> {
  const buf = new Uint8Array(await res.arrayBuffer());
  try {
    return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(buf));
  } catch {
    return JSON.parse(new TextDecoder("iso-8859-1").decode(buf));
  }
}

/** GET a EMTUSA con una renovación de token si responde 401. */
async function fetchEmtusa(path: string): Promise<unknown> {
  let token = await emtusaLogin();
  for (let intento = 0; intento < 2; intento++) {
    const res = await fetch(`${EMTUSA_BASE}${path}`, {
      headers: { Authorization: `Bearer ${token}`, Accept: "application/json" },
    });
    if (res.status === 401 && intento === 0) {
      resetToken();
      token = await emtusaLogin();
      continue;
    }
    if (!res.ok) throw new Error(`${path} HTTP ${res.status}`);
    return await resJson(res);
  }
  throw new Error(`${path} HTTP 401`);
}

// --- Cachés ------------------------------------------------------------------
interface Parada { idparada: number; descripcion: string; latitud: string; longitud: string; }
interface Llegada { linea: string; destino: string; minutos: number | null; actualizado: string | null; }
const arrivalsCache = new Map<number, { at: number; llegadas: Llegada[] }>();
let catalogCache: { at: number; paradas: Parada[] } | null = null;

async function fetchArrivalsReal(idparada: number): Promise<Llegada[]> {
  const hit = arrivalsCache.get(idparada);
  if (hit && Date.now() - hit.at < ARRIVALS_TTL_MS) return hit.llegadas;
  const data = await fetchEmtusa(`paradas/parada/${idparada}`) as {
    llegadas?: Array<{
      minutos?: number; horaActualizacion?: string;
      linea?: { codigo?: string }; trayecto?: { destino?: string };
    }>;
  };
  // "Sin llegadas" (lista vacía) es un dato; que FALTE el campo es "no sé":
  // se trata como fallo de la parada para no mostrar una parada vacía falsa.
  if (!Array.isArray(data.llegadas)) throw new Error(`parada ${idparada} sin campo llegadas`);
  const llegadas = data.llegadas.map((l) => ({
    linea: l.linea?.codigo ?? "?",
    destino: (l.trayecto?.destino ?? "").trim(),
    minutos: l.minutos ?? null,
    actualizado: l.horaActualizacion ?? null,
  }));
  arrivalsCache.set(idparada, { at: Date.now(), llegadas });
  return llegadas;
}

async function fetchCatalogReal(): Promise<Parada[]> {
  if (catalogCache && Date.now() - catalogCache.at < CATALOG_TTL_MS) return catalogCache.paradas;
  const paradas = await fetchEmtusa("paradas/todasParadas") as Parada[];
  catalogCache = { at: Date.now(), paradas };
  return paradas;
}

// --- SIMULADO (sin cuenta EMTUSA todavía): determinista y marcado ------------
function llegadasSimuladas(idparada: number): Llegada[] {
  const min1 = 3 + (idparada % 9);
  const min2 = min1 + 11;
  return [
    { linea: "L1", destino: "SIMULADO", minutos: min1, actualizado: null },
    { linea: "L6", destino: "SIMULADO", minutos: min2, actualizado: null },
  ];
}
const CATALOGO_SIM: Parada[] = [
  { idparada: 2, descripcion: "MUSELÍN (SIMULADO)", latitud: "43.5585", longitud: "-5.7038" },
  { idparada: 460, descripcion: "PLAZA DEL HUMEDAL (SIMULADO)", latitud: "43.5350", longitud: "-5.6611" },
];

// --- Datos de la nube del llamante (RLS con SU JWT; la función no es admin) --
interface StopRow { idparada: number; descripcion: string; position: number; }

async function stopsDelMayor(elderId: string, callerJwt: string): Promise<StopRow[]> {
  const url = `${SUPABASE_URL}/rest/v1/elder_bus_stops?elder_id=eq.${encodeURIComponent(elderId)}` +
    `&select=idparada,descripcion,position&order=position.asc`;
  const res = await fetch(url, {
    headers: { apikey: SUPABASE_ANON_KEY, Authorization: `Bearer ${callerJwt}`, Accept: "application/json" },
  });
  if (!res.ok) throw new Error(`elder_bus_stops HTTP ${res.status}`);
  return await res.json() as StopRow[];
}

// --- utilidades de búsqueda --------------------------------------------------
function norm(s: string): string {
  return s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
}
function distM(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const r = 6371000, toRad = (d: number) => (d * Math.PI) / 180;
  const a = Math.sin(toRad(lat2 - lat1) / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(toRad(lon2 - lon1) / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(a));
}

// --- handler -----------------------------------------------------------------
Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  if (req.method !== "POST") return errRes("solo POST", 405);

  const auth = req.headers.get("Authorization") ?? "";
  const callerJwt = auth.replace(/^Bearer\s+/i, "");
  if (!callerJwt) return errRes("falta la sesión (Authorization Bearer)", 401);
  // verify_jwt comprueba la firma, pero la clave anon es pública en los APK y
  // también pasa: hace falta un usuario de Supabase Auth detrás.
  if (!(await usuarioReal(callerJwt))) {
    return errRes("se necesita una sesión de usuario (la clave anon no sirve)", 401);
  }

  let body: { action?: string; elder_id?: string; q?: string; lat?: number; lon?: number };
  try {
    body = await req.json();
  } catch {
    return errRes("cuerpo JSON no válido", 400);
  }

  const simulado = !(EMTUSA_USER && EMTUSA_PASS);

  try {
    if (body.action === "arrivals") {
      const elderId = (body.elder_id ?? "").trim();
      if (!elderId) return errRes("falta elder_id", 400);
      const stops = (await stopsDelMayor(elderId, callerJwt)).slice(0, MAX_PARADAS);
      const paradas = [];
      for (const s of stops) {
        // El fallo de UNA parada no tumba el resto: va marcada con error y el
        // kiosk enseña "sin datos ahora" solo en esa tarjeta.
        try {
          const llegadas = simulado ? llegadasSimuladas(s.idparada) : await fetchArrivalsReal(s.idparada);
          paradas.push({ idparada: s.idparada, descripcion: s.descripcion, llegadas });
        } catch (e) {
          console.error(`parada ${s.idparada} sin datos`, e);
          paradas.push({ idparada: s.idparada, descripcion: s.descripcion, error: "sin datos ahora" });
        }
      }
      return jsonRes({ paradas, simulado });
    }

    if (body.action === "paradas") {
      const q = norm((body.q ?? "").trim());
      if (q.length < 2) return errRes("escribe al menos 2 letras", 400);
      const catalogo = simulado ? CATALOGO_SIM : await fetchCatalogReal();
      let out = catalogo.filter((p) => norm(p.descripcion).includes(q));
      if (typeof body.lat === "number" && typeof body.lon === "number") {
        const { lat, lon } = body as { lat: number; lon: number };
        out = out
          .map((p) => ({ p, d: distM(lat, lon, Number(p.latitud), Number(p.longitud)) }))
          .sort((a, b) => a.d - b.d)
          .map((x) => x.p);
      }
      return jsonRes({
        paradas: out.slice(0, CATALOG_MAX).map((p) => ({
          idparada: p.idparada,
          descripcion: p.descripcion.trim(),
          latitud: p.latitud,
          longitud: p.longitud,
        })),
        simulado,
      });
    }

    return errRes("action desconocida (usa arrivals o paradas)", 400);
  } catch (e) {
    // Genérico al cliente: los mensajes del stack pueden llevar URLs internas.
    console.error("emtusa-bus falló", e);
    return errRes("no se pudo consultar el bus ahora mismo", 502);
  }
});
