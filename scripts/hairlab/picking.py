"""Probe the same projections used by the background previews."""
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from .geometry import arc,interp
from .binding import units,world,get,target,head_geometry


def surfaces(model,items,mode):
    # Separate trees provide all locks along a ray without a fragile depth epsilon.
    trees={}
    if model.spec.get("context"):
        name=model.spec["context"]["object"]
        _,tree=head_geometry(target(name,("MESH",)))
        trees[None]=(tree,None,None)
    for ob in items:
        if ob.type!="MESH":
            continue
        k=ob["hair_id"]
        mesh=ob.data
        p=world(ob,get(mesh.vertices,"co"))
        mesh.calc_loop_triangles()
        tri=np.array([t.vertices[:] for t in mesh.loop_triangles])
        tree=BVHTree.FromPolygons(p.tolist(),tri.tolist(),all_triangles=True)
        count=5 if mode=="cards" else model.cfg["sides"]
        s=arc(model.locks[k].points)
        trees[k]=(tree,p[tri],s[tri//count])
    return trees


def probe(scene,model,items,job,aim):
    trees=surfaces(model,items,job["mode"])
    center=np.array(scene["HairLab.center"])
    span=scene["HairLab.span"]
    size=job["size"]
    answer=[]
    for view in job["views"]:
        aim(scene,view)
        bpy.context.view_layer.update()
        right,up,back=np.array(scene.camera.matrix_world)[:3,:3].T
        pixel=job["pixel"]
        if not pixel:
            p=model.locks[job["lock"]].points
            pt=interp(np.array([job["at"]]),np.column_stack((arc(p),p)),False)[0]
            pixel=np.floor(((pt-center)@np.stack((right,-up)).T/span+.5)*size).astype(int).tolist()
        u,v=(np.array(pixel)+.5)/size-.5
        origin=center+(u*right-v*up+2.8*back)*span
        hits=[]
        for key,(tree,tris,params) in trees.items():
            point,_,face,dist=tree.ray_cast(origin,-back)
            if point is None:
                continue
            q=np.array(point)
            hit=dict(lock=key,part="hair" if key else "head",world_mm=q.round(4).tolist(),
                     distance_mm=round(float(dist),5))
            if key:
                a,b,c=tris[face]
                bc=np.linalg.lstsq(np.column_stack((b-a,c-a)),q-a,rcond=None)[0]
                s=float(params[face]@np.r_[1-bc.sum(),bc])
                hit.update(at=round(s,6),nearest_knot=int(abs(arc(model.locks[key].points)-s).argmin()))
            hits.append(hit)
        hits.sort(key=lambda h:h["distance_mm"])
        answer.append(dict(view=view,pixel=pixel,first=hits[0] if hits else None,layers=hits))
    return dict(views=answer,size=size,scope="各ソリッド・髪板および頭部モデルの最初の交点。細毛・目の付属物・マテリアル透明度は未サンプリング。")
