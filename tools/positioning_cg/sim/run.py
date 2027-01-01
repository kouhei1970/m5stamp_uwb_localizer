"""真の動き → 測距（ノイズと外乱つき）→ リポジトリ本体の測位計算 → 画面に流すデータ。
使い方: python run.py <リポジトリの場所> <出力フォルダ> [乱数の種]"""
import sys,os,subprocess,numpy as np
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,os.path.join(H,'..','scene')); import path
repo,out=sys.argv[1:3]; seed=sys.argv[3] if len(sys.argv)>3 else '20270101'; os.makedirs(out,exist_ok=True); C=repo+'/components/'
inc=[f'-I{C}{d}' for d in('uwb_loc/include','uwb_loc/src','uwb_math/include','uwb_ranging/include','uwb_qm33120/include')]; df=['-DUWB_MAX_ANCHORS=8','-DUWB_MAX_MEAS=8','-O2']
objs=[]
for s in('uwb_loc/src/uwb_model.c','uwb_loc/src/uwb_closed_form.c','uwb_loc/src/uwb_nls.c','uwb_loc/src/uwb_ekf.c','uwb_math/src/uwb_math.c'):
    o=f'{out}/{os.path.basename(s)}.o'; subprocess.check_call(['cc','-std=c99',*df,*inc,'-c',C+s,'-o',o]); objs.append(o)
subprocess.check_call(['c++','-std=c++17',*df,*inc,H+'/positioning_sim.cpp',*[C+'uwb_ranging/src/'+f for f in('uwb_ranging_anchor_table.cpp','uwb_ranging_mode.cpp','uwb_ranging_pipeline.cpp')],*objs,'-lm','-o',out+'/positioning_sim'])
for o in objs: os.remove(o)
t=np.arange(-path.T,path.T+1,.0005); np.savetxt(out+'/truth.csv',np.c_[t,path.antenna(t)],fmt='%.6f',delimiter=',')
open(out+'/anchors.csv','w').write(''.join(f"{int(a['id'],16):x},{','.join(map(str,a['antenna']))}\n" for a in path.L['anchors']))
subprocess.check_call([out+'/positioning_sim',out+'/truth.csv',out+'/anchors.csv',out+'/stream.jsonl',out+'/sim_log.csv',seed]); os.remove(out+'/truth.csv')
import csv; R=[r for r in csv.DictReader(open(out+'/sim_log.csv')) if 0<=float(r['t'])<path.T]; g=lambda p:np.array([[float(r[p+k]) for k in('x','y','z')] for r in R])
e=g('ekf_')-g('true_'); print('周期数',len(R),'EKFの偏り[m]',e.mean(0).round(3),'まわりの揺れ[mm]',(e.std(0)*1000).round(1),'最大のずれ[m]',np.linalg.norm(e,axis=1).max().round(3)); print('イベント',{k:sum(k in r['events'] for r in R) for k in('outlier','block','miss')},[ (r['t'],r['events']) for r in R if 'outlier' in r['events']])
