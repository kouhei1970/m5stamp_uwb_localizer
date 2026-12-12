set -e
cd /home/user/work/stampuwb_adapter
rm -rf gerber && mkdir gerber
kicad-cli pcb export gerbers -o gerber/ -l F.Cu,B.Cu,F.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts --subtract-soldermask --no-x2 stampuwb_adapter.kicad_pcb >/dev/null
kicad-cli pcb export drill -o gerber/ --format excellon --excellon-units mm --excellon-zeros-format decimal stampuwb_adapter.kicad_pcb >/dev/null
rm -f gerber/*.gbrjob
rm -f stampuwb_adapter_gerber_jlcpcb.zip; (cd gerber && zip -q ../stampuwb_adapter_gerber_jlcpcb.zip *)
python3 /home/user/scripts/render.py stampuwb_adapter.kicad_pcb board_top_view.png both
kicad-cli pcb export pdf -l F.Cu,F.SilkS,F.Mask,Edge.Cuts -o f.pdf stampuwb_adapter.kicad_pcb >/dev/null
kicad-cli pcb export pdf -l B.Cu,B.SilkS,Edge.Cuts -m -o bk.pdf stampuwb_adapter.kicad_pcb >/dev/null
pdftoppm -r 1200 -png -singlefile -x 0 -y 0 -W 1100 -H 900 f.pdf f_raw; convert f_raw.png -trim +repage board_front_layer.png
pdftoppm -r 1200 -png -singlefile bk.pdf b_raw; convert b_raw.png -trim +repage board_back_layer_mirrored.png
rm -f f.pdf bk.pdf f_raw.png b_raw.png
unzip -l stampuwb_adapter_gerber_jlcpcb.zip
