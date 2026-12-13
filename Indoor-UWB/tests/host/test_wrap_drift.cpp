// End-to-end DS-TWR timestamp chain on host: 40-bit counters with random
// start phase (incl. exchanges straddling the 2^40 wrap), crystal offsets
// +-40 ppm, replies 0.3..7.5 ms, ToF 1..60 m. Replies stay under the
// firmware's 8 ms live-exchange bound (MAX_DELTA_TS40 in anchor.ino:
// tag abandons at 3 ms, maint initiator at 8 ms). Uses the REAL deltaTs40
// (extracted from the anchor sketch) and the REAL ds_processRTInfo of the lib
// (extracted from DW3000.cpp, not copied by hand). run_tests.sh also builds a
// mutated copy (sign of the Da*Db term flipped) and requires it to FAIL.
// Label: [simulado en host]; no hardware, no real CSV.
#include <cstdio>
#include <cstdint>
#include <cmath>
#include <random>
#include <fstream>
#include <sstream>
#include <string>
#include <algorithm>

#ifndef ANCHOR_SKETCH
#define ANCHOR_SKETCH "../../firmware/anchors/anchor/anchor.ino"
#endif
// deltaTs40 verbatim from the anchor sketch (deltats40.inc).
#include "deltats40.inc"

// REAL lib function, extracted verbatim from DW3000/src/DW3000.cpp by run_tests.sh
// (ds_processRTInfo; this lib has no calculateDSRTT) and renamed to a free function.
#include "ds_real.inc"
static int ds_process(int Ra,int Da,int Rb,int Db){ return ds_real(Ra,Da,Rb,Db,0); }
static int failures=0;
#define CHECK(c,n) do{ if(c) printf("PASS  %s\n",n); else {printf("FAIL  %s [%d]\n",n,__LINE__);failures++;} }while(0)
static const long long M40=0xFFFFFFFFFFLL;
static const double TICK_S=1.0/(499.2e6*128);

int main(){
    std::mt19937_64 g(12345);
    std::uniform_real_distribution<double> U(0,1);
    int n=0,wraps=0,rej=0; double worst_mm=0,sum=0;
    for(int i=0;i<200000;i++){
        double ppmA=(U(g)*2-1)*40, ppmB=(U(g)*2-1)*40;
        double tof_m=1+U(g)*59; double tof_s=tof_m/299792458.0;
        double repA_s=(0.0003+U(g)*0.0072), repB_s=(0.0003+U(g)*0.0072);
        // true-time events: A polls t0; B rx t0+tof; B replies after repB; A rx; A final after repA; B rx
        double t0=0;
        double tA_tx1=t0, tB_rx1=t0+tof_s, tB_tx=tB_rx1+repB_s, tA_rx=tB_tx+tof_s,
               tA_tx2=tA_rx+repA_s, tB_rx2=tA_tx2+tof_s;
        long long offA=(long long)(U(g)*M40), offB=(long long)(U(g)*M40);
        // force ~10% of cases to straddle wrap (window 10 ms: with replies
        // capped at 7.5 ms a 20 ms window rarely crosses and wraps<10000)
        if(i%10==0){ offA=M40-(long long)(U(g)*0.01/TICK_S); offB=M40-(long long)(U(g)*0.01/TICK_S);}        
        auto ca=[&](double t){return (long long)(offA+std::llround(t*(1+ppmA*1e-6)/TICK_S))&M40;};
        auto cb=[&](double t){return (long long)(offB+std::llround(t*(1+ppmB*1e-6)/TICK_S))&M40;};
        long long a_tx1=ca(tA_tx1),a_rx=ca(tA_rx),a_tx2=ca(tA_tx2);
        long long b_rx1=cb(tB_rx1),b_tx=cb(tB_tx),b_rx2=cb(tB_rx2);
        if((a_rx<a_tx1)||(b_rx2<b_rx1)) wraps++;
        int RA,DA,RB,DB;
        // anchor side (B): tReplyB = tx - rx1 ; tRoundB = rx2 - tx
        bool ok=deltaTs40(b_tx,b_rx1,&DB)&&deltaTs40(b_rx2,b_tx,&RB)
              &&deltaTs40(a_rx,a_tx1,&RA)&&deltaTs40(a_tx2,a_rx,&DA);
        if(!ok){rej++;continue;}
        int tof=ds_process(RA,DA,RB,DB);
        double err_mm=std::fabs(tof*TICK_S*299792458.0-tof_m)*1000;
        worst_mm=std::max(worst_mm,err_mm); sum+=err_mm; n++;
    }
    printf("n=%d wraps=%d rechazados=%d error medio %.3f mm, peor %.3f mm\n",n,wraps,rej,sum/n,worst_mm);
    CHECK(wraps>10000,"el barrido incluye >10000 intercambios que cruzan el wrap de 40 bit");
    CHECK(rej==0,"ningun intercambio con cada intervalo <8 ms rechazado");
    CHECK(worst_mm<20,"peor caso <20 mm con +-40 ppm, replies hasta 7.5 ms, wrap incluido");
    int o=0;
    CHECK(deltaTs40(5,M40-4,&o)&&o==10,"delta a traves del wrap = 10 ticks");
    CHECK(!deltaTs40(M40/2,0,&o),"intervalo enorme rechazado (el limite es por intervalo, no por intercambio)");
    CHECK(deltaTs40(MAX_DELTA_TS40,0,&o)&&o==(int)MAX_DELTA_TS40,"limite exacto MAX_DELTA_TS40 (8 ms) aceptado");
    CHECK(!deltaTs40(MAX_DELTA_TS40+1,0,&o),"MAX_DELTA_TS40+1 rechazado (timestamp stale/ajeno)");
    CHECK(!deltaTs40(0,0,&o),"intervalo cero rechazado (lectura stale)");
    printf(failures?"WRAP/DRIFT: FAIL\n":"WRAP/DRIFT: ALL PASS\n");
    return failures?1:0;
}
