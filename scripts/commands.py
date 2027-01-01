"""CLI discovery is built from the argparse definitions, without opening Blender."""
import json
import sys

S, N, I, O, A, B = "string", "number", "integer", "object", "array", "boolean"
status = {1:"execution", 2:"input", 3:"not_found", 4:"conflict", 5:"dependency", 130:"interrupted"}
scene = dict(blend=S, blender=S, sha256=S, meshes=I, bones=I, actions=I)
changes = dict(base=S, base_sha256=S, diff={"added":[S], "removed":[S],
                                           "changed":O, "violations":[S]})
COMMANDS = {
    "hair": ("パラメトリック髪の設計・ソルブ・事前検証・バージョン管理と Blender 出力", "project",
             dict(action=S, design=S, revision=I, result=O)),
    "tools": ("設定ファイルと実行ファイルのパスを確認", "read", dict(root=S, config=S, python=S, tools=O, available=O, setup=S)),
    "budget": ("アクティブ文書のサイズ予算をチェック", "read", {}),
    "capabilities": ("コマンド一覧と JSON コントラクトを照会", "read", dict(version=I, commands=O, errors=O)),
    "init": ("独立プロジェクトディレクトリと TODO を初期化", "create", dict(project=S, script=S, todo=S)),
    "guide-index": ("ガイド PDF または book.json の索引を作成", "create",
                    dict(index=S, pages=I, figures=I, sha256=S, mode=S, needs_visual=[I])),
    "guide-find": ("キーワード・ページ番号・図番号でガイドを検索", "read",
                   dict(source=S, sha256=S, edition=S, mode=S, needs_visual=[I], total=I,
                        hits=[dict(page=I, id=S, title=S, excerpt=S, figures=[O], **{"url?":S})])),
    "reference": ("動画から参考フレームを抽出", "create", dict(images=[S])),
    "overlay": ("固定原画カーブを同アングルモデル画像に重ね、必要に応じて実測エッジを比較", "create",
                dict(overlay=S, image=S, source=S, guide_sha256=S, image_sha256=S,
                     size=[I], registration=O, curves=O, marks=O, scope=S)),
    "build": ("プロジェクトソースから新規プロジェクトを構築", "create", dict(**scene, script=S, refs=[S], **{"hairmesh?": O})),
    "preview": ("プロジェクトを再オープンし、レンダー・グレーモデル・実トポロジ・診断画像を出力", "create", dict(**scene, previews=[S], heights=[I], box="array|null",
                                                  style=S, diagnostic=O, shots=[S], size=I,
                                                  only=[S], hide=[S],
                                                  **{"sheet?":S, "columns?":A, "rows?":[[S]], "row_roles?":[S],
                                                     "baseline?":dict(record=S, blend=S, previews=[S])})),
    "animate": ("無音アニメーションをレンダリング", "create", dict(**scene, movie=S, fps=N, frames=I)),
    "presenter": ("確定版音声または調整済みモーションから再利用可能な透過出演カットをレンダリング", "create",
                  dict(scene=S, engine=S, manifest=S, pattern=S, fps=I, frames=I, start=N,
                       duration=N, spans=[O], indices=[I], rendered=I, reused=I, timing=O)),
    "deliver": ("完成ファイルを単体コピーして納品", "create", dict(source=S, copy=S)),
    "inspect": ("保存済みプロジェクトのパーツ・マテリアル・リソースを確認", "read",
                dict(**scene, objects=[dict(name=S,type=S)], images=[dict(state=S)], frame=I,
                     history=[O], camera="string|null", scope=S)),
    "probe": ("プレビューのピクセルから各層表面を特定し、三角面頂点と重心ウェイトを返す", "read",
              dict(**scene, hits=[dict(object=S,instance=I,face=I,triangle=I,
                                       triangle_vertices=[I],barycentric=[N],world=[N],distance=N,
                                       uv=O, textures=[O],material="string|null",alpha_hint="number|null")],
                   resolution=[I], pixel=[I], origin=[N], direction=[N], skipped=[S],
                   shot=S, frame=I, box="array|null", scope=S)),
    "check-uv": ("評価済み三角形の UV 座標を検査", "read",
                 dict(**scene, objects=[dict(name=S,type=S, materials=[O], **{"layers?":[
                     dict(name=S,measured=I,nonfinite=O,degenerate_uv=O,outside=O,cross_tile=O,
                          stretched=O,max_ratio="number|null",render=B)]})], frame=I,
                      tiles=[I], stretch=N, metric=S, scope=S, checked=I, **{"atlases?":[O]})),
    "check-mesh": ("局所エッジフロー・面連結性・ウェイト・リソース予算を検査", "read",
                   dict(**scene, objects=[dict(name=S, issues=O, **{"face_islands?":dict(count=I, examples=[I])})],
                        totals=O, exceeded=O, frame=I, passed=B, **{"profile?":O})),
    "check-motion": ("フレームごとにルート移動・ループ継ぎ目・接地点・表面交差を検査", "read",
                     dict(**scene, samples=I, loop=O, root=O, contacts=[O], intersections=[O], tracks=[O], passed=B)),
    "export": ("新規ファイルをエクスポートして構造を再読込検証", "create", dict(**scene, file=S, target=S, readback=O)),
    "render-passes": ("保存済みプロジェクトから単フレームのマルチレイヤー EXR をレンダリングしチャンネル名を読み取る", "create",
                      dict(**scene, file=S, frame=I, channels=[S], bytes=I)),
    "check-runtime": ("three-vrm で VRM を実際に読み込み動作検証", "read",
                      dict(file=S, report=O, passed=B)),
    "reduce": ("スキニングとシェイプキーを保持し、GLB または VRM のポリゴン削減版を別名保存", "create",
               dict(file=S, source=S, primitives=[O], triangles=I, original=I, reduced=B, reached=B)),
    "compare": ("基準と候補版を比較し、保護対象の差分を一覧表示", "read", dict(**scene, **changes)),
    "patch": ("指定基準上で局所スクリプトを実行し別名保存", "create", dict(**scene, **changes, entry=O, **{"hairmesh?": O})),
    "base-inspect": ("外部ベースモデルのトポロジ・アーマチュア・ウェイト・テクスチャ・シェイプキーを検査", "read", dict(source=S, sha256=S, inventory=O)),
    "base-import": ("ベースモデルとライセンス情報を整理し、編集可能なプロジェクトとして別名保存", "create", dict(**scene, inventory=O, entry=O)),
    "base-select": ("実際の頭部比率と機能要件でローカルのマスター版を選定", "read", dict(matches=[O], excluded=[O], metric=S)),
    "base-index": ("ベースモデルを再オープンし、比率計測と機能マッピングの検証を実施", "create", dict(index=S, models=[O])),
    "deform-check": ("一時セッションで表情とボーン変形を実測", "read", dict(**scene, tests=[O], passed=B)),
}
for name, purpose in (("base-fit","体型パラメータに従い身体とアーマチュアを調整"), ("face-fit","顔型・シェイプキー・目ボーンを同期調整"),
                      ("shape-transfer","同トポロジのシェイプ差分を新版メッシュへ適用"), ("garment-fit","身体表面の変位とウェイトに合わせて衣装をフィット")):
    COMMANDS[name] = (purpose, "create", dict(**scene, **changes, entry=O, applied=O))


def schema(spec):
    if isinstance(spec, list):
        return {"type": A, "items": schema(spec[0])}
    if isinstance(spec, dict):
        return {"type": O, "required": [k for k in spec if not k.endswith("?")],
                "properties": {k.rstrip("?"): schema(v) for k,v in spec.items()}}
    return {"type": spec.split("|") if "|" in spec else spec}


def describe(parsers):
    info = {}
    for key, parser in parsers.items():
        purpose, effect, spec = COMMANDS[key]
        groups = [g._group_actions for g in parser._mutually_exclusive_groups]
        args = [{"name": a.option_strings[0] if a.option_strings else a.dest, "required": a.required,
                 "nargs": a.nargs, "default": a.default, "choices": a.choices,
                 "type": {int:I,float:N}.get(a.type,B if a.nargs==0 else S), "help": a.help}
                for a in parser._actions if a.dest != "help"]
        output = schema(spec)
        if key == "budget":
            output["additionalProperties"] = {"type":I}
        info[key] = {"purpose": purpose, "effect": effect, "arguments": args,
                     "exclusive": [{"fields": [a.dest for a in g], "required": group.required}
                                   for g, group in zip(groups, parser._mutually_exclusive_groups)],
                     "result": output}
    return {"version":1, "commands":info, "errors":status}


def validate(key, result):
    def check(spec, value, path):
        if isinstance(spec, dict):
            if not isinstance(value, dict):
                raise TypeError(path)
            for name, child in spec.items():
                if name.endswith("?") and name[:-1] not in value:
                    continue
                name = name.rstrip("?")
                check(child, value[name], path+"."+name)
        elif isinstance(spec, list):
            if not isinstance(value, list):
                raise TypeError(path)
            for i, row in enumerate(value):
                check(spec[0], row, f"{path}[{i}]")
        else:
            types = {S:(str,), I:(int,), O:(dict,), A:(list,), N:(float,int), B:(bool,), "null":(type(None),)}
            if not any(type(value) in types[t] for t in spec.split("|")):
                raise TypeError(f"{path}: {spec} required")
    check(COMMANDS[key][2], result, key)


class DependencyError(RuntimeError):
    pass


def error(exc):
    code = next((code for typ, code in ((ValueError,2), (FileNotFoundError,3),
                (FileExistsError,4), (DependencyError,5), (KeyboardInterrupt,130))
                 if isinstance(exc, typ)),1)
    print(json.dumps({"error":str(exc), "kind":status[code], "exit":code,
                      "command":sys.argv[1] if len(sys.argv)>1 else None}, ensure_ascii=False), file=sys.stderr)
    return code
