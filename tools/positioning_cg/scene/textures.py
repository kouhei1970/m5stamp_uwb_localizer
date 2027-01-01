"""床板・壁・木目の画像を自分で計算して作る（外部の素材は使わない）。"""
import numpy as np, sys, os
from PIL import Image
from scipy.ndimage import gaussian_filter, gaussian_filter1d, zoom
def save(a,p): Image.fromarray((np.clip(a,0,1)*255).astype('uint8')).save(p)
def wood(h,w,r,stretch=60,rings=7):
    """長手方向が x の木目 (h,w)"""
    base=gaussian_filter(r.normal(size=(h,w//8+8)),(h*.06,15)); base=zoom(base,(1,8),order=1)[:,:w]; base/=base.std()+1e-9
    y=np.linspace(0,1,h)[:,None]
    g=np.sin(2*np.pi*(rings*y+.55*base+r.uniform()))*.5+.5
    fine=zoom(gaussian_filter(r.normal(size=(h,w//stretch+4)),(.6,1)),(1,stretch),order=1)[:,:w]; fine/=fine.std()
    pore=(zoom(gaussian_filter(r.normal(size=(h,w//24+4)),(.35,.8)),(1,24),order=1)[:,:w]); pore=(pore/pore.std()>2.1)
    return g,fine,gaussian_filter1d(pore.astype(float),2,axis=1)
def floor(out,px=900,size=4.8,pw=.15,pl=1.2,seed=3):
    """size m 四方の床。幅15 cm の板を千鳥に張る"""
    r=np.random.default_rng(seed); N=int(px*size); col=np.zeros((N,N,3),'f4'); H=np.ones((N,N),'f4'); R=np.zeros((N,N),'f4')
    ph=int(pw*px); plen=int(pl*px); k=0
    for y in range(0,N,ph):
        x=-int(((k*.37)%1)*plen); k+=1
        while x<N:
            x0,x1=max(x,0),min(x+plen,N); y1=min(y+ph,N); g,f,p=wood(ph,plen,r,rings=r.uniform(1.5,5)); s=(slice(0,y1-y),slice(x0-x,x1-x))
            t=np.array([.70,.555,.40])*r.uniform(.89,1.07)+np.array([.008,0,-.010])*r.normal()
            v=.93+.085*g[s]+.022*f[s]; c=t[None,None]*v[...,None]; c-=p[s][...,None]*np.array([.10,.10,.08])
            col[y:y1,x0:x1]=c; R[y:y1,x0:x1]=.40+.05*r.normal()*.5+.06*(1-g[s])+.1*p[s]; h=1-.05*p[s]-.02*(1-g[s])
            e=np.minimum(np.minimum(np.arange(ph)[:,None],ph-1-np.arange(ph)[:,None])*np.ones((1,plen)),np.minimum(np.arange(plen),plen-1-np.arange(plen))[None])[s]
            H[y:y1,x0:x1]=h*np.clip(.25+e/3.,0,1); col[y:y1,x0:x1]*=np.clip(.45+e/3.,0,1)[...,None]; x+=plen
    smudge=zoom(gaussian_filter(r.normal(size=(N//16,N//16)),9),16,order=1)[:N,:N]; smudge/=smudge.std(); R+=.045*smudge
    save(col,out+'/floor_col.png'); save(R,out+'/floor_rough.png'); save(H,out+'/floor_h.png')
def desk(out,seed=8):
    r=np.random.default_rng(seed); g,f,p=wood(700,1800,r,rings=9); c=np.array([.74,.60,.44])*(.90+.12*g+.02*f)[...,None]-p[...,None]*.08; save(c,out+'/wood2.png')
if __name__=='__main__': os.makedirs(sys.argv[1],exist_ok=True); floor(sys.argv[1]); desk(sys.argv[1])
