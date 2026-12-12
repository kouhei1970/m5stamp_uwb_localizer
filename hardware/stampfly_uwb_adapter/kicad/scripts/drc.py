import sys, pcbnew
b = pcbnew.LoadBoard(sys.argv[1])
if len(sys.argv) > 3 and sys.argv[3] == 'fill':
    pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(sys.argv[1], b)
print(pcbnew.WriteDRCReport(b, sys.argv[2], pcbnew.EDA_UNITS_MILLIMETRES, True))
