"""Render read-only Blender scenes. This runs in Blender's embedded Python."""
import json
import math
from pathlib import Path
import sys
import time

import bpy
from mathutils import Euler, Vector


def setup(take):
    scene = bpy.context.scene
    profile = take["profile"]
    rig = scene.objects[profile["rig"]]
    scene.frame_set(1)
    for key, value in profile.get("scene", {}).items():
        if scene.get(key) != value:
            raise ValueError(f"シーンバージョン不一致: {key} の期待値は {value}")
    for key in profile.get("required", []):
        if not scene.get(key):
            raise ValueError(f"本版のシーン属性 {key} が不足している")
    for target in [scene, rig, *[scene.objects[n] for n in profile.get("mute", [])]]:
        if target.animation_data:
            target.animation_data.action = None
            for tr in target.animation_data.nla_tracks:
                tr.mute = True
    controls = {**profile["face"], **profile.get("extra", {})}
    for key in controls:
        if key not in scene:
            raise ValueError("駆動できないシーン属性: " + key)
    drivers = [(rig.pose.bones[name], axes) for name, axes in profile["bones"].items()]
    for bone, _ in drivers:
        bone.rotation_mode = "QUATERNION"
    camera = profile["camera"]
    cam = scene.objects[camera["name"]]
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = camera["height"] * max(1., take["size"][0] / take["size"][1])
    cam.data.shift_x = cam.data.shift_y = 0
    cam.data.dof.use_dof = False
    cam.location = (0, -camera["distance"], camera["center"])
    cam.rotation_euler = (math.pi/2, 0, 0)
    scene.camera = cam
    render = scene.render
    render.resolution_percentage = 100
    render.resolution_x, render.resolution_y = take["size"]
    render.fps, render.fps_base = take["fps"], 1
    render.use_border = render.use_crop_to_border = render.use_compositing = False
    render.use_sequencer = render.use_motion_blur = False
    render.use_simplify = render.film_transparent = render.use_persistent_data = True
    render.simplify_subdivision = render.simplify_subdivision_render = 1
    render.use_overwrite = render.use_placeholder = False
    if hasattr(render.image_settings, "media_type"):
        render.image_settings.media_type = "IMAGE"
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGBA"
    render.image_settings.color_depth = "8"
    render.image_settings.compression = 24
    scene.view_settings.view_transform = "Standard"
    if take["engine"] == "eevee":
        render.engine = "BLENDER_EEVEE"
        scene.eevee.taa_render_samples = take["samples"]
    else:
        render.engine = "CYCLES"
        cycles = scene.cycles
        cycles.samples = take["samples"]
        cycles.use_adaptive_sampling = cycles.use_animated_seed = False
        cycles.max_bounces, cycles.diffuse_bounces = 4, 1
        cycles.glossy_bounces, cycles.transmission_bounces = 2, 2
        cycles.transparent_max_bounces = 8
        cycles.use_denoising = True
        cycles.device, cycles.denoiser = "CPU", "OPENIMAGEDENOISE"
        pref = bpy.context.preferences.addons["cycles"].preferences
        for backend in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                pref.compute_device_type = backend
            except TypeError:
                continue
            pref.refresh_devices()
            if any(dev.type == backend for dev in pref.devices):
                for dev in pref.devices:
                    dev.use = dev.type == backend
                cycles.device = "GPU"
                if backend == "OPTIX":
                    cycles.denoiser = backend
                break
    if "omit_below" in profile:
        for obj in scene.objects:
            if (obj.type == "MESH" and not obj.hide_render and
                    not obj.name.startswith(tuple(profile.get("keep_prefix", []))) and
                    max((obj.matrix_world @ Vector(v)).z for v in obj.bound_box) < profile["omit_below"]):
                obj.hide_render = True

    def pose(active, *_):
        if active != scene or not 0 <= active.frame_current < len(take["poses"]):
            return
        values = take["poses"][active.frame_current]
        for key, (control, gain, bias) in controls.items():
            active[key] = float(values.get(control, 0)*gain + bias)
        for bone, axes in drivers:
            angles = tuple(math.radians(values.get(key, 0)*gain) for key, gain in axes)
            bone.rotation_quaternion = Euler(angles, "XYZ").to_quaternion()
        rig.update_tag()
        active.update_tag()
    return scene, pose


def render():
    path, selection = sys.argv[sys.argv.index("--")+1:]
    manifest = Path(path)
    take = json.loads(manifest.read_text(encoding="utf8"))
    ranges = json.loads(selection)
    scene, pose = setup(take)
    result = []
    previous = time.perf_counter()

    def after(active, *_):
        nonlocal previous
        if active == scene:
            now = time.perf_counter()
            result.append(now - previous)
            previous = now
    bpy.app.handlers.frame_change_pre.append(pose)
    bpy.app.handlers.render_write.append(after)
    try:
        scene.render.filepath = str(manifest.parent / "######")
        scene.frame_step = 1
        # Render contiguous spans in one invocation. Never write unrequested frames.
        for start, end in ranges:
            scene.frame_start, scene.frame_end = 0, end-1
            scene.frame_start = start
            bpy.ops.render.render(animation=True, scene=scene.name)
    finally:
        bpy.app.handlers.frame_change_pre.remove(pose)
        bpy.app.handlers.render_write.remove(after)
    print("PRESENTER", json.dumps({"seconds": result, "blender": bpy.app.version_string,
                                    "engine": scene.render.engine}))


render()
