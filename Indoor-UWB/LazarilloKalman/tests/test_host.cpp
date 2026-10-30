// Host test de LazarilloKalman: MISMO harness con el que se midio
// rfetick/Kalman + BLA 3.2 (raw RMSE 3D 0.6385 m, KF 0.4848 m, 1.1 us/paso).
// [medido host]
#include "../src/LazarilloKalman.h"
#include <chrono>
#include <cmath>
#include <cstdio>
#include <random>

#define NS 6
#define NO 3
int main() {
    KALMAN<NS, NO> K;
    const float DT = 0.033f;
    K.F = {1,0,0,DT,0,0, 0,1,0,0,DT,0, 0,0,1,0,0,DT, 0,0,0,1,0,0, 0,0,0,0,1,0, 0,0,0,0,0,1};
    K.H = {1,0,0,0,0,0, 0,1,0,0,0,0, 0,0,1,0,0,0};
    for (int i = 0; i < 3; i++) { K.Q(i,i) = 0.02f; K.Q(i+3,i+3) = 2.0f; K.R(i,i) = 0.15f*0.15f; }
    lazarillo_kalman::Vec<NO, float> obs;
    std::mt19937 rng(1);
    std::normal_distribution<double> nz(0.0, 0.15);
    const int N = 5000;
    double se_raw = 0, se_kf = 0; int n = 0;
    auto t0 = std::chrono::steady_clock::now();
    for (int t = 200; t < N; t++) {
        double tx = 1.0+8.6*(0.5+0.5*sin(t/400.0));
        double ty = 1.0+4.4*(0.5+0.5*sin(t/250.0+1));
        double tz = 1.2;
        obs(0,0) = (float)(tx+nz(rng)); obs(1,0) = (float)(ty+nz(rng)); obs(2,0) = (float)(tz+nz(rng)*4.0);
        K.update(obs);
        if (K.status != 0) { printf("FALLO: status=%d\n", K.status); return 1; }
        auto x = K.getxcopy();
        se_raw += (obs(0,0)-tx)*(obs(0,0)-tx)+(obs(1,0)-ty)*(obs(1,0)-ty)+(obs(2,0)-tz)*(obs(2,0)-tz);
        se_kf  += (x(0,0)-tx)*(x(0,0)-tx)+(x(1,0)-ty)*(x(1,0)-ty)+(x(2,0)-tz)*(x(2,0)-tz);
        n++;
    }
    auto us = std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::steady_clock::now()-t0).count();
    double rmse_raw = sqrt(se_raw/n), rmse_kf = sqrt(se_kf/n);
    printf("raw RMSE 3D: %.4f m\n", rmse_raw);
    printf("kf  RMSE 3D: %.4f m\n", rmse_kf);
    printf("update time: %.2f us/step (host x86)\n", (double)us/n);
    printf("sizeof(KALMAN<6,3>): %zu bytes RAM estatica\n", sizeof(K));
    // regresion: no peor que la referencia medida de upstream (0.4848)
    if (rmse_kf > 0.49 || rmse_kf >= rmse_raw) { printf("REGRESION\n"); return 1; }
    // guarda NaN: status != 0 y no propaga
    obs(0,0) = NAN; K.update(obs);
    if (K.status == 0) { printf("FALLO: NaN no detectado\n"); return 1; }
    printf("OK\n");
    return 0;
}
