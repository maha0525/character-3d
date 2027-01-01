"""Targeted interchange. Run only in the launcher's disposable Blender process."""
from fnmatch import fnmatchcase
import json
from pathlib import Path
import sys

import bpy


def configure_vrm(folder, options, selected):
    addon = Path(options["addon"])
    sys.path.insert(0, str(addon.parent))
    if "FINISHED" not in bpy.ops.preferences.addon_enable(module=addon.name):
        raise RuntimeError("VRM Add-on の有効化に失敗")
    config = json.loads((folder/options["mapping"]).read_text(encoding="utf-8-sig"))
    rigs = [o for o in selected if o.type=="ARMATURE"]
    if len(rigs)!=1:
        raise ValueError("VRM にはアーマチュアを1つ選択する必要がある")
    arm, = rigs
    ext = arm.data.vrm_addon_extension
    ext.spec_version = "1.0"
    vrm = ext.vrm1
    meta = config.get("meta",{})
    if not meta.get("name") or not meta.get("authors") or not isinstance(meta["authors"],list):
        raise ValueError("キャラクター名と実際の作者リストを指定すること")
    vrm.meta.vrm_name = meta["name"]
    vrm.meta.authors.clear()
    for author in meta["authors"]:
        if not isinstance(author,str) or not author.strip():
            raise ValueError("無効な作者名")
        vrm.meta.authors.add().value = author
    for k,v in meta.items():
        if k in ("name","authors"):
            continue
        if k not in vrm.meta.bl_rna.properties or k in ("vrm_name","rna_type"):
            raise ValueError("不明な VRM メタデータ: "+k)
        setattr(vrm.meta,k,v)
    human = vrm.humanoid.human_bones
    targets = {k.value:v.node for k,v in human.human_bone_name_to_human_bone().items()}
    names = config.get("bones",{})
    required = {"hips","spine","head"} | {s+n for s in ("left","right")
               for n in ("UpperArm","LowerArm","Hand","UpperLeg","LowerLeg","Foot")}
    if required-set(names):
        raise ValueError("必須ボーンが不足している: "+str(sorted(required-set(names))))
    if len(set(names.values()))!=len(names):
        raise ValueError("ヒューマノイドボーンのマッピングは重複不可")
    human.initial_automatic_bone_assignment = False
    for node in targets.values():
        node.bone_name = ""
    for tag,name in names.items():
        if tag not in targets or name not in arm.data.bones:
            raise ValueError("不明なボーンマッピング: "+tag+" / "+name)
        targets[tag].bone_name = name
    presets = vrm.expressions.preset.name_to_expression_dict()
    for tag,items in config.get("expressions",{}).items():
        if tag in presets:
            exp = presets[tag]
        else:
            exp = next((v for v in vrm.expressions.custom if v.custom_name==tag), None)
            if not exp:
                exp = vrm.expressions.custom.add()
                exp.custom_name = tag
        exp.morph_target_binds.clear()
        for mesh,key,weight in items:
            ob = bpy.context.scene.objects.get(mesh)
            if ob not in selected or ob.type!="MESH" or not ob.data.shape_keys or not 0<weight<=1:
                raise ValueError("無効な表情オブジェクトまたはウェイト: "+mesh)
            if ob.data.shape_keys.key_blocks.find(key)<1:
                raise ValueError("表情シェイプキーが見つからない: "+key)
            bind = exp.morph_target_binds.add()
            bind.node.mesh_object_name = mesh
            bind.index,bind.weight = key,weight
    if "springs" in config:
        ext.spring_bone1.springs.clear()
        for chain in config["springs"]:
            spring = ext.spring_bone1.springs.add()
            spring.vrm_name = chain["name"]
            parent = None
            if len(chain["bones"])<2:
                raise ValueError("スプリングボーンチェーンには始点と終点が必要")
            for name in chain["bones"]:
                bone = arm.data.bones.get(name)
                if not bone or (parent and bone.parent!=parent):
                    raise ValueError("スプリングボーンチェーンが連続していない: "+name)
                joint = spring.joints.add()
                joint.node.bone_name = name
                for k in ("hit_radius","stiffness","gravity_power","gravity_dir","drag_force"):
                    if k in chain:
                        setattr(joint,k,chain[k])
                parent = bone
    return arm,config


def inventory(objects):
    return dict(bones=sorted(b.name for o in objects if o.type=="ARMATURE" for b in o.data.bones),
                shapes=sorted(k.name for o in objects if o.type=="MESH" and o.data.shape_keys
                              for k in list(o.data.shape_keys.key_blocks)[1:]),
                sockets=sorted(o.name for o in objects if o.name.startswith("SOCKET_")),
                skinned=sum(o.type=="MESH" and o.find_armature() is not None for o in objects),
                meshes=sum(o.type=="MESH" for o in objects))


def export(folder, cfg):
    path = folder/cfg["out"]
    if path.exists():
        raise FileExistsError(path)
    target = cfg["target"]
    view = bpy.context.view_layer
    allowed = [o for o in view.objects if o.type in ("MESH","ARMATURE","EMPTY")]
    for pattern in cfg["only"]:
        if not any(fnmatchcase(o.name,pattern) for o in allowed):
            raise ValueError("一致する対象がない: "+pattern)
    selected = [o for o in allowed if (any(fnmatchcase(o.name,p) for p in cfg["only"])
                                      if cfg["only"] else o.visible_get() and not o.hide_render)]
    if not any(o.type=="MESH" for o in selected):
        raise ValueError("少なくとも1つのメッシュが必要")
    for o in selected:
        if o.type=="MESH" and o.find_armature() and o.find_armature() not in selected:
            raise ValueError("関連するアーマチュアも同時に選択すること: "+o.find_armature().name)
    config = None
    if target=="vrm":
        rig,config = configure_vrm(folder,cfg,selected)
    view.update()
    for o in view.objects:
        if o in selected:
            o.hide_set(False)
            o.hide_viewport = o.hide_select = False
    view.update()
    for o in view.objects:
        o.select_set(o in selected)
    view.objects.active = next((o for o in selected if o.type=="ARMATURE"), selected[0])
    view.update()
    if set(bpy.context.selected_objects)!=set(selected):
        raise ValueError("実際の選択状態がエクスポート要件と異なるため、コレクションの可視性を確認すること: " +
                         str([o.name for o in set(bpy.context.selected_objects)^set(selected)]))
    before = inventory(selected)
    opts = dict(filepath=str(path),check_existing=False)
    if target=="vrm":
        done = bpy.ops.export_scene.vrm(**opts, use_addon_preferences=False,
              armature_object_name=rig.name, export_only_selections=True,
              export_invisibles=False, export_try_sparse_sk=False, ignore_warning=True)
    elif target in ("unity","unreal"):
        done = bpy.ops.export_scene.fbx(**opts, use_selection=True, use_custom_props=True,
              use_mesh_modifiers=False, add_leaf_bones=False, use_armature_deform_only=False,
              axis_forward="-Z" if target=="unity" else "-Y", axis_up="Y" if target=="unity" else "Z",
              apply_scale_options="FBX_SCALE_UNITS" if target=="unity" else "FBX_SCALE_NONE",
              path_mode="COPY",embed_textures=True,bake_anim=cfg["motion"],
              bake_anim_use_all_actions=False,bake_anim_use_nla_strips=False,bake_anim_simplify_factor=0)
    else:
        done = bpy.ops.export_scene.gltf(**opts, export_format="GLB",use_selection=True,
              export_apply=False,export_extras=True,export_skins=True,export_morph=True,
              export_all_influences=True,export_yup=True,export_animations=cfg["motion"],
              export_animation_mode="SCENE",export_frame_range=True,export_try_sparse_sk=False)
    if "FINISHED" not in done or not path.is_file():
        raise RuntimeError("エクスポートに失敗: "+str(path))
    # Open a clean scene so old Actions, names and mesh datablocks cannot pass the check.
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if target=="vrm":
        addon = Path(cfg["addon"])
        if addon.name not in bpy.context.preferences.addons:
            bpy.ops.preferences.addon_enable(module=addon.name)
        done = bpy.ops.import_scene.vrm(filepath=str(path),use_addon_preferences=False,
                                        extract_textures_into_folder=False)
    elif target in ("unity","unreal"):
        done = bpy.ops.import_scene.fbx(filepath=str(path),use_image_search=False)
    else:
        done = bpy.ops.import_scene.gltf(filepath=str(path),disable_bone_shape=True)
    if "FINISHED" not in done:
        raise RuntimeError("エクスポート後の再読込に失敗: "+str(path))
    after = inventory(bpy.context.scene.objects)
    from collections import Counter
    missing = {k:list((Counter(before[k])-Counter(after[k])).elements()) for k in ("bones","shapes","sockets")}
    missing["skins"] = max(0,before["skinned"]-after["skinned"])
    missing["meshes"] = max(0,before["meshes"]-after["meshes"])
    if config:
        with path.open("rb") as f:
            f.seek(12)
            length = int.from_bytes(f.read(4),"little")
            f.seek(20)
            data = json.loads(f.read(length))
        vrm = data["extensions"]["VRMC_vrm"]
        bones = vrm["humanoid"]["humanBones"]
        expressions = {k:v for part in vrm.get("expressions",{}).values() for k,v in part.items()}
        missing["mapping"] = [k for k,v in config["bones"].items()
                              if k not in bones or data["nodes"][bones[k]["node"]]["name"]!=v]
        missing["binds"] = [k for k,v in config.get("expressions",{}).items()
                            if len(expressions.get(k,{}).get("morphTargetBinds",[]))!=len(v)]
        missing["springs"] = max(0,len(config.get("springs",[]))-
                                 len(data["extensions"].get("VRMC_springBone",{}).get("springs",[])))
    actions = [a.name for a in bpy.data.actions]
    passed = bool(after["meshes"] and not any(missing.values()) and (actions or not cfg["motion"]))
    return dict(file=str(path),target=target,readback=dict(source=before,imported=after,
                missing=missing,actions=actions,passed=passed,bytes=path.stat().st_size))
