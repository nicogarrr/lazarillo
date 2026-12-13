package org.lazarillo.os;

import android.app.Activity;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.drawable.BitmapDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.SpannableStringBuilder;
import android.text.Spanned;
import android.text.style.UnderlineSpan;
import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Bus EMTUSA (mejora F-GTFS): próximos buses SEGÚN HORARIO OFICIAL de las
 * paradas que la familia guardó para el mayor (migración 012).
 *
 * De dónde salen los datos: extracto compacto (res/raw/bus_horario.json) del
 * GTFS oficial de EMTUSA publicado en el Punto de Acceso Nacional del
 * Ministerio de Transportes. Licencia LDA/MITRAMS: producto derivado
 * permitido manteniendo la atribución "Powered by MITRAMS" y el enlace a
 * transportes.gob.es; ambos van visibles al pie de esta pantalla y en el
 * campo "fuente" del propio extracto. Renovación del feed: BUS-HORARIOS.md.
 *
 * Honestidad (regla C1: ninguna pantalla promete lo que no hay):
 *   - Nunca tiempo real: toda hora va etiquetada "según horario". (El código
 *     de tiempo real de la mejora F original — BusCore, fetchBusArrivals y la
 *     Edge Function emtusa-bus — se conserva en el repo APARCADO: no se usa
 *     aquí ni se despliega. Ver BUS-HORARIOS.md.)
 *   - Fuera de vigencia o día sin horario publicado (Nochebuena, Navidad,
 *     Nochevieja y Año Nuevo en el feed 2026-2027): la tarjeta lo dice en
 *     lugar de inventar horas o afirmar que no circulan buses.
 *   - Funciona sin conexión: el horario va dentro de la app.
 *   - La tarjeta no avisa de nada: es información a la vista, no alertas.
 *
 * Diseño para el mayor: parada, línea, destino y hora mandan en tamaño.
 * "En X min" solo cuando falta poco (<= PRONTO_MIN); si el siguiente bus está
 * lejos se muestra su hora (y "mañana" cuando toca), nunca "en 1035 min".
 */
public final class BusActivity extends Activity {
    /** Recalcula los "en X min" con la pantalla visible; no toca la red. */
    private static final long REFRESH_MS = 60_000L;
    private static final int MAX_LLEGADAS = 3;
    /** Ventana de "pronto": solo dentro de ella se muestran minutos. */
    static final int PRONTO_MIN = 120;

    /** Ganchos de prueba (Robolectric): horario y "ahora" fijos. Null = reales. */
    static BusHorarioCore.Horario horarioPrueba;
    static int fechaPrueba = -1;   // yyyymmdd
    static int minutosPrueba = -1; // minutos desde medianoche local

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private ScrollView paradasScroll;
    private ScrollView ficha;
    private LinearLayout lista;
    private TextView estado;
    private TextView pie;
    private BusHorarioCore.Horario horario;
    private boolean horarioFallo;
    private final Runnable refresco = new Runnable() {
        @Override public void run() {
            cargar();
            handler.postDelayed(this, REFRESH_MS);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(getColor(R.color.page));
        Ui.applySafeInsets(root, 14, 10, 12);

        LinearLayout cabecera = new LinearLayout(this);
        cabecera.setOrientation(LinearLayout.HORIZONTAL);
        cabecera.setGravity(Gravity.CENTER_VERTICAL);
        cabecera.setBackground(Ui.rounded(this, R.color.bus_amber, 18));
        int bp = Ui.dp(this, 12);
        cabecera.setPadding(bp, bp, bp, bp);
        TextView titulo = Ui.text(this, "🚌  BUS", 26, R.color.on_green, Ui.WEIGHT_HEAVY);
        cabecera.addView(titulo, new LinearLayout.LayoutParams(
                0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        estado = Ui.text(this, "según horario", 18, R.color.on_green, Ui.WEIGHT_SEMIBOLD);
        cabecera.addView(estado);
        root.addView(cabecera, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        lista = new LinearLayout(this);
        lista.setOrientation(LinearLayout.VERTICAL);
        // La ficha empieza arriba y no desplaza la lista que se estaba leyendo.
        // La atribución y la vuelta a Inicio quedan fijas en ambas vistas.
        paradasScroll = panel(root);
        paradasScroll.addView(lista);
        ficha = panel(root);
        ficha.setVisibility(View.GONE);
        ficha.setPadding(0, Ui.dp(this, 12), 0, 0);
        ficha.setAccessibilityPaneTitle("Fuente y licencia del horario");

        // Atribución exigida por la licencia LDA/MITRAMS: legible y siempre
        // visible. El enlace tiene que ser utilizable DENTRO de la app: como
        // el quiosco no abre navegador (LockTask), tocar el pie abre una ficha
        // interna con la fuente, el enlace y su QR, la fecha de
        // actualización del feed y las condiciones de la licencia.
        pie = Ui.text(this, "", 15, R.color.ink_muted, Ui.WEIGHT_SEMIBOLD);
        pie.setBackgroundResource(android.R.drawable.list_selector_background);
        int pp = Ui.dp(this, 10);
        pie.setPadding(pp, pp, pp, pp);
        pie.setLineSpacing(0, 1.15f);
        pie.setVisibility(View.GONE);
        pie.setFocusable(true);
        pie.setOnClickListener(v -> {
            if (ficha.getVisibility() == View.VISIBLE) volverABuses();
            else mostrarAtribucion();
        });
        root.addView(pie, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        TextView home = Ui.buildHomeButton(this);
        root.addView(home, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        setContentView(root);
        Ui.darkSystemBarIcons(this);
    }

    private ScrollView panel(LinearLayout root) {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setScrollbarFadingEnabled(false);
        scroll.setScrollBarStyle(View.SCROLLBARS_INSIDE_INSET);
        root.addView(scroll, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
        return scroll;
    }

    @Override
    protected void onResume() {
        super.onResume();
        handler.removeCallbacks(refresco);
        refresco.run(); // pinta ya y programa el siguiente recálculo a los 60 s
    }

    @Override
    protected void onPause() {
        super.onPause();
        handler.removeCallbacks(refresco);
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        io.shutdownNow();
    }

    private void cargar() {
        if (horarioPrueba != null || fechaPrueba > 0) {
            // Ensayo con hora fija: todo en el hilo de UI, sin red ni hilos.
            try {
                horario = horarioPrueba != null ? horarioPrueba : BusHorarioCore.cargar(leerRaw());
            } catch (Exception e) {
                horarioFallo = true;
            }
            pintar();
            return;
        }
        if (horario != null || horarioFallo) {
            pintar();
            return;
        }
        estado.setText("cargando horario…");
        io.execute(() -> {
            BusHorarioCore.Horario h = null;
            try {
                h = BusHorarioCore.cargar(leerRaw());
            } catch (Exception ignored) {
                // recurso ausente o con forma distinta: cuenta como fallo de lectura
            }
            final BusHorarioCore.Horario leido = h;
            runOnUiThread(() -> {
                if (isFinishing()) return;
                if (leido != null) {
                    horario = leido;
                } else {
                    horarioFallo = true;
                }
                pintar();
            });
        });
    }

    private String leerRaw() throws Exception {
        try (InputStream in = getResources().openRawResource(R.raw.bus_horario)) {
            ByteArrayOutputStream buf = new ByteArrayOutputStream();
            byte[] tmp = new byte[16384];
            int n;
            while ((n = in.read(tmp)) != -1) buf.write(tmp, 0, n);
            return new String(buf.toByteArray(), StandardCharsets.UTF_8);
        }
    }

    /** Zona del horario: los buses son de Gijón, cueste lo que cueste el viaje. */
    private static final TimeZone ZONA_HORARIO = TimeZone.getTimeZone("Europe/Madrid");

    /**
     * Fecha y minutos del "ahora" EN EUROPE/MADRID, aunque el teléfono esté
     * en otra zona: el horario es de EMTUSA (Gijón) y las horas se comparan
     * con la hora civil de allí.
     */
    static int[] ahoraMadrid(long epochMs) {
        Calendar c = Calendar.getInstance(ZONA_HORARIO);
        c.setTimeInMillis(epochMs);
        int fecha = c.get(Calendar.YEAR) * 10000
                + (c.get(Calendar.MONTH) + 1) * 100
                + c.get(Calendar.DAY_OF_MONTH);
        int minutos = c.get(Calendar.HOUR_OF_DAY) * 60 + c.get(Calendar.MINUTE);
        return new int[]{fecha, minutos};
    }

    private int[] ahora() {
        if (fechaPrueba > 0) return new int[]{fechaPrueba, minutosPrueba};
        return ahoraMadrid(System.currentTimeMillis());
    }

    private void pintar() {
        if (ficha.getVisibility() == View.VISIBLE) return; // la ficha de atribución aguanta el refresco
        lista.removeAllViews();
        if (horarioFallo) {
            TextView fallo = Ui.text(this,
                    "No se pudo leer el horario.\nToca para reintentar.",
                    24, R.color.ink, Ui.WEIGHT_SEMIBOLD);
            fallo.setGravity(Gravity.CENTER);
            fallo.setOnClickListener(v -> {
                horarioFallo = false;
                cargar();
            });
            lista.addView(fallo, new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.MATCH_PARENT));
            estado.setText("sin horario");
            pie.setVisibility(View.GONE);
            return;
        }
        if (horario == null) return; // aún cargando

        List<LazarilloStore.BusStop> paradas = LazarilloStore.busStops(this);
        if (paradas.isEmpty()) {
            TextView vacio = Ui.text(this,
                    "La familia aún no guardó tus paradas de bus.",
                    22, R.color.ink, Ui.WEIGHT_SEMIBOLD);
            vacio.setGravity(Gravity.CENTER);
            lista.addView(vacio, new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.MATCH_PARENT));
            estado.setText("según horario");
            actualizarPie(null);
            return;
        }

        int[] ahora = ahora();
        String aviso = null;
        boolean fueraVigencia = false;
        for (LazarilloStore.BusStop parada : paradas) {
            BusHorarioCore.Resultado r = BusHorarioCore.proximas(
                    horario, String.valueOf(parada.idparada), ahora[0], ahora[1], MAX_LLEGADAS + 2);
            if (r.estado == BusHorarioCore.Estado.FUERA_DE_VIGENCIA) {
                fueraVigencia = true;
            }
            if (r.aviso != null) aviso = r.aviso;
            lista.addView(tarjetaParada(parada, r, ahora[0]));
        }
        if (fueraVigencia) {
            estado.setText("horario caducado");
        } else {
            estado.setText("según horario");
        }
        actualizarPie(aviso);
    }

    private void actualizarPie(String aviso) {
        SpannableStringBuilder sb = new SpannableStringBuilder();
        sb.append(horario.fuente).append(" · www.transportes.gob.es");
        if (aviso != null) sb.append('\n').append(aviso);
        String accion = ficha.getVisibility() == View.VISIBLE
                ? "Volver a los buses" : "Ver fuente y licencia";
        sb.append('\n').append(accion, new UnderlineSpan(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        pie.setText(sb);
        pie.setVisibility(View.VISIBLE);
    }

    private View tarjetaParada(LazarilloStore.BusStop parada, BusHorarioCore.Resultado r, int hoy) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        int cp = Ui.dp(this, 18);
        card.setPadding(cp, cp, cp, Ui.dp(this, 14));

        String nombre = parada.descripcion == null || parada.descripcion.isEmpty()
                ? "Parada " + parada.idparada
                : parada.descripcion.toUpperCase(Locale.ROOT);
        TextView tv = Ui.text(this, nombre, 26, R.color.ink, Ui.WEIGHT_HEAVY);
        tv.setAccessibilityHeading(true);
        card.addView(tv);

        switch (r.estado) {
            case OK: {
                // Solo "pronto" (<= PRONTO_MIN) lleva minutos. Si ya hay buses
                // próximos no se rellena con salidas lejanas; si el siguiente
                // está lejos, se muestra su hora (y "mañana" si toca), nunca
                // "en 1035 min".
                List<BusHorarioCore.Llegada> pronto = new ArrayList<>();
                for (BusHorarioCore.Llegada l : r.llegadas) {
                    if (l.minPara <= PRONTO_MIN) pronto.add(l);
                }
                if (!pronto.isEmpty()) {
                    int max = Math.min(pronto.size(), MAX_LLEGADAS);
                    for (int i = 0; i < max; i++) {
                        card.addView(filaLlegada(pronto.get(i), true, hoy), margenSuperior(10));
                    }
                } else if (!r.llegadas.isEmpty()) {
                    card.addView(filaLlegada(r.llegadas.get(0), false, hoy), margenSuperior(10));
                }
                break;
            }
            case SIN_MAS_HOY: {
                // No prometemos que no circulen: es lo que dice el horario.
                TextView sinMas = Ui.text(this, "No quedan buses programados hoy",
                        24, R.color.ink, Ui.WEIGHT_BOLD);
                card.addView(sinMas, margenSuperior(8));
                if (!r.llegadas.isEmpty()) {
                    BusHorarioCore.Llegada p = r.llegadas.get(0);
                    TextView primero = Ui.text(this,
                            "El primero " + prefijoDia(p.fechaCivil, hoy) + ": "
                                    + p.hora + " · " + p.linea + " " + p.destino,
                            20, R.color.ink_muted, Ui.WEIGHT_SEMIBOLD);
                    card.addView(primero, margenSuperior(4));
                }
                break;
            }
            case SIN_SERVICIO_HOY: {
                // La parada existe pero hoy no para ningún bus según el
                // horario: se dice y se ofrece el primero de mañana (su hora,
                // sin minutos), igual que cuando ya pasó el último.
                card.addView(Ui.text(this, "Hoy no hay buses programados en esta parada",
                        24, R.color.ink, Ui.WEIGHT_BOLD), margenSuperior(8));
                if (!r.llegadas.isEmpty()) {
                    BusHorarioCore.Llegada p = r.llegadas.get(0);
                    card.addView(Ui.text(this,
                            "El primero " + prefijoDia(p.fechaCivil, hoy) + ": "
                                    + p.hora + " · " + p.linea + " " + p.destino,
                            20, R.color.ink_muted, Ui.WEIGHT_SEMIBOLD), margenSuperior(4));
                }
                break;
            }
            case FUERA_DE_VIGENCIA: {
                // El feed caducó o aún no empieza: se avisa dentro de la
                // tarjeta, como el resto de estados, y nunca se inventan horas.
                card.addView(Ui.text(this, "Horario no vigente para esta fecha",
                        24, R.color.ink, Ui.WEIGHT_BOLD), margenSuperior(8));
                if (r.aviso != null) {
                    card.addView(Ui.text(this, r.aviso, 16, R.color.ink_muted,
                            Ui.WEIGHT_SEMIBOLD), margenSuperior(6));
                }
                break;
            }
            case SIN_HORARIO_PUBLICADO:
                // Día especial sin horas en el feed: no sabemos, no "no hay buses".
                card.addView(Ui.text(this, "No hay horario publicado para este día",
                        24, R.color.ink, Ui.WEIGHT_BOLD), margenSuperior(8));
                break;
            case SIN_PARADA:
            default:
                card.addView(Ui.text(this, "Esta parada no está en el horario oficial",
                        20, R.color.ink_muted, Ui.WEIGHT_SEMIBOLD), margenSuperior(8));
                break;
        }

        Ui.styleCard(v -> cargar(), card, 18f); // tocar una tarjeta también recalcula
        card.setLayoutParams(margenSuperior(12));
        return card;
    }

    /** "2026-12-03" o "2026-12-03T10:22:11Z" -> "3 dic 2026" (sin hora ISO). */
    static String fechaLarga(String iso) {
        String[] meses = {"ene", "feb", "mar", "abr", "may", "jun",
                "jul", "ago", "sep", "oct", "nov", "dic"};
        String soloFecha = iso.split("[T ]")[0]; // nunca exponer la hora ISO
        String[] p = soloFecha.split("-");
        if (p.length != 3) return iso;
        int m;
        try {
            m = Integer.parseInt(p[1]);
        } catch (NumberFormatException e) {
            return iso;
        }
        int d;
        try {
            d = Integer.parseInt(p[2]);
        } catch (NumberFormatException e) {
            return iso;
        }
        return d + " " + meses[Math.max(0, Math.min(11, m - 1))] + " " + p[0];
    }

    /**
     * Ficha interna de atribución (sin navegador: el quiosco está en LockTask).
     * La licencia LDA/MITRAMS exige atribución y enlace utilizables dentro de
     * la app. La familia puede abrir el QR en su móvil. Tocar la tarjeta
     * o el pie vuelve a los buses.
     */
    private void mostrarAtribucion() {
        if (horario == null) return;
        paradasScroll.setVisibility(View.GONE);
        ficha.setVisibility(View.VISIBLE);
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        int cp = Ui.dp(this, 18);
        card.setPadding(cp, cp, cp, Ui.dp(this, 14));

        TextView titulo = Ui.text(this, "DE DÓNDE SALEN LOS HORARIOS",
                22, R.color.ink, Ui.WEIGHT_HEAVY);
        titulo.setAccessibilityHeading(true);
        card.addView(titulo);
        // La licencia exige precisar si son datos en bruto o explotados.
        card.addView(Ui.text(this, horario.fuente,
                18, R.color.ink, Ui.WEIGHT_SEMIBOLD), margenSuperior(10));
        card.addView(Ui.text(this,
                "Datos explotados: esta tarjeta muestra un extracto derivado "
                + "del GTFS oficial (los datos en bruto), descargable en el "
                + "Punto de Acceso Nacional.",
                16, R.color.ink_muted, Ui.WEIGHT_SEMIBOLD), margenSuperior(6));

        // Destino oficial verificado en la licencia LDA (restricción 2).
        // Ruta informativa sin cambiar el quiosco: la ficha NO abre apps ni
        // navegador en este dispositivo; la familia escanea el QR con SU
        // móvil (o teclea la dirección) y abre allí el destino oficial.
        TextView enlace = Ui.text(this, "https://www.transportes.gob.es/",
                18, R.color.bus_amber, Ui.WEIGHT_BOLD);
        // No selectable: el renderizado de pruebas (Robolectric native) pierde
        // el texto de TextViews seleccionables tras el refresco de 60 s; la
        // familia abre el enlace desde el panel (botón probado).
        card.addView(enlace, margenSuperior(6));

        ImageView qr = new ImageView(this);
        BitmapDrawable codigo = new BitmapDrawable(getResources(), qrBitmap("https://www.transportes.gob.es/"));
        codigo.setFilterBitmap(false); // ampliar sin difuminar los módulos blancos y negros
        qr.setImageDrawable(codigo);
        qr.setScaleType(ImageView.ScaleType.FIT_XY);
        qr.setContentDescription("Código QR con la fuente oficial de los horarios");
        int qp = Ui.dp(this, 220);
        LinearLayout.LayoutParams qlp = new LinearLayout.LayoutParams(qp, qp);
        qlp.gravity = Gravity.CENTER_HORIZONTAL;
        qlp.topMargin = Ui.dp(this, 8);
        card.addView(qr, qlp);

        StringBuilder det = new StringBuilder();
        if (horario.napActualizado != null && !horario.napActualizado.isEmpty()) {
            // Dato oficial del publicador, leído en la ficha web del conjunto
            // en el portal del NAP. Va aparte de la fecha de generación.
            det.append("El portal del NAP anuncia la fuente actualizada el ")
                    .append(fechaLarga(horario.napActualizado)).append(".\n");
        }
        if (horario.generado != null && !horario.generado.isEmpty()) {
            // Es la fecha de generación del extracto empaquetado, no una fecha
            // oficial de actualización: el GTFS no trae feed_info y el
            // Ministerio no publica esa fecha dentro del fichero.
            det.append("Extracto del horario generado el ")
                    .append(fechaLarga(horario.generado)).append(".\n");
        }
        det.append(BusHorarioCore.avisoVigencia(horario)).append(".\n");
        det.append("Condiciones de reutilización (licencia LDA del MITRAMS): "
                + "se permite usar estos datos manteniendo esta atribución y el "
                + "enlace, sin distorsionarlos y manteniéndolos al día.\n");
        det.append("Este quiosco no tiene navegador y no abre otras apps: "
                + "la familia escanea el QR o escribe la dirección en SU móvil.");
        card.addView(Ui.text(this, det.toString(), 16, R.color.ink_muted,
                Ui.WEIGHT_SEMIBOLD), margenSuperior(10));
        card.addView(Ui.text(this, "Toca para volver a los buses.",
                16, R.color.bus_amber, Ui.WEIGHT_BOLD), margenSuperior(12));

        Ui.styleCard(v -> volverABuses(), card, 18f);
        ficha.addView(card);
        ficha.scrollTo(0, 0);
        estado.setText("fuente de datos");
        actualizarPie(null);
    }

    private void volverABuses() {
        ficha.setVisibility(View.GONE);
        ficha.removeAllViews();
        paradasScroll.setVisibility(View.VISIBLE);
        pintar();
    }

    private LinearLayout.LayoutParams margenSuperior(int dp) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = Ui.dp(this, dp);
        return lp;
    }

    /** Bitmap del QR (con zona de silencio) para una URL corta. */
    private static Bitmap qrBitmap(String texto) {
        boolean[][] m = QrCodeGen.modulos(texto);
        int q = 4;
        int n = m.length + 2 * q;
        Bitmap bmp = Bitmap.createBitmap(n, n, Bitmap.Config.ARGB_8888);
        bmp.eraseColor(Color.WHITE);
        for (int i = 0; i < m.length; i++) {
            for (int j = 0; j < m.length; j++) {
                if (m[i][j]) bmp.setPixel(j + q, i + q, Color.BLACK);
            }
        }
        return bmp;
    }

    /** "de mañana" / "de pasado mañana" / "del 13 dic" según la fecha civil. */
    private static String prefijoDia(int fechaCivil, int hoy) {
        String et = BusHorarioCore.etiquetaDia(fechaCivil, hoy);
        if (et.isEmpty()) return "de hoy";
        if (et.equals("mañana")) return "de mañana";
        if (et.equals("pasado mañana")) return "de pasado mañana";
        return "del " + et;
    }

    /** Los destinos largos aprovechan todo el ancho sin quitar espacio a la hora. */
    private View filaLlegada(BusHorarioCore.Llegada l, boolean conMinutos, int hoy) {
        String et = BusHorarioCore.etiquetaDia(l.fechaCivil, hoy);
        String izquierda = l.linea + " → " + l.destino + (et.isEmpty() ? "" : " (" + et + ")");
        TextView linea = Ui.text(this, izquierda, 24, R.color.ink, Ui.WEIGHT_HEAVY);
        boolean apilar = linea.getPaint().measureText(izquierda)
                > Ui.dp(this, getResources().getConfiguration().screenWidthDp);
        LinearLayout fila = new LinearLayout(this);
        fila.setOrientation(apilar ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        fila.setGravity(Gravity.CENTER_VERTICAL);
        if (apilar) fila.addView(linea);
        else fila.addView(linea, new LinearLayout.LayoutParams(
                0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));

        LinearLayout derecha = new LinearLayout(this);
        derecha.setOrientation(apilar ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
        derecha.setGravity(apilar ? Gravity.CENTER_VERTICAL : Gravity.END);
        TextView hora = Ui.text(this, l.hora, 30, R.color.bus_amber, Ui.WEIGHT_HEAVY);
        derecha.addView(hora);
        if (conMinutos) {
            TextView min = Ui.text(this, l.minPara <= 1 ? "ahora" : "en " + l.minPara + " min",
                    16, R.color.ink_muted, Ui.WEIGHT_SEMIBOLD);
            if (apilar) min.setPaddingRelative(Ui.dp(this, 12), 0, 0, 0);
            derecha.addView(min);
        }
        fila.addView(derecha);
        return fila;
    }

    @Override
    public boolean dispatchKeyEvent(android.view.KeyEvent event) {
        return Ui.blockVolumeKeys(this, event) || super.dispatchKeyEvent(event);
    }
}
