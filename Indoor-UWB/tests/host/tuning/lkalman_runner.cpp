// lkalman_runner.cpp - LazarilloKalman (KALMAN<6,3> pos+vel 3D) sobre fixes
// GN, para la comparativa del banco de escenarios (compare_scenarios.py).
// [SIMULADO host] Mismo modelo y parametros que el EKF numpy de
// tests/sim/evaluate_alternatives.py: F dt=33 ms, Q diag(q_pos x3, q_vel x3),
// R = r_meas*I3. La comparacion ekf-vs-lkalman valida el port C++ contra la
// referencia numpy (ver test_tuning_bench.py).
//
// Uso: lkalman_runner <q_pos> <q_vel> <r_meas>
//   stdin  : una linea por ciclo: "F x y z" (hay fix GN) o "N" (sin fix)
//   stdout : una linea por ciclo: "x y z init"  (init=0 antes del primer fix;
//            posicion (0,0,0) como el firmware antes de su primer fix)
// Sin fix: solo prediccion (x = F x; P = F P F' + Q), sin inventar medida.
#include <cstdio>
#include <cstring>
#include <LazarilloKalman.h>

int main(int argc, char** argv) {
    if (argc != 4) { fprintf(stderr, "uso: lkalman_runner q_pos q_vel r_meas\n"); return 2; }
    const float q_pos = (float)atof(argv[1]);
    const float q_vel = (float)atof(argv[2]);
    const float r_meas = (float)atof(argv[3]);
    const float DT = 0.033f;  // cadencia del banco (DT_MS=33)

    KALMAN<6, 3> K;
    K.F = {1,0,0,DT,0,0, 0,1,0,0,DT,0, 0,0,1,0,0,DT,
           0,0,0,1,0,0, 0,0,0,0,1,0, 0,0,0,0,0,1};
    K.H = {1,0,0,0,0,0, 0,1,0,0,0,0, 0,0,1,0,0,0};
    for (int i = 0; i < 3; i++) {
        K.Q(i, i) = q_pos; K.Q(i + 3, i + 3) = q_vel;
        K.R(i, i) = r_meas;
    }
    K.P = lazarillo_kalman::Mat<6, 6, float>::Identity();

    bool init = false;
    char line[128];
    lazarillo_kalman::Vec<3, float> obs;
    while (fgets(line, sizeof line, stdin)) {
        if (line[0] == 'F') {
            float x, y, z;
            if (sscanf(line + 1, "%f %f %f", &x, &y, &z) != 3) return 2;
            obs(0, 0) = x; obs(1, 0) = y; obs(2, 0) = z;
            if (!init) {
                // primer fix: estado = medida, velocidad 0 (como EKF numpy)
                for (int i = 0; i < 3; i++) K.x(i, 0) = obs(i, 0);
                for (int i = 3; i < 6; i++) K.x(i, 0) = 0;
                init = true;
            } else {
                K.update(obs);
                if (K.status != 0) { fprintf(stderr, "filtro status=%d\n", K.status); return 1; }
            }
        } else if (line[0] == 'N') {
            if (init) {  // solo prediccion, sin medida
                K.x = K.F * K.x;
                K.P = K.F * K.P * lazarillo_kalman::Transpose(K.F) + K.Q;
            }
        } else {
            fprintf(stderr, "linea desconocida: %s\n", line); return 2;
        }
        auto xe = K.getxcopy();
        printf("%.9g %.9g %.9g %d\n", init ? xe(0, 0) : 0.0f, init ? xe(1, 0) : 0.0f,
               init ? xe(2, 0) : 0.0f, init ? 1 : 0);
    }
    return 0;
}
