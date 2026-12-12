import sys
D = sys.argv[1]
def txt(kind, val, x, y, layer, hide=False, size=0.8):
    return '(fp_text %s "%s" (at %g %g) (layer "%s")%s (effects (font (size %g %g) (thickness 0.12))))' % (kind, val, x, y, layer, ' hide' if hide else '', size, size)
def line(x1, y1, x2, y2, layer, w=0.12):
    return '(fp_line (start %g %g) (end %g %g) (stroke (width %g) (type solid)) (layer "%s"))' % (x1, y1, x2, y2, w, layer)
def rect(x1, y1, x2, y2, layer, w=0.05):
    return '\n'.join([line(x1,y1,x2,y1,layer,w), line(x2,y1,x2,y2,layer,w), line(x2,y2,x1,y2,layer,w), line(x1,y2,x1,y1,layer,w)])
def pad(n, x, y, w, h, shape='rect', rr=None, paste=True):
    extra = ' (roundrect_rratio %g)' % rr if rr else ''
    return '(pad "%s" smd %s (at %g %g) (size %g %g) (layers "F.Cu"%s "F.Mask")%s)' % (n, shape, x, y, w, h, ' "F.Paste"' if paste else '', extra)

# --- J2: HDGC 0.5K-AS-12PWB (LCSC C2911755), coordinates from LCSC land pattern ---
p = ['(footprint "HDGC_0.5K-AS-12PWB" (version 20221018) (generator pcbnew) (layer "F.Cu")',
     '(descr "HDGC 0.5K-AS-12PWB 0.5mm 12P FPC, top contact, slide lock, H2.0; FPC enters from +Y side. LCSC C2911755")',
     '(attr smd)', txt('reference', 'REF**', 0, -2.8, 'F.SilkS', size=0.6), txt('value', 'HDGC_0.5K-AS-12PWB', 0, 5, 'F.Fab')]
for n in range(1, 13):
    p.append(pad(n, 2.75 - 0.5 * (n - 1), -1.16, 0.3, 1.25))
p.append(pad('MP', -4.29, 1.16, 2, 3)); p.append(pad('MP', 4.29, 1.16, 2, 3))
for seg in [(-5.86,2.66,-5.56,2.66),(-5.58,-0.78,-5.58,2.66),(-3.26,-0.78,-5.58,-0.78),
            (-3.06,2.67,3.06,2.67),(3.22,-0.77,5.57,-0.77),(5.52,2.67,5.82,2.67),(5.57,-0.77,5.57,2.67),
            ]:
    p.append(line(*seg, 'F.SilkS'))
p.append(rect(-5.85, -2.05, 5.85, 4.0, 'F.CrtYd'))
p.append(rect(-5.8, -0.75, 5.8, 3.95, 'F.Fab', 0.1))
p.append(')')
open(D + '/HDGC_0.5K-AS-12PWB.kicad_mod', 'w').write('\n'.join(p))

# --- U1: StampUWB S017, official M5 pad coordinates, lands extended 1.0 mm outward for hand soldering ---
L = {1:-2.95, 2:-1.68, 3:-0.41, 4:0.86, 5:2.13, 6:3.4}
R = {7:3.4, 8:2.13, 9:0.86, 10:-0.41, 11:-1.68, 12:-2.95}
p = ['(footprint "StampUWB_S017_HandSolder" (version 20221018) (generator pcbnew) (layer "F.Cu")',
     '(descr "M5Stack Stamp UWB S017 castellated module 11.5x12.0mm, pads from official M5 footprint, lands extended 1.0mm outward for hand soldering")',
     '(attr smd exclude_from_pos_files exclude_from_bom)', txt('reference', 'REF**', 0, -1.2, 'F.Fab', size=0.8), txt('value', 'StampUWB_S017', 0, 0.2, 'F.Fab')]
for n, y in L.items(): p.append(pad(n, -6.2, y, 1.4, 0.6, 'roundrect', 0.25, paste=False))
for n, y in R.items(): p.append(pad(n, 6.4, y, 1.4, 0.6, 'roundrect', 0.25, paste=False))
p.append(rect(-5.91, -6.96, 6.11, 4.56, 'F.Fab', 0.1))
p.append(rect(-7.15, -7.2, 7.35, 4.8, 'F.CrtYd'))
# antenna area marking on fab
p.append(line(-5.969, -3.429, 6.096, -3.429, 'F.Fab', 0.1))
p.append(txt('user', 'ANT', 0, -5.2, 'F.Fab', size=0.8))
p.append(')')
open(D + '/StampUWB_S017_HandSolder.kicad_mod', 'w').write('\n'.join(p))
print('ok')
