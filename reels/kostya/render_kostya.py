#!/usr/bin/env python3
"""Рендер анимации Кости по файлу каналов (anim.json) — кадры PNG с альфой.

    python3 render_kostya.py ANIM.json OUT_DIR [--res 720x1280] [--samples 10]
                             [--step 1] [--blend file.blend]

anim.json: {"fps": 24, "frames": N,
            "rot":   {obj: [[x,y,z], ...]},     # Euler XYZ, радианы
            "loc":   {obj: [[dx,dy,dz], ...]},  # смещение от базовой позиции
            "scale": {obj: [[sx,sy,sz], ...]}}
Кадры пишутся как OUT_DIR/f_0001.png ... (с прозрачным фоном и тенью на полу).
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bpy  # noqa: E402

import kostya_model as km  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("anim")
    ap.add_argument("out")
    ap.add_argument("--res", default="720x1280")
    ap.add_argument("--samples", type=int, default=10)
    ap.add_argument("--step", type=int, default=1)
    ap.add_argument("--blend", default=None, help="сохранить сцену с анимацией в .blend")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])

    A = json.load(open(args.anim))
    w, h = map(int, args.res.split("x"))
    km.reset_scene()
    rig = km.build()
    km.setup_stage(w, h, args.samples)
    sc = bpy.context.scene
    n = A["frames"]
    sc.render.fps = A["fps"]
    sc.frame_start, sc.frame_end, sc.frame_step = 1, n, args.step

    t0 = time.time()
    base = {k: tuple(ob.location) for k, ob in rig.items()}
    for name, vals in A.get("rot", {}).items():
        ob = rig[name]
        for f, v in enumerate(vals):
            ob.rotation_euler = v
            ob.keyframe_insert("rotation_euler", frame=f + 1)
    for name, vals in A.get("loc", {}).items():
        ob, b = rig[name], base[name]
        for f, v in enumerate(vals):
            ob.location = (b[0] + v[0], b[1] + v[1], b[2] + v[2])
            ob.keyframe_insert("location", frame=f + 1)
    for name, vals in A.get("scale", {}).items():
        ob = rig[name]
        for f, v in enumerate(vals):
            ob.scale = v
            ob.keyframe_insert("scale", frame=f + 1)
    print(f"keyframes: {time.time() - t0:.1f}s", flush=True)

    if args.blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.blend), compress=True)

    os.makedirs(args.out, exist_ok=True)
    sc.render.filepath = os.path.join(os.path.abspath(args.out), "f_")
    t0 = time.time()
    bpy.ops.render.render(animation=True)
    print(f"render: {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
