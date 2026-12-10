package org.lazarillo.os;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.Iterator;
import java.util.List;
import java.util.Map;

/**
 * Horario oficial del bus de Gijón (mejora F-GTFS): lógica pura y testable que
 * calcula los próximos buses SEGÚN HORARIO a partir del extracto compacto del
 * GTFS oficial de EMTUSA publicado en el Punto de Acceso Nacional (MITRAMS).
 *
 * Reglas honestas del diseño:
 *   - Son horas del horario oficial, NUNCA llegadas en directo: la UI las
 *     etiqueta siempre "según horario" (licencia LDA/MITRAMS, que además pide
 *     la atribución "Powered by MITRAMS", incluida en el campo fuente).
 *   - El horario tiene vigencia (desde/hasta): fuera de ella no se muestran
 *     horas como si valieran; se dice que el horario no cubre ese día.
 *   - "No hay más hoy" solo se afirma cuando el horario de verdad no tiene
 *     más salidas hoy; si la parada no existe en el dato, se dice "no sé".
 *
 * El extracto (tools/gtfs_extract.py) trae por parada (stop_code de EMTUSA) las
 * líneas con destino, servicio y minutos desde medianoche DEL DÍA DE SERVICIO
 * (pueden pasar de 24:00, p.ej. búhos: 25:10 es la 1:10 del día siguiente).
 * Sin Android: se ensaya en JVM con BusHorarioCoreTest.
 */
final class BusHorarioCore {
    private BusHorarioCore() {}

    /** Servicio GTFS: patrón semanal + vigencia + excepciones (festivos). */
    static final class Servicio {
        boolean[] dias = new boolean[7]; // 0 = lunes
        int ini;   // yyyymmdd
        int fin;   // yyyymmdd
        int[] mas = new int[0];   // fechas añadidas (exception_type 1)
        int[] menos = new int[0]; // fechas quitadas (exception_type 2)
        int viajes;               // trips del feed: 0 = día especial sin horario publicado
    }

    /** Una línea que para en una parada, con su servicio y sus horas. */
    static final class LineaHorario {
        String linea;
        String destino;
        String servicio; // alias "s1"... dentro del extracto
        int[] min;       // minutos desde medianoche del día de servicio, ordenados
    }

    /** Parada con nombre y líneas. La clave en el mapa es el stop_code. */
    static final class Parada {
        String nombre;
        List<LineaHorario> lineas = new ArrayList<>();
    }

    /** El horario completo con su fuente y vigencia. */
    static final class Horario {
        String fuente;
        String generado; // fecha de GENERACIÓN del extracto (no oficial del feed)
        String napActualizado; // fecha oficial anunciada en el portal del NAP (si consta)
        int desde; // yyyymmdd, mínima de los servicios
        int hasta; // yyyymmdd, máxima
        Map<String, Servicio> servicios = new HashMap<>();
        Map<String, Parada> paradas = new HashMap<>();
    }

    /** Qué salió al preguntar por una parada un día concreto. */
    enum Estado {
        OK,                 // hay salidas que enseñar
        SIN_PARADA,         // la parada no está en el dato: "no sé", no "no hay buses"
        FUERA_DE_VIGENCIA,  // el día no lo cubre el horario publicado
        SIN_SERVICIO_HOY,   // la parada existe pero hoy no para ningún bus
        SIN_MAS_HOY,        // hoy ya no quedan; se ofrecen las primeras de mañana
        SIN_HORARIO_PUBLICADO // día especial sin horario en el feed: no sabemos, no "no hay buses"
    }

    /** Una salida concreta: línea, destino, hora, fecha civil y minutos que faltan. */
    static final class Llegada {
        String linea;
        String destino;
        int minPara;      // minutos desde "ahora" (puede superar 24h si es mañana)
        String hora;      // "7:05" hora local de paso
        boolean manana;   // true si pasa pasada medianoche (día local siguiente)
        int fechaCivil;   // yyyymmdd del día LOCAL (Europe/Madrid) en que pasa;
                          // puede ser hoy, mañana o más allá (búhos >24:00)

        Llegada(String linea, String destino, int minPara, String hora, boolean manana,
                int fechaCivil) {
            this.linea = linea;
            this.destino = destino;
            this.minPara = minPara;
            this.hora = hora;
            this.manana = manana;
            this.fechaCivil = fechaCivil;
        }
    }

    /** Respuesta para la tarjeta: estado, salidas y aviso de vigencia si toca. */
    static final class Resultado {
        Estado estado;
        List<Llegada> llegadas = new ArrayList<>();
        String aviso; // p.ej. "Horario válido del 30 nov al 3 ene"; null si no hay nada que avisar

        Resultado(Estado estado, String aviso) {
            this.estado = estado;
            this.aviso = aviso;
        }
    }

    /** Parsea el extracto compacto. Lanza JSONException si no es su forma. */
    static Horario cargar(String json) throws JSONException {
        JSONObject root = new JSONObject(json);
        Horario h = new Horario();
        h.fuente = root.optString("fuente", "");
        h.generado = root.optString("generado", "");
        // Dato oficial del publicador leído en la ficha web del conjunto en el
        // portal del NAP. Va aparte: no es la fecha de generación del extracto
        // ni una fecha que el propio GTFS traiga (no hay feed_info.txt).
        h.napActualizado = root.optString("nap_actualizado", "");
        h.desde = root.getInt("desde");
        h.hasta = root.getInt("hasta");
        JSONObject ss = root.getJSONObject("servicios");
        for (Iterator<String> it = ss.keys(); it.hasNext();) {
            String id = it.next();
            JSONObject o = ss.getJSONObject(id);
            Servicio s = new Servicio();
            JSONArray d = o.getJSONArray("dias");
            for (int i = 0; i < 7; i++) s.dias[i] = d.getInt(i) == 1;
            s.ini = o.getInt("ini");
            s.fin = o.getInt("fin");
            s.mas = aInts(o.optJSONArray("mas"));
            s.menos = aInts(o.optJSONArray("menos"));
            s.viajes = o.optInt("viajes", 0);
            h.servicios.put(id, s);
        }
        JSONObject pp = root.getJSONObject("paradas");
        for (Iterator<String> it = pp.keys(); it.hasNext();) {
            String code = it.next();
            JSONObject o = pp.getJSONObject(code);
            Parada p = new Parada();
            p.nombre = o.getString("nombre");
            JSONArray ll = o.getJSONArray("lineas");
            for (int i = 0; i < ll.length(); i++) {
                JSONObject lo = ll.getJSONObject(i);
                LineaHorario l = new LineaHorario();
                l.linea = lo.getString("linea");
                l.destino = lo.getString("destino");
                l.servicio = lo.getString("servicio");
                l.min = aInts(lo.getJSONArray("min"));
                p.lineas.add(l);
            }
            h.paradas.put(code, p);
        }
        return h;
    }

    private static int[] aInts(JSONArray a) {
        if (a == null) return new int[0];
        int[] r = new int[a.length()];
        for (int i = 0; i < a.length(); i++) r[i] = a.optInt(i);
        return r;
    }

    /** true si el servicio opera ese día local (patrón semanal + excepciones GTFS). */
    static boolean servicioActivo(Servicio s, int fecha) {
        for (int f : s.menos) if (f == fecha) return false;
        for (int f : s.mas) if (f == fecha) return true;
        return fecha >= s.ini && fecha <= s.fin && s.dias[diaDeSemana(fecha)];
    }

    /** 0 = lunes ... 6 = domingo. Aritmética de días, sin calendario del sistema. */
    static int diaDeSemana(int yyyymmdd) {
        return (int) ((diasDesdeEpoch(yyyymmdd) + 3) % 7); // 1 ene 1970 fue jueves
    }

    /** Días desde 1 ene 1970 para una fecha yyyymmdd (algoritmo de H. Hinnant). */
    static long diasDesdeEpoch(int yyyymmdd) {
        int y = yyyymmdd / 10000;
        int m = (yyyymmdd / 100) % 100;
        int d = yyyymmdd % 100;
        int yy = (m <= 2) ? y - 1 : y;
        int era = (yy >= 0 ? yy : yy - 399) / 400;
        int yoe = yy - era * 400;
        int doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
        int doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
        return era * 146097L + doe - 719468L;
    }

    /** Suma días a una fecha yyyymmdd. */
    static int sumaDias(int yyyymmdd, int n) {
        long z = diasDesdeEpoch(yyyymmdd) + n + 719468L;
        long era = (z >= 0 ? z : z - 146096L) / 146097L;
        int doe = (int) (z - era * 146097L);
        int yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
        int y = yoe + (int) era * 400;
        int doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
        int mp = (5 * doy + 2) / 153;
        int d = doy - (153 * mp + 2) / 5 + 1;
        int m = mp + (mp < 10 ? 3 : -9);
        return (m <= 2 ? y + 1 : y) * 10000 + m * 100 + d;
    }

    /** Fecha yyyymmdd a partir de días desde 1 ene 1970 (H. Hinnant, inverso). */
    static int fechaDesdeDias(long z0) {
        long z = z0 + 719468L;
        long era = (z >= 0 ? z : z - 146096L) / 146097L;
        long doe = z - era * 146097L;
        long yoe = (doe - doe / 1460L + doe / 36524L - doe / 146096L) / 365L;
        long y = yoe + era * 400L;
        long doy = doe - (365L * yoe + yoe / 4L - yoe / 100L);
        long mp = (5L * doy + 2L) / 153L;
        long d = doy - (153L * mp + 2L) / 5L + 1L;
        long m = mp + (mp < 10 ? 3L : -9L);
        long yy = y + (m <= 2 ? 1L : 0L);
        return (int) (yy * 10000L + m * 100L + d);
    }

    /**
     * Etiqueta de día para la vista, calculada con fechas CIVILES: nunca se
     * llama "mañana" a una salida de pasado mañana (los búhos del GTFS pasan
     * de 24:00 y una salida puede quedar a más de un día civil).
     */
    static String etiquetaDia(int fechaCivil, int hoy) {
        long diff = diasDesdeEpoch(fechaCivil) - diasDesdeEpoch(hoy);
        if (diff == 0) return "";
        if (diff == 1) return "mañana";
        if (diff == 2) return "pasado mañana";
        return fechaCorta(fechaCivil); // p. ej. "13 dic"
    }

    /** "7:05" a partir de minutos desde medianoche (acepta > 24:00). */
    static String horaTexto(int min) {
        int hh = (min / 60) % 24;
        int mm = min % 60;
        return hh + ":" + (mm < 10 ? "0" : "") + mm;
    }

    /** "4 MIN", "1 MIN", "AHORA" si es inminente. */
    static String formatMinutos(int minutos) {
        if (minutos < 0) return "--";
        if (minutos == 0) return "AHORA";
        return minutos + " MIN";
    }

    /** Aviso de vigencia para la tarjeta: rango cubierto por el horario. */
    static String avisoVigencia(Horario h) {
        return "Horario oficial del " + fechaCorta(h.desde) + " al " + fechaCorta(h.hasta);
    }

    /** "30 nov" / "3 ene" a partir de yyyymmdd. */
    static String fechaCorta(int yyyymmdd) {
        String[] meses = {"ene", "feb", "mar", "abr", "may", "jun",
                "jul", "ago", "sep", "oct", "nov", "dic"};
        int m = (yyyymmdd / 100) % 100;
        int d = yyyymmdd % 100;
        return d + " " + meses[Math.max(0, Math.min(11, m - 1))];
    }

    /**
     * Próximas salidas de una parada. fecha = día local yyyymmdd, minutos = hora
     * local (0..1439). Se miran los días de servicio de ayer, hoy y mañana para
     * cubrir los búhos (>24:00) y el cambio de día; solo se devuelven salidas
     * que pasan desde "ahora" en adelante, como máximo max.
     */
    static Resultado proximas(Horario h, String codigoParada, int fecha, int minutos, int max) {
        Parada p = h.paradas.get(codigoParada);
        if (p == null) return new Resultado(Estado.SIN_PARADA, null);

        // Vigencia: hoy tiene que solapar con el horario (contando búhos de ayer).
        int ayer = sumaDias(fecha, -1);
        boolean cubierto = !(fecha < h.desde) && !(ayer > h.hasta);
        if (!cubierto) {
            return new Resultado(Estado.FUERA_DE_VIGENCIA,
                    "Este horario cubre del " + fechaCorta(h.desde) + " al "
                            + fechaCorta(h.hasta) + "; ese día no está incluido");
        }

        long ahora = diasDesdeEpoch(fecha) * 1440L + minutos;
        long iniHoy = diasDesdeEpoch(fecha) * 1440L;
        long iniManana = iniHoy + 1440L;
        int manana = sumaDias(fecha, 1);
        List<Llegada> todas = new ArrayList<>();
        boolean hayServicioHoy = false; // hoy pasa algún bus, aunque ya hayan pasado todos
        for (LineaHorario l : p.lineas) {
            Servicio s = h.servicios.get(l.servicio);
            if (s == null) continue;
            // Candidatos: (día de servicio, minuto) -> instante local dia*1440 + min.
            int[] diasServicio = {ayer, fecha, manana};
            for (int dia : diasServicio) {
                if (!servicioActivo(s, dia)) continue;
                long base = diasDesdeEpoch(dia) * 1440L;
                for (int m : l.min) {
                    long cuando = base + m;
                    if (cuando >= iniHoy && cuando < iniManana) hayServicioHoy = true;
                    if (cuando < ahora) continue;
                    if (cuando - ahora > 26L * 60L) break; // más de 26h: no es "próximo"
                    boolean esManana = cuando >= iniManana;
                    todas.add(new Llegada(l.linea, l.destino, (int) (cuando - ahora),
                            horaTexto((int) (cuando % 1440L)), esManana,
                            fechaDesdeDias(cuando / 1440L)));
                }
            }
        }
        // Ordenar por instante y quedarnos con max, sin duplicados exactos.
        todas.sort((a, b) -> {
            if (a.minPara != b.minPara) return a.minPara - b.minPara;
            int c = a.linea.compareTo(b.linea);
            return c != 0 ? c : a.destino.compareTo(b.destino);
        });
        List<Llegada> out = new ArrayList<>();
        String ultima = null;
        for (Llegada l : todas) {
            String clave = l.linea + "|" + l.destino + "|" + l.minPara;
            if (clave.equals(ultima)) continue; // misma salida por dos días de servicio
            ultima = clave;
            out.add(l);
            if (out.size() >= max) break;
        }
        if (fecha > h.hasta && out.isEmpty()) {
            // Día siguiente al fin de vigencia, pasado el último arrastre real
            // de la víspera (búhos >24:00 del último día cubierto): no es
            // "ausencia de servicio"; es que el horario ya no cubre.
            return new Resultado(Estado.FUERA_DE_VIGENCIA,
                    "Este horario cubre del " + fechaCorta(h.desde) + " al "
                            + fechaCorta(h.hasta) + "; ese día no está incluido");
        }
        Resultado r = new Resultado(Estado.OK, avisoVigencia(h));
        r.llegadas = out;
        boolean algunaHoy = false;
        for (Llegada l : out) if (!l.manana) { algunaHoy = true; break; }
        // Un bus de madrugada marcado "mañana" pero a menos de 2h es un próximo
        // bus normal, no un "ya no quedan hoy".
        boolean pronto = !out.isEmpty() && out.get(0).minPara <= 120;
        if (!algunaHoy && !pronto) {
            // Día especial sin horario publicado: los únicos servicios activos
            // hoy no traen viajes en el feed (Nochebuena, Navidad, Nochevieja,
            // Año Nuevo). No afirmamos "no hay buses": no lo sabemos.
            boolean algunoActivoConViajes = false;
            boolean algunoActivoSinViajes = false;
            for (Servicio s : h.servicios.values()) {
                if (!servicioActivo(s, fecha)) continue;
                if (s.viajes == 0) algunoActivoSinViajes = true; else algunoActivoConViajes = true;
            }
            if (algunoActivoSinViajes && !algunoActivoConViajes) {
                // Nochebuena, Navidad, Nochevieja, Año Nuevo: el feed declara el
                // día especial pero no publica horas. No afirmamos "no hay buses".
                r.estado = Estado.SIN_HORARIO_PUBLICADO;
                r.aviso = "Este día no tiene horario publicado en el feed oficial";
                r.llegadas = new ArrayList<>();
            } else if (hayServicioHoy) {
                r.estado = Estado.SIN_MAS_HOY;
            } else {
                r.estado = Estado.SIN_SERVICIO_HOY;
            }
            if (out.isEmpty() && r.estado != Estado.SIN_HORARIO_PUBLICADO) r.aviso = null;
        }
        return r;
    }
}
