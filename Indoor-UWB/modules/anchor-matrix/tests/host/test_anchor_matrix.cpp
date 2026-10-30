// test_anchor_matrix.cpp - tests host + simulacion del modulo anchor-matrix.
// [SIMULADO]: posiciones y ruido modelados (misma habitacion ROOM6 que
// tests/sim/anchor_autocal.py para comparabilidad; ruido gaussiano sigma
// 0.03-0.30 m, coherente con el 0.06 m medido en CSVs reales del TFG).
#include <cstdio>
#include <cmath>
#include <random>
#include <chrono>
#include "../../src/anchor_matrix.h"
using anchormat::Vec3;

static int fails = 0;
#define CHECK(cond, ...) do { if (!(cond)) { printf("FAIL: "); printf(__VA_ARGS__); printf("\n"); fails++; } } while (0)

static const std::vector<Vec3> ROOM6 = {
    {1.57,0.34,2.13},{3.71,2.10,2.49},{8.08,4.38,2.50},
    {1.57,5.06,0.26},{6.38,2.14,0.14},{5.35,5.11,2.50}};

static double dist(const Vec3&a, const Vec3&b){
    return std::sqrt((a[0]-b[0])*(a[0]-b[0])+(a[1]-b[1])*(a[1]-b[1])+(a[2]-b[2])*(a[2]-b[2]));
}

int main(){
    const int N=6;
    // T1 [MEDIDO en host, entrada exacta]: MDS+refine con distancias perfectas.
    {
        anchormat::Book b(N);
        for(int i=0;i<N;i++)for(int j=i+1;j<N;j++)b.observe(i,j,dist(ROOM6[i],ROOM6[j]));
        auto pts=anchormat::mds3(b); anchormat::refine(b,pts,600);
        double e=anchormat::pairwise_rmse(pts,ROOM6);
        printf("[MEDIDO host] distancias exactas: pairwise_rmse=%.2e m (esperado <1e-4)\n",e);
        CHECK(e<1e-4,"MDS exacto rmse=%.2e",e);
        CHECK(std::fabs(b.coverage()-1.0)<1e-12,"cobertura %.3f",b.coverage());
        // duplicado simetrico: observar de nuevo no rompe nada
        b.observe(0,1,dist(ROOM6[0],ROOM6[1]));
        CHECK(std::fabs(b.dist(0,1)-dist(ROOM6[0],ROOM6[1]))<1e-9,"merge simetrico");
    }
    // T2 [SIMULADO]: matriz completa (ranging ancla-ancla) vs medir anclas a
    // mano con error sigma_manual [SUPUESTO: 0.05-0.10 m, como anchor_autocal.py].
    printf("[SIMULADO] ROOM6, 20 semillas; baseline = medicion manual [SUPUESTO]\n");
    printf("%10s %10s | %14s %14s | %8s\n","s_ranging","s_manual","matriz(rmse_m)","manual(rmse_m)","mejora");
    for(double sigma : {0.03,0.06,0.10}){
        for(double sman : {0.05,0.10}){
            double em=0,eb=0;
            for(int s=0;s<20;s++){
                std::mt19937_64 rg(1000+s);
                std::normal_distribution<double> Nn(0,sigma), Nm(0,sman);
                anchormat::Book b(N);
                for(int i=0;i<N;i++)for(int j=i+1;j<N;j++) b.observe(i,j,dist(ROOM6[i],ROOM6[j])+Nn(rg));
                auto pts=anchormat::mds3(b); anchormat::refine(b,pts,1200);
                em+=anchormat::pairwise_rmse(pts,ROOM6);
                std::vector<Vec3> est=ROOM6;
                for(int k=0;k<N;k++)for(int c=0;c<3;c++)est[k][c]+=Nm(rg);
                eb+=anchormat::pairwise_rmse(est,ROOM6);
            }
            em/=20; eb/=20;
            printf("%10.2f %10.2f | %14.4f %14.4f | %7.2fx\n",sigma,sman,em,eb,eb/em);
            if(sigma<=sman) CHECK(em<eb*1.15,"matriz deberia rendir parecido o mejor que manual (s_r=%.2f s_m=%.2f: %.4f vs %.4f)",sigma,sman,em,eb);
        }
    }
    // sub-check: con mas iteraciones el refinado converge mejor
    {
        std::mt19937_64 rg(7); std::normal_distribution<double> Nn(0,0.06);
        anchormat::Book b(N);
        for(int i=0;i<N;i++)for(int j=i+1;j<N;j++) b.observe(i,j,dist(ROOM6[i],ROOM6[j])+Nn(rg));
        auto p1=anchormat::mds3(b); anchormat::refine(b,p1,200);
        auto p2=p1; anchormat::refine(b,p2,2000);
        double e1=anchormat::pairwise_rmse(p1,ROOM6), e2=anchormat::pairwise_rmse(p2,ROOM6);
        printf("[MEDIDO host] refine 200 vs +2000 it: %.4f -> %.4f m\n",e1,e2);
        CHECK(e2<=e1+1e-9,"refine no deberia empeorar: %.4f -> %.4f",e1,e2);
    }
    // T3 [SIMULADO]: 20% de enlaces sin observar (perdida de tramas ajenas).
    {
        double e=0;
        for(int s=0;s<20;s++){
            std::mt19937_64 rg(2000+s); std::normal_distribution<double> Nn(0,0.10);
            std::bernoulli_distribution drop(0.2);
            anchormat::Book b(N);
            for(int i=0;i<N;i++)for(int j=i+1;j<N;j++) if(!drop(rg)) b.observe(i,j,dist(ROOM6[i],ROOM6[j])+Nn(rg));
            auto pts=anchormat::mds3_iterative(b); anchormat::refine(b,pts,1500);
            e+=anchormat::pairwise_rmse(pts,ROOM6);
        }
        e/=20; printf("[SIMULADO] 20%% enlaces caidos, sigma=0.10: pairwise_rmse=%.4f m\n",e);
        CHECK(e<0.45,"con 20%% caidos rmse=%.4f demasiado alto",e);
    }
    // T4 [MEDIDO en host]: coste.
    {
        anchormat::Book b(N);
        for(int i=0;i<N;i++)for(int j=i+1;j<N;j++)b.observe(i,j,dist(ROOM6[i],ROOM6[j]));
        auto t0=std::chrono::steady_clock::now();
        for(int k=0;k<1000;k++){auto pts=anchormat::mds3(b);anchormat::refine(b,pts,200);}
        auto t1=std::chrono::steady_clock::now();
        double us=std::chrono::duration<double,std::micro>(t1-t0).count()/1000.0;
        printf("[MEDIDO host] mds3+refine(200 it), N=6: %.0f us por calibracion\n",us);
        CHECK(us<200000,"demasiado lento: %.0f us",us);
    }
    if(fails==0)printf("OK: todos los checks de anchor-matrix pasan\n");
    return fails?1:0;
}
