import sys, pcbnew
OUT = sys.argv[1]
LIB = '/home/user/work/stampuwb_adapter/uwb.pretty'
SYS = '/usr/share/kicad/footprints/'
mm = pcbnew.FromMM
V = lambda x, y: pcbnew.VECTOR2I(mm(x), mm(y))
b = pcbnew.BOARD()
b.SetCopperLayerCount(2)
ds = b.GetDesignSettings()
ds.SetBoardThickness(mm(0.8))
ds.m_MinClearance = mm(0.15)
ds.m_TrackMinWidth = mm(0.15)
ds.m_ViasMinSize = mm(0.5)
ds.m_MinThroughDrill = mm(0.3)
ds.m_CopperEdgeClearance = mm(0.3)
ds.m_HoleClearance = mm(0.25)
ds.m_SolderMaskMinWidth = 0
nc = ds.m_NetSettings.m_DefaultNetClass
nc.SetClearance(mm(0.15)); nc.SetTrackWidth(mm(0.25)); nc.SetViaDiameter(mm(0.6)); nc.SetViaDrill(mm(0.3))
W, H = 18.0, 14.7
pts = [(0, 0), (W, 0), (W, H), (0, H)]
for i in range(4):
    s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(V(*pts[i])); s.SetEnd(V(*pts[(i + 1) % 4])); s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1)); b.Add(s)

nets = {}
def net(name):
    if name not in nets:
        n = pcbnew.NETINFO_ITEM(b, name); b.Add(n); nets[name] = n
    return nets[name]

def place(lib, name, ref, val, x, y, rot, padnets, lcsc=None):
    f = pcbnew.FootprintLoad(lib, name)
    f.SetFPID(pcbnew.LIB_ID('uwb' if lib == LIB else lib.split('/')[-1].replace('.pretty',''), name))
    f.SetReference(ref); f.SetValue(val)
    f.SetPosition(V(x, y)); f.SetOrientationDegrees(rot)
    if lcsc: f.SetProperty('LCSC', lcsc)
    b.Add(f)
    for p in f.Pads():
        nn = padnets.get(p.GetNumber())
        if nn: p.SetNet(net(nn))
    f.Reference().SetVisible(False)
    return f

j2nets = {'2': 'GP7_FPC', '3': 'WAKEUP', '4': 'IRQ', '6': 'GND', '7': 'RSTn', '8': 'MISO', '9': 'MOSI',
          '10': 'CLK', '11': '+3V3', '12': 'CS_FPC', 'MP': 'GND'}  # rev1.1: J2 pin n = J1 pin 13-n
u1nets = {'1': 'GND', '2': '+3V3', '3': 'WAKEUP', '4': 'IRQ', '5': 'GP7', '6': 'RSTn', '7': 'MISO', '8': 'GND',
          '9': 'MOSI', '10': 'CSn', '11': 'CLK', '12': 'GND'}
net('GND')
place(LIB, 'HDGC_0.5K-AS-12PWB', 'J2', 'HDGC 0.5K-AS-12PWB', 4.0, 7.35, -90, j2nets, 'C2911755')
place(LIB, 'StampUWB_S017_HandSolder', 'U1', 'StampUWB_S017', 14.4, 7.25, -90, u1nets)
place(SYS + 'Jumper.pretty', 'SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm', 'JP1', 'GP7_link', 7.9, 1.6, 0,
      {'1': 'GP7_FPC', '2': 'GP7'})
place(SYS + 'Capacitor_SMD.pretty', 'C_0805_2012Metric', 'C1', '22uF 25V X5R', 7.9, 4.6, 0, {'1': '+3V3', '2': 'GND'}, 'C45783')
place(SYS + 'Capacitor_SMD.pretty', 'C_0402_1005Metric', 'C2', '100nF 16V X7R', 7.9, 6.9, 0, {'1': '+3V3', '2': 'GND'}, 'C1525')
place(SYS + 'Resistor_SMD.pretty', 'R_0402_1005Metric', 'R1', '1k 1%', 7.9, 12.3, 0, {'1': 'CS_FPC', '2': 'CSn'}, 'C11702')

def zone(layer, poly, netname=None, keepout=False, prio=0):
    z = pcbnew.ZONE(b)
    z.SetLayer(layer)
    o = z.Outline(); o.NewOutline()
    for x, y in poly: o.Append(mm(x), mm(y))
    if keepout:
        z.SetIsRuleArea(True)
        z.SetDoNotAllowCopperPour(True); z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True)
        z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
        ls = pcbnew.LSET(); ls.AddLayer(pcbnew.F_Cu); ls.AddLayer(pcbnew.B_Cu); z.SetLayerSet(ls)
    else:
        z.SetNet(net(netname)); z.SetLocalClearance(mm(0.2)); z.SetMinThickness(mm(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.2)); z.SetThermalReliefSpokeWidth(mm(0.25))
        z.SetAssignedPriority(prio)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    b.Add(z)
    return z
full = [(0, 0), (W, 0), (W, H), (0, H)]
zone(pcbnew.F_Cu, full, 'GND')
zone(pcbnew.B_Cu, full, 'GND')
# UWB antenna keepout (module antenna overhangs the right edge)
zone(pcbnew.F_Cu, [(17.8, -0.5), (W + 4, -0.5), (W + 4, H + 0.5), (17.8, H + 0.5)], keepout=True)

def text(s, x, y, layer, size=0.8, th=0.15, mirror=False, just=0):
    t = pcbnew.PCB_TEXT(b); t.SetText(s); t.SetPosition(V(x, y)); t.SetLayer(layer)
    t.SetTextSize(V(size, size)); t.SetTextThickness(mm(th))
    if mirror: t.SetMirrored(True)
    if just < 0: t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    elif just > 0: t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_RIGHT)
    b.Add(t)
def sline(x1, y1, x2, y2, layer=pcbnew.F_SilkS, w=0.15):
    s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_SEGMENT); s.SetStart(V(x1, y1)); s.SetEnd(V(x2, y2))
    s.SetLayer(layer); s.SetWidth(mm(w)); b.Add(s)
F, B = pcbnew.F_SilkS, pcbnew.B_SilkS
# front: pin-1 / pin-12 marks at J2, jumper label, module left-edge guide
text('1', 6.5, 10.1, F, 0.8, 0.15)
text('12', 5.6, 3.55, F, 0.8, 0.15)
text('CS', 7.9, 13.6, F, 0.8, 0.15)
sline(9.7, 2.3, 9.7, 12.4)
# back: pin table (mirrored for bottom view)
lines = ['UWB-FPC v1.1', '1 NC   2 GP7  3 WAKE', '4 IRQ  5 NC   6 GND', '7 RST  8 MISO 9 MOSI', '10 CLK 11 3V3 12 CS', 'JP1: G18->GP7 (open)', 'J2 n = J1 13-n', 'Design: Kouhei Ito']
for i, s in enumerate(lines):
    text(s, 9.0, 1.35 + i * 1.75, B, 0.8 if i else 1.0, 0.15, mirror=True)
pcbnew.SaveBoard(OUT, b)
print('saved')
