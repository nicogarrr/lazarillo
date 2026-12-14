package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.util.Arrays;
import java.util.Collections;

/**
 * «TOCA Y DI QUE SÍ»: interpretación de lo oído y máquina de estados del
 * turno. Lo que se protege aquí: sin toque y permiso no se escucha nunca,
 * un turno es una sola escucha (sin continua ni reinicio automático) y
 * una medicina jamás se marca con una negación o una frase ambigua.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class VoiceConfirmCoreTest {

    private static VoiceConfirmCore.Verdict parse(String... heard) {
        return VoiceConfirmCore.parse(VoiceConfirmCore.Prompt.MEDICATION, Arrays.asList(heard));
    }

    // ---- Lo oído -------------------------------------------------------

    @Test
    public void soloLaDeclaracionCompletaConfirmaUnaToma() {
        assertEquals(VoiceConfirmCore.Verdict.YES, parse("¡Sí, ya me la tomé!"));
        assertEquals(VoiceConfirmCore.Verdict.YES, parse("ya me la he tomado", "ya la tomé"));
        assertEquals(VoiceConfirmCore.Verdict.YES, parse("ya me lo tomé"));
        for (String raw : new String[]{"sí", "vale, hecho", "sí, ya me he levantado",
                "estoy despierta", "creo que sí", "¿Ya me la tomé?", "ya me la tomé?",
                "ya me la tomé ayer", "si me acuerdo mañana me la tomo", "dudo si me la he tomado"}) {
            assertEquals(raw, VoiceConfirmCore.Verdict.UNCLEAR, parse(raw));
        }
    }

    @Test
    public void hipotesisIncompletasOContradictoriasNoConfirman() {
        assertEquals(VoiceConfirmCore.Verdict.UNCLEAR, parse("ya me la tomé", "sí"));
        assertEquals(VoiceConfirmCore.Verdict.UNCLEAR, parse("¿cuál?", "ya me la tomé"));
        assertEquals(VoiceConfirmCore.Verdict.UNCLEAR, parse("ya me la tomé", null));
        assertEquals(VoiceConfirmCore.Verdict.NO, parse("creo que sí", "ya me la tomé", "no"));
    }

    @Test
    public void elDespertadorYElAvisoDeAyunasNoExigenUnaToma() {
        assertEquals(VoiceConfirmCore.Verdict.YES, VoiceConfirmCore.parse(
                VoiceConfirmCore.Prompt.ALARM, Arrays.asList("estoy despierta", "sí, ya me he levantado")));
        assertEquals(VoiceConfirmCore.Verdict.YES, VoiceConfirmCore.parse(
                VoiceConfirmCore.Prompt.FASTING, Arrays.asList("sí", "entendido", "vale, hecho")));
        assertEquals(VoiceConfirmCore.Verdict.UNCLEAR, VoiceConfirmCore.parse(
                VoiceConfirmCore.Prompt.FASTING, Collections.singletonList("estoy despierta")));
    }

    @Test
    public void noClaroNoConfirma() {
        assertEquals(VoiceConfirmCore.Verdict.NO, parse("no"));
        assertEquals(VoiceConfirmCore.Verdict.NO, parse("todavía no"));
        assertEquals(VoiceConfirmCore.Verdict.NO, parse("no me la he tomado"));
        assertEquals(VoiceConfirmCore.Verdict.NO, parse("luego, avísame"));
        assertEquals(VoiceConfirmCore.Verdict.NO, parse("espera un rato"));
    }

    @Test
    public void laNegacionGanaAunqueTambienSeOigaSi() {
        assertEquals(VoiceConfirmCore.Verdict.NO, parse("sí, no te preocupes"));
        assertEquals(VoiceConfirmCore.Verdict.NO, parse("vale, pero todavía no"));
        // Hipótesis alternativas del mismo audio: si una lee negación, no.
        assertEquals(VoiceConfirmCore.Verdict.NO, parse("sí", "si no"));
        assertEquals(VoiceConfirmCore.Verdict.NO, parse("ya me la tomé", "no me la tomé"));
    }

    @Test
    public void ambiguoOVacioNoConfirma() {
        assertEquals(VoiceConfirmCore.Verdict.UNCLEAR, parse(""));
        assertEquals(VoiceConfirmCore.Verdict.UNCLEAR, parse("la pastilla azul"));
        assertEquals(VoiceConfirmCore.Verdict.UNCLEAR, parse("silla"));
        assertEquals(VoiceConfirmCore.Verdict.UNCLEAR,
                VoiceConfirmCore.parse(VoiceConfirmCore.Prompt.MEDICATION, Collections.emptyList()));
        assertEquals(VoiceConfirmCore.Verdict.UNCLEAR, VoiceConfirmCore.parse(VoiceConfirmCore.Prompt.MEDICATION, null));
    }

    @Test
    public void normalizaAcentosYPuntuacion() {
        assertEquals("si ya me la tome",
                VoiceConfirmCore.normalize("¡Sí,  ya me la tomé!"));
        assertEquals("", VoiceConfirmCore.normalize(null));
    }

    // ---- El turno: solo tras toque y permiso ---------------------------

    @Test
    public void sinPermisoElToquePidePermisoYNoEscucha() {
        VoiceConfirmCore.Session s = new VoiceConfirmCore.Session();
        assertEquals(VoiceConfirmCore.Action.REQUEST_PERMISSION, s.tap(false, true));
        assertFalse(s.isListening());
        assertEquals(VoiceConfirmCore.State.WAITING_PERMISSION, s.state());
    }

    @Test
    public void permisoConcedidoTrasElToqueEmpiezaElTurnoPedido() {
        VoiceConfirmCore.Session s = new VoiceConfirmCore.Session();
        s.tap(false, true);
        assertEquals(VoiceConfirmCore.Action.START_LISTENING, s.permissionResult(true));
        assertTrue(s.isListening());
    }

    @Test
    public void permisoDenegadoNoEscuchaNunca() {
        VoiceConfirmCore.Session s = new VoiceConfirmCore.Session();
        s.tap(false, true);
        assertEquals(VoiceConfirmCore.Action.ANSWER_DENIED, s.permissionResult(false));
        assertFalse(s.isListening());
        assertEquals(VoiceConfirmCore.State.IDLE, s.state());
    }

    @Test
    public void conPermisoElToqueEscuchaUnaVez() {
        VoiceConfirmCore.Session s = new VoiceConfirmCore.Session();
        assertEquals(VoiceConfirmCore.Action.START_LISTENING, s.tap(true, true));
        // Tocar otra vez mientras escucha no reinicia ni encadena turnos.
        assertEquals(VoiceConfirmCore.Action.NONE, s.tap(true, true));
        assertTrue(s.isListening());
    }

    @Test
    public void sinReconocedorNoHayEscucha() {
        VoiceConfirmCore.Session s = new VoiceConfirmCore.Session();
        assertEquals(VoiceConfirmCore.Action.ANSWER_UNAVAILABLE, s.tap(true, false));
        assertFalse(s.isListening());
    }

    @Test
    public void resultadoSiConfirmaYNoSePuedeConfirmarDosVeces() {
        VoiceConfirmCore.Session s = new VoiceConfirmCore.Session();
        s.tap(true, true);
        assertEquals(VoiceConfirmCore.Action.CONFIRM_YES,
                s.result(VoiceConfirmCore.Verdict.YES));
        assertFalse(s.isListening());
        assertEquals(VoiceConfirmCore.Action.NONE, s.tap(true, true));
        assertEquals(VoiceConfirmCore.Action.NONE,
                s.result(VoiceConfirmCore.Verdict.YES));
    }

    @Test
    public void resultadoNoCierraElTurnoYExigeToqueNuevo() {
        VoiceConfirmCore.Session s = new VoiceConfirmCore.Session();
        s.tap(true, true);
        assertEquals(VoiceConfirmCore.Action.ANSWER_NO,
                s.result(VoiceConfirmCore.Verdict.NO));
        assertFalse(s.isListening());
        // Nada escucha solo: hace falta tocar otra vez.
        assertEquals(VoiceConfirmCore.Action.START_LISTENING, s.tap(true, true));
    }

    @Test
    public void errorYTimeoutCierranElTurnoSinReintentoAutomatico() {
        VoiceConfirmCore.Session s = new VoiceConfirmCore.Session();
        s.tap(true, true);
        assertEquals(VoiceConfirmCore.Action.ANSWER_UNCLEAR,
                s.error(VoiceConfirmCore.ERROR_NO_MATCH));
        assertFalse(s.isListening());

        s.tap(true, true);
        assertEquals(VoiceConfirmCore.Action.ANSWER_UNCLEAR, s.timeout());
        assertFalse(s.isListening());
        assertEquals(VoiceConfirmCore.State.IDLE, s.state());
    }

    @Test
    public void errorDePermisoSeCuentaComoDenegado() {
        VoiceConfirmCore.Session s = new VoiceConfirmCore.Session();
        s.tap(true, true);
        assertEquals(VoiceConfirmCore.Action.ANSWER_DENIED,
                s.error(VoiceConfirmCore.ERROR_INSUFFICIENT_PERMISSIONS));
    }

    @Test
    public void cancelarEscuchandoParaElMicrofono() {
        VoiceConfirmCore.Session s = new VoiceConfirmCore.Session();
        assertEquals(VoiceConfirmCore.Action.NONE, s.cancel());
        s.tap(true, true);
        assertEquals(VoiceConfirmCore.Action.STOP_LISTENING, s.cancel());
        assertFalse(s.isListening());
        // Un resultado tardío tras cancelar no confirma nada.
        assertEquals(VoiceConfirmCore.Action.NONE,
                s.result(VoiceConfirmCore.Verdict.YES));
    }

    @Test
    public void erroresDeIdiomaSonLosDelReintentoEnElDispositivo() {
        assertTrue(VoiceConfirmCore.isLanguageError(
                VoiceConfirmCore.ERROR_LANGUAGE_NOT_SUPPORTED));
        assertTrue(VoiceConfirmCore.isLanguageError(
                VoiceConfirmCore.ERROR_LANGUAGE_UNAVAILABLE));
        assertFalse(VoiceConfirmCore.isLanguageError(
                VoiceConfirmCore.ERROR_NO_MATCH));
        assertTrue(VoiceConfirmCore.MAX_LISTEN_MS <= 15_000L);
    }
}
