"""Background Blender entry. The job is JSON on stdin, not part of the command line."""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def run():
    from hairlab import binding
    job = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    if job["action"]=="read-document":
        import bpy
        sc=bpy.context.scene
        if "HairLab.document" not in sc:
            raise ValueError("現在のシーンに HairLab ドキュメントがない")
        doc=bpy.data.texts.get(sc["HairLab.document"])
        if not doc:
            raise ValueError("埋め込みドキュメントが見つからない")
        return dict(revision=sc["HairLab.revision"],design=sc.get("HairLab.design"),
                    spec=json.loads(doc.as_string()))
    if job["action"] in {"create","analyze-head","bind"}:
        info = binding.analyze(job) if job.get("head") else {}
        if job["action"]=="bind":
            info.update(binding.capture(job))
        return info
    from hairlab.output import deliver
    return deliver(job)


try:
    answer = run()
except Exception as exc:
    import traceback
    traceback.print_exc()
    answer = dict(failure=type(exc).__name__,message=str(exc))
print("HAIRLAB: "+json.dumps(answer,ensure_ascii=True,allow_nan=False),flush=True)
