"""Runs INSIDE Blender, in the background: builds the scene picmatch.py worked out and renders it.

    blender -b --factory-startup --python picmatch_blender.py -- job.json

Nothing from Bubbl is imported here (Blender has a Python of its own). The job is a JSON file; the answer is job["done"], another
JSON file, written last, so a crash or a stop part way is never mistaken for a finished render. Works in Blender 4.x and 5.x.
"""
import json
import os
import sys
import time

import bpy
from mathutils import Matrix, Vector

MM = 0.001                                      # Blender works in metres; BREPcode in millimetres


def put(node, names, value):
    """Set an input by whichever of its names this Blender knows (they were renamed in 4.0). False when it has none of them."""
    for n in names:
        i = node.inputs.get(n)
        if i is not None:
            i.default_value = value
            return True
    return False


def nodes_of(thing):
    if getattr(thing, "node_tree", None) is None:
        thing.use_nodes = True                  # always on from 5.0; asked for only where it is not
    return thing.node_tree


def picture_nodes(tree, tex, space, rgb):
    """A texture laid on from three sides at its real size, tinted so that its average is the colour the fitting found."""
    n, l = tree.nodes, tree.links
    at = n.new("ShaderNodeTexCoord"); size = n.new("ShaderNodeMapping"); img = n.new("ShaderNodeTexImage"); mix = n.new("ShaderNodeVectorMath")
    k = 1.0 / max(1e-6, tex["size_mm"] * MM)
    size.inputs["Scale"].default_value = (k, k, k); size.inputs["Rotation"].default_value = (0, 0, tex.get("turn", 0.0))
    img.image = bpy.data.images.load(tex["path"], check_existing=True); img.projection = "BOX"; img.projection_blend = 0.25
    mix.operation = "MULTIPLY"; mean = tex.get("mean") or [0.5] * 3
    mix.inputs[1].default_value = [min(8.0, c / max(m, 0.004)) for c, m in zip(rgb, mean)]
    l.new(at.outputs[space], size.inputs["Vector"]); l.new(size.outputs["Vector"], img.inputs["Vector"]); l.new(img.outputs["Color"], mix.inputs[0])
    return img, mix


def material(m):
    """One part's look, as an ordinary Principled material the person can go on changing in Blender."""
    mat = bpy.data.materials.new(m.get("name") or "part"); tree = nodes_of(mat); n, l = tree.nodes, tree.links
    b = next((x for x in n if x.type == "BSDF_PRINCIPLED"), None)
    if b is None:
        n.clear(); b = n.new("ShaderNodeBsdfPrincipled"); o = n.new("ShaderNodeOutputMaterial"); l.new(b.outputs[0], o.inputs[0])
    rgb = list(m["color"]); put(b, ["Base Color"], (*rgb, 1)); put(b, ["Metallic"], m.get("metal", 0.0)); put(b, ["Roughness"], m.get("rough", 0.5))
    put(b, ["IOR"], m.get("ior", 1.46)); put(b, ["Transmission Weight", "Transmission"], m.get("clear", 0.0)); put(b, ["Coat Weight", "Clearcoat"], m.get("coat", 0.0))
    put(b, ["Specular IOR Level", "Specular"], m.get("mirror", 0.5)); put(b, ["Coat Roughness", "Clearcoat Roughness"], 0.05)
    if m.get("glow"):
        put(b, ["Emission Color", "Emission"], (*rgb, 1)); put(b, ["Emission Strength"], m["glow"])
    if m.get("film"):
        put(b, ["Thin Film Thickness"], 420.0); put(b, ["Thin Film IOR"], 1.6)
    if m.get("flake"):                          # glitter: small flat plates, each tilted its own way
        at = n.new("ShaderNodeTexCoord"); v = n.new("ShaderNodeTexVoronoi"); v.inputs["Scale"].default_value = 1.0 / (m.get("flake_mm", 0.8) * MM)
        l.new(at.outputs["Object"], v.inputs["Vector"]); g = n.new("ShaderNodeNewGeometry"); add = n.new("ShaderNodeVectorMath"); sub = n.new("ShaderNodeVectorMath"); mul = n.new("ShaderNodeVectorMath"); nor = n.new("ShaderNodeVectorMath")
        sub.operation = "SUBTRACT"; sub.inputs[1].default_value = (0.5, 0.5, 0.5); mul.operation = "SCALE"; mul.inputs["Scale"].default_value = m["flake"]; nor.operation = "NORMALIZE"
        l.new(v.outputs["Color"], sub.inputs[0]); l.new(sub.outputs[0], mul.inputs[0]); l.new(g.outputs["Normal"], add.inputs[0]); l.new(mul.outputs[0], add.inputs[1]); l.new(add.outputs[0], nor.inputs[0]); l.new(nor.outputs[0], b.inputs["Normal"])
        if m.get("rainbow"):
            hue = n.new("ShaderNodeHueSaturation"); sep = n.new("ShaderNodeSeparateXYZ"); hue.inputs["Color"].default_value = (*rgb, 1); hue.inputs["Saturation"].default_value = 1.6
            l.new(v.outputs["Color"], sep.inputs[0]); l.new(sep.outputs[0], hue.inputs["Hue"]); l.new(hue.outputs[0], b.inputs["Base Color"])
    tex = m.get("texture")
    if tex and os.path.exists(tex["path"]):
        img, mix = picture_nodes(tree, tex, "Object", rgb); l.new(mix.outputs[0], b.inputs["Base Color"])
        if tex.get("bump") and not m.get("flake"):
            bump = n.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = tex["bump"]; bump.inputs["Distance"].default_value = tex["size_mm"] * MM * 0.01
            l.new(img.outputs["Color"], bump.inputs["Height"]); l.new(bump.outputs[0], b.inputs["Normal"])
    mat.diffuse_color = (*rgb, 1)
    return mat


def mesh_object(name, tris, mat, smooth=38.0):
    """Triangles to a mesh with shared corners: round faces smooth, real edges sharp."""
    import math
    import numpy as np
    t = np.asarray(tris, dtype="float64") * MM; key = np.round(t.reshape(-1, 3) / 1e-6).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True); f = inv.reshape(-1, 3)
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]
    me = bpy.data.meshes.new(name); me.from_pydata(t.reshape(-1, 3)[first].tolist(), [], f.tolist()); me.validate(); me.update()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    if hasattr(me, "use_auto_smooth"):          # before 4.1
        me.use_auto_smooth = True; me.auto_smooth_angle = math.radians(smooth)
    elif hasattr(me, "set_sharp_from_angle"):
        me.set_sharp_from_angle(angle=math.radians(smooth))
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob); me.materials.append(mat)
    return ob


def sun(name, d, strength, color, soft, shows=True):
    li = bpy.data.lights.new(name, "SUN"); li.energy = strength; li.color = color; li.angle = soft
    ob = bpy.data.objects.new(name, li); bpy.context.collection.objects.link(ob); ob.visible_glossy = shows; ob.rotation_mode = "QUATERNION"; ob.rotation_quaternion = Vector(d).to_track_quat("Z", "Y"); ob.location = Vector(d) * 0.4
    return ob


def world(job):
    w = bpy.data.worlds.new("Light all round"); bpy.context.scene.world = w; tree = nodes_of(w); n, l = tree.nodes, tree.links; n.clear()
    out = n.new("ShaderNodeOutputWorld"); mix = n.new("ShaderNodeMixShader"); path = n.new("ShaderNodeLightPath"); light = n.new("ShaderNodeBackground"); back = n.new("ShaderNodeBackground")
    dim = n.new("ShaderNodeMath"); dim.operation = "MULTIPLY_ADD"; lit = 0.12 * sum(s["strength"] for s in job.get("suns") or []); dim.inputs[1].default_value = max(0.28, lit / max(job["ambient"][1], 1e-3)) - 1; dim.inputs[2].default_value = 1.0      # shiny things mirror a dim room: not a white tent, nor pitch black
    l.new(path.outputs["Is Glossy Ray"], dim.inputs[0]); l.new(dim.outputs[0], light.inputs[1]); light.inputs[0].default_value = (*job["ambient"], 1); back.inputs[0].default_value = (*job["background"], 1)
    l.new(path.outputs["Is Camera Ray"], mix.inputs[0]); l.new(light.outputs[0], mix.inputs[1]); l.new(back.outputs[0], mix.inputs[2]); l.new(mix.outputs[0], out.inputs[0])


def engine(scene, samples, use_gpu):
    """Cycles, on the graphics card where it can and the processor where it can't: it needs no window, so it runs in the background anywhere."""
    if "cycles" not in bpy.context.preferences.addons:
        try:
            bpy.ops.preferences.addon_enable(module="cycles")
        except Exception as e:
            print("cycles:", e)
    scene.render.engine = "CYCLES"; c = scene.cycles; c.samples = samples; c.use_denoising = True; c.use_adaptive_sampling = True; c.max_bounces = 6; c.device = "CPU"; got = "CPU"
    if use_gpu:
        try:
            p = bpy.context.preferences.addons["cycles"].preferences
            for kind in ("OPTIX", "CUDA", "METAL", "HIP", "ONEAPI"):
                try:
                    p.compute_device_type = kind
                except TypeError:
                    continue
                p.get_devices(); on = [d for d in p.devices if d.type == kind]
                if on:
                    for d in p.devices:
                        d.use = d.type == kind
                    c.device = "GPU"; got = kind; break
        except Exception as e:
            print("no graphics card for this:", e)
    return got


def render(scene, path, w, h):
    r = scene.render; r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100; r.image_settings.file_format = "PNG"; r.image_settings.color_mode = "RGBA" if r.film_transparent else "RGB"; r.filepath = path
    bpy.ops.render.render(write_still=True)


def camera(job, scene):
    c = job["camera"]; cam = bpy.data.cameras.new("Where the picture was taken"); ob = bpy.data.objects.new(cam.name, cam); bpy.context.collection.objects.link(ob); scene.camera = ob
    m = Matrix(c["matrix"]); m.translation = m.translation * MM; ob.matrix_world = m; cam.sensor_width = 36; cam.sensor_fit = "AUTO"; cam.lens = c["lens"]; cam.shift_x, cam.shift_y = c["shift_x"], c["shift_y"]
    cam.clip_start = 0.001; cam.clip_end = 1000
    return cam


def finish(job, t0, device):
    tmp = job["done"] + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"ok": True, "secs": round(time.time() - t0, 1), "device": device, "blender": bpy.app.version_string}, f)
    os.replace(tmp, job["done"])


def probe(job, scene, floor):
    """The scene lit from one side at a time, small and quick, in real light values: light adds up, so from these the mix of lights in the
    picture, shadows and all, can be worked out (picmatch_fit.mix_lights). Saved as one numpy array, a picture to a light."""
    import numpy as np
    t0 = time.time(); camera(job, scene); w, h = job["size"]; device = engine(scene, job["samples"], job.get("gpu", True)); r = scene.render; r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    r.image_settings.file_format = "OPEN_EXR"; r.filepath = job["out"]; out = []
    for d in job["probe"]:                      # a direction, or None for light from everywhere
        ob = sun("one", d, float(np.pi), (1, 1, 1), 0.3) if d else None
        world({"ambient": [0, 0, 0] if d else [1, 1, 1], "background": [0, 0, 0] if d else [1, 1, 1]})
        bpy.ops.render.render(write_still=True); im = bpy.data.images.load(job["out"]); px = np.empty(w * h * im.channels, dtype="float32"); im.pixels.foreach_get(px)
        out.append(px.reshape(h, w, im.channels)[::-1, :, :3].astype("float16")); bpy.data.images.remove(im)
        if ob:
            bpy.data.objects.remove(ob)
    np.save(job["lights"], np.stack(out)); os.remove(job["out"]); finish(job, t0, device)


def main(job):
    import numpy as np
    t0 = time.time(); bpy.ops.wm.read_factory_settings(use_empty=True); scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"; scene.unit_settings.length_unit = "MILLIMETERS"
    v = scene.view_settings; v.view_transform = "Standard"; v.look = "None"; v.exposure = 0; v.gamma = 1        # colours come out as the numbers say, to be laid beside the picture
    tris = np.fromfile(job["mesh"], "<f4").reshape(-1, 3, 3)
    for p in job["parts"]:
        mesh_object(p["name"], tris[p["start"]:p["start"] + p["count"]], material(p))
    floor = None; g = job.get("ground")
    if g:
        s = g["reach"] * MM; me = bpy.data.meshes.new("Ground"); x, y = g["centre"][0] * MM, g["centre"][1] * MM; z = g["z"] * MM - 2e-5
        me.from_pydata([(x - s, y - s, z), (x + s, y - s, z), (x + s, y + s, z), (x - s, y + s, z)], [], [(0, 1, 2, 3)]); me.update(); floor = bpy.data.objects.new("Ground", me); bpy.context.collection.objects.link(floor); me.materials.append(material({**g, "name": "Ground"}))
    if job.get("probe"):
        return probe(job, scene, floor)
    for i, s in enumerate(job["suns"]):
        sun(("Key light", "Second light", "Third light", "Fourth light")[min(i, 3)], s["dir"], s["strength"] * np.pi, s["color"], s.get("soft", 0.2), s.get("shows", True))
    world(job); cam = camera(job, scene)
    if job.get("reference") and os.path.exists(job["reference"]):
        try:                                    # the picture itself, behind the model when looking through the camera
            bg = cam.background_images.new(); bg.image = bpy.data.images.load(job["reference"], check_existing=True); bg.alpha = 0.5; cam.show_background_images = True
        except Exception as e:
            print("reference picture:", e)
    w, h = job["size"]; device = engine(scene, job["samples"], job.get("gpu", True))
    if job.get("blend"):
        scene.render.resolution_x, scene.render.resolution_y = w, h
        try:
            bpy.ops.file.pack_all()             # the textures travel inside the file
        except Exception as e:
            print("pack:", e)
        bpy.ops.wm.save_as_mainfile(filepath=job["blend"], compress=True)
    try:
        render(scene, job["out"], w, h)
    except RuntimeError as e:
        if device == "CPU":
            raise
        print("the graphics card failed, using the processor:", e); scene.cycles.device = device = "CPU"; render(scene, job["out"], w, h)
    if job.get("mask"):                         # the object alone, for measuring against the picture
        if floor:
            floor.hide_render = True
        scene.render.film_transparent = True; scene.cycles.samples = 4; scene.cycles.use_denoising = False; render(scene, job["mask"], w, h)
    finish(job, t0, device)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(args) == 1:
        with open(args[0], encoding="utf-8") as f:
            main(json.load(f))
