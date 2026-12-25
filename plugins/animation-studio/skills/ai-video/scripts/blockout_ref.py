"""Runs in Blender. Motion-reference videos from an unrendered scene (blockout, rig, previz): the exact depth of every
frame, and on request the limbs of a figure in two colours. For video_ref.py (H3 / LTX follow the video);
when and how: references/video-reference.md.

  blender -b scene.blend --python blockout_ref.py -- <out folder> [--frames 1:124] [--size 1344x768]
          [--right REGEX --left REGEX] [--near M --far M] [--samples 4]

Writes <out>/f.0000.png ... (8-bit grey, bright = near) and depth.json (near, far, fps, frames); video_ref.py takes the
folder. The scene is not saved. Every surface gets ONE emission material that shows its distance to the camera, so
lights, textures and render settings do not matter. The grey is 1/distance between the nearest and the farthest point
seen in the WHOLE clip (rays through the picture on 13 frames) - one fixed scale, so nothing pumps; --near / --far (in
metres) set it by hand. Sky = black.
--right / --left: regular expressions on object names; matching objects are drawn red / blue over their depth. Measured
on one walk: the colours ended a sudden left/right swap of the legs, they did not fix the step timing.
Hair, volumes and grease pencil are not covered. Only the camera of the scene is used (markers bound to cameras work).
"""
import json
import re
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def args():
    import argparse
    ap = argparse.ArgumentParser(prog="blockout_ref.py")
    ap.add_argument("out")
    ap.add_argument("--frames", help="first:last frame, both included (default: the scene's range)")
    ap.add_argument("--size", default="1344x768")
    ap.add_argument("--right")
    ap.add_argument("--left")
    ap.add_argument("--near", type=float)
    ap.add_argument("--far", type=float)
    ap.add_argument("--samples", type=int, default=4)
    return ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])


def seen(sc, frames, w, h):
    """Distances (camera z) hit by a grid of rays through the picture on up to 13 frames."""
    out = []
    for f in sorted({frames[round(i * (len(frames) - 1) / 12)] for i in range(13)}):
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        cam = sc.camera.evaluated_get(dg)
        m, inv = cam.matrix_world, cam.matrix_world.inverted()
        c = cam.data.view_frame(scene=sc)                       # four corners of the picture at distance 1 (perspective)
        lo = Vector((min(p.x for p in c), min(p.y for p in c), c[0].z))
        hi = Vector((max(p.x for p in c), max(p.y for p in c), c[0].z))
        for ix in range(48):
            for iy in range(27):
                p = Vector((lo.x + (hi.x - lo.x) * (ix + .5) / 48, lo.y + (hi.y - lo.y) * (iy + .5) / 27, lo.z))
                ortho = cam.data.type == "ORTHO"
                start = m @ Vector((p.x, p.y, 0)) if ortho else m.translation
                way = (m.to_3x3() @ (Vector((0, 0, -1)) if ortho else p)).normalized()
                ok, loc, *_ = sc.ray_cast(dg, start, way)
                if ok:
                    z = -(inv @ loc).z
                    if z > cam.data.clip_start:
                        out.append(z)
    return out


def material(name, near, far, tint=None):
    """Emission = 1/distance scaled to 0.1..1; tint (r, g, b) multiplies it."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    cam = t.nodes.new("ShaderNodeCameraData")
    one = t.nodes.new("ShaderNodeMath")
    one.operation = "DIVIDE"
    one.inputs[0].default_value = 1.0
    rng = t.nodes.new("ShaderNodeMapRange")
    rng.clamp = True
    for k, v in (("From Min", 1 / far), ("From Max", 1 / near), ("To Min", .1), ("To Max", 1.0)):
        rng.inputs[k].default_value = v
    em = t.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*(tint or (1, 1, 1)), 1)
    out = t.nodes.new("ShaderNodeOutputMaterial")
    t.links.new(cam.outputs["View Z Depth"], one.inputs[1])
    t.links.new(one.outputs[0], rng.inputs["Value"])
    t.links.new(rng.outputs[0], em.inputs["Strength"])
    t.links.new(em.outputs[0], out.inputs["Surface"])
    return mat


def main():
    a = args()
    sc = bpy.context.scene
    r = sc.render
    w, h = (int(v) for v in a.size.lower().split("x"))
    f0, f1 = (int(v) for v in a.frames.split(":")) if a.frames else (sc.frame_start, sc.frame_end)
    frames = list(range(f0, f1 + 1))
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    z = sorted(seen(sc, frames, w, h)) if not (a.near and a.far) else []
    if not z and not (a.near and a.far):
        raise SystemExit("the camera sees no surface - wrong camera or frame range?")
    near, far = a.near or z[0], a.far or z[int(.99 * (len(z) - 1))]
    if far <= near * 1.001:
        far = near * 1.1
    grey = material("ref_depth", near, far)
    marks = [(re.compile(p), material("ref_" + n, near, far, c)) for p, n, c in
             ((a.right, "right", (1.5, .22, .18)), (a.left, "left", (.15, .55, 1.5))) if p]
    hits = [0] * len(marks)
    for o in sc.objects:
        if o.type not in {"MESH", "CURVE", "SURFACE", "META", "FONT"}:
            continue
        mat = grey
        for i, (rx, m) in enumerate(marks):
            if rx.search(o.name):
                mat = m
                hits[i] += 1
        if not o.material_slots:
            o.data.materials.append(mat)
        for s in o.material_slots:
            s.link = "OBJECT"                                  # objects may share one mesh
            s.material = mat
    for (rx, _), n in zip(marks, hits):
        if not n:
            raise SystemExit(f"no object name matches {rx.pattern!r}")
    world = bpy.data.worlds.new("ref_black")
    world.use_nodes = True
    for n in world.node_tree.nodes:
        if n.type == "BACKGROUND":
            n.inputs["Strength"].default_value = 0
    sc.world = world
    r.engine = "CYCLES"
    sc.cycles.device = "CPU"                                   # a few samples of plain emission: no GPU, no lock
    sc.cycles.samples = a.samples
    sc.cycles.use_adaptive_sampling = sc.cycles.use_denoising = False
    sc.cycles.max_bounces = 0
    r.use_motion_blur = r.use_compositing = r.use_sequencer = False
    r.use_persistent_data = True
    r.film_transparent = False
    sc.view_settings.view_transform = "Raw"
    sc.view_settings.look = "None"
    sc.view_settings.exposure, sc.view_settings.gamma = 0, 1
    r.image_settings.media_type = "IMAGE"
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode, r.image_settings.color_depth = "RGB", "8"
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(out.glob("f.*.png")):
        raise SystemExit(f"{out} already holds frames - take a new folder")
    for i, f in enumerate(frames):
        sc.frame_set(f)
        r.filepath = str(out / f"f.{i:04d}.png")
        bpy.ops.render.render(write_still=True)
    (out / "depth.json").write_text(json.dumps({"near": near, "far": far, "fps": r.fps / r.fps_base, "size": [w, h],
                                                "frames": len(frames), "limbs": hits}, indent=1))
    print(f"REF {len(frames)} frames, near {near:.2f} far {far:.2f}, limbs {hits}")


main()
