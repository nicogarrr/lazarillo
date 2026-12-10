package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

import java.util.Collections;

/**
 * Modo exterior (A2, 10 dic 2026): SALIDA de la geocerca 'home' con fixes
 * aptos + pérdida de pulsera CONFIRMADA (no_fix/offline fresco) continua ≥ 5
 * min + fuera sostenido ≥ 5 min con ≥ 2 observaciones aptas distintas → GPS
 * del móvil. La UWB en casa manda sobre el GPS; sin muestra apta nunca se
 * declara nada; sin zona home la función está apagada.
 *
 * Cobertura pedida por la auditoría del 10 dic 2026 (cuatro rondas): fix de 31
 * min y GPS impreciso no evalúan; pérdida FRESCA exigida en el tick de
 * activación con huecos desconocidos que invalidan el reloj (dato caducado
 * y fetch fallido); un fix releído no es observación nueva; los fixes
 * inaptos no tocan el fence de exterior; retirada de home con exterior
 * restaurado; exterior activo + sync reciente + GPS ausente no rotula
 * exterior en familia (BandStatusScreenTest.exteriorFresco*). Tercera
 * ronda: la publicación del modo exige el fix apto del MISMO tick (fix
 * reciente impreciso o GPS ausente ⇒ sin_posicion sin coordenadas); los
 * fixes se comparan por reloj monotónico estrictamente creciente; las
 * fechas FUTURAS no son frescura (ni pulsera ni presentación). Cuarta
 * ronda: una restauración tras reinicio no hereda cronómetros (tramo ni
 * reloj de pérdida), un "fuera" sin tramo abierto lo abre con esa
 * observación, y los dos temporizadores se miden en monotónico para que
 * un ajuste del reloj de pared no simule cinco minutos de evidencia.
 */
public class OutdoorCoreTest {

    private static final long T0 = 1_700_000_000_000L;
    private static final long L = OutdoorCore.TAG_LOST_MS;
    private static final int FS = OutdoorCore.FENCE_SIN_MUESTRA;
    private static final int FF = OutdoorCore.FENCE_FUERA;
    private static final int FD = OutdoorCore.FENCE_DENTRO;
    private static final int FZ = OutdoorCore.FENCE_SIN_ZONA;
    private static final int TD = OutdoorCore.TAG_DESCONOCIDA;
    private static final int TO = OutdoorCore.TAG_OK;
    private static final int TP = OutdoorCore.TAG_PERDIDA;

    @Test
    public void fixAptoExigeFrescuraYPrecision() {
        assertTrue(OutdoorCore.fixAptoParaExterior(5 * 60_000L, true, 12f));
        assertTrue(OutdoorCore.fixAptoParaExterior(OutdoorCore.FIX_MAX_AGE_MS, true, 100f));
        // 31 min sin fix: vencido, no alimenta la geocerca de exterior.
        assertFalse(OutdoorCore.fixAptoParaExterior(31 * 60_000L, true, 12f));
        // GPS impreciso (red, kilómetros): tampoco.
        assertFalse(OutdoorCore.fixAptoParaExterior(60_000L, true, 1500f));
        assertFalse(OutdoorCore.fixAptoParaExterior(60_000L, false, 0f));
    }

    @Test
    public void estadoTagDistinguePerdidaConfirmadaDeDesconocida() {
        long now = T0;
        assertEquals(TO, OutdoorCore.estadoTagDesdeNube("ok", now - 60_000L, now));
        assertEquals(TP, OutdoorCore.estadoTagDesdeNube("no_fix", now - 60_000L, now));
        assertEquals(TP, OutdoorCore.estadoTagDesdeNube("offline", now - 60_000L, now));
        // Dato caducado (>10 min): desconocida, NO pérdida confirmada.
        assertEquals(TD, OutdoorCore.estadoTagDesdeNube("no_fix",
                now - 31 * 60_000L, now));
        // Fetch fallido (caché vaciada) o sin pulsera: desconocida.
        assertEquals(TD, OutdoorCore.estadoTagDesdeNube("", 0, now));
        assertEquals(TD, OutdoorCore.estadoTagDesdeNube("", now - 60_000L, now));
        assertEquals(TD, OutdoorCore.estadoTagDesdeNube("ok", 0, now));
    }

    @Test
    public void dentroDeCasaNuncaEsExterior() {
        OutdoorCore o = new OutdoorCore();
        assertFalse(o.evaluar(FD, TP, T0, T0, T0));
        assertFalse(o.evaluar(FD, TP, T0 + 60_000L, T0 + 30 * 60_000L, T0 + 30 * 60_000L));
        assertFalse(o.esExterior());
    }

    @Test
    public void salidaConPerdidaConfirmadaYDosObservacionesDeclaraExterior() {
        OutdoorCore o = new OutdoorCore();
        o.evaluar(FD, TO, T0 - 60_000L, T0 - 60_000L, T0 - 60_000L);
        // Sale: primera observación fuera + pulsera pasa a no_fix confirmado.
        assertFalse(o.evaluar(FF, TP, T0, T0, T0));
        // El MISMO fix releído cada tick NO es observación nueva: 30 min
        // después sigue sin activar por mucho que los temporizadores corran.
        assertFalse(o.evaluar(FF, TP, T0, T0 + 30 * 60_000L, T0 + 30 * 60_000L));
        assertFalse(o.esExterior());
        // Una segunda observación distinta tras un hueco > 30 min rompe el
        // tramo sostenido: tampoco activa (empieza tramo nuevo).
        assertFalse(o.evaluar(FF, TP, T0 + 31 * 60_000L, T0 + 31 * 60_000L, T0 + 31 * 60_000L));
        assertFalse(o.esExterior());
        // Otra observación a los 5 min del nuevo tramo: dos observaciones,
        // fuera sostenido 5 min y pérdida confirmada continua: activa.
        assertTrue(o.evaluar(FF, TP, T0 + 36 * 60_000L, T0 + 36 * 60_000L, T0 + 36 * 60_000L));
        assertTrue(o.esExterior());
        // Estable en ticks siguientes.
        assertFalse(o.evaluar(FF, TP, T0 + 37 * 60_000L, T0 + 37 * 60_000L, T0 + 37 * 60_000L));
        assertTrue(o.esExterior());
    }

    @Test
    public void laPerdidaTieneQueEstarConfirmadaEnElTickDeActivacion() {
        // Secuencia exacta de la auditoría: PERDIDA en t0, DESCONOCIDA a los
        // 5 min (dato caducado o fetch fallido): NO activa, y el hueco no
        // suma al reloj.
        OutdoorCore o = new OutdoorCore();
        assertFalse(o.evaluar(FF, TP, T0, T0, T0));
        assertFalse(o.evaluar(FF, TD, T0 + L, T0 + L, T0 + L));
        assertFalse(o.esExterior());
        // La pérdida vuelve confirmada: el reloj empieza de cero.
        assertFalse(o.evaluar(FF, TP, T0 + L + 60_000L, T0 + L + 60_000L, T0 + L + 60_000L));
        assertFalse(o.esExterior());
        // 5 min de confirmación continua después: activa.
        assertTrue(o.evaluar(FF, TP, T0 + 2 * L + 60_000L, T0 + 2 * L + 60_000L, T0 + 2 * L + 60_000L));
        assertTrue(o.esExterior());
    }

    @Test
    public void tagDesconocidaNuncaActivaExterior() {
        OutdoorCore o = new OutdoorCore();
        o.evaluar(FD, TO, T0, T0, T0);
        for (int i = 1; i <= 10; i++) {
            long t = T0 + i * 10 * 60_000L;
            assertFalse(o.evaluar(FF, TD, t, t, t));
        }
        assertFalse(o.esExterior());
    }

    @Test
    public void arranqueFueraSinEntradaPreviaNecesitaDosObservacionesYTemporizadores() {
        OutdoorCore o = new OutdoorCore();
        assertFalse(o.evaluar(FF, TP, T0, T0, T0));
        assertFalse(o.esExterior());
        // Segunda observación a los 4 min: fuera aún no sostenido 5 min.
        assertFalse(o.evaluar(FF, TP, T0 + 4 * 60_000L, T0 + 4 * 60_000L, T0 + 4 * 60_000L));
        // Tercera a los 5 min: activa.
        assertTrue(o.evaluar(FF, TP, T0 + L, T0 + L, T0 + L));
        assertTrue(o.esExterior());
    }

    @Test
    public void huecoLargoSinObservacionRompeElFueraSostenido() {
        OutdoorCore o = new OutdoorCore();
        assertFalse(o.evaluar(FF, TP, T0, T0, T0));
        // 40 min sin observación apta (> OBS_GAP_MAX_MS): el tramo se rompe.
        assertFalse(o.evaluar(FF, TP, T0 + 40 * 60_000L, T0 + 40 * 60_000L, T0 + 40 * 60_000L));
        assertFalse(o.esExterior());
        // Otra observación a los 5 min del nuevo tramo: ahora sí.
        assertTrue(o.evaluar(FF, TP, T0 + 45 * 60_000L, T0 + 45 * 60_000L, T0 + 45 * 60_000L));
        assertTrue(o.esExterior());
    }

    @Test
    public void politicaDeReinicioDentroPersistidoYLuegoFuera() {
        // Antes del reinicio estábamos dentro (persistido); la primera
        // observación apta nueva fuera cuenta como salida observada, pero la
        // activación sigue exigiendo dos observaciones y los dos relojes.
        OutdoorCore o = new OutdoorCore();
        o.restaurar(1, -1, 0, -1, -1, -1, false, -1);
        assertFalse(o.evaluar(FF, TP, T0, T0, T0));
        assertFalse(o.esExterior());
        assertFalse(o.evaluar(FF, TP, T0 + 4 * 60_000L, T0 + 4 * 60_000L, T0 + 4 * 60_000L));
        assertTrue(o.evaluar(FF, TP, T0 + L, T0 + L, T0 + L));
        assertTrue(o.esExterior());
    }

    @Test
    public void laVueltaACasaApagaElModo() {
        OutdoorCore o = new OutdoorCore();
        o.evaluar(FF, TP, T0, T0, T0);
        o.evaluar(FF, TP, T0 + L, T0 + L, T0 + L);
        assertTrue(o.esExterior());
        assertTrue(o.evaluar(FD, TP, T0 + 2 * L, T0 + 2 * L, T0 + 2 * L));
        assertFalse(o.esExterior());
    }

    @Test
    public void laPulseraRecuperadaApagaElModoAunqueElGpsDigaFuera() {
        OutdoorCore o = new OutdoorCore();
        o.evaluar(FF, TP, T0, T0, T0);
        o.evaluar(FF, TP, T0 + L, T0 + L, T0 + L);
        assertTrue(o.esExterior());
        // GPS clavado fuera al volver: la UWB manda y apaga el modo.
        assertTrue(o.evaluar(FS, TO, T0 + 2 * L, T0 + 2 * L, T0 + 2 * L));
        assertFalse(o.esExterior());
    }

    @Test
    public void sinMuestraGpsNoSeDeclaraNada() {
        OutdoorCore o = new OutdoorCore();
        assertFalse(o.evaluar(FS, TP, -1, T0, T0));
        assertFalse(o.evaluar(FS, TP, -1, T0 + 30 * 60_000L, T0 + 30 * 60_000L));
        assertFalse(o.esExterior());
        // Con el modo ya activo, perder el GPS lo conserva (histéresis).
        o.evaluar(FF, TP, T0 + 40 * 60_000L, T0 + 40 * 60_000L, T0 + 40 * 60_000L);
        o.evaluar(FF, TP, T0 + 40 * 60_000L + L, T0 + 40 * 60_000L + L, T0 + 40 * 60_000L + L);
        assertTrue(o.esExterior());
        assertFalse(o.evaluar(FS, TP, -1, T0 + 41 * 60_000L + L, T0 + 41 * 60_000L + L));
        assertTrue(o.esExterior());
    }

    @Test
    public void sinZonaHomeApagaElModoAunqueVinieraRestaurado() {
        // Retirada de home con exterior restaurado (auditoría 10 dic): el
        // modo NO se conserva indefinidamente, se desactiva.
        OutdoorCore o = new OutdoorCore();
        o.restaurar(0, T0, 2, T0, T0, T0, true, T0 + L);
        assertTrue(o.esExterior());
        assertTrue(o.evaluar(FZ, TP, -1, T0 + 2 * L, T0 + 2 * L));
        assertFalse(o.esExterior());
        assertEquals(-1, o.dentroCasa());
    }

    @Test
    public void elEstadoPersistidoSobreviveAlReinicio() {
        OutdoorCore o = new OutdoorCore();
        o.evaluar(FF, TP, T0, T0, T0);
        o.evaluar(FF, TP, T0 + L, T0 + L, T0 + L);
        assertTrue(o.esExterior());

        OutdoorCore r = new OutdoorCore();
        r.restaurar(o.dentroCasa(), o.fueraDesdeMonoMs(), o.obsFuera(),
                o.ultimoFixMonoMs(), o.ultimaObsMonoMs(), o.tagPerdidaDesdeMonoMs(),
                o.esExterior(), o.exteriorDesdeMs());
        assertTrue(r.esExterior());
        assertEquals(o.exteriorDesdeMs(), r.exteriorDesdeMs());
        // El fix ya evaluado no se re-cuenta tras el reinicio.
        assertFalse(r.evaluar(FF, TP, T0 + L, T0 + L + 60_000L, T0 + L + 60_000L));
        assertTrue(r.esExterior());
        assertTrue(r.evaluar(FD, TP, T0 + 2 * L, T0 + 2 * L, T0 + 2 * L));
        assertFalse(r.esExterior());
    }

    @Test
    public void restaurarModoCasaIgnoraLaMarcaDeExterior() {
        OutdoorCore r = new OutdoorCore();
        r.restaurar(1, -1, 0, -1, -1, -1, false, T0);
        assertFalse(r.esExterior());
        assertEquals(-1, r.exteriorDesdeMs());
    }

    @Test
    public void composicionConElFenceDeExteriorRespetaLaAptitud() {
        // Atraviesa el adaptador: un FenceCore dedicado alimentado SOLO con
        // fixes aptos, como hace LazarilloCoreService. Un fix impreciso o
        // vencido no toca el fence; un mismo fix releído no re-cuenta.
        FenceCore fenceExterior = new FenceCore();
        OutdoorCore o = new OutdoorCore();
        float radio = 100f;

        // Fix apto fuera (distancia 500): primera observación.
        fenceExterior.muestra(Collections.singletonList(new FenceCore.Zona("casa", 500f, radio)));
        assertFalse(o.evaluar(FF, TP, T0, T0, T0));
        // Fix IMPRECISO (1500 m) que daría "dentro" (distancia 50): el
        // servicio NO lo alimenta al fence de exterior; solo llega SIN_MUESTRA.
        assertFalse(o.evaluar(FS, TP, T0 + 60_000L, T0 + 60_000L, T0 + 60_000L));
        assertFalse(o.esExterior());
        // Fix apto dentro al llegar a casa: el fence dedicado declara y apaga.
        fenceExterior.muestra(Collections.singletonList(new FenceCore.Zona("casa", 50f, radio)));
        assertTrue(fenceExterior.estaDentro("casa"));
        assertFalse(o.evaluar(FD, TP, T0 + 2 * 60_000L, T0 + 2 * 60_000L, T0 + 2 * 60_000L));
        assertFalse(o.esExterior());
        assertEquals(1, o.dentroCasa());
    }

    @Test
    public void losFixesSeComparanPorMonotonicoEstrictamenteCreciente() {
        // Tercera ronda: la marca del fix es MONOTÓNICA (elapsedRealtime) y
        // solo cuenta si es estrictamente mayor que la última evaluada: un
        // fix desordenado (menor) o releído (igual) no es observación nueva.
        OutdoorCore o = new OutdoorCore();
        assertFalse(o.evaluar(FF, TP, 1_000L, T0, T0));
        assertEquals(1, o.obsFuera());
        // Marca MENOR (fix viejo desordenado): ignorada aunque los relojes
        // de pared del tick ya cumplirían los temporizadores.
        assertFalse(o.evaluar(FF, TP, 500L, T0 + L, T0 + L));
        assertEquals(1, o.obsFuera());
        assertFalse(o.esExterior());
        // Marca IGUAL (el mismo fix releído): ignorada.
        assertFalse(o.evaluar(FF, TP, 1_000L, T0 + L, T0 + L));
        assertEquals(1, o.obsFuera());
        // Marca estrictamente mayor: segunda observación, y con 5 min fuera
        // y pérdida continua confirmada, activa.
        assertTrue(o.evaluar(FF, TP, 1_001L, T0 + L, T0 + L));
        assertTrue(o.esExterior());
    }

    @Test
    public void fechaFuturaDePulseraNoEsFrescura() {
        long now = T0;
        // updated_at FUTURO más allá del desfase tolerado: dato inválido.
        assertEquals(TD, OutdoorCore.estadoTagDesdeNube("no_fix", now + 30 * 60_000L, now));
        assertEquals(TD, OutdoorCore.estadoTagDesdeNube("ok", now + 30 * 60_000L, now));
        // Dentro del desfase (1 min, relojes móvil/nube poco ajustados): vale.
        assertEquals(TP, OutdoorCore.estadoTagDesdeNube("no_fix", now + 60_000L, now));
    }

    @Test
    public void publicacionExteriorExigeElFixAptoDelMismoTick() {
        // Adaptador de publicación (tercera ronda): el modo que viaja al
        // sync se decide con la MISMA puerta de aptitud que la geocerca.
        // Caso exacto de la auditoría: exterior activo + fix de red reciente
        // con precisión 700 m + GPS ausente ⇒ sin_posicion, sin coordenadas
        // que parezcan exteriores (el fence lo rechazó, el sync también).
        boolean aptoImpreciso = OutdoorCore.fixAptoParaExterior(2 * 60_000L, true, 700f);
        assertFalse(aptoImpreciso);
        assertEquals(OutdoorCore.MODO_SIN_POSICION,
                OutdoorCore.modoPosicionSync(true, aptoImpreciso));
        // GPS ausente en el tick: igual.
        assertEquals(OutdoorCore.MODO_SIN_POSICION,
                OutdoorCore.modoPosicionSync(true, false));
        // Fix apto (fresco Y preciso): el único que rotula exterior_gps.
        assertEquals(OutdoorCore.MODO_EXTERIOR_GPS,
                OutdoorCore.modoPosicionSync(true,
                        OutdoorCore.fixAptoParaExterior(2 * 60_000L, true, 12f)));
        // Fix fresco pero de 31 min: vencido, tampoco.
        assertEquals(OutdoorCore.MODO_SIN_POSICION,
                OutdoorCore.modoPosicionSync(true,
                        OutdoorCore.fixAptoParaExterior(31 * 60_000L, true, 12f)));
        // En modo casa el modo publicado es casa_uwb haya fix o no.
        assertEquals(OutdoorCore.MODO_CASA_UWB, OutdoorCore.modoPosicionSync(false, true));
        assertEquals(OutdoorCore.MODO_CASA_UWB, OutdoorCore.modoPosicionSync(false, false));
    }

    @Test
    public void lasMarcasMonotonicasSoloValenDentroDelMismoArranque() {
        // BOOT_COUNT: igual = mismo arranque; distinto o ausente = no.
        assertTrue(OutdoorCore.mismaBoot(7, 7));
        assertFalse(OutdoorCore.mismaBoot(7, 8));
        assertFalse(OutdoorCore.mismaBoot(-1, 7));
    }

    @Test
    public void restauracionDesdeFueraInactivoNoHeredaCronometros() {
        // Cuarta ronda: tras un reinicio del dispositivo en un tramo FUERA
        // aún no activado, el almacén descarta tramo, marcas y reloj de
        // pérdida (restaurar con todo -1) pero conserva dentroCasa=0. Dos
        // fixes aptos separados por SEGUNDOS NO pueden activar: el tramo y
        // la pérdida necesitan sus 5 min nuevos de evidencia.
        OutdoorCore o = new OutdoorCore();
        o.restaurar(0, -1, 0, -1, -1, -1, false, -1);
        assertFalse(o.evaluar(FF, TP, 100L, T0, T0));
        assertFalse(o.esExterior());
        assertFalse(o.evaluar(FF, TP, 200L, T0 + 5_000L, T0 + 5_000L));
        assertFalse(o.esExterior());
        // Un fix a ≥ 5 min (con pérdida confirmada continua esos 5 min): sí.
        assertTrue(o.evaluar(FF, TP, 300L, T0 + L, T0 + L));
        assertTrue(o.esExterior());
    }

    @Test
    public void fueraSinTramoAbiertoEmpiezaElTramoConEsaObservacion() {
        // Defensa (cuarta ronda): aunque una restauración trajera un reloj
        // de pérdida viejo, un "fuera" con fueraDesde < 0 abre tramo con la
        // PRIMERA observación nueva: los 5 min de fuera son siempre nuevos.
        OutdoorCore o = new OutdoorCore();
        o.restaurar(0, -1, 0, -1, -1, T0 - 3_600_000L, false, -1);
        assertFalse(o.evaluar(FF, TP, 100L, T0, T0));
        assertFalse(o.evaluar(FF, TP, 200L, T0 + 5_000L, T0 + 5_000L));
        assertFalse(o.esExterior());
        assertTrue(o.evaluar(FF, TP, 300L, T0 + L, T0 + L));
        assertTrue(o.esExterior());
    }

    @Test
    public void unAjusteDelRelojDeParedNoSimulaEvidencia() {
        // Cuarta ronda: los dos temporizadores son monotónicos. Si el reloj
        // de pared salta 10 minutos entre dos fixes separados por 10
        // segundos reales, la activación NO puede ocurrir.
        OutdoorCore o = new OutdoorCore();
        long mono0 = 50_000L;
        assertFalse(o.evaluar(FF, TP, 100L, mono0, T0));
        // Pared +10 min, monotónico +10 s: sigue sin activar.
        assertFalse(o.evaluar(FF, TP, 200L, mono0 + 10_000L, T0 + 10 * 60_000L));
        assertFalse(o.esExterior());
        // 5 min MONOTÓNICOS después: ahora sí (pérdida continua esos 5 min).
        assertTrue(o.evaluar(FF, TP, 300L, mono0 + L, T0 + 10 * 60_000L + L));
        assertTrue(o.esExterior());
    }
}
