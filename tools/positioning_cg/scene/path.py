"""タグの真の動き。計算と描画の両方が使う（人が棒を持って動かす。くり返しでつながる周期関数）。"""
import json, os, numpy as np
from scipy.interpolate import CubicSpline
HERE=os.path.dirname(os.path.abspath(__file__))
L=json.load(open(os.path.join(HERE,'layout.json')))
T=L['loop_s']; W=np.array(L['tag_waypoints_t_xyz'],float)
_cs=CubicSpline(np.r_[W[:,0],T],np.vstack([W[:,1:],W[:1,1:]]),bc_type='periodic')
def _tremor(t,seed,amp):
    # 手の揺れ。周期 T で閉じるよう、整数回の正弦波だけを足す（1.5〜7 Hz、高いほど小さい）
    r=np.random.default_rng(seed); o=np.zeros(np.shape(t)+(3,))
    for k in range(15,71,5):
        a=amp*(15/k)**1.2*r.normal(size=3); p=r.uniform(0,2*np.pi,3)
        o+=a*np.sin(2*np.pi*k*np.asarray(t)[...,None]/T+p)
    return o
def antenna(t):
    """UWBアンテナの真の位置 [m]"""
    t=np.asarray(t,float); return _cs(np.mod(t,T))+_tremor(t,11,0.0016)
def rot(t):
    """機体の傾き [rad]（手の揺れによる小さな x, y 回りの傾き）"""
    return _tremor(t,12,0.006)[...,:2]
