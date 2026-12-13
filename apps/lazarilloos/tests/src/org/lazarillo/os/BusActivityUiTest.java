package org.lazarillo.os;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import android.content.Context;
import android.graphics.Rect;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.ImageView;
import android.widget.ScrollView;
import android.widget.TextView;

import androidx.test.platform.app.InstrumentationRegistry;

import android.content.Intent;
import android.os.Looper;

import org.junit.After;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowLooper;

import java.util.concurrent.TimeUnit;

import static org.robolectric.Shadows.shadowOf;
import org.robolectric.annotation.GraphicsMode;

import java.util.ArrayList;
import java.util.List;

/**
 * Tarjeta de bus SEGÚN HORARIO (mejora F-GTFS) integrada en el quiosco:
 * capturas PNG reales de BusActivity y comprobación del texto de cada estado.
 * Dos bloques: estados con FIXTURE sintético (marcado) y capturas con el
 * extracto REAL del GTFS del NAP que viaja en res/raw/bus_horario.json
 * (vigencia 30 nov 2026 - 3 ene 2027; las fechas de los casos reales están
 * dentro). La regla de "pronto" (sin "en 1035 min" ni búhos de relleno) se
 * comprueba con el fixture.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class BusActivityUiTest {

    /**
     * FIXTURE SINTÉTICO (no es dato real): parada 140 "INSTITUTO" con línea 4
     * a las 8:00/8:15 de lunes a viernes y búho B4 a 25:10; festivo con viajes
     * el 6 dic; servicio especial SIN viajes el 25 dic (día sin horario
     * publicado). Vigencia 30 nov 2026 - 3 ene 2027.
     */
    private static final String FIXTURE = "{"
            + "\"fuente\":\"FIXTURE DE TEST · Powered by MITRAMS\","
            + "\"generado\":\"2026-12-03T10:22:11Z\","
            + "\"desde\":20261130,\"hasta\":20270103,"
            + "\"servicios\":{"
            + "  \"lv\":{\"dias\":[1,1,1,1,1,0,0],\"ini\":20261130,\"fin\":20270103,\"mas\":[],\"menos\":[20261225],\"viajes\":100},"
            + "  \"fest\":{\"dias\":[0,0,0,0,0,0,0],\"ini\":20261130,\"fin\":20270103,\"mas\":[20261206],\"menos\":[],\"viajes\":50},"
            + "  \"esp\":{\"dias\":[0,0,0,0,0,0,0],\"ini\":20261130,\"fin\":20270103,\"mas\":[20261225],\"menos\":[],\"viajes\":0}"
            + "},"
            + "\"paradas\":{"
            + "  \"140\":{\"nombre\":\"INSTITUTO\",\"lineas\":["
            + "    {\"linea\":\"4\",\"destino\":\"VIESQUES\",\"servicio\":\"lv\",\"min\":[480,495]},"
            + "    {\"linea\":\"4\",\"destino\":\"VIESQUES\",\"servicio\":\"fest\",\"min\":[600]},"
            + "    {\"linea\":\"B4\",\"destino\":\"VEGA\",\"servicio\":\"lv\",\"min\":[1510]}"
            + "  ]}"
            + "}}";

    private static Context ctx() {
        return InstrumentationRegistry.getInstrumentation().getTargetContext();
    }

    @After
    public void reset() {
        BusActivity.horarioPrueba = null;
        BusActivity.fechaPrueba = -1;
        BusActivity.minutosPrueba = -1;
        LazarilloStore.saveBusStops(ctx(), new ArrayList<>());
    }

    private void paradas(int... ids) {
        List<LazarilloStore.BusStop> list = new ArrayList<>();
        for (int id : ids) list.add(new LazarilloStore.BusStop(id, "Parada " + id));
        LazarilloStore.saveBusStops(ctx(), list);
    }

    private List<String> textos(View v) {
        List<String> out = new ArrayList<>();
        if (v instanceof TextView) out.add(((TextView) v).getText().toString());
        if (v instanceof ViewGroup) {
            ViewGroup g = (ViewGroup) v;
            for (int i = 0; i < g.getChildCount(); i++) out.addAll(textos(g.getChildAt(i)));
        }
        return out;
    }

    private static ImageView buscarImagen(View v, String descripcion) {
        if (v instanceof ImageView
                && descripcion.contentEquals(String.valueOf(v.getContentDescription()))) {
            return (ImageView) v;
        }
        if (v instanceof android.view.ViewGroup) {
            android.view.ViewGroup g = (android.view.ViewGroup) v;
            for (int i = 0; i < g.getChildCount(); i++) {
                ImageView r = buscarImagen(g.getChildAt(i), descripcion);
                if (r != null) return r;
            }
        }
        return null;
    }

    private static boolean algunoContiene(List<String> textos, String trozo) {
        for (String t : textos) if (t.contains(trozo)) return true;
        return false;
    }

    /** Monta la pantalla con el FIXTURE y la hora fijas y devuelve sus textos. */
    private List<String> montarConFixture(String nombrePng, int fecha, int minutos) throws Exception {
        BusActivity.horarioPrueba = BusHorarioCore.cargar(FIXTURE);
        BusActivity.fechaPrueba = fecha;
        BusActivity.minutosPrueba = minutos;
        BusActivity activity = Robolectric.buildActivity(BusActivity.class).setup().get();
        View decor = activity.getWindow().getDecorView();
        List<String> textos = textos(decor);
        Screenshot.capture(decor, nombrePng);
        return textos;
    }

    /** Monta la pantalla con el extracto REAL de res/raw y la hora fija. */
    private List<String> montarConHorarioReal(String nombrePng, int fecha, int minutos) {
        BusActivity.horarioPrueba = null; // fuerza leer res/raw/bus_horario.json
        BusActivity.fechaPrueba = fecha;
        BusActivity.minutosPrueba = minutos;
        BusActivity activity = Robolectric.buildActivity(BusActivity.class).setup().get();
        View decor = activity.getWindow().getDecorView();
        List<String> textos = textos(decor);
        try {
            Screenshot.capture(decor, nombrePng);
        } catch (Exception e) {
            throw new AssertionError("captura fallida", e);
        }
        return textos;
    }

    /** El helper PNG mide 1080×2400; a xxhdpi eso son 360×800 dp, no una pantalla gigante. */
    private View movilConLetraGrande() throws Exception {
        org.robolectric.RuntimeEnvironment.setFontScale(1.3f);
        paradas(140, 77);
        BusActivity.horarioPrueba = BusHorarioCore.cargar(
                FIXTURE.replace("VIESQUES", "CAMPUS UNIVERSITARIO DE VIESQUES"));
        BusActivity.fechaPrueba = 20261210;
        BusActivity.minutosPrueba = 475;
        return Robolectric.buildActivity(BusActivity.class).setup().get().getWindow().getDecorView();
    }

    private static void visible(TextView text) {
        Rect rect = new Rect();
        assertTrue("No se ve completo: " + text.getText(),
                text.getHeight() >= text.getLineHeight() && text.getGlobalVisibleRect(rect)
                        && rect.height() == text.getHeight());
    }

    private static ScrollView panelDe(View contenido) {
        View contenedor = contenido;
        while (!(contenedor instanceof ScrollView) && contenedor.getParent() instanceof View)
            contenedor = (View) contenedor.getParent();
        assertTrue("El contenido no cabe y no se puede desplazar", contenedor instanceof ScrollView);
        ScrollView scroll = (ScrollView) contenedor;
        assertTrue("Debe haber contenido más abajo", scroll.canScrollVertically(1));
        return scroll;
    }

    @Test
    @Config(sdk = 34, qualifiers = "w360dp-h800dp-xxhdpi")
    public void ultimaParadaAlcanzableConLetraGrande() throws Exception {
        View decor = movilConLetraGrande();
        Screenshot.capture(decor, "bus-movil-paradas");
        TextView destino = buscarTexto(decor, "CAMPUS UNIVERSITARIO");
        TextView ultima = buscarTexto(decor, "Esta parada no está");
        ScrollView scroll = panelDe(ultima);
        assertTrue("El destino debe caber entero", destino.getLayout().getHeight() <= destino.getHeight());
        assertTrue(buscarTexto(decor, "PARADA 140").createAccessibilityNodeInfo().isHeading());
        assertTrue(buscarTexto(decor, "PARADA 77").createAccessibilityNodeInfo().isHeading());
        visible(destino);
        visible(buscarTexto(decor, "8:00"));
        // Acciones que expone Android al lector, sin un servicio TalkBack real.
        AccessibilityNodeInfo nodo = scroll.createAccessibilityNodeInfo();
        assertTrue(nodo.isScrollable());
        assertTrue(nodo.getActionList().contains(AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_FORWARD));
        assertTrue(scroll.performAccessibilityAction(AccessibilityNodeInfo.ACTION_SCROLL_FORWARD, null));
        ShadowLooper.shadowMainLooper().idleFor(1, TimeUnit.SECONDS);
        scroll.computeScroll();
        visible(ultima);
        visible(buscarTexto(decor, "Powered by MITRAMS"));
        visible(buscarTexto(decor, "VOLVER AL INICIO"));
        ShadowLooper.shadowMainLooper().idleFor(61, TimeUnit.SECONDS);
        Screenshot.capture(decor, "bus-movil-ultima");
        assertTrue("No volver al inicio cada minuto", scroll.getScrollY() > 0);
        visible(buscarTexto(decor, "Esta parada no está"));
    }

    @Test
    @Config(sdk = 34, qualifiers = "w360dp-h800dp-xxhdpi")
    public void fichaDeFuenteLegibleYConVueltaAccesible() throws Exception {
        View decor = movilConLetraGrande();
        Screenshot.capture(decor, "bus-movil-inicio");
        TextView pie = buscarTexto(decor, "transportes.gob.es");
        TextView parada = buscarTexto(decor, "PARADA 140");
        ScrollView lista = panelDe(buscarTexto(decor, "PARADA 77"));
        // Un deslizamiento sobre la tarjeta pulsable no debe activarla.
        long inicio = android.os.SystemClock.uptimeMillis();
        int[] eventos = {MotionEvent.ACTION_DOWN, MotionEvent.ACTION_MOVE,
                MotionEvent.ACTION_MOVE, MotionEvent.ACTION_UP};
        for (int i = 0; i < eventos.length; i++) {
            MotionEvent e = MotionEvent.obtain(inicio, inicio + i * 50, eventos[i],
                    lista.getWidth() / 2f, lista.getHeight() * (0.8f - i * 0.2f), 0);
            lista.dispatchTouchEvent(e);
            e.recycle();
        }
        int posicion = lista.getScrollY();
        assertTrue("No se pudo desplazar con el dedo", posicion > 0);
        assertTrue("Deslizar no debe repintar la lista", parada.isShown());
        assertTrue(pie.isFocusable());
        assertTrue(pie.performAccessibilityAction(AccessibilityNodeInfo.ACTION_CLICK, null));
        Screenshot.capture(decor, "bus-movil-fuente");
        visible(buscarTexto(decor, "DE DÓNDE SALEN"));
        assertFalse("No mezclar paradas y ficha", lista.isShown());
        assertTrue(pie.getText().toString().contains("Volver a los buses"));
        ImageView qr = buscarImagen(decor, "Código QR con la fuente oficial de los horarios");
        Rect rect = new Rect();
        qr.getDrawingRect(rect);
        qr.requestRectangleOnScreen(rect, true);
        assertTrue(qr.getGlobalVisibleRect(rect) && rect.width() == qr.getWidth()
                && rect.height() == qr.getHeight() && qr.getHeight() == Ui.dp(ctx(), 220));
        Screenshot.capture(decor, "bus-movil-qr");
        TextView vuelta = buscarTexto(decor, "Toca para volver a los buses.");
        ScrollView ficha = panelDe(vuelta);
        ficha.scrollTo(0, ficha.getChildAt(0).getHeight());
        visible(vuelta);
        visible(pie);
        visible(buscarTexto(decor, "VOLVER AL INICIO"));
        assertTrue(pie.performAccessibilityAction(AccessibilityNodeInfo.ACTION_CLICK, null));
        Screenshot.capture(decor, "bus-movil-vuelta");
        assertTrue(lista.isShown() && lista.getScrollY() == posicion);
        assertTrue(pie.getText().toString().contains("Ver fuente y licencia"));
        assertTrue(pie.getText().toString().contains("Horario oficial del"));
    }

    @Test
    public void diaLaborableMuestraProximosSegunHorario() throws Exception {
        paradas(140);
        List<String> t = montarConFixture("bus-ok", 20261210, 475); // jueves 7:55
        assertTrue(algunoContiene(t, "según horario"));
        assertTrue(algunoContiene(t, "PARADA 140"));
        assertTrue(algunoContiene(t, "4 → VIESQUES"));
        assertTrue(algunoContiene(t, "8:00"));
        assertTrue(algunoContiene(t, "en 5 min"));
        assertTrue(algunoContiene(t, "Powered by MITRAMS"));
        assertTrue(algunoContiene(t, "transportes.gob.es"));
    }

    @Test
    public void noRellenaConBuhoLejanoNiMinutosDeRelleno() throws Exception {
        paradas(140);
        // Jueves 7:55: hay buses próximos (8:00, 8:15); el búho de la 1:10
        // (1035 min) NO debe aparecer rellenando la lista.
        List<String> t = montarConFixture("bus-sin-relleno", 20261210, 475);
        assertFalse(algunoContiene(t, "1035"));
        assertFalse(algunoContiene(t, "B4 → VEGA (mañana)"));
    }

    @Test
    public void siguienteLejanoMuestraSuHoraSinMinutos() throws Exception {
        paradas(140);
        // Jueves 5:00 de la madrugada: el siguiente bus es el de las 8:00, a
        // 180 min (> ventana "pronto"). El core devuelve OK y la tarjeta
        // muestra su hora SIN minutos: nunca "en 180 min".
        List<String> t = montarConFixture("bus-siguiente-lejano", 20261210, 300);
        assertTrue(algunoContiene(t, "según horario"));
        assertTrue(algunoContiene(t, "4 → VIESQUES"));
        assertTrue(algunoContiene(t, "8:00"));
        assertFalse(algunoContiene(t, "180"));
        assertFalse(algunoContiene(t, "en 195 min"));
    }

    @Test
    public void diaSinServicioLoDiceYOfreceElPrimeroDeManana() throws Exception {
        paradas(140);
        // Domingo 13 dic 10:00: no para ningún bus en la parada; se dice y se
        // ofrece el primero de mañana (lunes 8:00), con hora y sin minutos.
        List<String> t = montarConFixture("bus-sin-servicio-hoy", 20261213, 600);
        assertTrue(algunoContiene(t, "Hoy no hay buses programados en esta parada"));
        assertTrue(algunoContiene(t, "El primero de mañana: 8:00 · 4 VIESQUES"));
        assertFalse(algunoContiene(t, "Esta parada no está en el horario oficial"));
        assertFalse(algunoContiene(t, "en 1320 min"));
    }

    @Test
    public void sinMasHoyNoPrometeQueNoCirculen() throws Exception {
        paradas(140);
        List<String> t = montarConFixture("bus-sin-mas-hoy", 20261210, 1200); // jueves 20:00
        assertTrue(algunoContiene(t, "No quedan buses programados hoy"));
        assertTrue(algunoContiene(t, "El primero de mañana:"));
    }

    @Test
    public void diaSinHorarioPublicadoLoDiceSinAfirmar() throws Exception {
        paradas(140);
        List<String> t = montarConFixture("bus-sin-horario-publicado", 20261225, 600); // Navidad
        assertTrue(algunoContiene(t, "No hay horario publicado para este día"));
    }

    @Test
    public void fueraDeVigenciaAvisaYNoEnsenaHoras() throws Exception {
        paradas(140);
        List<String> t = montarConFixture("bus-fuera-vigencia", 20270110, 600); // 10 ene 2027
        assertTrue(algunoContiene(t, "Horario no vigente para esta fecha"));
        assertTrue(algunoContiene(t, "horario caducado"));
    }

    @Test
    public void paradaQueNoExisteLoDice() throws Exception {
        paradas(9999);
        List<String> t = montarConFixture("bus-sin-parada", 20261210, 475);
        assertTrue(algunoContiene(t, "Esta parada no está en el horario oficial"));
    }

    @Test
    public void sinParadasGuardadasLoExplica() throws Exception {
        paradas();
        List<String> t = montarConFixture("bus-sin-paradas-guardadas", 20261210, 475);
        assertTrue(algunoContiene(t, "La familia aún no guardó tus paradas de bus."));
        assertTrue(algunoContiene(t, "Powered by MITRAMS"));
        assertFalse(algunoContiene(t, "Horario oficial del"));
    }

    @Test
    public void atribucionTappableMuestraFuenteEnlaceLicenciaYFecha() throws Exception {
        paradas(140);
        BusActivity.horarioPrueba = BusHorarioCore.cargar(FIXTURE);
        BusActivity.fechaPrueba = 20261210;
        BusActivity.minutosPrueba = 475;
        BusActivity activity = Robolectric.buildActivity(BusActivity.class).setup().get();
        View decor = activity.getWindow().getDecorView();
        TextView pie = buscarTexto(decor, "transportes.gob.es");
        assertTrue("el pie con la atribución existe", pie != null);
        pie.performClick();
        List<String> t = textos(decor);
        assertTrue(algunoContiene(t, "DE DÓNDE SALEN LOS HORARIOS"));
        assertTrue(algunoContiene(t, "https://www.transportes.gob.es/"));
        assertTrue(algunoContiene(t, "Datos explotados"));
        assertTrue(algunoContiene(t, "datos en bruto"));
        assertTrue(algunoContiene(t, "Extracto del horario generado el 3 dic 2026"));
        assertFalse(algunoContiene(t, "10:22")); // la hora ISO no se expone
        // Ruta informativa sin abrir apps: QR en la propia ficha, y la fecha
        // oficial del NAP va aparte de la de generación cuando consta.
        assertTrue(buscarImagen(decor, "Código QR con la fuente oficial de los horarios") != null);
        assertTrue(algunoContiene(t, "MITRAMS"));
        assertTrue(algunoContiene(t, "sin distorsionarlos"));
        Screenshot.capture(decor, "bus-atribucion");
    }

    @Test
    public void ahoraSeCalculaEnEuropeMadridAunqueElTelefonoViaje() {
        java.util.TimeZone original = java.util.TimeZone.getDefault();
        try {
            java.util.TimeZone.setDefault(java.util.TimeZone.getTimeZone("America/New_York"));
            // 10 dic 2026 13:30 en Europe/Madrid = 12:30 UTC (invierno, UTC+1).
            java.util.Calendar utc = java.util.Calendar.getInstance(
                    java.util.TimeZone.getTimeZone("UTC"));
            utc.set(2026, 11, 10, 12, 30, 0);
            utc.set(java.util.Calendar.MILLISECOND, 0);
            int[] a = BusActivity.ahoraMadrid(utc.getTimeInMillis());
            org.junit.Assert.assertEquals(20261210, a[0]);
            org.junit.Assert.assertEquals(13 * 60 + 30, a[1]);
        } finally {
            java.util.TimeZone.setDefault(original);
        }
    }

    private static TextView buscarTexto(View v, String trozo) {
        if (v instanceof TextView
                && ((TextView) v).getText().toString().contains(trozo)) {
            return (TextView) v;
        }
        if (v instanceof ViewGroup) {
            ViewGroup g = (ViewGroup) v;
            for (int i = 0; i < g.getChildCount(); i++) {
                TextView r = buscarTexto(g.getChildAt(i), trozo);
                if (r != null) return r;
            }
        }
        return null;
    }

    @Test
    public void laFichaAguantaElRefrescoDeLos60s() throws Exception {
        paradas(140);
        BusActivity.horarioPrueba = BusHorarioCore.cargar(FIXTURE);
        BusActivity.fechaPrueba = 20261210;
        BusActivity.minutosPrueba = 475;
        BusActivity activity = Robolectric.buildActivity(BusActivity.class).setup().get();
        View decor = activity.getWindow().getDecorView();
        TextView pie = buscarTexto(decor, "transportes.gob.es");
        assertTrue(pie != null);
        pie.performClick();
        assertTrue(algunoContiene(textos(decor), "DE DÓNDE SALEN LOS HORARIOS"));
        // Pasa el refresco periódico con la ficha abierta: no debe cerrarse.
        ShadowLooper.shadowMainLooper().idleFor(61, TimeUnit.SECONDS);
        List<String> t = textos(decor);
        assertTrue(algunoContiene(t, "DE DÓNDE SALEN LOS HORARIOS"));
        assertTrue(algunoContiene(t, "https://www.transportes.gob.es/"));
        decor.invalidate();
        ShadowLooper.runUiThreadTasks();
        Screenshot.capture(decor, "bus-ficha-aguanta-refresco");
    }

    @Test
    public void realBuhoDePasadoMananaNoSeLlamaManana() {
        // Regresión [medido 10 dic]: parada 623 (RESIDENCIA EL CARMEN) el
        // 10 dic 2026 a las 23:50: la primera salida es el B3 del día de
        // servicio 11 a las 24:49, es decir, el 12 dic a las 0:09 civil:
        // es PASADO mañana, no "mañana".
        paradas(623);
        BusActivity.horarioPrueba = null; // fuerza leer res/raw/bus_horario.json
        BusActivity.fechaPrueba = 20261210;
        BusActivity.minutosPrueba = 1430; // 23:50
        BusActivity activity = Robolectric.buildActivity(BusActivity.class).setup().get();
        View decor = activity.getWindow().getDecorView();
        List<String> t = textos(decor);
        assertTrue(algunoContiene(t, "Hoy no hay buses programados en esta parada"));
        assertTrue(algunoContiene(t, "El primero de pasado mañana: 0:09 · B3 MONTEVIL"));
        assertFalse(algunoContiene(t, "El primero de mañana:"));
        try {
            Screenshot.capture(decor, "bus-pasado-manana");
        } catch (Exception e) {
            throw new AssertionError("captura fallida", e);
        }
    }

    // --- Capturas con el extracto REAL del GTFS del NAP (res/raw) ---

    @Test
    public void realAtribucionConExtractoReal() {
        paradas(140);
        BusActivity.horarioPrueba = null; // fuerza leer res/raw/bus_horario.json
        BusActivity.fechaPrueba = 20261210;
        BusActivity.minutosPrueba = 810;
        BusActivity activity = Robolectric.buildActivity(BusActivity.class).setup().get();
        View decor = activity.getWindow().getDecorView();
        TextView pie = buscarTexto(decor, "transportes.gob.es");
        assertTrue(pie != null);
        pie.performClick();
        List<String> t = textos(decor);
        assertTrue(algunoContiene(t, "EMTUSA (Ayuntamiento de Gijón)"));
        assertTrue(algunoContiene(t, "https://www.transportes.gob.es/"));
        assertTrue(algunoContiene(t, "Extracto del horario generado el 3 dic 2026"));
        // Fecha oficial del portal NAP conservada aparte, no como sustituto.
        assertTrue(algunoContiene(t,
                "El portal del NAP anuncia la fuente actualizada el 3 dic 2026"));
        assertTrue(buscarImagen(decor, "Código QR con la fuente oficial de los horarios") != null);
        try {
            Screenshot.capture(decor, "bus-real-atribucion");
        } catch (Exception e) {
            throw new AssertionError("captura fallida", e);
        }
    }


    @Test
    public void realLaborableDosParadas() {
        paradas(140, 77);
        List<String> t = montarConHorarioReal("bus-real-laborable", 20261210, 810); // 10 dic 13:30
        assertTrue(algunoContiene(t, "PARADA 140"));
        assertTrue(algunoContiene(t, "PARADA 77"));
        assertTrue(algunoContiene(t, "EMTUSA (Ayuntamiento de Gijón)"));
        assertTrue(algunoContiene(t, "Powered by MITRAMS"));
        assertTrue(algunoContiene(t, "transportes.gob.es"));
    }

    @Test
    public void realBuhoViernesNoche() {
        paradas(77);
        List<String> t = montarConHorarioReal("bus-real-buho", 20261211, 1430); // 11 dic 23:50
        assertTrue(algunoContiene(t, "B4 → VEGA (mañana)"));
        assertTrue(algunoContiene(t, "0:01"));
        assertTrue(algunoContiene(t, "en 11 min"));
    }

    @Test
    public void realNavidadSinHorarioPublicado() {
        paradas(140);
        List<String> t = montarConHorarioReal("bus-real-25dic", 20261225, 600); // 25 dic 10:00
        assertTrue(algunoContiene(t, "No hay horario publicado para este día"));
        assertTrue(algunoContiene(t, "no tiene horario publicado en el feed oficial"));
    }
}
