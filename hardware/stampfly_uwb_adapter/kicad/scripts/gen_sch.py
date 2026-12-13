import sys, uuid
sys.path.insert(0, '/home/user/scripts')
from sexp import extract_block, pins
OUT = sys.argv[1]
U = lambda: str(uuid.uuid4())
ROOT = U()
SYM = '/usr/share/kicad/symbols/'
def libsym(lib, name):
    t = open(SYM + lib + '.kicad_sym').read()
    b = extract_block(t, '(symbol "%s"' % name)
    return b.replace('(symbol "%s"' % name, '(symbol "%s:%s"' % (lib, name), 1), pins(b)

libs = {}
pinmap = {}
for lib, name in [('Connector_Generic','Conn_01x12'), ('Device','R'), ('Device','C'),
                  ('Jumper','SolderJumper_2_Open'), ('power','GND'), ('power','+3V3'), ('power','PWR_FLAG')]:
    b, p = libsym(lib, name)
    libs[lib+':'+name] = b; pinmap[lib+':'+name] = p

# custom S017 symbol
F = '(effects (font (size 1.27 1.27)))'
upins = [  # num, name, type, x, y, angle
 ('2','VCC_3V3','power_in',0, 13.97,270),
 ('1','GND','power_in',-2.54,-13.97,90), ('8','GND','power_in',0,-13.97,90), ('12','GND','power_in',2.54,-13.97,90),
 ('3','WAKEUP','input',-17.78, 3.81,0), ('4','IRQ','output',-17.78,1.27,0),
 ('5','GP7','bidirectional',-17.78,-1.27,0), ('6','RSTn','bidirectional',-17.78,-3.81,0),
 ('11','CLK','input',17.78,3.81,180), ('10','CSn','input',17.78,1.27,180),
 ('9','MOSI(CDI)','input',17.78,-1.27,180), ('7','MISO(CDO)','output',17.78,-3.81,180)]
s = ['(symbol "uwb:StampUWB_S017" (pin_names (offset 1.016)) (in_bom yes) (on_board yes)',
     '(property "Reference" "U" (at 8 13 0) %s)' % F,
     '(property "Value" "StampUWB_S017" (at 0 -6 0) %s)' % F,
     '(property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))',
     '(property "Datasheet" "https://docs.m5stack.com/en/stamp/Stamp_UWB" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))',
     '(symbol "StampUWB_S017_0_1" (rectangle (start -15.24 11.43) (end 15.24 -11.43) (stroke (width 0.254) (type default)) (fill (type background))))',
     '(symbol "StampUWB_S017_1_1"']
for n, nm, ty, x, y, a in upins:
    s.append('(pin %s line (at %g %g %d) (length 2.54) (name "%s" %s) (number "%s" %s))' % (ty, x, y, a, nm, F, n, F))
s.append('))')
libs['uwb:StampUWB_S017'] = '\n'.join(s)
pinmap['uwb:StampUWB_S017'] = {p[0]: (p[3], p[4], p[5], p[2]) for p in upins}

items = []
def sym(lib_id, ref, val, x, y, fp='', extra=None, hide_ref=False, rot=0, ref_off=(3,-1.5), val_off=(3,1.5)):
    p = pinmap[lib_id]
    props = [('Reference', ref, (x + ref_off[0], y + ref_off[1]), hide_ref), ('Value', val, (x + val_off[0], y + val_off[1]), False),
             ('Footprint', fp, (x, y), True), ('Datasheet', '', (x, y), True)]
    for k, v in (extra or {}).items(): props.append((k, v, (x, y), True))
    out = ['(symbol (lib_id "%s") (at %g %g %d) (unit 1) (in_bom yes) (on_board yes) (dnp no) (uuid %s)' % (lib_id, x, y, rot, U())]
    for k, v, (px, py), hide in props:
        out.append('(property "%s" "%s" (at %g %g 0) (effects (font (size 1.27 1.27))%s))' % (k, v, px, py, ' hide' if hide else ''))
    for n in p: out.append('(pin "%s" (uuid %s))' % (n, U()))
    out.append('(instances (project "stampuwb_adapter" (path "/%s" (reference "%s") (unit 1))))' % (ROOT, ref))
    out.append(')')
    items.append('\n'.join(out))
    return {n: (x + px, y - py) for n, (px, py, a, t) in p.items()}

def label(name, pt, ang=0):
    items.append('(label "%s" (at %g %g %d) (fields_autoplaced) (effects (font (size 1.27 1.27)) (justify %s)) (uuid %s))'
                 % (name, pt[0], pt[1], ang, 'right' if ang in (180, 270) else 'left', U()))
def power(kind, pt, ref):
    vo = (0, 5.08) if kind == 'GND' else (0, -5.08)
    sym('power:' + kind, ref, kind, pt[0], pt[1], hide_ref=True, val_off=vo)
def wire(a, b):
    items.append('(wire (pts (xy %g %g) (xy %g %g)) (stroke (width 0) (type default)) (uuid %s))' % (a[0], a[1], b[0], b[1], U()))
def pwr(kind, pt, dx):
    end = (pt[0] + dx, pt[1]); wire(pt, end); power(kind, end, pref())
def nc(pt): items.append('(no_connect (at %g %g) (uuid %s))' % (pt[0], pt[1], U()))
def text(t, x, y, size=1.27):
    items.append('(text "%s" (at %g %g 0) (effects (font (size %g %g)) (justify left)) (uuid %s))' % (t, x, y, size, size, U()))

pw = [0]
def pref():
    pw[0] += 1; return '#PWR%02d' % pw[0]

# J2: FPC to StampS3A J1
J = sym('Connector_Generic:Conn_01x12', 'J2', 'FPC_12P_0.5mm', 63.5, 88.9,
        fp='uwb:HDGC_0.5K-AS-12PWB', extra={'LCSC': 'C2911755', 'MPN': 'HDGC 0.5K-AS-12PWB'}, ref_off=(0,-19), val_off=(0,19))
jnet = {'1': None, '2': 'GP7_FPC', '3': 'WAKEUP', '4': 'IRQ', '5': None, '6': 'GND',
        '7': 'RSTn', '8': 'MISO', '9': 'MOSI', '10': 'CLK', '11': '+3V3', '12': 'CS_FPC'}
fpcname = {'1':'VIN_5V (NC)','2':'G18','3':'G17','4':'G16','5':'BL_3V3 (NC)','6':'GND',
           '7':'G33','8':'G34','9':'G35','10':'G36','11':'3V3','12':'G37'}  # J1 pin 13-n
for n, net in jnet.items():
    pt = J[n]
    if net is None: nc(pt)
    elif net == 'GND': pwr('GND', pt, -15.24)
    elif net == '+3V3': pwr('+3V3', pt, -15.24)
    else: label(net, pt, 180)
    text('J1: %s' % fpcname[n], pt[0] + 10.16, pt[1] + 0.5, 1.0)
text('J2 pin n = StampS3A J1 pin 13-n (FFC wraps around StampS3A top edge)', 45.72, 63.5)

# U1 S017
Up = sym('uwb:StampUWB_S017', 'U1', 'StampUWB_S017', 162.56, 88.9, fp='uwb:StampUWB_S017_HandSolder',
         extra={'Note': 'hand solder, not assembled'}, ref_off=(10,-13), val_off=(0,5))
unet = {'1':'GND','2':'+3V3','3':'WAKEUP','4':'IRQ','5':'GP7','6':'RSTn','7':'MISO','8':'GND','9':'MOSI','10':'CSn','11':'CLK','12':'GND'}
wire(Up['1'], Up['8']); wire(Up['8'], Up['12']); power('GND', Up['8'], pref())
power('+3V3', Up['2'], pref())
for n, net in unet.items():
    if net in ('GND', '+3V3'): continue
    label(net, Up[n], 180 if Up[n][0] < 162.56 else 0)

# R1 CS series (reverse-insertion protection)
R = sym('Device:R', 'R1', '1k', 111.76, 76.2, fp='Resistor_SMD:R_0402_1005Metric', extra={'LCSC': 'C11702'}, ref_off=(2.5,-1.27), val_off=(2.5,1.27))
label('CS_FPC', R['1'], 90); label('CSn', R['2'], 270)
text('R1: limits current if FFC is reversed (5V on CS)', 119.38, 76.2, 1.0)
# JP1 GP7 optional
JP = sym('Jumper:SolderJumper_2_Open', 'JP1', 'GP7_link', 111.76, 101.6,
         fp='Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm', ref_off=(0,-3.5), val_off=(0,3.5))
label('GP7_FPC', JP['1'], 180); label('GP7', JP['2'], 0)
text('JP1: open by default (G18->GP7 optional)', 101.6, 109.22, 1.0)
# decoupling
C1 = sym('Device:C', 'C1', '22u', 157.48, 129.54, fp='Capacitor_SMD:C_0805_2012Metric', extra={'LCSC': 'C45783'})
C2 = sym('Device:C', 'C2', '100n', 172.72, 129.54, fp='Capacitor_SMD:C_0402_1005Metric', extra={'LCSC': 'C1525'})
for c in (C1, C2):
    power('+3V3', c['1'], pref()); power('GND', c['2'], pref())
f1 = (C1['1'][0] - 7.62, C1['1'][1]); wire(C1['1'], f1); sym('power:PWR_FLAG', '#FLG01', 'PWR_FLAG', f1[0], f1[1], hide_ref=True, val_off=(-8,-2))
f2 = (C1['2'][0] - 7.62, C1['2'][1]); wire(C1['2'], f2); sym('power:PWR_FLAG', '#FLG02', 'PWR_FLAG', f2[0], f2[1], rot=180, hide_ref=True, val_off=(-8,2))
text('Place C1/C2 next to U1 pin 2 (VCC)', 147.32, 142.24, 1.0)
text('StampUWB (S017) to StampS3A rear 12P FPC adapter  rev 1.1  2026-12-13', 45.72, 50.8, 1.8)

doc = ['(kicad_sch (version 20230121) (generator eeschema)', '(uuid %s)' % ROOT, '(paper "A4")',
       '(title_block (title "StampUWB-StampFly FPC adapter") (date "2026-12-13") (rev "1.1"))',
       '(lib_symbols', *libs.values(), ')', *items,
       '(sheet_instances (path "/" (page "1")))', ')']
open(OUT, 'w').write('\n'.join(doc))
print('ok')
