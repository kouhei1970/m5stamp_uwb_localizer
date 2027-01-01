#!/usr/bin/env python3
"""変換基板 rev1.1 の 3D モデル（STEP / STL）を KiCad の基板データから作る。

    pip install cadquery
    python3 make_3d.py

ビア穴の位置は ../kicad の基板データから読む。部品は KiCad 側に 3D モデルが無いので、
基板データと同じ位置に、外形寸法だけを写した単純な形で置く（端子・刻印・はんだは省く）。

座標: X = KiCad の X、Y = -KiCad の Y、Z = 部品面が上（基板の下面が 0）。単位 mm。
"""
import os
import re

import cadquery as cq

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(HERE, "..", "kicad", "stampuwb_adapter.kicad_pcb")
NAME = os.path.join(HERE, "stampuwb_adapter_rev1.1")
T = 0.8  # 基板の厚さ


def block(x0, x1, y0, y1, z0, z1):
    """KiCad の XY 範囲と高さから直方体を作る。"""
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, -y1, z0))


def board():
    """18.0 x 14.7 x 0.8 の基板に、基板データのビア穴をあける。"""
    with open(PCB, encoding="utf-8") as f:
        vias = re.findall(r"\(via \(at ([\d.]+) ([\d.]+)\) \(size [\d.]+\) \(drill ([\d.]+)\)", f.read())
    assert vias, "ビアが読めない"
    b = block(0, 18.0, 0, 14.7, 0, T)
    for x, y, d in vias:
        b = b.cut(cq.Workplane("XY").circle(float(d) / 2).extrude(T).translate((float(x), -float(y), 0)))
    return b


def module():
    """S017。基板 12.02 x 11.52 x 0.6、シールド込みの厚さ 1.6。1 番側の角に 2 mm の面取り。"""
    x0, x1, y0, y1 = 9.84, 21.36, 1.34, 13.36
    pts = [(x0, -y0), (x1 - 2, -y0), (x1, -y0 - 2), (x1, -y1), (x0, -y1)]
    pcb = cq.Workplane("XY").polyline(pts).close().extrude(0.6).translate((0, 0, T))
    for i in range(6):  # 側面の半円端子
        x = 17.35 - 1.27 * i
        for y in (-y0, -y1):
            pcb = pcb.cut(cq.Workplane("XY").circle(0.25).extrude(3).translate((x, y, 0)))
    can = block(10.14, 17.64, 2.05, 12.65, T + 0.6, T + 1.6).edges("|Z").fillet(0.5)
    return pcb, can


def connector():
    """J2 HDGC 0.5K-AS-12PWB。11.6 x 4.7 x 2.0。FFC は左（x=0 側）から入る。"""
    body = block(0.05, 4.75, 1.55, 13.15, T, T + 2.0)
    slot = block(-0.1, 3.0, 7.35 - 3.3, 7.35 + 3.3, T + 0.9, T + 1.25)
    return body.cut(slot)


def main():
    pcb, can = module()
    parts = [
        ("PCB", board(), (0.07, 0.35, 0.22)),
        ("J2_FPC_12P", connector(), (0.90, 0.88, 0.80)),
        ("U1_S017_board", pcb, (0.09, 0.10, 0.12)),
        ("U1_S017_shield", can, (0.76, 0.77, 0.78)),
        ("C1_0805", block(6.9, 8.9, 3.975, 5.225, T, T + 1.25), (0.72, 0.60, 0.44)),
        ("C2_0402", block(7.4, 8.4, 6.65, 7.15, T, T + 0.5), (0.72, 0.60, 0.44)),
        ("R1_0402", block(7.4, 8.4, 12.05, 12.55, T, T + 0.35), (0.12, 0.12, 0.13)),
    ]
    asm = cq.Assembly(name="stampuwb_adapter_rev1_1")
    for name, shape, rgb in parts:
        asm.add(shape, name=name, color=cq.Color(*rgb))
    asm.export(NAME + ".step") if hasattr(asm, "export") else asm.save(NAME + ".step")
    solids = [s for _, shape, _ in parts for s in shape.solids().vals()]
    cq.exporters.export(cq.Workplane(obj=cq.Compound.makeCompound(solids)), NAME + ".stl",
                        tolerance=0.02, angularTolerance=0.3)
    for name, shape, _ in parts:
        bb = shape.val().BoundingBox()
        print(f"{name:16s} x {bb.xmin:6.2f}..{bb.xmax:6.2f}  y {bb.ymin:6.2f}..{bb.ymax:6.2f}  z {bb.zmin:5.2f}..{bb.zmax:5.2f}")
        if os.environ.get("PARTS_DIR"):  # 画像づくり用に部品ごとの STL も出す
            cq.exporters.export(shape, os.path.join(os.environ["PARTS_DIR"], name + ".stl"), tolerance=0.02, angularTolerance=0.3)


if __name__ == "__main__":
    main()
