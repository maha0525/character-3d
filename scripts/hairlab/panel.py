"""Blender sidebar editing the embedded recipe. No external processes or network."""
import json
import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty,
                       PointerProperty, StringProperty)
from .engine import Design
from .mesh import generate
from .geometry import arc
from .binding import paths


def state(ctx):
    sc = ctx.scene
    if "HairLab.document" not in sc:
        raise ValueError("HairLab が生成したプロジェクトを開くこと")
    doc = bpy.data.texts.get(sc["HairLab.document"])
    root = sc.collection.children.get(sc.get("HairLab.collection",""))
    if not doc or not root:
        raise ValueError("現在のシーンに再構築可能なパラメトリックヘアがない")
    return doc,root,json.loads(doc.as_string())


def rebuild(ctx,doc,root,spec,previous=None):
    design = Design(spec)
    design.require_valid()
    sc = ctx.scene
    only = json.loads(sc["HairLab.only"])
    if only and not set(only)<=set(design.locks):
        raise ValueError("修正後のデザインに出力対象の一部の髪束が欠けている")
    reuse={}
    if previous is not None and previous.cfg==design.cfg:
        changed=set(design.changes_from(previous))
        for obj in root.all_objects:
            k=obj.get("hair_id")
            if k in design.locks and k not in changed:
                reuse.setdefault(k,[]).append(obj)
    new,items = generate(design,sc["HairLab.mode"],only,sc,reuse)
    if design.cfg["mounts"]:
        from .output import fit_mounts
        fit_mounts(sc,design)
    sc.collection.children.unlink(root)
    sc["HairLab.collection"]=new.name
    sc["HairLab.local_edits"]=sc.get("HairLab.local_edits",0)+1
    doc.from_string(json.dumps(spec,ensure_ascii=False,indent=2))
    ctx.view_layer.update()
    current = next((o for o in items if o.get("hair_id")==sc.hairlab.key),None)
    if current:
        current.select_set(True)
        ctx.view_layer.objects.active=current
    return design


class HairSettings(bpy.types.PropertyGroup):
    key: StringProperty(name="髪束 ID")
    width: FloatProperty(name="幅倍率",default=1,min=.01,max=20)
    depth: FloatProperty(name="厚み倍率",default=1,min=.01,max=20)
    roll: FloatProperty(name="ねじれ °",min=-360,max=360)
    shift: FloatVectorProperty(name="毛先オフセット mm",size=3,subtype="XYZ",precision=2)
    limit: FloatProperty(name="最大移動 mm",min=.01,max=100,default=1)
    start: FloatProperty(name="始点",min=0,max=1,default=0)
    end: FloatProperty(name="終点",min=0,max=1,default=1)
    keep: BoolProperty(name="平均長を維持",default=True)
    view: EnumProperty(name="固定ビュー",items=[("front","正面",""),("side","側面",""),("top","上面","")])
    status: StringProperty()


class HAIRLAB_OT_action(bpy.types.Operator):
    bl_idname="hairlab.action"
    bl_label="HairLab"
    bl_options={"REGISTER","UNDO"}
    mode: StringProperty()

    def execute(self,ctx):
        opts = ctx.scene.hairlab
        try:
            doc,root,spec=state(ctx)
            key=opts.key
            if self.mode=="read":
                obj=ctx.active_object
                if obj and obj.name in root.all_objects and obj.get("hair_id"):
                    key=obj["hair_id"]
                if not key:
                    raise ValueError("髪束を選択するか ID を入力すること")
                opts.key=key
            if self.mode=="rebuild":
                result=rebuild(ctx,doc,root,spec)
                opts.status=f"{len(result.locks)} 束を再構築した"
                return {"FINISHED"}
            if not key or not any(o.get("hair_id")==key for o in root.all_objects):
                raise ValueError(f"髪束が見つからない: {key}")
            if self.mode in ("solo","show"):
                for ob in root.all_objects:
                    if ob.get("hair_part")!="guide":
                        ob.hide_set(self.mode=="solo" and ob["hair_id"]!=key)
                return {"FINISHED"}
            guide=next(o for o in root.all_objects if o["hair_id"]==key and o["hair_part"]=="guide")
            if self.mode=="guide":
                guide.hide_viewport=False
                ctx.view_layer.update()
                for ob in ctx.selected_objects:
                    ob.select_set(False)
                guide.select_set(True)
                ctx.view_layer.objects.active=guide
                if ctx.space_data and ctx.space_data.type=="VIEW_3D":
                    ctx.space_data.overlay.show_overlays=True
                opts.status="ガイドラインを編集し、オブジェクトモードに戻って読み込むこと"
                return {"FINISHED"}
            if self.mode=="read":
                design=Design(spec)
                item=design.definitions[key]
                opts.width=item.get("width_scale",1.)
                opts.depth=item.get("thickness_scale",1.)
                opts.roll=item.get("roll_deg",0.)
                opts.shift=item.get("tip_offset_mm",[0,0,0])
                data=design.metrics[key]
            else:
                previous=Design(json.loads(doc.as_string()))
                if self.mode=="edit":
                    item=spec["locks"].setdefault(key,{})
                    item.update(width_scale=opts.width,thickness_scale=opts.depth,roll_deg=opts.roll,
                                tip_offset_mm=list(opts.shift))
                elif self.mode=="solve":
                    spec["solves"].append(dict(lock=key,range=[opts.start,opts.end],
                                              preserve=opts.view,length=opts.keep,limit_mm=opts.limit))
                elif self.mode=="capture":
                    current=previous.locks[key]
                    rows=paths(guide)[0]
                    if len(rows)<8:
                        raise ValueError("ガイドラインには8点以上が必要")
                    import numpy as np
                    profile=np.column_stack((arc(current.points),current.profile))
                    spec["locks"][key]=dict(group=current.group,points=rows.tolist(),
                        stations=len(rows),axis=current.axis.tolist(),profile=profile.tolist(),
                        tip="point" if current.profile[-1,0]==0 else "flat")
                    spec["solves"]=[op for op in spec["solves"] if op["lock"]!=key]
                else:
                    raise ValueError("未知の操作")
                result=rebuild(ctx,doc,root,spec,previous)
                data=result.metrics[key]
            opts.status=f"{key}   {data['length_mm']:.1f} mm   最大折れ角 {data['peak_deg']['3d']['worst']:.1f}°"
        except Exception as e:
            self.report({"ERROR"},str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


class HAIRLAB_PT_panel(bpy.types.Panel):
    bl_label="髪束デザイン"
    bl_idname="HAIRLAB_PT_panel"
    bl_space_type="VIEW_3D"
    bl_region_type="UI"
    bl_category="HairLab"

    def draw(self,ctx):
        sc=ctx.scene
        ui=self.layout
        opts=sc.hairlab
        if "HairLab.collection" not in sc or sc.get("HairLab.bound"):
            ui.label(text="レシピから生成したヘアを開くこと")
            return
        if ctx.mode!="OBJECT":
            ui.label(text="オブジェクトモードに戻って変更を適用すること")
            return
        def button(row,title,cmd):
            row.operator("hairlab.action",text=title).mode=cmd
        ui.prop(opts,"key")
        button(ui,"選択髪束を読み込み","read")
        row=ui.row(align=True)
        button(row,"単独表示","solo")
        button(row,"すべて表示","show")
        ui.separator()
        for key in ("width","depth","roll","shift"):
            ui.prop(opts,key)
        button(ui,"形状を更新","edit")
        ui.separator()
        row=ui.row(align=True)
        button(row,"ガイドラインを選択","guide")
        button(row,"独立パスへ変換","capture")
        ui.separator()
        ui.prop(opts,"view")
        row=ui.row(align=True)
        row.prop(opts,"start")
        row.prop(opts,"end")
        ui.prop(opts,"limit")
        ui.prop(opts,"keep")
        button(ui,"局所スムージングを実行","solve")
        if opts.status:
            ui.label(text=opts.status)
        ui.separator()
        button(ui,"埋め込み JSON から再構築","rebuild")


classes=(HairSettings,HAIRLAB_OT_action,HAIRLAB_PT_panel)


def register():
    if hasattr(bpy.types.Scene,"hairlab"):
        return
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.hairlab=PointerProperty(type=HairSettings)


def unregister():
    if hasattr(bpy.types.Scene,"hairlab"):
        del bpy.types.Scene.hairlab
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
