"""描いた絵を重ねて1コマに仕上げる。背景 + 影の変化 + 棒と機体 + 画面 + 案内の線 + カメラのざらつき + CGの表示。
使い方: python compose.py <描画フォルダ> <画面フォルダ> <sim_log.csv> <stream.jsonl> <出力フォルダ> [開始-終了] [--grain 1]"""
import sys,os,json,csv,cv2,numpy as np
from PIL import Image,ImageDraw,ImageFont
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); import path
rd,ui,log,stream,out=sys.argv[1:6]; rg=sys.argv[6] if len(sys.argv)>6 else '0-239'; GR=float(os.environ.get('GRAIN','1')); os.makedirs(out,exist_ok=True)
FPS=path.L['fps']; N=round(FPS*path.L['loop_s']); CUT=round(path.L['cut_s']*FPS); W,H=2112,1188; OW,OH=1920,1080
FB=next(p for p in('/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc','/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc') if os.path.exists(p))
rd16=lambda p:cv2.imread(p,-1)[...,:3].astype('f4')/65535
tol=lambda x:np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4).astype('f4'); tos=lambda x:np.where(x<=.0031308,x*12.92,1.055*np.maximum(x,1e-8)**(1/2.4)-.055).astype('f4')
PL={};J={}
for s in'AB':
    if os.path.exists(f'{rd}/plate_{s}.png'): PL[s]=(rd16(f'{rd}/plate_{s}.png'),cv2.GaussianBlur(rd16(f'{rd}/platelow_{s}.png'),(0,0),.8)); J[s]=json.load(open(f'{rd}/shot_{s}.json'))
# 距離の表示（4周期=約0.14秒ごとに、そのとき測れた値）。案内の線の色も計算のできごとに合わせる
DIST=[];
for l in open(stream):
    if '"type":"meas"' in l: o=json.loads(l); DIST.append((o['t'],{m['a']:m['d'] for m in o['meas']}))
EV=[(float(r['t']),r['events']) for r in csv.DictReader(open(log))]; DT=np.array([d[0] for d in DIST]); ET=np.array([e[0] for e in EV]); IDS=[f"A{int(a['id'],16):04X}" for a in path.L['anchors']]
font=lambda n:ImageFont.truetype(FB,n)
def rrmask(w,h,r):
    k=4; im=Image.new('L',(w*k,h*k),0); ImageDraw.Draw(im).rounded_rectangle((0,0,w*k-1,h*k-1),r*k,fill=255); return np.asarray(im.resize((w,h),Image.LANCZOS),'f4')/255
def screen(base,s,f):
    u=cv2.imread(f'{ui}/ui_{f:04d}.png').astype('f4')/255; u=np.concatenate([np.ones((88,u.shape[1],3),'f4'),u],0); cv2.circle(u,(u.shape[1]//2,44),17,(.03,.03,.03),-1,cv2.LINE_AA)
    h,w=u.shape[:2]; m=rrmask(w,h,70)[...,None]; c=np.float32([[x*W,(1-y)*H] for x,y in J[s]['corners']]); k=w/np.linalg.norm(c[1]-c[0]); sg=max(.01,.42*max(k-.6,0)+.25)
    lu=tol(u)*np.array([1.0,.985,.965],'f4')*.92; rgba=np.concatenate([lu*m,m],2); rgba=cv2.GaussianBlur(rgba,(0,0),sg); M=cv2.getPerspectiveTransform(np.float32([[0,0],[w,0],[w,h],[0,h]]),c)
    o=cv2.warpPerspective(rgba,M,(W,H),flags=cv2.INTER_LINEAR); a=o[...,3:]; L=tol(base); glow=cv2.resize(cv2.GaussianBlur(cv2.resize(o[...,:3],(W//8,H//8),interpolation=cv2.INTER_AREA),(0,0),7),(W,H))
    return tos(np.clip(o[...,:3]+L*(1-a)+L*a*.55+glow*.035*(1-a),0,1))     # 画面の光 + ガラスの映り込み + わずかなにじみ
def overlay(im,s,f):
    """A の画角だけ: アンカーからタグへの細い線と、測れた距離。"""
    if s!='A': return im
    t=f/FPS; K=2; lay=Image.new('RGBA',(W,H),(0,0,0,0)); big=Image.new('L',(W*K//1,H*K//1),0); d=ImageDraw.Draw(big); q=J[s]['tag'][f]; T=(q[0]*W,(1-q[1])*H-6); i=int(np.searchsorted(DT,t)); i0=i-i%4; D={}
    for k in range(max(0,i0-8),i0+1): D.update(DIST[k][1]) if k<len(DIST) else None
    fade=min(1,(CUT-f)/6+.1)
    for n,(p,id_) in enumerate(zip(J[s]['anchors'],IDS)):
        A=(p[0]*W,(1-p[1])*H); v=np.subtract(T,A); L=np.hypot(*v); u=v/L; a=np.add(A,u*26); b=np.subtract(T,u*58); ph=((t*2.0+n*.25)%1); d.line([*(a*K),*(b*K)],fill=int(120*fade),width=3*K//1)
        c=a+(b-a)*ph; r=7*K; x,y=c*K; d.ellipse((x-r,y-r,x+r,y+r),fill=int(245*fade*min(1,4*ph*(1-ph)+.25)))
    a=np.asarray(big.resize((W,H),Image.LANCZOS),'f4')[...,None]/255; g=cv2.GaussianBlur(a,(0,0),5)[...,None]; im=im*(1-g*.28); im=im*(1-a)+np.array([1,.95,.86],'f4')*a
    d=ImageDraw.Draw(lay); F=font(32); OFF=[(66,-62),(-300,-66),(38,-8),(-84,-88)]
    for p,id_,o in zip(J[s]['anchors'],IDS,OFF):
        x,y=p[0]*W+o[0],(1-p[1])*H+o[1]; tx=f"アンカー {D.get(id_,0):.2f} m"; w=d.textlength(tx,font=F); al=int(215*fade); d.rounded_rectangle((x-14,y-6,x+w+14,y+45),12,fill=(18,24,32,int(al*.72))); d.text((x,y-3),tx,font=F,fill=(255,255,255,int(255*fade)))
    tx='StampFly'; w=d.textlength(tx,font=F); x,y=T[0]-w-24,T[1]+78; d.rounded_rectangle((x-14,y-6,x+w+14,y+45),12,fill=(206,92,20,int(200*fade))); d.text((x,y-3),tx,font=F,fill=(255,255,255,int(255*fade)))
    l=np.asarray(lay,'f4')/255; return im*(1-l[...,3:])+l[...,2::-1]*l[...,3:]
LAB=None
def label():
    tx='CG（シミュレーション）'; F=font(46); w=int(ImageDraw.Draw(Image.new('L',(9,9))).textlength(tx,font=F)); im=Image.new('RGBA',(w+44,78),(0,0,0,0)); d=ImageDraw.Draw(im); d.rounded_rectangle((0,0,w+43,77),16,fill=(12,16,22,178)); d.text((22,4),tx,font=F,fill=(255,255,255,255)); return np.asarray(im,'f4')/255
LAB=label()
DY={'A':-30,'B':0}      # 切り出す位置の上下。カメラは三脚で固定した想定で、手ぶれは足さない
yy,xx=np.mgrid[0:OH,0:OW].astype('f4'); VIG=1-.16*(((xx-OW/2)/(OW/2))**2*.6+((yy-OH/2)/(OH/2))**2*.4)[...,None]**1.3
def soft(x,d=.012): return np.sign(x)*np.maximum(np.abs(x)-d,0)      # 描画のざらつきの大きさの変化は0とみなす
def ratio(s,f):
    """影と照り返しの変化（背景に掛ける明るさの比）"""
    lo=cv2.GaussianBlur(rd16(f'{rd}/{s}_{f:04d}_low.png'),(0,0),1.0); pl=cv2.GaussianBlur(PL[s][1],(0,0),.6); r=tol(lo)/np.maximum(tol(pl),.004)
    return np.clip(cv2.GaussianBlur((1+soft(r-1)).astype('f4'),(0,0),1.0),.25,1.25)
a0,a1=map(int,rg.split('-'))
for f in range(a0,a1+1):
    s='A' if f<CUT else 'B'
    if s not in PL or not os.path.exists(f'{rd}/{s}_{f:04d}.png'): continue
    P,pl=PL[s]; r=ratio(s,f)*.5; nb=[k for k in(f-1,f+1) if (0<=k<CUT)==(s=='A') and os.path.exists(f'{rd}/{s}_{k:04d}_low.png')]
    r=r+(sum(ratio(s,k) for k in nb)/len(nb)*.5 if nb else r); r=np.where(np.abs(r-1)<.004,1,r).astype('f4')
    im=tos(np.clip(tol(P)*cv2.resize(r,(W,H),interpolation=cv2.INTER_CUBIC),0,1))
    bx=json.load(open(f'{rd}/{s}_{f:04d}.json')); c=rd16(f'{rd}/{s}_{f:04d}.png'); h,w=c.shape[:2]; x0=int(round(bx[0]*W)); y0=H-int(round(bx[2]*H))-h; x0=min(max(x0,0),W-w); y0=min(max(y0,0),H-h)
    fe=np.ones((h,w),'f4'); n=14
    for i in range(n):
        v=(i+.5)/n
        if y0>0: fe[i]*=v
        if y0+h<H: fe[h-1-i]*=v
        if x0>0: fe[:,i]*=v
        if x0+w<W: fe[:,w-1-i]*=v
    fe=fe[...,None]; im[y0:y0+h,x0:x0+w]=im[y0:y0+h,x0:x0+w]*(1-fe)+c*fe
    im=screen(im,s,f); im=overlay(im,s,f)
    y0=(H-OH)//2-DY[s]; x0=(W-OW)//2; im=im[y0:y0+OH,x0:x0+OW]
    im=np.clip(im,0,1)*VIG; g=np.random.default_rng(1000+f)
    if GR>0: n=cv2.GaussianBlur(g.normal(size=(OH,OW,3)).astype('f4'),(0,0),.7); n=n*.5+n.mean(2,keepdims=True)*.9; im=im+GR*.0125*n*(1.25-im.mean(2,keepdims=True))
    h,w=LAB.shape[:2]; y,x=OH-h-28,28; al=LAB[...,3:]; im[y:y+h,x:x+w]=im[y:y+h,x:x+w]*(1-al)+LAB[...,2::-1]*al
    cv2.imwrite(f'{out}/f_{f:04d}.png',(np.clip(im,0,1)*255+.5).astype('uint8'),[cv2.IMWRITE_PNG_COMPRESSION,1])
