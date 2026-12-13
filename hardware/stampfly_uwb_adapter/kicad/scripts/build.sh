set -e
cd /home/user/work/stampuwb_adapter
python3 /home/user/scripts/gen_pcb.py stampuwb_adapter.kicad_pcb >/dev/null
python3 /home/user/scripts/route.py stampuwb_adapter.kicad_pcb "+3V3,RSTn,MISO,MOSI,CLK,CS_FPC,CSn,IRQ,WAKEUP,GP7_FPC,GP7" pre | grep -E 'FAIL|stitch|ALL|INCOMP'
python3 /home/user/scripts/drc.py stampuwb_adapter.kicad_pcb drc.rpt fill >/dev/null
grep -E '^\[' drc.rpt | sed 's/\].*/]/' | sort | uniq -c
