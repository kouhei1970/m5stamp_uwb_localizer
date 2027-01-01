// 測位のシミュレーション（CG動画の点の動きを作る）。実機の記録ではない。
// 位置の計算には、ファームウェアと同じ components/uwb_ranging + uwb_loc をそのまま使う。
//   入力: truth.csv（t, x, y, z。0.5 ms 刻みの真の位置）  出力: 画面に流す JSON Lines と sim_log.csv
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>
#include "uwb_ranging_anchor_table.hpp"
#include "uwb_ranging_pipeline.hpp"
using namespace uwb;
struct Rng { uint32_t s; uint32_t next(){ s^=s<<13; s^=s>>17; s^=s<<5; return s; }
  double u(){ return (next()>>8)*(1.0/16777216.0); }
  double n(){ double a=u(),b=u(); if(a<1e-12)a=1e-12; return std::sqrt(-2*std::log(a))*std::cos(6.283185307179586*b); } };
struct Row { double t,x,y,z; };
// ---- シミュレーションの条件（根拠は README.md の表）
static const double SIGMA[4]   = {0.018,0.021,0.026,0.014}; // ばらつき 14〜26 mm / 21 mm
static const double BIAS[4]    = {0.11,0.10,0.12,0.11};     // アンテナ遅延が未校正のときの +0.11 m 前後
static const double P_FAIL     = 0.002;                     // 成功率 99.6〜100 %
static const double P_OUTLIER  = 1.0/250.0;                 // 成功扱いの異常値 250 回に 1 回
static const double LINK_S=0.008, GAP_S=0.003;              // 1 リンク 8 ms、4 台で 1 周 35 ms
struct Block { int a; double t0,t1,bias,pfail; };           // 遮られたときの正のずれと失敗（仮定）
static const Block BLOCK[] = {{1,2.45,3.05,0.24,0.25},{2,6.75,7.20,0.20,0.20}};
static void body(FILE*f,const PositionResult&r){
  fprintf(f,"\"ok\":%s,\"ambiguous\":%s,\"solvable\":%s,\"p\":[%.4f,%.4f,%.4f],\"gdop\":%.4f,\"residual_rms\":%.4f,\"sigma\":%.4f,\"n_used\":%d,\"n_total\":%d,\"redundancy\":%d,\"excluded\":\"0x%08lX\"",
    r.ok?"true":"false",r.ambiguous?"true":"false",r.solvable?"true":"false",r.p[0],r.p[1],r.p[2],r.gdop,r.residualRms,r.sigma,r.nUsed,r.nTotal,r.redundancy,r.excluded); }
int main(int argc,char**argv){
  if(argc<6){ fprintf(stderr,"usage: %s truth.csv anchors.csv out.jsonl log.csv seed\n",argv[0]); return 2; }
  std::vector<Row> tr; { FILE*f=fopen(argv[1],"r"); Row r; while(fscanf(f,"%lf,%lf,%lf,%lf",&r.t,&r.x,&r.y,&r.z)==4) tr.push_back(r); fclose(f); }
  AnchorEntry e[4]; { FILE*f=fopen(argv[2],"r"); unsigned id; for(int i=0;i<4;i++){ if(fscanf(f,"%x,%f,%f,%f",&id,&e[i].pos[0],&e[i].pos[1],&e[i].pos[2])!=4) return 3; e[i].short_addr=(uint16_t)id; e[i].enabled=true; } fclose(f); }
  AnchorTable table; table.setEkfTuning(EkfTuning{}); if(!table.set(e,4)) return 4; table.setDimension3D();
  PositioningPipeline pipe(table); const EkfTuning tn=table.ekfTuning();
  pipe.initEkf(tn.model==1?UWB_MOTION_CA:UWB_MOTION_CV,tn.sigmaA,tn.gate);
  Rng rng{(uint32_t)atoi(argv[5])}; FILE*o=fopen(argv[3],"w"),*lg=fopen(argv[4],"w");
  fprintf(lg,"t,true_x,true_y,true_z,ekf_x,ekf_y,ekf_z,nls_ok,nls_x,nls_y,nls_z,events\n");
  fprintf(o,"{\"v\":1,\"type\":\"anchors\",\"t\":%.3f,\"mode\":\"3d\",\"anchors\":[",tr[0].t);
  for(int i=0;i<4;i++) fprintf(o,"%s{\"id\":\"A%04X\",\"p\":[%.3f,%.3f,%.3f],\"enabled\":true}",i?",":"",e[i].short_addr,e[i].pos[0],e[i].pos[1],e[i].pos[2]); fprintf(o,"]}\n");
  const double t0=tr[0].t,dt=tr[1].t-tr[0].t; int att[4]={0},suc[4]={0}; long cyc=0; PositionResult ekf; double t=t0;
  auto at=[&](double tt){ double k=(tt-t0)/dt; size_t i=(size_t)k; double w=k-i; if(i+1>=tr.size()){i=tr.size()-2;w=1;} Row a=tr[i],b=tr[i+1]; return Row{tt,a.x+(b.x-a.x)*w,a.y+(b.y-a.y)*w,a.z+(b.z-a.z)*w}; };
  while(t+4*LINK_S+GAP_S<tr.back().t){
    RangingSample s[4]; std::string ev;
    for(int i=0;i<4;i++){
      const double tm=t+i*LINK_S; Row p=at(tm); double d=std::sqrt(std::pow(p.x-e[i].pos[0],2)+std::pow(p.y-e[i].pos[1],2)+std::pow(p.z-e[i].pos[2],2));
      double pf=P_FAIL,b=0; for(const Block&k:BLOCK) if(k.a==i&&tm>=k.t0&&tm<k.t1){ double w=std::sin(3.14159265*(tm-k.t0)/(k.t1-k.t0)); b=k.bias*w*(0.8+0.4*rng.u()); pf=k.pfail; }
      double z=d+BIAS[i]+SIGMA[i]*rng.n()+b; bool fail=rng.u()<pf; bool out=rng.u()<P_OUTLIER; double ou=rng.u(),om=rng.u(); if(out){ z= ou<0.5? -2.45 : z+0.3+0.7*om; ev+="outlier"+std::to_string(i)+" "; }
      if(b>0) ev+="block"+std::to_string(i)+" "; if(fail) ev+="miss"+std::to_string(i)+" ";
      s[i].anchor_index=i; s[i].ok=!fail; s[i].distance_m=(float)z; s[i].elapsed_ms=8; s[i].t_us=(int64_t)std::llround((tm-t0+1)*1e6);
      att[i]++; if(!fail){ suc[i]++; ekf=pipe.updateEkf(s[i].t_us/1e6,&s[i],1); } }   // ファームウェアと同じく 1 本ごとに更新
    const PositionResult lv2=pipe.solve(s,4,SolverLevel::Lv2); const double te=t+4*LINK_S+GAP_S; 
    fprintf(o,"{\"v\":1,\"type\":\"meas\",\"t\":%.3f,\"tag\":\"tag0\",\"meas\":[",te); bool first=true; for(int i=0;i<4;i++) if(s[i].ok){ fprintf(o,"%s{\"a\":\"A%04X\",\"d\":%.4f}",first?"":",",e[i].short_addr,s[i].distance_m); first=false; } fprintf(o,"]}\n");
    fprintf(o,"{\"v\":1,\"type\":\"fix\",\"t\":%.3f,\"tag\":\"tag0\",\"cycle_ms\":%d,\"primary_level\":\"Lv2\",\"mode\":\"3d\",",te,(int)std::lround((4*LINK_S+GAP_S)*1000+(rng.u()-0.5)*2)); body(o,lv2); fprintf(o,",\"lv3\":{"); body(o,ekf); fprintf(o,"},\"anchors\":[");
    for(int i=0;i<4;i++) fprintf(o,"%s{\"a\":\"A%04X\",\"ok\":%s,\"elapsed_ms\":8}",i?",":"",e[i].short_addr,s[i].ok?"true":"false"); fprintf(o,"]}\n");
    if(++cyc%28==0){ fprintf(o,"{\"v\":1,\"type\":\"stats\",\"t\":%.3f,\"anchors\":[",te); for(int i=0;i<4;i++) fprintf(o,"%s{\"a\":\"A%04X\",\"att\":%d,\"succ\":%d,\"retries\":0,\"rescued\":0}",i?",":"",e[i].short_addr,att[i],suc[i]); fprintf(o,"]}\n"); }
    Row p=at(te); fprintf(lg,"%.3f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%d,%.4f,%.4f,%.4f,%s\n",te,p.x,p.y,p.z,ekf.p[0],ekf.p[1],ekf.p[2],lv2.ok,lv2.p[0],lv2.p[1],lv2.p[2],ev.c_str());
    t=te; }
  fclose(o); fclose(lg); }
