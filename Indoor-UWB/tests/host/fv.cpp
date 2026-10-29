// fv.cpp - banco A/B de la formula DS-TWR vieja (Fhilb) vs asimetrica APS013.
// Build: g++ -O2 -std=c++17 fv.cpp -o /tmp/fv && /tmp/fv
// (adaptacion publicacion: includes estandar anadidos; el original los tomaba del entorno del sandbox)
#include <cstdio>
#include <cmath>
#include <random>
#include <vector>
#include "real_fn.inc"
// Modelo fisico DS-TWR con deriva de reloj. Tag=A, Anchor=B.
// eT,eA: error relativo de frecuencia (ppm*1e-6). tof en segundos. Replies verdaderos en s.
// Medidas en ticks de 15.65 ps con redondeo (como el chip), y la trama real: deltas de 32 bit.
static const double DTU=1.0/(499.2e6*128.0);
struct R{ int tRa,tDa,tRb,tDb; };
static R exch(double tof,double Dbt,double Dat,double eT,double eA, std::mt19937_64&g,double jit_ticks){
  std::normal_distribution<double> n(0,jit_ticks);
  auto q=[&](double s_true,double e){ return (long long)llround(s_true*(1+e)/DTU + (jit_ticks>0?n(g):0)); };
  R r; r.tDb=(int)q(Dbt,eA);                      // anchor: poll_rx -> resp_tx
  r.tRa=(int)q(2*tof+Dbt,eT);                     // tag: poll_tx -> resp_rx
  r.tDa=(int)q(Dat,eT);                           // tag: resp_rx -> final_tx
  r.tRb=(int)q(Dat+2*tof,eA);                     // anchor: resp_tx -> final_rx
  return r;
}
// ratio que ve el CHIP del tag al recibir del anchor: offset del emisor (anchor) respecto al receptor (tag)
// Convencion del chip: carrier integrator ~ (f_tx - f_rx)/f ; raw = -ratio*1e6/CLOCK_OFFSET_CONST (inverso de getClockOffset real)
static double ppm_of_raw(int raw){ return raw*(-0.5731e-3); }
int main(){
  const double c=299792458.0; std::mt19937_64 g(7);
  double tof=10.0/c; // 10 m
  printf("# distancia real 10.000 m. Error de rango = (d_medida-10 m) en mm\n");
  printf("# Da=tag reply (resp_rx->final_tx), Db=anchor reply (poll_rx->resp_tx)\n");
  printf("%6s %6s %6s %6s | %10s %10s %10s %10s %10s\n","dppm","Da_us","Db_us","convSgn","sin_corr","fhilb(+)","fhilb(-)","asimetr.","ideal_sin");
  int bad=0;
  for(double dppm : {10.0,20.0,40.0, -10.0,-20.0,-40.0}){
   for(auto pr : std::vector<std::pair<double,double>>{{900,300},{300,900},{600,600},{500,400},{400,500}}){
    double eT=dppm*0.5e-6, eA=-dppm*0.5e-6; // tag - anchor = dppm
    R r=exch(tof,pr.second*1e-6,pr.first*1e-6,eT,eA,g,0);
    auto mm=[&](double ticks){ return (ticks*DTU*c - 10.0)*1000; };
    // sin correccion de reloj (offset=0)
    double sin_c=mm(DW3000Class::ds_processRTInfo(r.tRa,r.tDa,r.tRb,r.tDb,0));
    // con offset 'correcto' en las dos convenciones de signo del registro del chip: raw tal que getClockOffset = +/-(eA-eT) 
    // el chip del tag mide al anchor: ratio = eA-eT.  getClockOffset(raw)=raw*C/1e6 => raw = ratio*1e6/C
    double ratio_a=(eA-eT);
    int rawp=(int)llround( ratio_a*1e6/(-0.5731e-3));    // convencion A
    int rawn=-rawp;                                       // convencion B
    double fp=mm(DW3000Class::ds_processRTInfo(r.tRa,r.tDa,r.tRb,r.tDb,rawp));
    double fn=mm(DW3000Class::ds_processRTInfo(r.tRa,r.tDa,r.tRb,r.tDb,rawn));
    double tsym=(double)((long long)r.tRa*r.tRb-(long long)r.tDa*r.tDb)/((double)r.tRa+r.tRb+r.tDa+r.tDb);
    double as=mm(tsym);
    printf("%6.0f %6.0f %6.0f %6s | %10.1f %10.1f %10.1f %10.2f\n",dppm,pr.first,pr.second,"",sin_c,fp,fn,as);
   }}
}
