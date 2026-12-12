# Small grid A* router (2 layers) written for this board. Usage: route.py board.kicad_pcb order...
import sys, heapq, math, numpy as np, pcbnew
PCB = sys.argv[1]
ORDER = sys.argv[2].split(',')
G = 0.05; HW = 0.1; TW = 0.2; CLR = 0.15; MARG = 0.03; VR = 0.3; VD = 0.3; EDGE = 0.3; KEEP_X = 17.8
VIA_COST = 30; TURN_COST = 2
b = pcbnew.LoadBoard(PCB)
W, H = 18.0, 14.7
NX, NY = int(round(W / G)) + 1, int(round(H / G)) + 1
xs = np.arange(NX) * G; ys = np.arange(NY) * G
X, Y = np.meshgrid(xs, ys, indexing='ij')
LAY = [pcbnew.F_Cu, pcbnew.B_Cu]
items = []  # (net, layers set, kind, geom)
for p in b.GetPads():
    bb = p.GetBoundingBox()
    r = (bb.GetX() / 1e6, bb.GetY() / 1e6, (bb.GetX() + bb.GetWidth()) / 1e6, (bb.GetY() + bb.GetHeight()) / 1e6)
    ls = [i for i, L in enumerate(LAY) if p.IsOnLayer(L)]
    items.append((p.GetNetname(), ls, 'rect', r, pcbnew.Cast_to_FOOTPRINT(p.GetParent()).GetReference() if hasattr(pcbnew,'Cast_to_FOOTPRINT') else p.GetParent().Cast().GetReference()))
def dist_rect(r, x0, x1, y0, y1):
    sx = slice(max(0, int(x0 / G)), min(NX, int(x1 / G) + 2)); sy = slice(max(0, int(y0 / G)), min(NY, int(y1 / G) + 2))
    Xs, Ys = X[sx, sy], Y[sx, sy]
    dx = np.maximum(np.maximum(r[0] - Xs, Xs - r[2]), 0); dy = np.maximum(np.maximum(r[1] - Ys, Ys - r[3]), 0)
    return sx, sy, np.hypot(dx, dy)
def dist_seg(a, c, rad, reach):
    reach += rad
    x0, x1 = min(a[0], c[0]) - reach, max(a[0], c[0]) + reach; y0, y1 = min(a[1], c[1]) - reach, max(a[1], c[1]) + reach
    sx = slice(max(0, int(x0 / G)), min(NX, int(x1 / G) + 2)); sy = slice(max(0, int(y0 / G)), min(NY, int(y1 / G) + 2))
    Xs, Ys = X[sx, sy], Y[sx, sy]
    vx, vy = c[0] - a[0], c[1] - a[1]; L2 = vx * vx + vy * vy
    t = np.clip(((Xs - a[0]) * vx + (Ys - a[1]) * vy) / L2, 0, 1) if L2 > 0 else 0
    d = np.hypot(Xs - (a[0] + t * vx), Ys - (a[1] + t * vy)) - rad
    return sx, sy, np.maximum(d, 0)
def item_dist(it, reach):
    kind, g = it[2], it[3]
    if kind == 'rect': return dist_rect(g, g[0] - reach, g[2] + reach, g[1] - reach, g[3] + reach)
    if kind == 'seg': return dist_seg(g[0], g[1], g[2], reach)
    if kind == 'via': return dist_seg(g[0], g[0], g[1], reach)
edge_d = np.minimum(np.minimum(X, W - X), np.minimum(Y, H - Y))
def masks(net):
    blk = [np.zeros((NX, NY), bool) for _ in LAY]
    vblk = np.zeros((NX, NY), bool)
    for it in items:
        if it[0] == net: continue
        sx, sy, d = item_dist(it, CLR + VR + MARG + 0.05)
        for l in it[1]:
            blk[l][sx, sy] |= d < CLR + HW + MARG
        vblk[sx, sy] |= d < CLR + VR + MARG
    for l in range(2):
        blk[l] |= edge_d < EDGE + HW
        blk[l] |= X > KEEP_X - HW
    vblk |= edge_d < EDGE + VR + 0.05
    vblk |= X > KEEP_X - VR
    # vias must not land on any pad (incl. same net) -- avoid via-in-pad
    for it in items:
        if it[2] == 'rect':
            sx, sy, d = item_dist(it, VR + 0.2)
            vblk[sx, sy] |= d < VR + 0.1
    return blk, vblk
def cells_of(it, l):
    m = np.zeros((NX, NY), bool)
    if l not in it[1]: return m
    sx, sy, d = item_dist(it, 0.1)
    if it[2] == 'rect':
        g = it[3]; sh = 0.15 if min(g[2]-g[0], g[3]-g[1]) > 0.9 else 0.08
        sx, sy, d = dist_rect((g[0]+sh, g[1]+sh, g[2]-sh, g[3]-sh), g[0], g[2], g[1], g[3])
        m[sx, sy] = d <= 0.0001
    else:
        m[sx, sy] = d <= 0.05
    return m
DIRS = [(1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)]
def astar(src, dst, blk, vblk):
    # src/dst: list of 2 bool masks (per layer)
    tgt = [np.argwhere(dst[l]) for l in range(2)]
    allt = np.vstack([t for t in tgt if len(t)])
    cx, cy = allt[:, 0].mean(), allt[:, 1].mean()
    hfun = lambda i, j: math.hypot(i - cx, j - cy) * 0.9 - 6
    openq = []; best = {}; prev = {}
    for l in range(2):
        for i, j in np.argwhere(src[l]):
            s = (int(i), int(j), l, -1)
            best[s] = 0; heapq.heappush(openq, (hfun(i, j), 0, s))
    n = 0
    while openq:
        f, gc, s = heapq.heappop(openq)
        if best.get(s, 1e18) < gc: continue
        i, j, l, dprev = s
        if dst[l][i, j]: 
            path = [s]
            while s in prev: s = prev[s]; path.append(s)
            return path[::-1]
        n += 1
        if n > 3_000_000: return None
        for k, (di, dj) in enumerate(DIRS):
            ni, nj = i + di, j + dj
            if not (0 <= ni < NX and 0 <= nj < NY) or (blk[l][ni, nj] and not dst[l][ni, nj] and not src[l][ni, nj]): continue
            c = gc + (1.4142 if k >= 4 else 1) + (TURN_COST if dprev not in (-1, k) else 0)
            t = (ni, nj, l, k)
            if c < best.get(t, 1e18):
                best[t] = c; prev[t] = s; heapq.heappush(openq, (c + max(0, hfun(ni, nj)), c, t))
        ol = 1 - l
        if not vblk[i, j] and not blk[ol][i, j]:
            c = gc + VIA_COST; t = (i, j, ol, -1)
            if c < best.get(t, 1e18):
                best[t] = c; prev[t] = s; heapq.heappush(openq, (c + max(0, hfun(i, j)), c, t))
    return None
def commit(net, path):
    ni = b.FindNet(net)
    runs = []; cur = [path[0]]; vias = []
    for s0, s1 in zip(path, path[1:]):
        if s1[2] != s0[2]:
            vias.append((s0[0] * G, s0[1] * G)); runs.append(cur); cur = [s1]
        else: cur.append(s1)
    runs.append(cur)
    nseg = 0
    for run in runs:
        pts = [(r[0], r[1]) for r in run]
        keep = [pts[0]]
        for k in range(1, len(pts) - 1):
            d1 = (pts[k][0] - pts[k-1][0], pts[k][1] - pts[k-1][1]); d2 = (pts[k+1][0] - pts[k][0], pts[k+1][1] - pts[k][1])
            if d1 != d2: keep.append(pts[k])
        if len(pts) > 1: keep.append(pts[-1])
        l = run[0][2]
        for a, c in zip(keep, keep[1:]):
            a = (a[0] * G, a[1] * G); c = (c[0] * G, c[1] * G)
            t = pcbnew.PCB_TRACK(b); t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(a[0]), pcbnew.FromMM(a[1])))
            t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(c[0]), pcbnew.FromMM(c[1]))); t.SetWidth(pcbnew.FromMM(TW))
            t.SetLayer(LAY[l]); t.SetNet(ni); b.Add(t); nseg += 1
            items.append((net, [l], 'seg', (a, c, HW)))
    for v in vias:
        if any(it[2] == 'via' and it[0] == net and math.hypot(it[3][0][0] - v[0], it[3][0][1] - v[1]) < 0.06 for it in items): continue
        vv = pcbnew.PCB_VIA(b); vv.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(v[0]), pcbnew.FromMM(v[1])))
        vv.SetWidth(pcbnew.FromMM(2 * VR)); vv.SetDrill(pcbnew.FromMM(VD)); vv.SetNet(ni); b.Add(vv)
        items.append((net, [0, 1], 'via', ((v[0], v[1]), VR)))
    return nseg, len(vias)
def gnd_drop(refs):
    # connect each GND pad on F.Cu to a via that lands in open B.Cu pour
    for pad in [it for it in items if it[0] == 'GND' and it[2] == 'rect' and it[4] in refs]:
        blk, vblk = masks('GND')
        far = np.ones((NX, NY), bool)
        for it in items:
            if it[0] == 'GND' or 1 not in it[1]: continue
            sx, sy, d = item_dist(it, 1.0)
            far[sx, sy] &= d > 0.5
        far &= edge_d > 0.9; far &= X < KEEP_X - 1.0
        if pad[4] == 'U1' and 12 < (pad[3][0]+pad[3][2])/2 < 13:
            far &= np.hypot(X - (pad[3][0]+pad[3][2])/2, Y - (pad[3][1]+pad[3][3])/2) > 2.5
        dst = [np.zeros((NX, NY), bool), far & ~blk[1]]
        p = astar([cells_of(pad, 0), np.zeros((NX, NY), bool)], dst, blk, vblk)
        if p is None: print('GND FAIL', pad[3]); continue
        print('GND', [round(v, 2) for v in pad[3]], commit('GND', p))
ok = True
MODE = sys.argv[3] if len(sys.argv) > 3 else ''
if 'pre' in MODE: gnd_drop(('U1','J2'))
for net in ORDER:
    pads = [it for it in items if it[0] == net and it[2] == 'rect']
    CHAIN = ['J2', 'C2', 'C1', 'U1']
    chain = len(pads) > 2
    if chain: pads.sort(key=lambda it: CHAIN.index(it[4]))
    blk, vblk = masks(net)
    conn = [cells_of(pads[0], l) for l in range(2)]
    for target in pads[1:]:
        dst = [cells_of(target, l) for l in range(2)]
        # allow reaching any already-routed copper of this net too: src grows
        p = astar(conn, dst, blk, vblk)
        if p is None:
            print('FAIL', net); ok = False; break
        print(net, 'segs/vias', commit(net, p), 'len', len(p))
        if chain: conn = [cells_of(target, l) for l in range(2)]
        else:
            for it in items:
                if it[0] == net:
                    for l in range(2): conn[l] |= cells_of(it, l)
    if not ok: break
if ok and MODE:
    gnd_drop(('C1','C2') if 'pre' in MODE else ('U1','J2','C1','C2'))
    # GND stitching vias wherever there is room on both layers
    blk, vblk = masks('GND')
    room = ~vblk
    for it in items:
        if it[0] == 'GND': continue
        sx, sy, d = item_dist(it, 1.0)
        room[sx, sy] &= d > CLR + VR + 0.25
    room &= edge_d > 0.8
    room &= ~((X < 6.2) & (Y > 1.3) & (Y < 13.4))
    placed = [it[3][0] for it in items if it[2] == 'via' and it[0] == 'GND']
    nst = 0
    for i in range(0, NX, 6):
        for j in range(0, NY, 6):
            if not room[i, j]: continue
            x, y = i * G, j * G
            if any(math.hypot(x - px, y - py) < 1.6 for px, py in placed): continue
            vv = pcbnew.PCB_VIA(b); vv.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
            vv.SetWidth(pcbnew.FromMM(2 * VR)); vv.SetDrill(pcbnew.FromMM(VD)); vv.SetNet(b.FindNet('GND')); b.Add(vv)
            placed.append((x, y)); nst += 1
    print('stitch vias', nst)
if ok: pcbnew.SaveBoard(PCB, b)
print('ALLOK' if ok else 'INCOMPLETE'); sys.exit(0 if ok else 1)
