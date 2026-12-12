import sys, pcbnew, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Circle, Rectangle
b = pcbnew.LoadBoard(sys.argv[1]); out = sys.argv[2]; side = sys.argv[3] if len(sys.argv) > 3 else 'both'
mm = lambda v: v / 1e6
fig, ax = plt.subplots(figsize=(9, 7.6), dpi=170)
ax.add_patch(Rectangle((0, 0), 18, 14.7, fc='#1f4d2b', ec='k', lw=1.5, zorder=0))
COL = {pcbnew.F_Cu: '#d9534f', pcbnew.B_Cu: '#4a7bd0'}
layers = [pcbnew.B_Cu, pcbnew.F_Cu] if side == 'both' else ([pcbnew.F_Cu] if side == 'top' else [pcbnew.B_Cu])
for z in b.Zones():
    if z.GetIsRuleArea():
        bb = z.GetBoundingBox()
        ax.add_patch(Rectangle((17.8, 0), 0.2, 14.7, fc='none', ec='orange', hatch='///', lw=0, zorder=1))
        continue
    L = z.GetLayer()
    if L not in layers: continue
    fp = z.GetFilledPolysList(L)
    for i in range(fp.OutlineCount()):
        o = fp.Outline(i)
        pts = [(mm(o.CPoint(k).x), mm(o.CPoint(k).y)) for k in range(o.PointCount())]
        ax.add_patch(Polygon(pts, closed=True, fc=COL[L], alpha=0.28 if side == 'both' else 0.45, ec='none', zorder=1 + layers.index(L)))
for t in b.GetTracks():
    if t.GetClass() == 'PCB_VIA':
        p = t.GetPosition(); ax.add_patch(Circle((mm(p.x), mm(p.y)), 0.3, fc='#c8a000', ec='k', lw=0.3, zorder=6))
        ax.add_patch(Circle((mm(p.x), mm(p.y)), 0.15, fc='k', zorder=7))
    elif t.GetLayer() in layers:
        s, e = t.GetStart(), t.GetEnd()
        ax.plot([mm(s.x), mm(e.x)], [mm(s.y), mm(e.y)], color=COL[t.GetLayer()], lw=0.2 * 72 / 25.4 * 4.6, solid_capstyle='round', zorder=4 + layers.index(t.GetLayer()))
for f in b.GetFootprints():
    for p in f.Pads():
        if pcbnew.F_Cu not in layers and not p.IsOnLayer(pcbnew.B_Cu): continue
        bb = p.GetBoundingBox()
        ax.add_patch(Rectangle((mm(bb.GetX()), mm(bb.GetY())), mm(bb.GetWidth()), mm(bb.GetHeight()), fc='#e0b040', ec='k', lw=0.3, zorder=8))
        if f.GetReference() in ('J2', 'U1') and p.GetNumber() != 'MP':
            c = p.GetPosition(); ax.text(mm(c.x), mm(c.y), p.GetNumber(), fontsize=5, ha='center', va='center', zorder=9)
    if pcbnew.F_Cu in layers:
        c = f.GetPosition(); r = f.GetReference()
        dx = {'J2': (-2.0, 0), 'U1': (0, 0)}.get(r, (0, 0.95))
        ax.text(mm(c.x) + dx[0], mm(c.y) + dx[1], r, fontsize=7, color='w', ha='center', va='center', weight='bold', zorder=10)
if pcbnew.F_Cu in layers:
    ax.add_patch(Rectangle((9.84, 1.34), 21.36 - 9.84, 13.36 - 1.34, fc='none', ec='w', ls='--', lw=1, zorder=11))
    ax.text(19.7, 7.3, 'S017\nantenna\n(overhang)', color='k', fontsize=7, ha='center', va='center')
    ax.add_patch(Rectangle((-1.2, 4.2), 1.2, 6.3, fc='#c9b27c', ec='k', lw=0.5, zorder=2))
    ax.text(-0.6, 7.35, 'FFC\nto J1', fontsize=6, ha='center', va='center', rotation=90)
ax.set_xlim(-2, 22); ax.set_ylim(15.5, -1); ax.set_aspect('equal')
ax.set_xlabel('mm'); ax.grid(alpha=0.15)
ax.set_title({'both': 'Top view (red: top copper, blue: bottom copper)', 'top': 'Top copper', 'bottom': 'Bottom copper (seen from top)'}[side] + '  18.0 x 14.7 mm, t=0.8', fontsize=9)
fig.tight_layout(); fig.savefig(out)
