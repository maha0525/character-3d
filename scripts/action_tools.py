"""Explicit armature-space matching, layered reusable Actions and NLA strips."""
from math import radians
import bpy
from mathutils import Vector


def _control(name, location):
    ob = bpy.data.objects.new(name,None)
    bpy.context.collection.objects.link(ob)
    ob.location = location
    ob.empty_display_type = "CUBE"
    ob.empty_display_size = .04
    return ob


def limb(rig, lower, *, angle=None, distance=None):
    """Build a two-bone chain in FK. Targets are world-space empties."""
    end = rig.pose.bones[lower]
    base = end.parent
    if not base or (base.tail-end.head).length>1e-5:
        raise ValueError("連続する2本のボーンが必要")
    if any(c.type=="IK" for c in end.constraints):
        raise ValueError("すでに IK コンストレイントが存在する")
    direction = (end.tail-base.head).normalized()
    bend = end.head-base.head
    axis = bend-direction*bend.dot(direction)
    if axis.length<1e-6:
        raise ValueError("肘または膝の初期曲げ方向を先に指定すること")
    axis.normalize()
    goal = _control(lower+" IK",rig.matrix_world@end.tail)
    pole = _control(lower+" Pole",rig.matrix_world@(end.head+axis*(distance or base.length+end.length)))
    c = end.constraints.new("IK")
    c.name = "Limb IK"
    c.influence = 0
    c.chain_count = 2
    c.use_stretch = False
    c.target,c.pole_target = goal,pole
    if angle is None:
        normal = direction.cross(axis)
        projected = normal.cross(base.vector).normalized()
        angle = base.x_axis.angle(projected)
        if base.x_axis.cross(projected).dot(base.vector)>0:
            angle = -angle
    c.pole_angle = angle
    return c


def switch(rig, lower, ik, *, frame=None):
    """Match a non-stretching chain before changing its IK influence. Report snap."""
    if frame is not None:
        bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()
    end = rig.pose.bones[lower]
    base,c = end.parent,end.constraints["Limb IK"]
    matrices = [base.matrix.copy(),end.matrix.copy()]
    if ik:
        line = (end.tail-base.head).normalized()
        offset = end.head-base.head
        normal = offset-line*line.dot(offset)
        if normal.length<1e-6:
            raise ValueError("直線状のボーンチェーンではポール方向を決定できない")
        c.target.matrix_world.translation = rig.matrix_world @ end.tail
        c.pole_target.matrix_world.translation = rig.matrix_world @ (end.head+normal.normalized()*(base.length+end.length))
        c.influence = 1
    else:
        c.influence = 0
        for bone,m in zip((base,end),matrices):
            bpy.context.view_layer.update()
            bone.matrix = m
    bpy.context.view_layer.update()
    if frame is not None:
        c.keyframe_insert("influence",frame=frame)
        if ik:
            for o in (c.target,c.pole_target):
                o.keyframe_insert("location",frame=frame)
        else:
            for bone in (base,end):
                bone.keyframe_insert("location",frame=frame)
                mode = bone.rotation_mode
                path = {"QUATERNION":"rotation_quaternion","AXIS_ANGLE":"rotation_axis_angle"}.get(mode,"rotation_euler")
                bone.keyframe_insert(path,frame=frame)
    return dict(snap=max((b.matrix.translation-m.translation).length for b,m in zip((base,end),matrices)),
                tail_snap=(end.tail-(matrices[1]@Vector((0,end.length,0)))).length)


def twist(rig, driver, helper, share=.5):
    """Distribute local Y twist onto an independent, rest-aligned helper."""
    bone = rig.pose.bones[helper]
    src = rig.pose.bones[driver]
    if not 0<=share<=1 or driver==helper or src in bone.parent_recursive or bone in src.parent_recursive:
        raise ValueError("補助ボーンは二重回転を避けるため駆動チェーンから独立させること")
    bone.rotation_mode = "XYZ"
    d = bone.driver_add("rotation_euler",1).driver
    var = d.variables.new()
    var.type,var.name = "TRANSFORMS","axial"
    t = var.targets[0]
    t.id,t.bone_target = rig,driver
    t.transform_space,t.transform_type,t.rotation_mode = "LOCAL_SPACE","ROT_Y","SWING_TWIST_Y"
    d.type,d.expression = "SCRIPTED",f"axial*{float(share)}"
    return bone


def clip(owner, name, channels, *, start=1, repeat=1., blend="REPLACE", influence=1.,
         interpolation="BEZIER", extrapolation="NOTHING"):
    """channels[(RNA path, component)] = [(frame, value), ...]. Negative component for scalar."""
    if not channels or repeat<=0 or not 0<=influence<=1:
        raise ValueError("カーブが不足しているか、ブレンドパラメータが無効")
    ad = owner.animation_data_create()
    if ad.action:
        raise ValueError("アクティブな Action が NLA を上書きするため、元のアクションのトラック配置を先に決めること")
    action = bpy.data.actions.new(name)
    slot = action.slots.new(id_type=owner.id_type,name=owner.name)
    layer = action.layers.new(name)
    strip = layer.strips.new(type="KEYFRAME")
    bag = strip.channelbag(slot,ensure=True)
    for (path,index),points in channels.items():
        value = owner.path_resolve(path)
        if index>=0:
            value[index]
        if len(points)<2 or any(b[0]<=a[0] for a,b in zip(points,points[1:])):
            raise ValueError("各カーブには少なくとも2フレームが必要で、時間は昇順であること")
        curve = bag.fcurves.new(path,index=max(index,0))
        for f,v in points:
            key = curve.keyframe_points.insert(f,v,options={"FAST"})
            key.interpolation = interpolation
            key.handle_left_type = key.handle_right_type = "AUTO_CLAMPED"
        curve.update()
    track = ad.nla_tracks.new()
    track.name = name
    take = track.strips.new(name,int(start),action)
    take.action_slot = slot
    take.repeat = repeat
    take.blend_type,take.extrapolation = blend,extrapolation
    if influence!=1:
        take.use_animated_influence = True
        take.influence = influence
    return take


def presenter(rig, *, chest, head, start, period, nod_at, repeat=1, amplitude=1.5, nod=6.):
    """Two non-destructive additive layers, on explicitly chosen Euler X controls."""
    if period<8 or head==chest:
        raise ValueError("独立した2つの制御ボーンと有効な周期を指定すること")
    def channel(name):
        bone = rig.pose.bones[name]
        if bone.rotation_mode in ("QUATERNION","AXIS_ANGLE"):
            raise ValueError("オイラー角の制御ボーンが必要。リギング段階で回転モードを明示すること")
        return bone.path_from_id("rotation_euler"),0
    body,neck = channel(chest),channel(head)
    a = radians(amplitude)
    breath = [(0,0),(1,0),(period*.4,a),(period*.8,0),(period,0)]
    tilt = [(0,0),(period*.12,radians(nod)),(period*.26,-a*.4),(period*.38,0)]
    return (clip(rig,"Breathing",{body:breath},start=start,repeat=repeat,blend="ADD"),
            clip(rig,"Nod",{neck:tilt},start=nod_at,blend="ADD"))


def bake_fk(rig, names, first, last):
    """Return local visual transforms for clip() on a matching, unconstrained export rig."""
    if first>=last:
        raise ValueError("複数フレームのモーションが必要")
    channels,prev = {},{}
    for frame in range(first,last+1):
        bpy.context.scene.frame_set(frame)
        for name in names:
            b = rig.pose.bones[name]
            m = rig.convert_space(pose_bone=b,matrix=b.matrix,from_space="POSE",to_space="LOCAL")
            pos,q,scale = m.decompose()
            if name in prev and prev[name].dot(q)<0:
                q.negate()
            prev[name] = q
            for path,vals in (("location",pos),("rotation_quaternion",q),("scale",scale)):
                for i,v in enumerate(vals):
                    channels.setdefault((b.path_from_id(path),i),[]).append((frame,v))
    return channels
