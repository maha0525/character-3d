"""Revisions of a saved Blender project. No live UI or implicit overwrites."""
from fnmatch import fnmatchcase
from glob import escape
from hashlib import sha256
from pathlib import Path
import json
import os
import runpy
import sys
import uuid

import bpy
import numpy as np

HISTORY = "character-3d.history.json"


def file_hash(path):
    with Path(path).open("rb") as f:
        h = sha256()
        for block in iter(lambda: f.read(1024*1024), b""):
            h.update(block)
        return h.hexdigest()


def history():
    log = bpy.data.texts.get(HISTORY)
    if log is None:
        return []
    items = json.loads(log.as_string())
    if not isinstance(items, list):
        raise ValueError(f"プロジェクト内に非互換の {HISTORY} がすでに存在する")
    return items


def record(folder, script, cfg):
    entries = history()
    sources = {script.resolve()} if script else set()
    for mod in tuple(sys.modules.values()):
        src = getattr(mod, "__file__", None)
        if isinstance(src, str) and src.endswith(".py") and Path(src).is_absolute():
            path = Path(src).resolve()
            if path.is_relative_to(folder) and path.is_file():
                sources.add(path)
    texts = {}
    for path in sorted(sources):
        content = path.read_bytes()
        key = sha256(content).hexdigest()
        name = "character-3d.source." + key[:24] + ".txt"
        if not bpy.data.texts.get(name):
            data = bpy.data.texts.new(name)
            data.write(content.decode("utf-8-sig"))
            data.use_fake_user = True
        texts[str(path.relative_to(folder))] = {"sha256": key, "text": name}
    helpers = Path(__file__).resolve().parent
    entry = {"operation": cfg["command"], "version": cfg["version"], "script": script.name if script else None,
             "sources": texts, "blender": bpy.app.version_string,
             "base": cfg.get("blend"), "base_sha256": cfg.get("source_hash"),
             "helper_hashes": {p.name: file_hash(p) for p in helpers.glob("*.py")},
             "input_hashes": {p: file_hash(p) for p in cfg.get("ref", []) if Path(p).is_file()},
             "refs": cfg.get("ref", []), "rigify": cfg.get("rigify", False)}
    if cfg.get("hairmesh_info"):
        entry["hairmesh"] = cfg["hairmesh_info"]
    if script and cfg.get("protect"):
        entry["protect"] = list(cfg["protect"])
    if not script:
        entry["options"] = {k: v for k,v in cfg.items() if k not in {"ref","command","version","source_hash"}}
    entries.append(entry)
    log = bpy.data.texts.get(HISTORY) or bpy.data.texts.new(HISTORY)
    log.use_fake_user = True
    log.from_string(json.dumps(entries, ensure_ascii=False, indent=2))
    return entry


def _plain(v):
    if isinstance(v, bpy.types.ID):
        return (v.bl_rna.identifier, v.name_full)
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, set):
        return sorted(v)
    if isinstance(v, getattr(bpy.types,"ActionSlot",())):
        return (v.identifier, v.target_id_type)
    if hasattr(v, "items"):
        try:
            items = v.items()
        except TypeError:
            return v.bl_rna.identifier
        return {k: _plain(val) for k, val in items}
    if hasattr(v, "__iter__") or hasattr(v, "__len__"):
        return [_plain(a) for a in v]
    return v.bl_rna.identifier if hasattr(v, "bl_rna") else type(v).__name__


def properties(obj):
    out = {}
    for p in obj.bl_rna.properties:
        if p.is_readonly or p.type == "COLLECTION" or p.identifier in {"select", "show_expanded"}:
            continue
        out[p.identifier] = _plain(getattr(obj, p.identifier))
    if hasattr(obj, "keys"):
        try:
            out["custom"] = {k: _plain(obj[k]) for k in obj.keys() if k != "_RNA_UI"}
        except TypeError:
            pass
    return out


def signature(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode()).hexdigest()


def column(items, name, width=1, dtype=np.float32):
    a = np.empty(len(items)*width, dtype=dtype)
    if a.size:
        items.foreach_get(name, a)
    return sha256(a).hexdigest()


def tree_state(tree, seen=None):
    if tree is None:
        return None
    seen = set() if seen is None else seen
    if tree in seen:
        return tree.name_full
    seen.add(tree)
    nodes = {}
    for n in tree.nodes:
        state = [n.bl_idname, properties(n), [
            (s.identifier, _plain(s.default_value)) for s in (*n.inputs, *n.outputs)
            if hasattr(s, "default_value")]]
        if hasattr(n, "color_ramp"):
            state.extend([properties(n.color_ramp), [properties(e) for e in n.color_ramp.elements]])
        # A fixed hem shadow can change with just one control point, without rewiring the shader.
        mapping = getattr(n, "mapping", None)
        if isinstance(mapping, bpy.types.CurveMapping):
            state.append([properties(mapping), [[(tuple(p.location), p.handle_type)
                                                 for p in curve.points] for curve in mapping.curves]])
        if getattr(n, "image", None):
            im = n.image
            packed = im.packed_file
            # Blender can rewrite the same texture as //../x or //x between projects.
            resolved = os.path.normpath(bpy.path.abspath(im.filepath, library=im.library)) if im.filepath else ""
            state.append((im.name_full, resolved,
                          im.colorspace_settings.name, im.alpha_mode,
                          sha256(packed.data).hexdigest() if packed else None))
        if getattr(n, "node_tree", None):
            state.append(tree_state(n.node_tree, seen))
        nodes[n.name] = state
    links = sorted((l.from_node.name, l.from_socket.identifier, l.to_node.name,
                    l.to_socket.identifier) for l in tree.links)
    return nodes, links


def curve_state(f):
    return (f.data_path, f.array_index, f.mute, f.extrapolation,
            [(list(p.co), list(p.handle_left), list(p.handle_right), p.interpolation)
             for p in f.keyframe_points], [properties(m) for m in f.modifiers])


def action_state(action):
    if not action:
        return None
    return (_plain(action), [(layer.name, getattr(bag,"slot_handle",None),
            [curve_state(f) for f in bag.fcurves]) for layer in getattr(action,"layers",())
            for strip in layer.strips for bag in getattr(strip,"channelbags",())])


def animation(block):
    data = getattr(block, "animation_data", None)
    if not data:
        return None
    drivers = []
    for f in data.drivers:
        d = f.driver
        drivers.append((f.data_path, f.array_index, d.expression, d.type,
                        [(v.name, v.type, [properties(t) for t in v.targets]) for v in d.variables]))
    tracks = [(track.name, track.mute, track.is_solo,
               [(properties(s), action_state(s.action), [curve_state(f) for f in s.fcurves])
                for s in track.strips]) for track in data.nla_tracks]
    return action_state(data.action), drivers, data.use_nla, tracks


def skin_attributes(mesh):
    """Named masks and projection coordinates can tint skin independently of vertex colours."""
    fields = {"FLOAT": ("value", 1), "FLOAT_VECTOR": ("vector", 3)}
    return sorted((a.name, a.domain, a.data_type, column(a.data, *fields[a.data_type]))
                  for a in mesh.attributes if a.data_type in fields
                  and not a.name.startswith(".") and a.name != "position")


def snapshot(protect=()):
    result, materials = {}, {}
    for ob in bpy.data.objects:
        d = ob.data
        parts = {
            "transform": [list(ob.matrix_world), list(ob.matrix_parent_inverse)],
            "object": [ob.type, _plain(d), ob.hide_render, ob.hide_viewport, list(ob.color),
                       sorted(c.name_full for c in ob.users_collection),
                       {k: _plain(ob[k]) for k in ob.keys() if k != "_RNA_UI"}],
            "modifiers": [(m.name, m.type, properties(m), tree_state(getattr(m, "node_group", None)))
                          for m in ob.modifiers],
            "binding": [_plain(ob.parent), ob.parent_type, ob.parent_bone,
                        [properties(c) for c in ob.constraints], [g.name for g in ob.vertex_groups]],
            "animation": [animation(ob), animation(d)],
        }
        for m in ob.modifiers:
            if m.type == "CLOTH":
                parts["modifiers"].append((properties(m.settings),properties(m.collision_settings),
                                           m.point_cache.frame_start,m.point_cache.frame_end))
            elif m.type == "COLLISION" and ob.collision:
                parts["modifiers"].append(properties(ob.collision))
        slots = []
        for slot in ob.material_slots:
            m = slot.material
            if m and m not in materials:
                materials[m] = signature([m.name_full, properties(m), tree_state(m.node_tree),
                                          animation(m), animation(m.node_tree)])
            slots.append((slot.link, materials.get(m)))
        parts["materials"] = slots
        if ob.type == "MESH":
            parts["vertices"] = column(d.vertices, "co", 3)
            parts["topology"] = [column(d.edges, "vertices", 2, np.int32),
                                 column(d.loops, "vertex_index", 1, np.int32),
                                 column(d.polygons, "loop_start", 1, np.int32)]
            parts["materials"].append(column(d.polygons, "material_index", 1, np.int32))
            parts["shading"] = column(d.polygons, "use_smooth", 1, np.bool_)
            parts["uv"] = [(u.name, u.active_render, column(u.uv, "vector", 2)) for u in d.uv_layers]
            parts["colors"] = [(a.name, a.domain, column(a.data, "color", 4)) for a in d.color_attributes]
            if any(fnmatchcase(ob.name_full, pattern) for pattern in protect):
                parts["attributes"] = skin_attributes(d)
            if ob.vertex_groups:
                h = sha256()
                for v in d.vertices:
                    for group in v.groups:
                        h.update(f"{v.index}:{group.group}:{group.weight};".encode())
                parts["binding"].append(h.hexdigest())
            if d.shape_keys:
                parts["shape_keys"] = [(k.name, k.value, column(k.data, "co", 3))
                                       for k in d.shape_keys.key_blocks]
                parts["animation"].append(animation(d.shape_keys))
        elif ob.type == "CURVE":
            parts["curve"] = [properties(d), [(properties(s), [properties(p) for p in s.points],
                                               [properties(p) for p in s.bezier_points]) for s in d.splines]]
        elif ob.type == "CURVES":
            from character_audit import hair_data
            parts["curve"] = [sha256(a).hexdigest() for a in hair_data(d)] + [
                column(d.curve_offset_data, "value", 1, np.int32)]
        elif ob.type == "ARMATURE":
            parts["binding"].append([(b.name, b.parent.name if b.parent else None,
                                      list(b.matrix_local), b.length, b.use_deform) for b in d.bones])
            parts["pose"] = [(b.name, list(b.matrix_basis), [properties(c) for c in b.constraints])
                             for b in ob.pose.bones]
        elif ob.type in {"CAMERA", "LIGHT"}:
            parts["data"] = properties(d)
            if ob.type == "CAMERA":
                parts["focus"] = properties(d.dof)
        result[ob.name_full] = {k: signature(_plain(v)) for k, v in parts.items()}
    return result


def difference(before, after, protect):
    changed = {k: sorted(f for f in before[k].keys() | after[k].keys()
                         if before[k].get(f) != after[k].get(f)) for k in sorted(before.keys() & after.keys())}
    changed = {k: v for k, v in changed.items() if v}
    removed = sorted(before.keys() - after.keys())
    added = sorted(after.keys() - before.keys())
    violations = sorted(k for k in [*changed, *removed, *added]
                        if any(fnmatchcase(k, pattern) for pattern in protect))
    return {"added": added, "removed": removed, "changed": changed, "violations": violations}


def reopen(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    if Path(bpy.data.filepath).resolve() != path:
        raise RuntimeError(f"再オープンしたプロジェクトが一致しない: {path}")
    bpy.context.view_layer.update()


def revision(source, folder, cfg):
    protect = cfg["protect"]
    if cfg["command"] == "garment-fit":
        from base_assets import mesh
        # --body is a literal object name. Keep any additional user-specified patterns.
        body = escape(mesh(cfg["body"]).name_full)
        if body not in protect:
            protect = [*protect, body]
            cfg = dict(cfg, protect=protect)
    base = snapshot(protect)
    for pattern in protect:
        if not any(fnmatchcase(k, pattern) for k in base):
            raise ValueError(f"一致する保護対象がない: {pattern}")
    out = {"base": str(source), "base_sha256": cfg["source_hash"]}
    if cfg["command"] == "compare":
        candidate = Path(cfg["against"])
        expected = file_hash(candidate)
        reopen(candidate)
        if file_hash(candidate) != expected:
            raise FileExistsError("比較中に候補版が変更された")
    else:
        target = folder / (cfg["version"] + ".blend")
        if target.exists():
            raise FileExistsError(target)
        script = None
        if cfg["command"] == "patch":
            script = folder / cfg["script"]
            sys.path.insert(0, str(folder))
            runpy.run_path(str(script))["patch"](folder)
        else:
            from base_fit import apply
            out["applied"] = apply(cfg)
        bpy.context.view_layer.update()
        if Path(bpy.data.filepath).resolve() != source:
            raise ValueError("patch は現在のセッションのみ変更すること。独自にプロジェクトを開いたり保存したりしてはならない")
        diff = difference(base, snapshot(protect), protect)
        if diff["violations"]:
            raise FileExistsError(f"保護対象オブジェクトが変更された: {diff['violations']}")
        out["entry"] = record(folder, script, cfg)
        candidate = folder / (".pending-" + uuid.uuid4().hex + ".blend")
        bpy.context.preferences.filepaths.save_version = 0
        if "FINISHED" not in bpy.ops.wm.save_as_mainfile(
                filepath=str(candidate), compress=True, relative_remap=True, copy=True):
            raise RuntimeError("候補版の保存に失敗")
        reopen(candidate)
        if not history() or history()[-1] != out["entry"]:
            raise RuntimeError(f"再構築履歴が保存されていない: {candidate}")
    out["diff"] = difference(base, snapshot(protect), protect)
    if file_hash(source) != cfg["source_hash"]:
        raise FileExistsError("ソースプロジェクトが変更されているため、再確認すること")
    if cfg["command"] != "compare":
        if out["diff"]["violations"]:
            raise FileExistsError(f"再オープン後に保護対象オブジェクトの変化を検出したため、候補版を {candidate} に保持する: {out['diff']['violations']}")
        # Both names are on the project volume. Windows rename refuses an existing target.
        if os.name == "nt":
            candidate.rename(target)
        else:
            os.link(candidate, target)
            candidate.unlink()
        candidate = target
    out.update(blend=str(candidate), sha256=file_hash(candidate), blender=bpy.app.version_string,
               meshes=len(bpy.data.meshes), bones=sum(len(a.bones) for a in bpy.data.armatures),
               actions=len(bpy.data.actions))
    return out
