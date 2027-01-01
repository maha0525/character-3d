"""HairLab numerical API is importable outside Blender. UI loads only on registration."""
bl_info = {"name":"HairLab · 髪束デザイン","author":"Character 3D","version":(1,0,0),
           "blender":(5,2,0),"location":"View3D > Sidebar > HairLab","category":"Object"}


def register():
    from . import panel
    panel.register()


def unregister():
    from . import panel
    panel.unregister()
