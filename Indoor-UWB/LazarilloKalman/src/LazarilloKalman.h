/*
 * LazarilloKalman.h - filtro de Kalman lineal de tamano fijo, sin
 * dependencias (ni BasicLinearAlgebra ni Arduino.h).
 *
 * Derivado de rfetick/Kalman (https://github.com/rfetick/Kalman),
 * commit base e70d4470da37c14f2d63496929afa332cafcf0df, (c) 2019
 * Romain JL. Fetick, licencia MIT (ver ../license.md). Misma API
 * (KALMAN<Nstate,Nobs,Ncom>, matrices publicas F,H,B,Q,R,P,x,
 * update(obs) / update(obs,com), getxcopy(), status).
 *
 * Cambios locales (marcados "Lazarillo fix"):
 *   1. Sin dependencia de BasicLinearAlgebra: upstream exige BLA 3.2
 *      exacta (la BLA actual elimino Array/Identity y no compila) y
 *      arrastra <Arduino.h>. Aqui las matrices son propias, estaticas
 *      y sin asignacion dinamica: compila en host (g++/clang) y en
 *      ESP32 (Arduino/PlatformIO) sin shims.
 *   2. Almacenamiento completo en vez de BLA::Symmetric para Q/R/P
 *      (claridad y misma velocidad; coste RAM medido en tests/).
 *   3. Log solo con KALMAN_LAZARILLO_VERBOSE + ARDUINO definidos.
 *   4. Comprobaciones NaN/inf conservadas de upstream (KALMAN_CHECK).
 *
 * Modelo (igual que upstream):
 *   x_k = F*x_{k-1} + B*u_k + q_k ;  y_k = H*x_k + r_k
 */
#ifndef LAZARILLO_KALMAN_H
#define LAZARILLO_KALMAN_H

#include <cmath>
#include <cstddef>

#ifndef KALMAN_CHECK
#define KALMAN_CHECK true
#endif

namespace lazarillo_kalman {

template <int R, int C, typename T>
struct Mat {
    T d[R * C];
    void Fill(T v) { for (int i = 0; i < R * C; i++) d[i] = v; }
    T& operator()(int r, int c) { return d[r * C + c]; }
    T operator()(int r, int c) const { return d[r * C + c]; }
    static Mat Identity() {
        Mat m; m.Fill((T)0);
        for (int i = 0; i < R && i < C; i++) m(i, i) = (T)1;
        return m;
    }
};

template <int R, int C, typename T>
Mat<R, C, T> operator+(const Mat<R, C, T>& a, const Mat<R, C, T>& b) {
    Mat<R, C, T> m;
    for (int i = 0; i < R * C; i++) m.d[i] = a.d[i] + b.d[i];
    return m;
}

template <int R, int C, typename T>
Mat<R, C, T> operator-(const Mat<R, C, T>& a, const Mat<R, C, T>& b) {
    Mat<R, C, T> m;
    for (int i = 0; i < R * C; i++) m.d[i] = a.d[i] - b.d[i];
    return m;
}

template <int R, int K, int C, typename T>
Mat<R, C, T> operator*(const Mat<R, K, T>& a, const Mat<K, C, T>& b) {
    Mat<R, C, T> m;
    for (int i = 0; i < R; i++)
        for (int k = 0; k < C; k++) {
            T s = (T)0;
            for (int j = 0; j < K; j++) s += a(i, j) * b(j, k);
            m(i, k) = s;
        }
    return m;
}

template <int R, int C, typename T>
Mat<C, R, T> Transpose(const Mat<R, C, T>& a) {
    Mat<C, R, T> m;
    for (int i = 0; i < R; i++)
        for (int j = 0; j < C; j++) m(j, i) = a(i, j);
    return m;
}

// Lazarillo fix: inversion LU con pivoteo parcial (sustituye a la de BLA).
// In-place sobre 'a'; devuelve false si la matriz es singular.
template <int N, typename T>
bool Invert(Mat<N, N, T>& a) {
    Mat<N, N, T> inv = Mat<N, N, T>::Identity();
    for (int col = 0; col < N; col++) {
        int piv = col;
        for (int r = col + 1; r < N; r++)
            if (std::fabs(a(r, col)) > std::fabs(a(piv, col))) piv = r;
        if (std::fabs(a(piv, col)) < (T)1e-12) return false;
        if (piv != col)
            for (int j = 0; j < N; j++) {
                T t = a(col, j); a(col, j) = a(piv, j); a(piv, j) = t;
                t = inv(col, j); inv(col, j) = inv(piv, j); inv(piv, j) = t;
            }
        T d = a(col, col);
        for (int j = 0; j < N; j++) { a(col, j) /= d; inv(col, j) /= d; }
        for (int r = 0; r < N; r++) {
            if (r == col) continue;
            T f = a(r, col);
            if (f == (T)0) continue;
            for (int j = 0; j < N; j++) {
                a(r, j) -= f * a(col, j);
                inv(r, j) -= f * inv(col, j);
            }
        }
    }
    a = inv;
    return true;
}

template <int Nstate, typename T>
using Vec = Mat<Nstate, 1, T>;

}  // namespace lazarillo_kalman

namespace lk = lazarillo_kalman;

template <int Nstate, int Nobs, int Ncom = 0, typename T = float>
class KALMAN {
    void _update(const lk::Vec<Nobs, T>& obs, const lk::Vec<Nstate, T>& comstate) {
        if (KALMAN_CHECK) {
            for (int i = 0; i < Nobs; i++) {
                if (std::isnan(obs(i, 0)) || std::isinf(obs(i, 0))) {
                    status = 1;
                    return;
                }
            }
        }
        // UPDATE (igual que upstream)
        x = F * x + comstate;
        P = F * P * lk::Transpose(F) + Q;
        // ESTIMATION (igual que upstream)
        lk::Mat<Nobs, Nobs, T> S = H * P * lk::Transpose(H) + R;
        bool is_nonsingular = lk::Invert(S);  // S <- S^-1
        lk::Mat<Nstate, Nobs, T> K = P * lk::Transpose(H) * S;
        if (is_nonsingular) {
            x = x + K * (obs - H * x);
            P = (lk::Mat<Nstate, Nstate, T>::Identity() - K * H) * P;
            // Lazarillo fix: flush de subnormales en P. Con ruido real las
            // covarianzas fuera de diagonal decaen a <1e-38 y cada producto
            // con un operando subnormal penaliza ~x100 en x86 (medido:
            // 6.9 us -> 0.7 us por update). En Xtensa/ESP32 el FPU ya hace
            // flush-to-zero por hardware. Un valor <1e-30 no aporta
            // precision en float; la RMSE queda identica (ver tests/).
            for (int i = 0; i < Nstate * Nstate; i++) {
                T v = P.d[i];
                if (v != (T)0 && std::fabs(v) < (T)1e-30) P.d[i] = (T)0;
            }
            if (KALMAN_CHECK) {
                for (int i = 0; i < Nstate; i++) {
                    if (std::isnan(x(i, 0)) || std::isinf(x(i, 0))) {
                        status = 1;
                        return;
                    }
                }
            }
        } else {
            P.Fill((T)0);  // estrategia de upstream: reiniciar P
        }
    }

   public:
    lk::Mat<Nstate, Nstate, T> F;  // evolucion del estado
    lk::Mat<Nobs, Nstate, T> H;    // matriz de observacion
    lk::Mat<Nstate, Ncom, T> B;    // comando (opcional)
    lk::Mat<Nstate, Nstate, T> Q;  // covarianza del modelo
    lk::Mat<Nobs, Nobs, T> R;      // covarianza de la medida
    lk::Mat<Nstate, Nstate, T> P;  // covarianza posterior (no tocar salvo init)
    lk::Vec<Nstate, T> x;          // estado (no tocar salvo init)
    int status;                    // 0 si el filtro computo bien

    KALMAN() {
        // Lazarillo fix: upstream solo inicializaba P y x; el resto quedaba
        // con basura de pila (patrones subnormales incluidos: penalizacion
        // ~x100 en x86 y resultados impredecibles). Todo a cero.
        F.Fill((T)0);
        H.Fill((T)0);
        B.Fill((T)0);
        Q.Fill((T)0);
        R.Fill((T)0);
        P.Fill((T)0);
        x.Fill((T)0);
        status = 0;
    }

    void update(const lk::Vec<Nobs, T>& obs) {
        lk::Vec<Nstate, T> nullcom;
        nullcom.Fill((T)0);
        _update(obs, nullcom);
    }

    void update(const lk::Vec<Nobs, T>& obs, const lk::Vec<Ncom, T>& com) {
        if (KALMAN_CHECK) {
            for (int i = 0; i < Ncom; i++) {
                if (std::isnan(com(i, 0)) || std::isinf(com(i, 0))) {
                    status = 1;
                    return;
                }
            }
        }
        _update(obs, B * com);
    }

    lk::Vec<Nstate, T> getxcopy() { return x; }
};

#endif  // LAZARILLO_KALMAN_H
