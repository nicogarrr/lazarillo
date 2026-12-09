package org.lazarillo.os;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Fence del móvil (B, 9 dic 2026): vigila TODAS las geocercas que la
 * familia creó y declara entradas y salidas. El aviso a la familia lo
 * hace el AlertEngine (cola SIMULADO que sube por la vía 006); aquí solo
 * se decide dentro/fuera con histéresis, sin Android.
 *
 * Histéresis como la de la zona quieta del CoreService: dentro si la
 * distancia es <= radio; fuera solo si supera radio + BANDA_MUERTA_M.
 * Entre medias no cambia el estado: un GPS tembloroso en el borde no
 * genera salidas y entradas fantasma.
 *
 * Interino: TODA zona avisa al salir. El flag 'alarma' por zona llega con
 * la migración 011 de Nico; aquí no se toca.
 */
public final class FenceCore {

    /** Banda muerta de salida: hay que pasar el radio + esto para "fuera". */
    public static final float BANDA_MUERTA_M = 40f;

    public enum Evento { ENTRADA, SALIDA }

    /** Una transición declarada: zona + tipo. */
    public static final class Transicion {
        public final String zona;
        public final Evento evento;
        public Transicion(String zona, Evento evento) {
            this.zona = zona;
            this.evento = evento;
        }
    }

    /** Una geocerca con su distancia medida en esta muestra. */
    public static final class Zona {
        public final String nombre;
        public final float distanciaM;
        public final float radioM;
        public Zona(String nombre, float distanciaM, float radioM) {
            this.nombre = nombre;
            this.distanciaM = distanciaM;
            this.radioM = radioM;
        }
    }

    /** Estado por zona: true = dentro. Una zona desconocida empieza fuera. */
    private final Map<String, Boolean> dentro = new HashMap<>();

    /**
     * Una muestra: todas las zonas conocidas con su distancia. Devuelve las
     * transiciones (normalmente ninguna o una). Las zonas ausentes de la
     * muestra no cambian de estado: una zona que la familia borra no
     * declara una "entrada" fantasma al desaparecer.
     */
    public List<Transicion> muestra(List<Zona> zonas) {
        List<Transicion> salida = new ArrayList<>();
        if (zonas == null) return salida;
        for (Zona z : zonas) {
            if (z == null || z.nombre == null || z.nombre.isEmpty()) continue;
            boolean estabaDentro = Boolean.TRUE.equals(dentro.get(z.nombre));
            if (estabaDentro) {
                if (z.distanciaM > z.radioM + BANDA_MUERTA_M) {
                    dentro.put(z.nombre, false);
                    salida.add(new Transicion(z.nombre, Evento.SALIDA));
                }
            } else {
                if (z.distanciaM <= z.radioM) {
                    dentro.put(z.nombre, true);
                    salida.add(new Transicion(z.nombre, Evento.ENTRADA));
                }
            }
        }
        return salida;
    }

    /** true si la zona está dentro según la última muestra (tests/UI). */
    public boolean estaDentro(String zona) {
        return Boolean.TRUE.equals(dentro.get(zona));
    }
}
