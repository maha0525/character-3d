# ターゲット別エクスポートと実機再生確認

承認済みの編集用プロジェクトから納品物を派生させる。インスタンス・カーブ・モディファイア・ドライバー・マテリアル変換・必要なベイクは先に複製側で処理する。エクスポーターはハイポリ・カッター・クロスプロキシ・補助ボーンのうち何を納品すべきか自動判断しない。`--only` はワイルドカードに対応する。関連アーマチュア・メッシュ・ソケット・必要な親を明示列挙する（省略時は現在可視かつレンダリング対象の Mesh・Armature・Empty を選択）。出力先は通常プロジェクトディレクトリ内の新規ファイルのみとする。

```powershell
& $p -X utf8 -B $run export mio --version game --target unity --out hero.fbx --only Rig Body Head --motion
& $p -X utf8 -B $run export mio --version game --target unreal --out hero-ue.fbx --only Rig Body Head "SOCKET_*" --motion
& $p -X utf8 -B $run export mio --version game --target godot --out hero.glb --only Rig Body Head
& $p -X utf8 -B $run export mio --version live --target vrm --out hero.vrm --mapping avatar.json --only Rig Body Head
```

エクスポートごとに空シーンへ再読み込みし、ボーン名・表情名・スキニング済みメッシュ数・`SOCKET_` 接頭辞ソケット・要求モーションが読み戻せるか比較する。`readback.source`・`imported`・`missing`・`actions`・`passed` を確認する。失敗ファイルも切り分けのため保持する。同名データが読み戻せただけでは軸向き・関節ウェイト・アニメーション・マテリアルの完全一致は保証されない。ユーザー指定のターゲットソフトでの実インポート結果で最終判断する。

| ターゲット | 現行の出力方針 | ターゲット側での確認内容 |
| --- | --- | --- |
| Unity | FBX（-Z 前方、Y 上向き、単位埋め込み、余分な末端ボーン無効） | まず身長と向きを確認。Humanoid は必須ボーン・レストポーズ・マッスル制限を調整、汎用リグは Generic とし、BlendShape とルートモーションも確認 |
| Unreal | FBX（-Y 前方、Z 上向き、補助ボーン・シェイプ・カスタム属性保持） | ルートボーン数・身長・前方・Morph Target インポート・ソケット親ボーン・武器保持点を確認。`SOCKET` 名の Empty が自動的にボーンソケット扱いされるとは限らない |
| Godot または汎用 glTF | `godot` / `glb` とも Y 上向きの GLB を出力し、スキニング・シェイプ・追加属性を保持 | Skeleton 階層・リターゲット・Blend Shapes・透過髪板の描画順・モーションループ・ルートトラックを確認 |
| VRM | VRM 1.0 ヒューマノイドボーンと表情マッピング（スプリングチェーン添付可、モーションクリップ非出力） | 正面向き・作者とライセンス・必須ボーン・実表情・視線追従・髪とスカート裾の静止および回転を確認 |

FBX と GLB はシェイプキー喪失を防ぐため、デフォルトでメッシュモディファイアを自動適用しない。見た目どおりの結果が必要な場合は使い捨て複製側で最終ジオメトリを確定し、三角形分割・スキニング・表情を確認する。`--motion` は現行シーンのタイムラインをサンプリングするだけであり、ライブラリ内全アクションを一括出力しない。複数の独立モーションはそれぞれの範囲と名称を保持する。複雑なノードマテリアルは[色調とベイク](textures.md#トーンとアウトライン)に従って処理する。

## VRM マッピング

プロジェクト内に `avatar.json` を配置し、例の作者名とボーン名を実データへ置き換える。`meta` には現行アドオンが対応するメタデータ項目（`version`・`copyright_information`・`allow_redistribution` など）を追記できる。納品前にライセンスと利用範囲を1項目ずつ確認する。未指定項目は現行アドオンまたはプロジェクト設定を引き継ぐ。

```json
{
  "meta": {"name":"Example", "authors":["Example Artist"], "version":"1.0"},
  "bones": {
    "hips":"Hips", "spine":"Spine", "head":"Head",
    "leftUpperArm":"UpperArm.L", "leftLowerArm":"Forearm.L", "leftHand":"Hand.L",
    "rightUpperArm":"UpperArm.R", "rightLowerArm":"Forearm.R", "rightHand":"Hand.R",
    "leftUpperLeg":"Thigh.L", "leftLowerLeg":"Shin.L", "leftFoot":"Foot.L",
    "rightUpperLeg":"Thigh.R", "rightLowerLeg":"Shin.R", "rightFoot":"Foot.R"
  },
  "expressions":{
    "blink":[["Head","Blink.L",1],["Head","Blink.R",1]],
    "happy":[["Head","Smile",1]], "aa":[["Head","Open",0.8]]
  },
  "springs":[{"name":"Side lock","bones":["Lock1","Lock2","Lock3"],
              "stiffness":0.7,"drag_force":0.4,"gravity_power":0.1,"hit_radius":0.008}]
}
```

`bones` は VRM ヒューマノイド規格名と Blender ボーン名を1対1で対応付ける。首・胸・眼球・指が必要な場合は明示追加する。`expressions` の各要素は「オブジェクト名・相対シェイプキー名・ウェイト」であり、複数パーツで1表情を構成する場合はすべて紐付ける。スプリングチェーンは連続する親子ボーン順に並べ、末端で方向を与える。`springs` を指定するとスプリング一覧が再構築されるため、既存のコリジョングループ・センターボーン・制限設定は元プロジェクトと読み戻し版で逐一再確認する。マテリアル切替・MToon・眼球視線制御・複雑コリジョンは基本マッピングだけでは自動設計されない。

`--addon` で互換 VRM Add-on の Python パッケージディレクトリを一時指定できる。永続パスはローカル `local.json` の `vrm_addon` に書き、プラグインの自動インストールは行わない。検査ツールには Node と導入済みの `three`・`@pixiv/three-vrm`・`pngjs`・`gltf-validator` が必要で、`--modules` または `local.json` の `modules` に `node_modules` を含むディレクトリを指定する。非 PNG 埋め込みテクスチャには FFmpeg も要する。自己完結型 VRM 1.0 を対象とし、通常 GLB の構造読み戻しは `export` 側で行う。

## コールドスタートからモーションまで

```powershell
& $p -X utf8 -B $run check-runtime mio --source hero.vrm --require blink happy aa --settle 30 --max-drift 8
& $p -X utf8 -B $run check-runtime mio --source hero.vrm --poses poses.json
```

まず `report.errors` と `warningCodes` を確認する。ツールは実テクスチャとシーンを読み込み、毎秒 60 ステップで静止安定させ、初期方向からのスプリング最大角変位を報告する。`--max-drift` の単位は度で、閾値はプロジェクトの姿勢と重力設定から決める。次に各表情を順に発動し、インデックスが実際に参照する頂点の最大ローカル変位とリセット結果を確認する。`--require` にはメッシュ変形が必須のキーのみを列挙する。ニュートラル表情やマテリアル専用表情は変位ゼロでもよい。デフォルトでは頭ボーンを回転させてから復帰させ、ボーン行列の有効性を検査する。

カスタムの `poses.json` は正規化ヒューマノイドボーンのローカルクォータニオンを `x, y, z, w` 順で指定する。1行が1フレームであり、省略した制御量は前フレーム値を維持する。回転はサブステップ球面補間、表情はフレーム単位で適用される。以下はフォーマット例である。

```json
{"fps":30,"frames":[
  {"bones":{"head":[0,0,0,1]},"expressions":{"happy":0}},
  {"bones":{"head":[0,0.08,0,0.9968]},"expressions":{"happy":0.5}},
  {"bones":{"head":[0,0,0,1]},"expressions":{"happy":0}}
]}
```

再生テストの合格が保証するのは、three-vrm による対象ファイルの実読み込み・変形・行列検査のみである。テクスチャ色味・目つき・シェイプ振幅・実アプリ側の物理処理順・カメラ上の印象は、引き続きターゲット環境で再確認する。フォーマット警告と失敗項目は分けて報告する。
