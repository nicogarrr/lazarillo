// test_floorfix.cpp - A/B del "floor fix" de z (uwb_tag.ino TaskUWB):
//   A (actual):  kalman_z fuera de [0,2.5] -> forzar 1.0 m
//   B (propuesta): clamp a [0,2.5]
// Misma secuencia de medidas WLSQ (semilla fija) por ambas variantes.
// Escenario: de pie 5 s (z=1.2), caida y 35 s tumbado (z=0.25); durante
// la fase tumbado el 25% de los fixes WLSQ llegan con z basura (-1.5 o 4.0),
// que es lo que dispara el floor fix en la realidad (geometria z degradada).
#include <cstdint>
#include <sys/time.h>
#include "DW3000.h" // mock (millis y demas shims host)
#define TAG_ID 1
#define NUM_ANCHORS 6
const float anchorsPos[NUM_ANCHORS][3] = {
  {0.0,  0.0,  1.8},
  {0.0,  6.35, 0.8},
  {4.0,  6.35, 1.8},
  {10.6, 6.35, 0.8},
  {10.6, 0.0,  1.8},
  {5.5,  0.0,  0.8}
};
#include "tag_core.cpp"
#include <random>
#include <vector>
#include <cstdio>
#include <cmath>
using namespace tag;

struct Res { double rmse_lying=0; int masked=0, lying_n=0, false_fall=0, stand_n=0; };

template<int MODE> // 0=fuerza1.0 1=clamp 2=rechaza medida z OOB
Res run(const std::vector<double>& zseq) {
  reset_state();
  Res r; double se=0;
  for (size_t i=0;i<zseq.size();i++) {
    float zm = (float)zseq[i];
    if (MODE==2 && (zm<0.0f || zm>2.5f)) zm = kalman_z; // z OOB = basura geometrica: no integrar
    kalmanFilterPosition3D(2.0f, 3.0f, zm);
    if (MODE==1) { if (kalman_z<0) kalman_z=0; else if (kalman_z>2.5f) kalman_z=2.5f; }
    else if (MODE==0) { if (kalman_z<0 || kalman_z>2.5f) kalman_z=1.0f; }
    double pub=kalman_z;
    if (i>=90) { // tumbado, tras asentar
      r.lying_n++; se += (pub-0.25)*(pub-0.25);
      if (pub>0.35) r.masked++;       // la caida queda oculta este ciclo
    } else if (i>=15 && i<75) {       // de pie, tras asentar
      r.stand_n++;
      if (pub<0.35) r.false_fall++;   // falsa caida publicada
    }
  }
  r.rmse_lying = std::sqrt(se/r.lying_n);
  return r;
}

int main(){
  std::mt19937 rng(42);
  std::normal_distribution<double> noise(0.0,0.2);
  std::uniform_real_distribution<double> u01(0.0,1.0);
  std::vector<double> zseq(600);
  for (int i=0;i<600;i++){
    bool lying = i>=75;
    double z = lying ? 0.25 : 1.2;
    z += noise(rng);
    if (lying && u01(rng)<0.25) z = (u01(rng)<0.5) ? -1.5 : 4.0; // pico basura
    zseq[i]=z;
  }
  Res a=run<0>(zseq), b=run<1>(zseq), c=run<2>(zseq);
  // P4: pipeline completo smooth-limit+rechazo con basura alta extrema (5 m):
  // z comprimida = 2.5+(5-2.5)*0.1 = 2.75 > 2.5 -> rechazada, z retenida.
  reset_state();
  for (int i=0;i<40;i++) kalmanFilterPosition3D(2.0f,3.0f,1.2f); // de pie, asentado
  float z_wlsq = 5.0f;
  float zc = z_wlsq; if (zc<0.0f) zc*=0.1f; else if (zc>2.5f) zc = 2.5f + (zc-2.5f)*0.1f; // smooth (nuevo tope)
  float z_in = (zc<0.0f || zc>2.5f) ? kalman_z : zc;                                        // floor fix r4
  kalmanFilterPosition3D(2.0f,3.0f,z_in);
  printf("P4 basura 5 m -> comprimida %.2f -> %s (z publicada %.2f, esperada ~1.2)\n",
         zc, z_in!=zc?"RECHAZADA":"integrada", kalman_z);
  printf("A fuerza-1.0 (actual):  RMSE tumbado %.3f m | caida oculta %d/%d ciclos (%.0f%%) | falsas caidas de pie %d/%d\n",
         a.rmse_lying, a.masked, a.lying_n, 100.0*a.masked/a.lying_n, a.false_fall, a.stand_n);
  printf("B clamp [0,2.5]:        RMSE tumbado %.3f m | caida oculta %d/%d ciclos (%.0f%%) | falsas caidas de pie %d/%d\n",
         b.rmse_lying, b.masked, b.lying_n, 100.0*b.masked/b.lying_n, b.false_fall, b.stand_n);
  printf("C rechaza z OOB:        RMSE tumbado %.3f m | caida oculta %d/%d ciclos (%.0f%%) | falsas caidas de pie %d/%d\n",
         c.rmse_lying, c.masked, c.lying_n, 100.0*c.masked/c.lying_n, c.false_fall, c.stand_n);
  return 0;
}
