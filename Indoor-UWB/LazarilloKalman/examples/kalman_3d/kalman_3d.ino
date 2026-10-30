// Ejemplo minimo: KALMAN<6,3> posicion+velocidad 3D sobre fixes UWB.
// Misma API que rfetick/Kalman (MIT), sin dependencias. Ver PROVENANCE.md.
#include <LazarilloKalman.h>

KALMAN<6, 3> K;
lazarillo_kalman::Vec<3, float> obs;

void setup() {
    Serial.begin(115200);
    const float DT = 0.033f;  // 30 Hz, cadencia tipica del tag
    K.F = {1,0,0,DT,0,0, 0,1,0,0,DT,0, 0,0,1,0,0,DT,
           0,0,0,1,0,0, 0,0,0,0,1,0, 0,0,0,0,0,1};
    K.H = {1,0,0,0,0,0, 0,1,0,0,0,0, 0,0,1,0,0,0};
    for (int i = 0; i < 3; i++) {
        K.Q(i, i) = 0.02f; K.Q(i + 3, i + 3) = 2.0f;
        K.R(i, i) = 0.15f * 0.15f;
    }
}

void loop() {
    // sustituir por la lectura real del fix UWB:
    obs(0, 0) = 1.0f; obs(1, 0) = 2.0f; obs(2, 0) = 1.2f;
    unsigned long t0 = micros();
    K.update(obs);
    unsigned long us = micros() - t0;
    if (K.status == 0) {
        auto x = K.getxcopy();
        Serial.printf("x=%.3f y=%.3f z=%.3f  update=%lu us  sizeof=%u\n",
                      x(0, 0), x(1, 0), x(2, 0), us, (unsigned)sizeof(K));
    }
    delay(500);
}
