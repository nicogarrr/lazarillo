// cir_quality.h - metricas de calidad LOS/NLOS a partir del CIR del DW3000.
//
// Implementacion PROPIA de Lazarillo (clean-room). La idea de extraer el
// acumulador CIR completo con dwt_readaccdata() y los diagnosticos ipatov
// (fpIndex, F1/F2/F3, power, peak) para clasificar LOS/NLOS viene de:
//   - yws94/UWB_CIR_DW3000 @800f4e1 (SIN LICENCIA -> solo idea citada, ver
//     README.md de este modulo; no se copio ni una linea).
//   - API publica Qorvo DW3000 (nombres de registros/diagnosticos).
//
// Sin hardware: validado solo con vectores CIR sinteticos [SIMULADO]. Los
// pesos de la puntuacion NLOS son [SUPUESTO] hasta calibrar con capturas
// reales del DW3000 de Nico (protocolo F3 del TFM-PLAN).
#pragma once
#include <cstddef>
#include <cstdint>
#include <cmath>

namespace cirq {

// Espejo de los campos ipatov de dwt_rxdiag_t (API publica Qorvo) que el
// firmware ya lee parcialmente (f1/f2/f3). fp_index_raw lleva 6 bits
// fraccionarios; peak_raw: [31:21] indice, [20:0] amplitud.
struct Diag {
    uint32_t fp_index_raw = 0;
    uint32_t f1 = 0, f2 = 0, f3 = 0;
    uint32_t ipatov_power = 0;
    uint32_t peak_raw = 0;
    bool valid = false;
};

struct Features {
    double fp_index = 0;      // muestra estimada del primer camino
    double peak_index = 0;    // muestra del pico
    double fp_amp = 0;        // amplitud en el primer camino
    double peak_amp = 0;      // amplitud del pico
    double fp_to_peak = 0;    // fp_amp / peak_amp (1.0 = LOS limpio)
    double rise = 0;          // peak_index - fp_index (muestras)
    double delay_spread = 0;  // dispersion de retardo ponderada por energia
    double noise_mean = 0;    // suelo de ruido antes del primer camino
    double noise_std = 0;
    double nlos_score = 0;    // 0..1; >0.5 sospecha NLOS [SUPUESTO]
    bool confident = false;   // false si la entrada es ruido puro o degenerada
};

// Magnitud de muestras I/Q intercaladas (como sale el acumulador del DW3000:
// parte real + imaginaria por muestra). out debe tener n pares de sitio.
inline void magnitude(const int32_t* iq, size_t n_pairs, double* out) {
    for (size_t i = 0; i < n_pairs; ++i) {
        double re = (double)iq[2 * i], im = (double)iq[2 * i + 1];
        out[i] = std::sqrt(re * re + im * im);
    }
}

// Analiza un vector CIR de magnitudes. fp_hint < 0 -> deteccion propia por
// borde de subida sobre el suelo de ruido (media + 6*sigma de la zona previa).
inline Features analyze(const double* mag, size_t n, double fp_hint = -1.0) {
    Features f;
    if (!mag || n < 32) return f;

    if (!std::isfinite(fp_hint) || (fp_hint >= 0 && fp_hint >= (double)n)) return f;
    for (size_t i=0;i<n;++i) if (!std::isfinite(mag[i]) || mag[i]<0) return f;
    // Suelo de ruido: primer octavo del vector (el preambulo util empieza
    // despues en el acumulador del DW3000; en LOS el primer camino esta ~740).
    size_t nn = n / 8;
    double s = 0, s2 = 0;
    for (size_t i = 0; i < nn; ++i) { s += mag[i]; s2 += mag[i] * mag[i]; }
    f.noise_mean = s / nn;
    double variance = s2 / nn - f.noise_mean * f.noise_mean;
    f.noise_std = std::sqrt(variance > 0 ? variance : 0);
    double thr = f.noise_mean + 6.0 * (f.noise_std > 1e-9 ? f.noise_std : 1e-9);

    size_t pk = 0; double pk_amp = 0;
    for (size_t i = 0; i < n; ++i) if (mag[i] > pk_amp) { pk_amp = mag[i]; pk = i; }
    f.peak_index = (double)pk; f.peak_amp = pk_amp;
    if (pk_amp <= thr) return f;  // ruido puro: sin confianza

    size_t fp;
    if (fp_hint >= 0) fp = (size_t)fp_hint;
    else {
        fp = pk;
        for (size_t i = nn; i < pk; ++i)
            if (mag[i] > thr && mag[i] <= mag[i + 1]) { fp = i; break; }
    }
    // Amplitud del primer camino: maximo local en la ventana [fp, fp+4];
    // en el borde de subida la muestra exacta aun es pequena por la rampa.
    double fp_amp = mag[fp];
    for (size_t i = fp + 1; i < n && i <= fp + 4; ++i) if (mag[i] > fp_amp) fp_amp = mag[i];
    f.fp_index = (double)fp; f.fp_amp = fp_amp;
    f.fp_to_peak = f.fp_amp / pk_amp;
    f.rise = f.peak_index - f.fp_index;

    // Dispersion de retardo: std ponderada por energia sobre-umbral tras fp.
    double m = 0, e = 0;
    for (size_t i = fp; i < n; ++i) if (mag[i] > 0.1 * pk_amp) { double w = mag[i] * mag[i]; m += w * (double)i; e += w; }
    if (e > 0) {
        m /= e; double v = 0;
        for (size_t i = fp; i < n; ++i) if (mag[i] > 0.1 * pk_amp) { double w = mag[i] * mag[i]; double d = (double)i - m; v += w * d * d; }
        f.delay_spread = std::sqrt(v / e);
    }

    // Puntuacion NLOS [SUPUESTO: pesos sin calibrar con datos reales].
    double a = 1.0 - (f.fp_to_peak > 1.0 ? 1.0 : f.fp_to_peak);  // primer camino atenuado
    double b = f.rise / 10.0; if (b > 1) b = 1;                   // pico tardio
    double c = f.delay_spread / 20.0; if (c > 1) c = 1;           // multicamino extenso
    f.nlos_score = 0.45 * a + 0.25 * b + 0.30 * c;
    f.confident = true;
    return f;
}

// Puntuacion solo con registros de diagnostico (sin acumulador): complementa
// el margen totalPower-fpPower que ya usa rangingQuality() del firmware con la
// asimetria F1/F3 y la distancia pico-primer_camino.
inline double score_from_diag(const Diag& d) {
    if (!d.valid || d.f3 == 0) return 0.5;
    double fp_idx = d.fp_index_raw / 64.0;
    double pk_idx = (double)(d.peak_raw >> 21);
    double asym = d.f1 > d.f3 ? (double)d.f3 / d.f1 : (double)d.f1 / d.f3; // 1 = simetrico
    double gap = (pk_idx - fp_idx); if (gap < 0) gap = 0; if (gap > 12) gap = 12;
    return 0.6 * (1.0 - asym) + 0.4 * (gap / 12.0);  // [SUPUESTO] sin calibrar
}

}  // namespace cirq
