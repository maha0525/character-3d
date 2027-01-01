"""Run from the repository with python -B tests/test_hairlab.py. No Blender or project data."""
from pathlib import Path
from importlib.util import find_spec
from io import BytesIO
import json
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from hairlab.engine import Design,document,merge
from hairlab.geometry import arc,interp


def custom(locks,**options):
    return document(dict(recipe={"style":"custom"},locks=locks,**options))


@unittest.skipUnless(find_spec("PIL") and find_spec("scipy"),"原画認識には Pillow と SciPy が必要")
class HairReadingTests(unittest.TestCase):
    @staticmethod
    def drawing(over):
        from PIL import Image
        from hairlab.tracing import analyze
        y,x=np.mgrid[-190:191,-190:191]
        a,b=x-.58*y,x+.58*y
        image=np.full(x.shape,83,dtype=np.uint8)
        for i,(p,q) in enumerate(((a,b),(b,a))):
            image[(abs(p)<1.5)&((abs(q)>7)|(over is None)|(over==i))]=16
        f=BytesIO()
        Image.fromarray(image).save(f,"PNG")
        return analyze(f,dict(part_px=[190,5],section=[40,100,340],spacing_px=32,
                            selection={"liner_start":1.1}))

    def test_detected_order_survives_styling_and_hiding_details(self):
        from hairlab.bundles import compile_flow,check_order,direction_checks
        for i,k in enumerate(("S01","S02")):
            with self.subTest(over=k):
                drawing=self.drawing(i)
                self.assertEqual(drawing["crossings"][0]["over"],k)
                flow=compile_flow(drawing)
                spec=document(dict(recipe=dict(style="layered_bob",layers=2,count=9,wisps=0,
                               layered={"back_pairs":0},dress={"flow":flow})))
                model=Design(spec)
                model.require_valid()
                row,=model.layer_checks
                self.assertEqual((row["nearest"],row["primary"]),(k,k))
                self.assertGreater(row["separation_mm"],0.)
                self.assertEqual(direction_checks(model)[k]["reversed_or_flat"],0)
                # A stray third lock closer to the camera invalidates the
                # claimed order even if both measured locks stayed put.
                point=model.locks["G."+k+".a1"]
                point.points[:]=model.locks["G."+k].points+[0,80,0]
                model.definitions[point.key]["bundle"]="other"
                self.assertFalse(check_order(model)[0]["satisfied"])
                # A straight core must be detectable even with the original
                # decorative strands still following their measured paths.
                model.locks["G."+k].points[:,0]=0
                self.assertGreater(direction_checks(model)[k]["reversed_or_flat"],0)

    def test_visible_x_has_no_depth_evidence(self):
        from hairlab.bundles import compile_flow
        drawing=self.drawing(None)
        self.assertEqual(len(drawing["bundles"]),2)
        self.assertIsNone(drawing["crossings"][0]["over"])
        self.assertEqual(compile_flow(drawing)["order"],[])
        flank=dict(drawing,view="rear-three")
        result=compile_flow(drawing,flank)
        self.assertEqual(result["bands"]["F.S01"]["yaw"],42)
        self.assertEqual(result["bands"]["M.S01"]["yaw"],-42)

    def test_paired_contours_detect_occlusion_beyond_the_local_window(self):
        from PIL import Image
        from hairlab.tracing import analyze
        from hairlab.bundles import compile_flow
        y,x=np.mgrid[-200:201,-200:201]
        u,v=x-.60*y,x+.60*y
        guides={k:dict(via_px=[[200+sign*96,40],[200,200],[200-sign*96,360]],
                       width_px=22,kind="veil") for k,sign in [("a",-1),("b",1)]}
        for selected in (0,1,None):
            raster=np.full(x.shape,100,dtype=np.uint8)
            for j,(p,q) in enumerate(((u,v),(v,u))):
                raster[(abs(abs(p)-13)<1.4)&((abs(q)>17)|(selected==j)|(selected is None))]=10
            f=BytesIO()
            Image.fromarray(raster).save(f,"PNG")
            data=analyze(f,dict(part_px=[200,6],seeds=dict(a=[99,53],b=[301,53]),ribbons=guides))
            hit,=data["crossings"]
            self.assertEqual(len(hit["contacts"]),4)
            self.assertEqual(hit["over"],None if selected is None else "ab"[selected])
            flow=compile_flow(data)
            self.assertAlmostEqual(np.median(flow["bands"]["a"]["widths"])*395,22,delta=3.)

    def test_paper_gap_cannot_be_selected_as_a_blue_lock(self):
        from PIL import Image
        from hairlab.tracing import analyze
        raster=np.full((305,224),255,dtype=np.uint8)
        raster[:,74:98]=55
        raster[:,112:130]=72
        f=BytesIO()
        Image.fromarray(raster).save(f,"PNG")
        guide=dict(part_px=[86,6],seeds={"side":[75,75]},lineart=True,
                   ribbons={"side":dict(via_px=[[86,30],[104,154],[86,272]],width_px=22,kind="under")})
        data=analyze(f,guide)
        self.assertTrue(data["_outline"])
        self.assertTrue(all(74<x<98 for x,y in data["tracks"]["side"]["points"]))


class HairDesignTests(unittest.TestCase):
    def test_cut_is_shared_between_combing_and_crossing(self):
        spec=document(dict(recipe=dict(style="layered_bob",count=9,layers=2,stations=68,
            dress=dict(cuts_mm={"A.R":194.5},turn_start=.56))))
        model=Design(spec)
        self.assertAlmostEqual(-model.cuts["A.R"].points[-1,2],194.5)
        self.assertEqual(model.summary()["max_length_error_mm"],0.)
        for key,strip in model.cuts.items():
            np.testing.assert_array_equal(strip.points[:,:2],0.)
            np.testing.assert_array_equal(strip.profile[:,3],0.)
            for state in (model.straight,model.locks):
                np.testing.assert_array_equal(state[key].profile[:,:3],strip.profile[:,:3])
                np.testing.assert_allclose(np.linalg.norm(np.diff(state[key].points,axis=0),axis=1),
                                           -np.diff(strip.points[:,2]),atol=1e-9)
        with self.assertRaisesRegex(ValueError,"有効化されていない"):
            Design(merge(spec,{"recipe":{"dress":{"cuts_mm":{"missing":150}}}}))

    def test_order_is_measured_after_bending(self):
        rule=dict(over="R",under="L",view="front",start=.5,gap_mm=.8)
        locks={k:dict(points=[[sign*12,0,10],[-sign*3,0,-20]],axis=[1,0,0],
                      profile=[[0,1,1,1,0],[.75,1,1,1,-13],[1,0,0,0,0]])
               for k,sign in [("R",1),("L",-1)]}
        def pair(**opts):
            return Design(document(dict(recipe=dict(style="custom",
                          dress={"crossings":[rule],**opts}),locks=locks)))
        model=pair()
        model.require_valid()
        self.assertGreater(model.straight["R"].points[-1,0],0)
        self.assertLess(model.locks["R"].points[-1,0],0)
        self.assertGreaterEqual(model.crossings[0]["measured_mm"],.8)
        self.assertNotIn("crossings",model.stage_summary("straight"))
        locks["L"]["group"]="inner"
        stacked=pair(crossings=[dict(over="R",under_group="inner",view="front",start=.5,gap_mm=.8)])
        stacked.require_valid()
        np.testing.assert_allclose(stacked.locks["R"].points,model.locks["R"].points)
        flat=pair(crossings=[{**rule,"limit_mm":0.}])
        self.assertLess(flat.crossings[0]["measured_mm"],0)
        missing=pair(cuts_mm={"R":3,"L":3})
        self.assertIsNone(missing.crossings[0]["measured_mm"])
        for failed in (flat,missing):
            with self.assertRaisesRegex(ValueError,"満たしていない"):
                failed.require_valid()

    def test_profile_detects_a_blocked_side_view(self):
        spec=custom({"side":{"points":[[85,-110,23],[85,-110,-23]],"axis":[1,0,0]}},
                    head=dict(center=[0,0,0],radii=[95,104,115],
                              eyes={"iris":{"center":[47,-103,0],"radii":[16,18]}}),
                    limits={"eyes_clear":True,"min_profile_mm":6})
        front=Design(spec)
        self.assertEqual(front.summary()["eye_hits"],[])
        self.assertEqual(front.issues[0]["kind"],"min_profile_mm")
        moved=Design(merge(spec,{"locks":{"side":{"offset":[[0,0,24,0],[1,0,24,0]]}}}))
        moved.require_valid()
        np.testing.assert_array_equal(front.locks["side"].points[:,[0,2]],
                                      moved.locks["side"].points[:,[0,2]])

    def test_root_inset_applies_only_to_first_section(self):
        spec=custom({"main":{"points":[[0,0,10],[0,0,70]]},
                     "child":{"parent":"main","at":.4,"root_across":.86}})
        a=Design(spec).locks["child"]
        b=Design(merge(spec,{"locks":{"child":{"root_inset":.3}}})).locks["child"]
        np.testing.assert_allclose(b.points[0,:2],.7*a.points[0,:2])
        np.testing.assert_array_equal(a.points[20:],b.points[20:])

    def test_parted_bob_controls_are_independent(self):
        base=document(dict(recipe=dict(style="layered_bob",count=9,stations=68,nape=6,
                                       layered=dict(cheek_tiers=2,cross_mm=12,tuft_height_mm=47))))
        original=Design(base)
        edited=Design(merge(base,{"recipe":{"layered":{"cross_mm":19,"cheek_tiers":3}}}))
        self.assertIn("C.R3",edited.locks)
        self.assertNotIn("C.R3",original.locks)
        for key in ("F01","U1.02","D.R1","N03","W01"):
            np.testing.assert_array_equal(original.locks[key].points,edited.locks[key].points)
        self.assertAlmostEqual(edited.locks["A.R"].points[-1,0]-original.locks["A.R"].points[-1,0],-7)
        self.assertAlmostEqual(edited.locks["A.L"].points[-1,0]-original.locks["A.L"].points[-1,0],7)
        self.assertTrue(all(m["tip_radius_mm"]==0 for m in edited.metrics.values()))

    def test_layered_head_translation(self):
        base=document(dict(recipe=dict(style="layered_bob",count=6,stations=50,
                                       wisps=0,accents=0,layered=dict(cheek_tiers=1))))
        delta=[31.,-40.,1560.]
        a=Design(base)
        b=Design(merge(base,{"head":{"center":delta}}))
        for k in a.locks:
            np.testing.assert_allclose(a.locks[k].points+delta,b.locks[k].points,atol=1e-7)
        with self.assertRaisesRegex(ValueError,"染色"):
            Design(merge(base,{"recipe":{"finish":{"tip_end":.6,"tip_start":0.}}}))

    def test_stable_branch_and_mirror(self):
        source = json.loads((ROOT/"examples"/"hairlab"/"fork.json").read_text(encoding="utf8"))
        for stations in (48,100):
            model = Design(document(merge(source,{"locks":{"curl.L":{"stations":stations}}})))
            model.require_valid()
            left,right = [model.locks["curl."+side] for side in ("L","R")]
            np.testing.assert_allclose(left.points*[-1,1,1],right.points)
            np.testing.assert_allclose(left.profile[:,0],right.profile[:,1])
            child = model.locks["tip.L"]
            expected = interp(np.array([.48]),np.column_stack((arc(left.points),left.strip([.22])[:,0])),False)
            np.testing.assert_allclose(expected[0],child.points[0])
            np.testing.assert_allclose(child.points*[-1,1,1],model.locks["tip.R"].points)
            self.assertTrue(np.all(child.profile[-1,:3]==0))

    def test_coherent_projected_smoothing(self):
        s=np.linspace(0,1,27)
        center=np.column_stack((s*8,2*np.sin(np.pi*s)+.65*abs(s-.5),-s*30))
        center[13,1]+=.8
        fibers=center[None]+np.array([[-1,.1,0],[0,0,0],[1,-.1,0]])[:,None]
        op=dict(lock="B",knots=[3,23],limit_mm=1.,preserve="front",length=True)
        d=Design(custom({},binding={"id":"B"},solves=[op]),fibers)
        y=d.locks["B"].fibers
        np.testing.assert_allclose(y[:,:,[0,2]],fibers[:,:,[0,2]],atol=1e-12)
        np.testing.assert_allclose(y[:,[0,3,4,22,23,-1]],fibers[:,[0,3,4,22,23,-1]])
        np.testing.assert_allclose(np.diff(y,axis=0),np.diff(fibers,axis=0),atol=1e-12)
        report=d.solves[0]
        a,b=report["mean_length_mm"]
        self.assertAlmostEqual(a,b,places=6)
        self.assertLessEqual(report["max_move_mm"],1.00001)
        self.assertLess(report["after"]["3d"]["worst"],report["before"]["3d"]["worst"])

    def test_cover_and_conflict(self):
        a=dict(front=[[0,0,80],[1,0,-20]], depth=[[0,-122],[1,-122]])
        b=dict(a, depth=[[0,-120],[1,-120]])
        rule=dict(lock="L",other="R",kind="cover",range=[.25,.83],mm=1,adjust=True,preserve="front")
        spec=custom({"L":a,"R":b},rules=[rule])
        d=Design(spec)
        d.require_valid()
        np.testing.assert_allclose(d.locks["L"].points[:,0],0)
        failed=Design(merge(spec,{"rules":[dict(rule,limit_mm=.01)]}))
        self.assertFalse(failed.summary()["passed"])
        with self.assertRaises(ValueError):
            failed.require_valid()

    def test_conflicting_orthographic_views(self):
        design=custom({"P":{"points":[[0,1,2],[3,4,5]],
                         "project":{"front":[[0,0,2],[1,3,5]],"side":[[0,1,8],[1,4,5]]}}})
        with self.assertRaisesRegex(ValueError,"Z"):
            Design(design)

    def test_tip_and_acyclic_references(self):
        with self.assertRaises(ValueError):
            Design(custom({"one":{"parent":"two"},"two":{"mirror":"one"}}))
        d=Design(custom({"a":{"points":[[10,0,0],[10,0,20]],"tip":"flat",
                                     "profile":[[0,4,6,2,0],[1,2,3,1,0]]}},
                        limits={"max_tip_radius_mm":1}))
        self.assertEqual(d.issues[0]["actual"],3.)

    def test_branch_cannot_silently_disconnect(self):
        spec=custom({"base":{"points":[[0,0,0],[0,0,20]]},
                     "tip":{"parent":"base","bend":[[0,10,0],[1,0,0]]}})
        with self.assertRaises(ValueError):
            Design(spec)


if __name__=="__main__":
    unittest.main()
