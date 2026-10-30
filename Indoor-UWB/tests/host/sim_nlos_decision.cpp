// sim_nlos_decision.cpp - [SIMULADO] jitter de la decision NLOS por trama (peso 1.0/0.25 de rangingQuality)
// frente a histeresis y mediana, con ruido de margen MODELADO (SUPUESTO: sigma 0.5-3 dB; no hay capturas reales).
// Usa isLikelyNLOS/rangingQuality REALES extraidas de uwb_tag.ino (ver run_nlos_decision.sh).
#include <cstdio>
#include <cmath>
#include <random>
#include <vector>
#include <algorithm>
#include "nlos_extract.h"
static const double AX[6]={0,10.6,10.6,0,5.3,5.3}, AY[6]={0,0,6.35,6.35,0,6.35}, AZ[6]={2.5,2.5,2.5,2.5,0.4,2.2};
struct Dec { int mode; bool st=false; float buf[5]={0}; int n=0;
  // 0 = por trama (firmware actual) 1 = histeresis 4.5/7.5 dB 2 = mediana de 5 margenes + umbral 6
  float weight(float tot,float fp){ float m=tot-fp;
    if(mode==0) return rangingQuality(tot,fp);
    if(mode==1){ if(!st && m>NLOS_MARGIN_DB+1.5f) st=true; else if(st && m<NLOS_MARGIN_DB-1.5f) st=false; return st?NLOS_WEIGHT_FACTOR:1.0f; }
    buf[n++%5]=m; int k=n<5?n:5; float t[5]; for(int i=0;i<k;i++)t[i]=buf[i]; std::sort(t,t+k);
    return t[k/2]>NLOS_MARGIN_DB?NLOS_WEIGHT_FACTOR:1.0f; } };
// WLS 3D por Gauss-Newton (suficiente para comparar pesos)
static bool solve(const double*d,const float*w,double*p){ for(int it=0;it<15;it++){ double H[9]={0},g[3]={0};
  for(int a=0;a<6;a++){ double dx=p[0]-AX[a],dy=p[1]-AY[a],dz=p[2]-AZ[a],r=sqrt(dx*dx+dy*dy+dz*dz)+1e-9; double J[3]={dx/r,dy/r,dz/r},e=r-d[a];
    for(int i=0;i<3;i++){g[i]+=w[a]*J[i]*e;for(int j=0;j<3;j++)H[i*3+j]+=w[a]*J[i]*J[j];}}
  for(int i=0;i<3;i++)H[i*4]+=1e-6; // Cramer 3x3
  double det=H[0]*(H[4]*H[8]-H[5]*H[7])-H[1]*(H[3]*H[8]-H[5]*H[6])+H[2]*(H[3]*H[7]-H[4]*H[6]); if(fabs(det)<1e-12)return false;
  double inv[9]={(H[4]*H[8]-H[5]*H[7])/det,(H[2]*H[7]-H[1]*H[8])/det,(H[1]*H[5]-H[2]*H[4])/det,(H[5]*H[6]-H[3]*H[8])/det,(H[0]*H[8]-H[2]*H[6])/det,(H[2]*H[3]-H[0]*H[5])/det,(H[3]*H[7]-H[4]*H[6])/det,(H[1]*H[6]-H[0]*H[7])/det,(H[0]*H[4]-H[1]*H[3])/det};
  for(int i=0;i<3;i++)p[i]-=inv[i*3]*g[0]+inv[i*3+1]*g[1]+inv[i*3+2]*g[2]; } return std::isfinite(p[0]+p[1]+p[2]); }
struct Res{double flips_s,mis,rmse; long n;};
// mtrue: margen medio real del ancla NLOS; sig: sigma ruido de margen; todos los demas anclas LOS margen 1.5 (emu net.h)
static Res run(int mode,double mtrue,double sig,unsigned seed,double secs){
  std::mt19937_64 rg(seed); std::normal_distribution<double> N(0,1); Dec dec[6]; for(auto&d:dec)d.mode=mode;
  bool prev[6]={0}; long flips=0,mis=0,cnt=0,fixes=0; double se=0; int NL=0; // ancla 0 NLOS (+0.4 m bias, supuesto net.h)
  for(int k=0;k<(int)(secs*10);k++){ double t=k*0.1; double p0[3]={5.3+3.5*sin(0.3*t),3.175+2*sin(0.4*t+.7),1.2};
    double d[6]; float w[6]; for(int a=0;a<6;a++){ double dx=p0[0]-AX[a],dy=p0[1]-AY[a],dz=p0[2]-AZ[a]; bool nl=(a==NL);
      d[a]=sqrt(dx*dx+dy*dy+dz*dz)+0.03*N(rg)+(nl?0.40:0); double m=(nl?mtrue:1.5)+sig*N(rg); float tp=-70,fp=(float)(tp-m);
      w[a]=dec[a].weight(tp,fp); bool dn=w[a]<1.0f; if(k>0&&dn!=prev[a])flips++; prev[a]=dn; cnt++; if(dn!=nl)mis++; }
    double p[3]={5.3,3.2,1.2}; if(solve(d,w,p)){ fixes++; if(k>20){se+=(p[0]-p0[0])*(p[0]-p0[0])+(p[1]-p0[1])*(p[1]-p0[1]);} } }
  return {flips/(6*secs),(double)mis/cnt,sqrt(se/std::max(1L,fixes-20)),fixes}; }
int main(){ const char*nm[3]={"por-trama(fw)","histeresis","mediana5"}; int fails=0; double fl[3]={0},rm[3]={0};
  printf("[SIMULADO, ruido de margen = SUPUESTO] NLOS_MARGIN=%.1f dB, peso NLOS=%.2f; ancla0 NLOS con +0.40 m (net.h); 6 anclas, 60 s x 8 semillas, 10 Hz\n",NLOS_MARGIN_DB,NLOS_WEIGHT_FACTOR);
  printf("%-14s %6s %5s | %9s %8s %9s\n","decision","mNLOS","sig","flips/s/a","mis[%]","rmse_xy_m");
  for(double mt:{4.0,6.0,8.0}) for(double sg:{0.5,1.5,3.0}) for(int m=0;m<3;m++){ double f=0,mi=0,r=0; for(int s=0;s<8;s++){Res x=run(m,mt,sg,100+s,60);f+=x.flips_s;mi+=x.mis;r+=x.rmse; if(x.n<550){printf("FAIL pocos fixes %ld\n",x.n);fails++;}}
    f/=8;mi/=8;r/=8; printf("%-14s %6.1f %5.1f | %9.3f %8.1f %9.4f\n",nm[m],mt,sg,f,100*mi,r); if(!std::isfinite(r)){printf("FAIL NaN\n");fails++;} if(mt==8.0&&sg==3.0){fl[m]=f;rm[m]=r;} }
  // aserciones de ordenacion en el punto de mas ruido (estructurales, no cifras absolutas)
  if(!(fl[1]<fl[0])){printf("FAIL histeresis no reduce flips\n");fails++;}
  if(!(fl[2]<fl[0])){printf("FAIL mediana no reduce flips\n");fails++;}
  printf(fails?"NLOS_DECISION: %d FAIL\n":"NLOS_DECISION: ALL PASS\n",fails); return fails?1:0; }
