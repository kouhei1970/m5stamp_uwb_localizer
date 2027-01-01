"""CGの部屋を組み立てて描く（Blender 5.3 の Python モジュール bpy、Cycles）。単位は m。
使い方: python scene.py --shot A|B --mode plate|move|still|save --out 出力先 [--frames 0-119] [--spp 128] [--scale 1.0]
  plate: 動かない物だけを1枚描く（動く棒・機体なし）  move: 動く物のまわりだけをコマごとに描く
素材の場所は環境変数 ASSETS（fly.blend, anchor.blend）、TEX（textures.py の出力）"""
import bpy, math, os, sys, json, argparse, numpy as np
from mathutils import Vector, Matrix, Euler
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); import path
ap=argparse.ArgumentParser(); ap.add_argument('--shot',default='A'); ap.add_argument('--mode',default='still'); ap.add_argument('--out',required=True); ap.add_argument('--frames',default='0'); ap.add_argument('--spp',type=int,default=64); ap.add_argument('--scale',type=float,default=1.); ap.add_argument('--threads',type=int,default=0); ap.add_argument('--step',type=int,default=1)
a=ap.parse_args(); AS=os.environ.get('ASSETS','assets3d'); TEX=os.path.abspath(os.environ.get('TEX',HERE+'/../out/tex'))
bpy.ops.wm.read_factory_settings(use_empty=True); S=bpy.context.scene; COL=bpy.context.collection; rng=np.random.default_rng(5)
def lin(h): return [ (c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4) for c in (int(h[i:i+2],16)/255 for i in(1,3,5)) ]
def mat(name,h,rough=.5,metal=0,**k):
    m=bpy.data.materials.new(name); m.use_nodes=True; b=m.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value=(*lin(h),1); b.inputs['Roughness'].default_value=rough; b.inputs['Metallic'].default_value=metal
    for q,v in k.items(): b.inputs[q.replace('_',' ')].default_value=v
    return m
def noise_bump(m,scale,dist,detail=6,rough_var=0):
    nt=m.node_tree; b=nt.nodes['Principled BSDF']; tc=nt.nodes.new('ShaderNodeTexCoord'); n=nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value=scale; n.inputs['Detail'].default_value=detail; bp=nt.nodes.new('ShaderNodeBump'); bp.inputs['Distance'].default_value=dist; nt.links.new(tc.outputs['Object'],n.inputs['Vector']); nt.links.new(n.outputs[0],bp.inputs['Height']); nt.links.new(bp.outputs[0],b.inputs['Normal'])
    return m
def add(me,name,m,parent=None,smooth=None):
    o=bpy.data.objects.new(name,me); COL.objects.link(o); me.materials.append(m)
    if smooth is not None:
        me.shade_smooth() if smooth>=180 else me.shade_auto_smooth(math.radians(smooth)) if hasattr(me,'shade_auto_smooth') else me.set_sharp_from_angle(angle=math.radians(smooth)) or [setattr(p,'use_smooth',True) for p in me.polygons]
    if parent: o.parent=parent
    return o
def mesh(name,v,f,m,parent=None,smooth=None):
    me=bpy.data.meshes.new(name); me.from_pydata([tuple(map(float,p)) for p in v],[],[tuple(map(int,q)) for q in f]); me.update(); return add(me,name,m,parent,smooth)
def box(c,s,m,bev=0,rot=0,parent=None,name='box'):
    x,y,z=[q/2 for q in s]; v=[(i*x,j*y,k*z) for i in(-1,1) for j in(-1,1) for k in(-1,1)]; f=[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)]
    o=mesh(name,v,f,m,parent,35 if bev else None); o.location=c; o.rotation_euler=(0,0,rot)
    if bev: b=o.modifiers.new('b','BEVEL'); b.width=bev; b.segments=3
    return o
def lathe(prof,m,c=(0,0,0),n=64,parent=None,name='lathe',smooth=40):
    v=[];f=[]
    for r,z in prof:
        for i in range(n): t=2*math.pi*i/n; v.append((r*math.cos(t),r*math.sin(t),z))
    for k in range(len(prof)-1):
        for i in range(n): j=(i+1)%n; f.append((k*n+i,k*n+j,(k+1)*n+j,(k+1)*n+i))
    o=mesh(name,v,f,m,parent,smooth); o.location=c; return o
def tube(pts,r,m,parent=None,name='tube',res=6,spline='NURBS'):
    cu=bpy.data.curves.new(name,'CURVE'); cu.dimensions='3D'; cu.bevel_depth=r; cu.bevel_resolution=res; cu.use_fill_caps=True; sp=cu.splines.new('POLY' if spline=='POLY' else 'NURBS'); sp.points.add(len(pts)-1)
    for p,q in zip(sp.points,pts): p.co=(*q,1)
    if spline!='POLY': sp.use_endpoint_u=True; sp.order_u=4; sp.resolution_u=12
    o=bpy.data.objects.new(name,cu); COL.objects.link(o); cu.materials.append(m); 
    if parent: o.parent=parent
    return o
# ---- 材質
WALL=noise_bump(mat('wall','#dedbd3',.88),260,.0006); BASE=mat('baseboard','#eceae4',.35); BLACK=mat('black','#17191c',.42); RUB=mat('rubber','#101113',.75); ALU=mat('alu','#aeb3b8',.32,.95); STEEL=mat('steel','#c8ccd0',.22,1); WHITE=mat('white','#eef0f1',.38); CARB=mat('pole','#1d2024',.30); CARD=noise_bump(mat('card','#b58f63',.85),90,.0004); TAPE=mat('tape','#2f74b5',.62); LEAF=mat('leaf','#3f6b35',.42,Subsurface_Weight=.0); SOIL=noise_bump(mat('soil','#3a2c20',.95),80,.01); POT=mat('pot','#d8d2c6',.55); CABLE=mat('cable','#e9e9e6',.45); BATT=mat('battery','#2b3038',.4)
def imgmat(name,col,rough=None,height=None,size=1,rot=0):
    m=bpy.data.materials.new(name); m.use_nodes=True; nt=m.node_tree; b=nt.nodes['Principled BSDF']; tc=nt.nodes.new('ShaderNodeTexCoord'); mp=nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value=(1/size,)*3; mp.inputs['Rotation'].default_value=(0,0,rot); nt.links.new(tc.outputs['Object'],mp.inputs['Vector'])
    def im(p,nc):
        t=nt.nodes.new('ShaderNodeTexImage'); t.image=bpy.data.images.load(TEX+'/'+p); t.image.colorspace_settings.name='Non-Color' if nc else 'sRGB'; nt.links.new(mp.outputs[0],t.inputs['Vector']); return t
    nt.links.new(im(col,0).outputs[0],b.inputs['Base Color'])
    if rough: nt.links.new(im(rough,1).outputs[0],b.inputs['Roughness'])
    else: b.inputs['Roughness'].default_value=.45
    if height: bp=nt.nodes.new('ShaderNodeBump'); bp.inputs['Distance'].default_value=.0009; nt.links.new(im(height,1).outputs[0],bp.inputs['Height']); nt.links.new(bp.outputs[0],b.inputs['Normal'])
    return m
FLOOR=imgmat('floor','floor_col.png','floor_rough.png','floor_h.png',4.8); WOOD=imgmat('wood2','wood2.png',size=1.6)
# ---- 部屋（x -1.7〜4.0, y -2.2〜3.7、窓は左の壁）
X0,X1,Y0,Y1,ZC=-1.75,3.9,-2.4,3.55,2.5
mesh('floor',[(X0,Y0,0),(X1,Y0,0),(X1,Y1,0),(X0,Y1,0)],[(0,1,2,3)],FLOOR); mesh('ceil',[(X0,Y0,ZC),(X0,Y1,ZC),(X1,Y1,ZC),(X1,Y0,ZC)],[(0,1,2,3)],WHITE)
def wallquad(p,q,z0=0,z1=ZC): mesh('wall',[(*p,z0),(*q,z0),(*q,z1),(*p,z1)],[(0,1,2,3)],WALL)
wallquad((X0,Y1),(X1,Y1)); wallquad((X1,Y1),(X1,Y0)); wallquad((X1,Y0),(X0,Y0))
WY0,WY1,WZ0,WZ1=.35,2.75,.75,2.2     # 窓
for q in(((X0,Y0),(X0,WY0),0,ZC),((X0,WY1),(X0,Y1),0,ZC),((X0,WY0),(X0,WY1),0,WZ0),((X0,WY0),(X0,WY1),WZ1,ZC)): wallquad(*q)
for p,s in(((X0+.5*(X1-X0),Y1-.006,.035),(X1-X0,.012,.07)),((X1-.006,.5*(Y0+Y1),.035),(.012,Y1-Y0,.07)),((X0+.006,.5*(Y0+Y1),.035),(.012,Y1-Y0,.07))): box(p,s,BASE,.002)
for y in(WY0,(WY0+WY1)/2,WY1): box((X0-.03,y,(WZ0+WZ1)/2),(.06,.05,WZ1-WZ0),WHITE,.003)
for z in(WZ0,WZ1): box((X0-.03,(WY0+WY1)/2,z),(.06,WY1-WY0+.05,.05),WHITE,.003)
box((X0+.06,(WY0+WY1)/2,WZ0-.03),(.16,WY1-WY0+.16,.03),WHITE,.004)
# ---- 奥の家具
def sideboard(x,y,w,d,h,rot=0):
    e=bpy.data.objects.new('sb',None); COL.objects.link(e); e.location=(x,y,0); e.rotation_euler=(0,0,rot); t=.02
    for c,s in(((0,0,h-t/2),(w,d,t)),((0,0,.09),(w,d,t)),((-w/2+t/2,0,h/2+.04),(t,d,h-.1)),((w/2-t/2,0,h/2+.04),(t,d,h-.1)),((0,0,h/2+.04),(t,d-.01,h-.1)),((w*.25,0,h*.55),(w/2-t,d-.01,t))): box(c,s,WOOD,.0015,parent=e)
    box((0,d/2-.005,h/2+.04),(w-.01,.006,h-.1),WHITE,parent=e)
    box((-w*.25,-d/2+.008,h/2+.04),(w/2-.03,.018,h-.14),mat('door','#7d8a8c',.5),.002,parent=e); box((-w*.05,-d/2-.008,h*.62),(.012,.02,.14),ALU,.003,parent=e)
    for sx in(-1,1):
        for sy in(-1,1): box((sx*(w/2-.05),sy*(d/2-.05),.04),(.035,.035,.08),BLACK,.002,parent=e)
    return e
SB=sideboard(.95,Y1-.25,1.7,.40,.72)
pal=['#7c8b93','#c9b99a','#42525c','#a85f46','#d9d6cd','#5d7a6b','#8e8171','#32404f','#c7c9c6']
def books(x,y,z,n,parent,hmax=.25,w=.3):
    k=0
    while k<w:
        t=rng.uniform(.012,.035); h=hmax*rng.uniform(.72,1); box((x+k+t/2,y+rng.uniform(-.01,.01),z+h/2),(t*.96,rng.uniform(.15,.2),h),mat('bk',pal[rng.integers(len(pal))],.6),.0015,parent=parent); k+=t
books(.05,.02,.41,10,SB,.26,.5); books(.07,.02,.10,8,SB,.25,.34); box((.62,0,.19),(.26,.28,.18),mat('bin','#6f8792',.6),.01,parent=SB)
books(-.72,.03,.72,7,SB,.24,.22); box((-.2,0,.79),(.30,.22,.14),WHITE,.004,parent=SB); box((-.2,0,.875),(.27,.20,.03),mat('nb','#46586a',.6),.002,rot=.1,parent=SB)
def plant(x,y,s=1,seed=2,nl=34):
    r=np.random.default_rng(seed); e=bpy.data.objects.new('pl',None); COL.objects.link(e); e.location=(x,y,0); e.scale=(s,)*3
    lathe([(0,0),(.12,0),(.13,.01),(.165,.30),(.172,.32),(.16,.32),(.15,.29),(0,.29)],POT,parent=e); lathe([(0,.288),(.151,.288)],SOIL,parent=e)
    for k in range(nl):
        th=k*2.399+r.uniform(-.3,.3); up=r.uniform(.25,.95); L=r.uniform(.28,.42); el=.35+1.0*up; b=Vector((.03*math.cos(th),.03*math.sin(th),.3)); m=b+Vector((math.cos(th)*math.cos(el),math.sin(th)*math.cos(el),math.sin(el)*1.0))*(.25+.55*up)
        tube([b,b.lerp(m,.4)+Vector((0,0,.04)),b.lerp(m,.8)+Vector((0,0,.03)),m],.0035,LEAF,e,res=2)
        n=12; v=[];f=[]; d=Vector((math.cos(th),math.sin(th),.15)); sd=Vector((-math.sin(th),math.cos(th),0))
        for i in range(n+1):
            t=i/n; w=.085*math.sin(math.pi*min(1,t**.75))*(1-.15*t)+.0005; c=m+d*L*t+Vector((0,0,.10*math.sin(t*2.2)-.24*t*t))
            for j in(-1,-.5,0,.5,1): v.append(c+sd*w*j+Vector((0,0,.018*abs(j)+.006*math.sin(9*t+j))))
        for i in range(n):
            for j in range(4): q=i*5+j; f.append((q,q+1,q+6,q+5))
        mesh('leaf',v,f,LEAF,e,180)
plant(2.62,Y1-.42,1.0)
# 段ボール箱と椅子がわりのスツール
box((-.62,Y1-.32,.16),(.46,.36,.32),CARD,.002,rot=.12); box((-.62,Y1-.32,.3215),(.05,.361,.0012),mat('ptape','#c9b38a',.3),rot=.12)
def stool(x,y):
    lathe([(0,.45),(.17,.45),(.178,.442),(.178,.425),(.17,.418),(0,.418)],WOOD,(x,y,0))
    for k in range(4): t=math.pi/4+k*math.pi/2; tube([(x+.10*math.cos(t),y+.10*math.sin(t),.42),(x+.19*math.cos(t),y+.19*math.sin(t),0)],.011,BLACK,spline='POLY')
stool(3.15,2.35)
# カーテン
def curtain(y0,y1,x):
    n=180; v=[];f=[]
    for i in range(n+1):
        t=i/n; y=y0+(y1-y0)*t; 
        for z in np.linspace(2.35,.06,10): a_=.030+.012*math.sin(7*t); v.append((x+a_*math.sin(t*math.pi*2*9+.5*math.sin(5*t))+.006*math.sin(z*3+9*t),y,z))
    for i in range(n):
        for j in range(9): q=i*10+j; f.append((q,q+10,q+11,q+1))
    m=mat('curtain','#d5d6d0',.9); nt=m.node_tree; b=nt.nodes['Principled BSDF']; tr=nt.nodes.new('ShaderNodeBsdfTranslucent'); tr.inputs[0].default_value=(.75,.75,.70,1); mx=nt.nodes.new('ShaderNodeMixShader'); mx.inputs[0].default_value=.45; nt.links.new(b.outputs[0],mx.inputs[1]); nt.links.new(tr.outputs[0],mx.inputs[2]); nt.links.new(mx.outputs[0],nt.nodes['Material Output'].inputs['Surface']); mesh('curtain',v,f,m,None,180)
curtain(WY1-.12,WY1+.42,X0+.10); curtain(WY0-.42,WY0+.06,X0+.10)
# ---- 床の目印（1.8 m 四方の養生テープ）
def tape(p,q,w=.018):
    p,q=Vector((*p,.0006)),Vector((*q,.0006)); d=(q-p).normalized(); s=Vector((-d.y,d.x,0))*w/2; mesh('tape',[p-s,q-s,q+s,p+s],[(0,1,2,3)],TAPE)
Q=[(0,0),(1.8,0),(1.8,1.8),(0,1.8)]
for i in range(4): p,q=np.array(Q[i]),np.array(Q[(i+1)%4]); o=rng.normal(0,.002,4); d=(q-p)/1.8; tape(p+d*.10+o[:2],q-d*.10+o[2:])
for x,y in Q: tape((x-.05,y),(x+.05,y)); tape((x,y-.05),(x,y+.05))
# ---- 素材の取り込み（mm → m）
def append(fn,sep):
    with bpy.data.libraries.load(f'{AS}/{fn}.blend') as (src,dst): dst.objects=[n for n in src.objects]
    R=bpy.data.objects.new(fn,None); COL.objects.link(R); R.scale=(.001,)*3; got=[]
    for o in dst.objects:
        if o is None or o.type in('LIGHT','CAMERA'): continue
        COL.objects.link(o); w=o.matrix_world.copy() if o.parent else o.matrix_basis.copy(); o.parent=None; o.matrix_basis=w; o.parent=R; got.append(o)
    return R,got
FLY,_fo=append('fly',0); ANC,_ao=append('anchor',0)
TEXT={m.name:m for m in bpy.data.materials}
def tune(n,**k):
    for m in bpy.data.materials:
        if m.name.split('.')[0]==n and m.use_nodes:
            b=m.node_tree.nodes.get('Principled BSDF')
            for q,v in k.items(): b.inputs[q.replace('_',' ')].default_value=v
tune('frame',Roughness=.38); tune('foot',Roughness=.5); tune('hood',Roughness=.52); tune('blade',Alpha=.62,Roughness=.18)
for n,sc_,ds in(('foot',6,.00005),('hood',6,.00005)):   # 3Dプリントの積層のすじ（0.2 mm 間隔）
    for m in bpy.data.materials:
        if m.name==n: nt=m.node_tree; b=nt.nodes['Principled BSDF']; tc=nt.nodes.new('ShaderNodeTexCoord'); w=nt.nodes.new('ShaderNodeTexWave'); w.wave_type='BANDS'; w.bands_direction='Z'; w.inputs['Scale'].default_value=.314*5; w.inputs['Distortion'].default_value=.15; bp=nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value=.25; bp.inputs['Distance'].default_value=.00006; nt.links.new(tc.outputs['Object'],w.inputs['Vector']); nt.links.new(w.outputs[0],bp.inputs['Height']); nt.links.new(bp.outputs[0],b.inputs['Normal'])
def anchor_at(x,y,yaw,z):
    R=ANC if not anchor_at.n else None
    if R is None:
        R=bpy.data.objects.new('anc',None); COL.objects.link(R); R.scale=(.001,)*3
        for o in _ao: c=o.copy(); COL.objects.link(c); c.parent=R
    anchor_at.n+=1; R.location=(x,y,z); R.rotation_euler=(0,0,yaw)
anchor_at.n=0
def tripod(x,y,h,foot,yaw=0,r=.008):
    hub=h-.055 if h<.4 else .62*h
    lathe([(0,h-.012),(.017,h-.012),(.019,h-.009),(.019,h-.002),(.017,h),(0,h)],BLACK,(x,y,0),40); lathe([(0,h-.034),(.011,h-.034),(.014,h-.024),(.011,h-.012),(0,h-.012)],ALU,(x,y,0),40)
    tube([(x,y,hub-.03),(x,y,h-.03)],r*.9,BLACK if h<.4 else ALU,spline='POLY'); lathe([(0,hub-.02),(r*2.4,hub-.02),(r*2.6,hub-.015),(r*2.6,hub+.012),(r*2,hub+.018),(0,hub+.018)],BLACK,(x,y,0),40)
    for k in range(3):
        t=yaw+k*2*math.pi/3; e=(x+foot*math.cos(t),y+foot*math.sin(t),.006); tube([(x+r*2*math.cos(t),y+r*2*math.sin(t),hub),e],r*.8,BLACK,spline='POLY'); o=lathe([(0,-.008),(r*1.2,-.007),(r*1.4,0),(r*1.1,.014),(0,.016)],RUB,e,24)
        if h>.4: m=Vector((x,y,hub)).lerp(Vector(e),.5); tube([(x,y,hub*.52),m],r*.5,ALU,spline='POLY')
    if h>.4: lathe([(0,.30*h),(r*1.9,.30*h),(r*1.9,.34*h),(0,.34*h)],BLACK,(x,y,0),32)
for i,A in enumerate(path.L['anchors']):
    x,y,z=A['antenna']; zb=z-.040; c=math.atan2(.9-y,.9-x); yaw=c+math.pi/2   # 「UWB」の面を内側へ
    tripod(x,y,zb,.075 if zb<.4 else .30,c+math.pi/3,.006 if zb<.4 else .009); anchor_at(x,y,yaw,zb)
    d=Vector((math.cos(c+math.pi),math.sin(c+math.pi),0)); sd=Vector((-d.y,d.x,0)); p=Vector((x,y,0)); b=p+d*(.15 if zb<.4 else .12)+sd*(.10 if i!=2 else .16)
    box((b.x,b.y,.008),(.062,.118,.015),BATT,.004,rot=c+.5+i*.4); s0=p+d*.016+Vector((0,0,zb+.006))
    if zb<.4: tube([s0,s0+d*.05,p+d*.10+Vector((0,0,.03)),p+d*.17+sd*-.03+Vector((0,0,.0025)),p+d*.25+sd*.03+Vector((0,0,.0025)),b+d*.09+Vector((0,0,.0025)),b+d*.05+sd*.02+Vector((0,0,.008)),b+Vector((0,0,.008))],.0017,CABLE)
    else: tube([s0,s0+d*.05+Vector((0,0,-.03)),p+d*.03+Vector((0,0,zb*.7)),p+d*.016+sd*.012+Vector((0,0,zb*.45)),p+d*.03+Vector((0,0,zb*.2)),p+d*.07+sd*.05+Vector((0,0,.003)),b+d*.08+Vector((0,0,.0025)),b+Vector((0,0,.008))],.0017,CABLE)
# ---- 動く物: 棒の先の台に載せた StampFly。プロペラは止まったまま
FLY_BOT=-.0172; ANT_Z=.0262                     # 機体の原点から見た、足の下端と UWB アンテナの高さ [m]
RIG=bpy.data.objects.new('rig',None); COL.objects.link(RIG)   # 原点 = アンテナの真の位置
FLY.parent=RIG; FLY.location=(.0118*0,0,-ANT_Z); TR=bpy.data.objects.new('tray',None); COL.objects.link(TR); TR.parent=RIG; TR.location=(-.012,0,-ANT_Z+FLY_BOT)
lathe([(0,0),(.0425,0),(.044,-.0012),(.044,-.0034),(.0425,-.0045),(0,-.005)],mat('tray','#3c444c',.45),parent=TR,n=96); lathe([(0,-.004),(.014,-.004),(.014,-.010),(.009,-.014),(.009,-.026),(0,-.026)],BLACK,parent=TR,n=48)
POLE=bpy.data.objects.new('pole',None); COL.objects.link(POLE); PL=path.L['pole_length']
for r,x0,x1,m in((.0062,0,.52,CARB),(.0078,.50,1.05,CARB),(.0094,1.03,PL+.3,CARB)): tube([(x0,0,0),(x1,0,0)],r,m,POLE,spline='POLY',res=8)
for x,r in((.515,.0100),(1.04,.0118)): o=lathe([(0,-.022),(r*.9,-.022),(r,-.018),(r,.018),(r*.9,.022),(0,.022)],ALU,parent=POLE,n=40); o.rotation_euler=(0,math.pi/2,0); o.location=(x,0,0)
o=lathe([(0,-.022),(.0078,-.022),(.0092,-.016),(.0092,.012),(.007,.018),(0,.018)],BLACK,parent=POLE,n=40); o.rotation_euler=(0,math.pi/2,0); o.location=(0,0,0)
MOV=[o for o in bpy.data.objects if o in(FLY,RIG,TR,POLE) or any(p in(RIG,POLE) for p in [o.parent]+([o.parent.parent] if o.parent else []))]
MOVG=[o for o in MOV if o.type in('MESH','CURVE')]
HAND0=Vector((-1.02,1.05,1.12))
def pose(t):
    p=Vector(path.antenna(t)); r=path.rot(t); 
    d=(HAND0-p); d.z=min(d.z,.34)*.8+.06; d.normalize(); yaw=math.atan2(d.y,d.x)
    RIG.matrix_world=Matrix.Translation(p)@Euler((float(r[0]),float(r[1]),yaw+math.pi*.72)).to_matrix().to_4x4()
    q=p+Vector((0,0,-ANT_Z+FLY_BOT-.029)); POLE.matrix_world=Matrix.Translation(q)@d.to_track_quat('X','Z').to_matrix().to_4x4()
# ---- スマホと台
PW,PH,PT=.0775,.1630,.0083; SW,SH=.0725,.0725*932/430; 
CUT=round(path.L['cut_s']*path.L['fps'])
SHOT={'A':dict(cam=(-.52,-.68,1.28),look=(.94,.47,.27),lens=20,phone=(.128,-.008,-.215),yaw=-14,pitch=-4,f0=0,f1=CUT,focus=1.1,fs=20),
      'B':dict(cam=(-.16,-.34,1.10),look=(.50,.24,.80),lens=34,phone=(.066,.016,-.232),yaw=-13,pitch=-4,f0=CUT,f1=240,focus=.62,fs=32)}[a.shot]
W_,H_=2112,1188   # 切り出しの余白こみ。仕上がりは 1920x1080
cd=bpy.data.cameras.new('cam'); CAM=bpy.data.objects.new('cam',cd); COL.objects.link(CAM); S.camera=CAM; cd.sensor_width=36*W_/1920; cd.lens=SHOT['lens']; cd.clip_start=.02
CAM.location=SHOT['cam']; CAM.rotation_euler=(Vector(SHOT['look'])-Vector(SHOT['cam'])).to_track_quat('-Z','Y').to_euler(); cd.dof.use_dof=True; cd.dof.focus_distance=SHOT['focus']; cd.dof.aperture_fstop=SHOT['fs']; cd.dof.aperture_blades=0
bpy.context.view_layer.update(); CM=CAM.matrix_world.copy()
PHN=bpy.data.objects.new('phone',None); COL.objects.link(PHN); pc=CM@Vector(SHOT['phone'])
PHN.matrix_world=Matrix.Translation(pc)@CM.to_3x3().to_4x4()@Euler((math.radians(SHOT['pitch']),math.radians(SHOT['yaw']),0)).to_matrix().to_4x4()
def rrect(w,h,r,n=12):
    P=[]
    for cx,cy,t0 in((w/2-r,h/2-r,0),(-w/2+r,h/2-r,90),(-w/2+r,-h/2+r,180),(w/2-r,-h/2+r,270)):
        for k in range(n+1): t=math.radians(t0+90*k/n); P.append((cx+r*math.cos(t),cy+r*math.sin(t)))
    return P
def slab(w,h,r,z0,z1,m,bev,parent,name):
    P=rrect(w,h,r); n=len(P); o=mesh(name,[(x,y,z0) for x,y in P]+[(x,y,z1) for x,y in P],[tuple(range(n))[::-1],tuple(range(n,2*n))]+[(i,(i+1)%n,n+(i+1)%n,n+i) for i in range(n)],m,parent,40)
    if bev: b=o.modifiers.new('b','BEVEL'); b.width=bev; b.segments=4; b.limit_method='ANGLE'; b.angle_limit=.9
    return o
slab(PW,PH,.0115,-PT,-.0004,mat('pframe','#3a3e44',.28,.9),.0016,PHN,'body'); GL=mat('glass','#020203',.045); GL.node_tree.nodes['Principled BSDF'].inputs['Coat Weight'].default_value=0
slab(PW-.0026,PH-.0026,.0102,-.0008,0,GL,.0003,PHN,'glass')
# 台: ばね式のホルダーと細い支柱
box((0,-.012,-PT-.010),(.030,.060,.014),BLACK,.004,parent=PHN)
for s in(-1,1): box((s*(PW/2+.0035),-.012,-PT/2-.003),(.006,.034,PT+.010),BLACK,.0022,parent=PHN); box((s*(PW/4+.006),-.012,-PT-.0075),(PW/2-.010,.022,.005),ALU,.001,parent=PHN)
bpy.context.view_layer.update(); hp=PHN.matrix_world@Vector((0,-.018,-PT-.028)); tube([PHN.matrix_world@Vector((0,-.012,-PT-.014)),hp,hp+Vector((0,0,-.05))],.006,BLACK); tube([hp+Vector((0,0,-.03)),(hp.x,hp.y,.02)],.008,ALU,spline='POLY'); 
# ---- 光: 窓からの日ざしと空の光、天井の弱い照明
W=bpy.data.worlds.new('w'); S.world=W; W.use_nodes=True; bg=W.node_tree.nodes['Background']; bg.inputs[0].default_value=(.62,.76,1,1); bg.inputs[1].default_value=1.2
def light(kind,loc,to,e,col,**k):
    l=bpy.data.lights.new(kind,kind); l.energy=e; l.color=col
    for q,v in k.items(): setattr(l,q,v)
    o=bpy.data.objects.new(kind,l); COL.objects.link(o); o.location=loc; o.rotation_euler=(Vector(to)-Vector(loc)).to_track_quat('-Z','Y').to_euler(); return o
sd=Vector((1.0,.33,-.80)); light('SUN',-sd*5,(0,0,0),5.5,(1,.90,.76),angle=math.radians(.9))
o=light('AREA',(X0-.10,(WY0+WY1)/2,(WZ0+WZ1)/2),(2,(WY0+WY1)/2,.9),105,(.80,.90,1),shape='RECTANGLE',size=WY1-WY0,size_y=WZ1-WZ0); o.visible_camera=False
for xy in((.9,.8),): o=light('AREA',(*xy,ZC-.03),(*xy,0),26,(1,.96,.90),shape='RECTANGLE',size=2.2,size_y=1.6); o.visible_camera=False; o.visible_glossy=False
o=light('AREA',(-1.2,-2.0,2.1),(.6,.5,.6),22,(1,.97,.93),shape='RECTANGLE',size=1.6,size_y=1.2); o.visible_camera=False; o.visible_glossy=False
# ---- 描画の設定
R=S.render; R.engine='CYCLES'; C=S.cycles; C.device='CPU'; C.samples=a.spp; C.use_adaptive_sampling=True; C.adaptive_threshold=.03; C.use_denoising=True; C.denoiser='OPENIMAGEDENOISE'; C.denoising_input_passes='RGB_ALBEDO_NORMAL'; C.use_light_tree=False; C.max_bounces=5; C.diffuse_bounces=3; C.glossy_bounces=3; C.transmission_bounces=4; C.transparent_max_bounces=10; C.caustics_reflective=False; C.caustics_refractive=False; C.sample_clamp_indirect=6; C.blur_glossy=.5
R.resolution_x,R.resolution_y=W_,H_; R.resolution_percentage=round(100*a.scale); R.use_persistent_data=True; S.view_settings.view_transform='AgX'; S.view_settings.look='AgX - Medium High Contrast'; S.view_settings.exposure=.25
if a.threads: R.threads_mode='FIXED'; R.threads=a.threads
R.image_settings.file_format='PNG'; R.image_settings.color_mode='RGB'; R.image_settings.color_depth='16'; R.image_settings.compression=30
S.render.fps=path.L['fps']; R.use_motion_blur=True; R.motion_blur_shutter=.32; S.frame_start=-2; S.frame_end=242
def proj(P):
    P=Vector(P); q=CM.inverted()@P; s=cd.lens/cd.sensor_width; return (.5+s*q.x/-q.z, .5+s*q.y/-q.z*W_/H_)
json.dump({'corners':[proj(PHN.matrix_world@Vector((sx*SW/2,sy*SH/2,0))) for sx,sy in((-1,1),(1,1),(1,-1),(-1,-1))],'res':[W_,H_],'f0':SHOT['f0'],'f1':SHOT['f1'],'anchors':[proj(A['antenna']) for A in path.L['anchors']],'tag':[proj(path.antenna(f/24)) for f in range(240)],'lens':cd.lens,'sensor':cd.sensor_width},open(f'{a.out}/shot_{a.shot}.json','w'))
def key(f0,f1):
    for o in(RIG,POLE): o.rotation_mode='QUATERNION'
    last={}
    for f in range(f0-1,f1+2):
        pose(f/24)
        for o in(RIG,POLE):
            l,q,_=o.matrix_world.decompose()
            if o in last and last[o].dot(q)<0: q=-q
            last[o]=q; o.location=l; o.rotation_quaternion=q; o.keyframe_insert('location',frame=f); o.keyframe_insert('rotation_quaternion',frame=f)
fs=[int(x) for x in a.frames.split('-')]; fs=range(fs[0],fs[-1]+1,a.step)
LOW=1/4      # 影と照り返しの変化だけを見る、縮小の描画
def low(path_,spp=48):
    k=(R.resolution_percentage,C.samples,R.use_border); R.resolution_percentage=round(100*a.scale*LOW); C.samples=spp; R.use_border=False; R.filepath=path_; bpy.ops.render.render(write_still=True); R.resolution_percentage,C.samples,R.use_border=k
if a.mode=='save':
    key(0,240); S.frame_set(SHOT['f0']); bpy.ops.file.pack_all(); bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(f'{a.out}/scene_{a.shot}.blend'),compress=True); sys.exit()
if a.mode=='plate':   # 動かない背景。1枚だけなので丁寧に描く
    for o in MOVG: o.hide_render=True
    R.use_motion_blur=False; C.adaptive_threshold=.008; low(f'{a.out}/platelow_{a.shot}.png',200); R.filepath=f'{a.out}/plate_{a.shot}.png'; bpy.ops.render.render(write_still=True); sys.exit()
key(fs[0],fs[-1])
def boxpts(o,dg):
    m=o.evaluated_get(dg).matrix_world; return [m@Vector(c) for c in o.bound_box]
for f in fs:
    fn=f'{a.out}/{a.shot}_{f:04d}.png'; S.frame_set(f)
    if os.path.exists(fn): continue
    if a.mode=='move':
        dg=bpy.context.evaluated_depsgraph_get(); q=CM.inverted(); V=[]
        for o in MOVG:
            B=boxpts(o,dg)
            if o.parent==POLE: # 長い棒は細かく区切って、画面に入る所だけを数える
                m=o.evaluated_get(dg).matrix_world; xs=[c[0] for c in o.bound_box]; r=max(abs(c[1]) for c in o.bound_box); B=[m@Vector((x,y,z)) for x in np.linspace(min(xs),max(xs),30) for y in(-r,r) for z in(-r,r)] if o.type=='CURVE' else B
            V+=[proj(p) for p in B if (q@p).z<-.05]
        V=[p for p in V if -.06<p[0]<1.06 and -.06<p[1]<1.06]; x=[p[0] for p in V]; y=[p[1] for p in V]; pad=.014
        bx=[max(0,min(x)-pad),min(1,max(x)+pad),max(0,min(y)-pad),min(1,max(y)+pad)]; low(fn[:-4]+'_low.png',24)
        R.use_border=True; R.use_crop_to_border=True; R.border_min_x,R.border_max_x,R.border_min_y,R.border_max_y=bx; json.dump(bx,open(fn[:-4]+'.json','w'))
    R.filepath=fn; bpy.ops.render.render(write_still=True)
