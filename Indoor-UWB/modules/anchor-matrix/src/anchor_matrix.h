// anchor_matrix.h - matriz de distancias ancla-ancla + autocalibracion (MDS).
//
// Implementacion PROPIA de Lazarillo (clean-room, C++17 sin dependencias,
// portable a firmware). La idea de que cada nodo escuche los intercambios
// ajenos y acabe con la matriz de distancias completa viene de
// kk9six/dw3000 @1857deab (SIN LICENCIA -> solo idea citada; cero lineas
// copiadas, ver README.md). La validacion algoritmica previa con scipy esta
// en tests/sim/anchor_autocal.py; aqui va la version portable sin numpy.
//
// Evidencia: algoritmo y ruido de los tests = [SIMULADO]; pesos/constantes
// marcadas = [SUPUESTO]; pasada de tests = [MEDIDO en host].
#pragma once
#include <cmath>
#include <cstddef>
#include <vector>
#include <array>
#include <stdexcept>

namespace anchormat {

using Vec3 = std::array<double, 3>;
static constexpr double UNKNOWN = -1.0;  // distancia aun no observada

// Libro de distancias entre N nodos. Cada observacion ancla-ancla se fusiona
// con la media exponencial simetrica (el intercambio lo oyen los dos
// extremos y los demas nodos: la misma medicion puede llegar repetida).
class Book {
public:
    explicit Book(int n) : n_(n) {
        if(n<2 || n>64) throw std::invalid_argument("anchor count must be2..64");
        d_.assign(n*n,UNKNOWN);w_.assign(n*n,0.0);
    }
    int n() const { return n_; }
    void observe(int i, int j, double dist, double quality = 1.0) {
        if (i == j || i < 0 || j < 0 || i >= n_ || j >= n_ || !(dist > 0) || !std::isfinite(dist) || !std::isfinite(quality) || quality<=0 || quality>1) return;
        double& d = d_[i * n_ + j];
        double& w = w_[i * n_ + j];
        // alpha 0.3 [SUPUESTO]: histéresis frente a ruido, afinable con datos.
        const double alpha = 0.3;
        d = (w <= 0) ? dist : (1 - alpha) * d + alpha * dist;
        w += quality;
        d_[j * n_ + i] = d;  // simetrica por construccion
        w_[j * n_ + i] = w;
    }
    bool known(int i, int j) const { return d_[i * n_ + j] > 0; }
    double dist(int i, int j) const { return d_[i * n_ + j]; }
    double coverage() const {  // fraccion de enlaces observados
        int k = 0;
        for (int i = 0; i < n_; ++i) for (int j = i + 1; j < n_; ++j) if (known(i, j)) ++k;
        return 2.0 * k / (n_ * (n_ - 1.0));
    }
private:
    int n_; std::vector<double> d_, w_;
};

// Autovalores/autovectores de matriz simetrica pequena (Jacobi ciclico).
// Devuelve valores descendentes y vectores columna en v[k*n..].
inline bool jacobi_eig(std::vector<double> a, int n, std::vector<double>& evals,
                       std::vector<double>& evecs, int sweeps = 60) {
    evecs.assign(n * n, 0.0);
    for (int i = 0; i < n; ++i) evecs[i * n + i] = 1.0;
    for (int s = 0; s < sweeps; ++s) {
        double off = 0;
        for (int p = 0; p < n; ++p) for (int q = p + 1; q < n; ++q) off += a[p * n + q] * a[p * n + q];
        if (off < 1e-24) break;
        for (int p = 0; p < n; ++p) for (int q = p + 1; q < n; ++q) {
            double apq = a[p * n + q];
            if (std::fabs(apq) < 1e-18) continue;
            double app = a[p * n + p], aqq = a[q * n + q];
            double phi = 0.5 * std::atan2(2 * apq, aqq - app);
            double c = std::cos(phi), sn = std::sin(phi);
            for (int k = 0; k < n; ++k) {
                double akp = a[k * n + p], akq = a[k * n + q];
                a[k * n + p] = c * akp - sn * akq; a[k * n + q] = sn * akp + c * akq;
            }
            for (int k = 0; k < n; ++k) {
                double apk = a[p * n + k], aqk = a[q * n + k];
                a[p * n + k] = c * apk - sn * aqk; a[q * n + k] = sn * apk + c * aqk;
            }
            for (int k = 0; k < n; ++k) {
                double ekp = evecs[k * n + p], ekq = evecs[k * n + q];
                evecs[k * n + p] = c * ekp - sn * ekq; evecs[k * n + q] = sn * ekp + c * ekq;
            }
        }
    }
    evals.assign(n, 0.0);
    for (int i = 0; i < n; ++i) evals[i] = a[i * n + i];
    // ordenar descendente (n es pequeno: insercion)
    for (int i = 1; i < n; ++i) {
        double ev = evals[i];
        std::vector<double> col(n);
        for (int k = 0; k < n; ++k) col[k] = evecs[k * n + i];
        int j = i - 1;
        while (j >= 0 && evals[j] < ev) {
            evals[j + 1] = evals[j];
            for (int k = 0; k < n; ++k) evecs[k * n + j + 1] = evecs[k * n + j];
            --j;
        }
        evals[j + 1] = ev;
        for (int k = 0; k < n; ++k) evecs[k * n + j + 1] = col[k];
    }
    return true;
}

// MDS clasico a 3D desde el libro. Enlaces desconocidos se imputan a la media
// de la fila [SUPUESTO: imputacion simple; mejor con medias de Hop].
inline std::vector<Vec3> mds3(const Book& b) {
    int n = b.n();
    std::vector<double> dd(n * n, 0.0), rowmean(n, 0.0);
    std::vector<int> rowcnt(n, 0);
    for (int i = 0; i < n; ++i) for (int j = 0; j < n; ++j)
        if (i != j && b.known(i, j)) { rowmean[i] += b.dist(i, j); rowcnt[i]++; }
    for (int i = 0; i < n; ++i) rowmean[i] = rowcnt[i] ? rowmean[i] / rowcnt[i] : 1.0;
    for (int i = 0; i < n; ++i) for (int j = 0; j < n; ++j) {
        double d = (i == j) ? 0.0 : (b.known(i, j) ? b.dist(i, j) : (rowmean[i] + rowmean[j]) / 2);
        dd[i * n + j] = d * d;
    }
    std::vector<double> ri(n, 0), rj(n, 0);
    double rr = 0;
    for (int i = 0; i < n; ++i) { for (int j = 0; j < n; ++j) ri[i] += dd[i * n + j]; ri[i] /= n; rr += ri[i]; }
    rr /= n;
    for (int j = 0; j < n; ++j) { for (int i = 0; i < n; ++i) rj[j] += dd[i * n + j]; rj[j] /= n; }
    std::vector<double> B(n * n);
    for (int i = 0; i < n; ++i) for (int j = 0; j < n; ++j)
        B[i * n + j] = -0.5 * (dd[i * n + j] - ri[i] - rj[j] + rr);
    std::vector<double> ev, V;
    jacobi_eig(B, n, ev, V);
    std::vector<Vec3> pts(n, {0, 0, 0});
    for (int k = 0; k < 3 && k < n; ++k) {
        double s = ev[k] > 0 ? std::sqrt(ev[k]) : 0.0;
        for (int i = 0; i < n; ++i) pts[i][k] = s * V[i * n + k];
    }
    return pts;
}

// MDS con imputacion iterativa para enlaces no observados: cada ronda
// re-imputa los desconocidos desde la configuracion actual (mejor que la
// media de fila cuando hay perdidas; con cobertura completa equivale a mds3).
inline std::vector<Vec3> mds3_iterative(const Book& b, int rounds = 4) {
    auto pts = mds3(b);
    for (int r = 0; r < rounds - 1; ++r) {
        Book bb(b.n());
        bool any_missing = false;
        for (int i = 0; i < b.n(); ++i) for (int j = i + 1; j < b.n(); ++j) {
            if (b.known(i, j)) bb.observe(i, j, b.dist(i, j));
            else {
                any_missing = true;
                double dx = pts[i][0]-pts[j][0], dy = pts[i][1]-pts[j][1], dz = pts[i][2]-pts[j][2];
                double d = std::sqrt(dx*dx+dy*dy+dz*dz);
                if (d > 1e-6) bb.observe(i, j, d);
            }
        }
        if (!any_missing) break;
        pts = mds3(bb);
    }
    return pts;
}

// Refinado por descenso de gradiente sobre el stress de las distancias
// OBSERVADAS (los enlaces imputados no cuentan). Determinista.
inline void refine(const Book& b, std::vector<Vec3>& p, int iters = 400) {
    int n = b.n();
    double lr = 0.25 / n;  // [SUPUESTO] paso inicial, decae x0.995/iter
    for (int it = 0; it < iters; ++it) {
        for (int i = 0; i < n; ++i) for (int j = i + 1; j < n; ++j) {
            if (!b.known(i, j)) continue;
            double dx = p[i][0] - p[j][0], dy = p[i][1] - p[j][1], dz = p[i][2] - p[j][2];
            double d = std::sqrt(dx * dx + dy * dy + dz * dz);
            if (d < 1e-9) continue;
            double e = d - b.dist(i, j), g = lr * e / d;
            p[i][0] -= g * dx; p[i][1] -= g * dy; p[i][2] -= g * dz;
            p[j][0] += g * dx; p[j][1] += g * dy; p[j][2] += g * dz;
        }
        lr *= 0.995;
    }
}

// RMSE de la matriz de distancias reconstruida frente a la verdad:
// invariante a rotacion/traslacion, no hace falta alineado Procrustes.
inline double pairwise_rmse(const std::vector<Vec3>& est, const std::vector<Vec3>& truth) {
    int n = est.size(); double s = 0; int k = 0;
    for (int i = 0; i < n; ++i) for (int j = i + 1; j < n; ++j) {
        double de = 0, dt = 0;
        for (int c = 0; c < 3; ++c) {
            double a = est[i][c] - est[j][c], b = truth[i][c] - truth[j][c];
            de += a * a; dt += b * b;
        }
        double r = std::sqrt(de) - std::sqrt(dt);
        s += r * r; ++k;
    }
    return k ? std::sqrt(s / k) : 0.0;
}

}  // namespace anchormat
