# HairLab パラメトリック髪ツール

外部エージェントは `scripts/run.py hair` 経由で操作する。数値計算は Python と NumPy、計測・モデリング・レンダリングは独立バックグラウンドの Blender プロセスで行う。プロジェクト内にチャット・モデル呼出・常駐サービスはない。現行検証環境は Windows・Python 3.12・Blender 5.2.6。Blender パスは案件の `local.json` または PATH を使う。

## CLI からの基本操作

リポジトリルートで実行する。以下の `$py` はローカル環境用であり、他環境では NumPy 入り Python へ差し替える。各コマンド成功時は `action, design, revision, result` を含む JSON を標準出力へ返し、エラーは標準エラーへ書く。終了コード 2＝入力エラー、3＝リソース未検出、4＝バージョンまたはパス競合、5＝依存不足。

```powershell
$py = 'D:/Tools/Python312/python.exe'
& $py -X utf8 -B scripts/run.py hair demo schema
& $py -X utf8 -B scripts/run.py hair demo create --design curl --recipe examples/hairlab/fork.json
& $py -X utf8 -B scripts/run.py hair demo inspect --design curl --lock curl.L
& $py -X utf8 -B scripts/run.py hair demo sheet --design curl --lock curl.L --out curl.html
& $py -X utf8 -B scripts/run.py hair demo edit --design curl --revision 1 --change '{"locks":{"curl.L":{"width_scale":1.15}}}' --plan wide
& $py -X utf8 -B scripts/run.py hair demo check --design curl --plan wide --full
& $py -X utf8 -B scripts/run.py hair demo preview --design curl --plan wide --views front three --out wide.png
& $py -X utf8 -B scripts/run.py hair demo apply --design curl --revision 1 --plan wide
& $py -X utf8 -B scripts/run.py hair demo build --design curl --mode hybrid --out curl.blend
& $py -X utf8 -B scripts/run.py hair demo restore --design curl --revision 2 --to 1
& $py -X utf8 -B scripts/run.py hair demo history --design curl
```

`hair` 直後の第1位置引数がプロジェクト名、`--design` が同一プロジェクト内の髪型区分（省略時は `main`）。例の出力先は `artifacts/demo/hair/curl/`。髪型名・提案名・ファイル名にディレクトリは含められない。既存バージョン・提案・同名出力は上書きされないため再試行時は新名称を使う。PowerShell でインライン JSON のクォート問題が出る場合は UTF-8 JSON ファイルパスを直接渡す。

- `schema` は利用可能アクション・出力モード・パラメータ名・既定値・説明パスを返す。`inspect --full` は完全設計、`inspect --lock ID` は1束の制御値・計測・展開データを返す。
- `edit`・`solve`・`fit-head` は現行バージョン番号が必須。`--plan` 省略時は計算のみ、指定時は現行版を変えず名前付き提案を保存する。過去提案の参照時は作成時の `--revision` も渡す。
- 返り値の `result.passed` と `issues` を確認する（終了コード 0 はコマンド完了のみを示す）。制約未達の試作もプレビュー可能だが、`apply` と `build` は設計ハード制約違反を拒否する。実体接触の調査は別途 `audit` を実行する。検査結果は暗黙のグローバル制限として書き込まれない。
- `apply` は提案の基準版が最新版のままなら新版を追加する。`restore` でも旧版は全保持される。提案・元サンプリング・版文書は納品 `.blend` と別管理。版ファイルはパラメータ記録であり、再構築には現行アルゴリズムと関連参考ファイルが使われる。
- `--change` は JSON Merge Patch（オブジェクト再帰統合、配列全置換、`null` で上書き解除）。自動髪束の無効化は `enabled:false` とする（上書き削除で自動生成復帰）。

## 実頭部モデルからのショートヘア全体生成

−Y 前向き・Z 上向きの独立頭部メッシュを用意する。目オブジェクトや頭部モデル・顔パーツのみのコレクションを渡せる。全身や帽子を含むモデルなら先に独立頭部を選ぶ。下例のオブジェクト名はローカルの夜希（Nyxie）Fiber190 用であり、リポジトリに元モデルは同梱されない。

```powershell
$src = (Resolve-Path 'artifacts/midnight-cat/Midnight-Cat-Hair-Fiber190.blend').Path
$head = '参考 · 80 · Visage'
$iris = '参考 · 80 · Iris'
& $py -X utf8 -B scripts/run.py hair demo create --design bob --recipe examples/hairlab/bob.json --blend $src --head $head --eye $iris --eye "$iris.001" --context '06  头模参考'
& $py -X utf8 -B scripts/run.py hair demo edit --design bob --revision 1 --change examples/hairlab/eye-clearance.json --plan face
& $py -X utf8 -B scripts/run.py hair demo apply --design bob --revision 1 --plan face
& $py -X utf8 -B scripts/run.py hair demo audit --design bob
& $py -X utf8 -B scripts/run.py hair demo fit-head --design bob --revision 2 --limit-mm 10 --plan nape
& $py -X utf8 -B scripts/run.py hair demo audit --design bob --plan nape
& $py -X utf8 -B scripts/run.py hair demo apply --design bob --revision 2 --plan nape
& $py -X utf8 -B scripts/run.py hair demo build --design bob --out portrait.blend
& $py -X utf8 -B scripts/run.py hair demo preview --design bob --views front three side back --out portrait.png --size 896 --samples 20
```

`analyze-head --blend ... --head ...` で寸法を単独計測できる（`create` 時は自動実行）。96 方位 × 49 極角で外表面をサンプリングし欠損方向は頭部包囲楕円体で近似する。`coverage`・顎・頭頂マーカーの妥当性を確認する。凹み・開口・耳・開口部・非標準向きがあると誤差が出得る。髪型の mm 座標は現行ワールド座標系で記録される。新プロジェクトは元ファイルの頭部コレクションをリンクするため、移動時は相対位置を保つか Blender で再リンクする。頭部モデルなし時は `head.center` と `head.radii` の参考楕円体を使い髪のみ出力する。

## 夜希（Nyxie）のレイヤーショートヘア

[夜希レシピ](../examples/hairlab/nyxie.json)は `layered_bob` を用い、頭部中心・半径・顎・目位置を読む。3次スプラインでメイン束を記述し、カール末端は入口接線から円弧接続、幅・厚み・捻り・収束比が弧長沿いに変化する。元プロジェクトは頭顔・猫耳・三日月ヘアピンの3コレクションのみリンクし、寸法単位は mm。別プロジェクトディレクトリからも同一設計を再構築できる。

```powershell
$src = (Resolve-Path 'artifacts/midnight-cat/Midnight-Cat-Hair-Fiber197.blend').Path
$iris = '参考 · 80 · Iris'
& $py -X utf8 -B scripts/run.py hair demo create --design midnight --recipe examples/hairlab/nyxie.json --blend $src --head '参考 · 80 · Visage' --eye $iris --eye "$iris.001" --context '06  头模参考' --context '07  猫耳与耳毛' --context '08  月亮发夹（可隐藏）'
& $py -X utf8 -B scripts/run.py hair demo edit --design midnight --revision 1 --change '{"recipe":{"layered":{"cheek_turn_deg":117,"cross_mm":18}}}' --plan curl
& $py -X utf8 -B scripts/run.py hair demo preview --design midnight --plan curl --views front side three back --out curl.png
& $py -X utf8 -B scripts/run.py hair demo audit --design midnight --plan curl
& $py -X utf8 -B scripts/run.py hair demo sheet --design midnight --plan curl --lock C.R2 --out cheek.html
```

本機の既存プロジェクトは `hair-studio`、髪型名は `midnight`。先に `inspect` で現行版を読んでから修正提案する。モデル変更時は `--context` と `recipe.mounts` のコレクション名を合わせる。アクセサリー無し時は該当コレクションを省き `mounts` を `{}` とする。目マーカー欠如時は目依存の2つの limits も外す。

| スタイル部位 | パラメータとチェック |
|---|---|
| 交差前髪 | `recipe.layered.cross_mm` は片側から分け目越え距離、`sweep_mm` は交差中心平行移動、`opening_mm` は眉上開口。主前髪は `keep_front` 有効で額回避時に深度のみ動かす |
| 頬沿いカール | `cheek_tiers` は片側段数、`cheek_step_mm` は段間高差、`cheek_reach_mm` はカール先端〜頭部正中目標距離、`cheek_turn_deg` はカール角度。`profile_clearance_mm` は目尻のもみあげ退避、`jaw_depth_mm` は頬側への巻き込み深度 |
| 後ろ髪・細毛 | `back_pairs`・`back_cross_mm` が背面交差。トップレベル `recipe.nape` が襟足内層数、`layered.nape_raise_mm` が内層持ち上げ。外巻き伸びと跳ね返りは `loop_reach_mm`・`loop_turn_deg`。分岐の `root_inset`（0〜1）は大きいほど親束中心寄り |
| アホ毛・配色 | `tuft_height_mm`・`tuft_span_mm`・`tuft_width_mm`・`tuft_direction` がアホ毛。`recipe.finish` の `tip`・`fringe` で個別着色、着色とハイライト高は頭部中心相対 Z ÷ 頭部半高。`portrait` で白光ポートレートプレビュー有効化 |
| アクセサリー | `recipe.mounts` は独立コレクション名をキーとする。`x_mm`・`z_mm`・`tilt_deg` で移動・傾斜後、正面視線沿いに下側髪表面を測り `gap_mm` で一括移動。深度は各メッシュの分位数推定のため小チャームは斜めで要確認 |

`limits.eyes_clear` は正面虹彩楕円、`limits.min_profile_mm` は虹彩中央半分高内・目外側にある髪断面の眼球中心平面からの最小後退量を検査する（いずれも髪のみ対象。髪飾り・まつ毛・横顔輪郭はレンダリングで判定）。`audit` は三角面交差による `component_count` と主グループ外の `outside_main` も返す（他束に完全内包される小束も列挙され得る。1交差グループでも複数編集オブジェクトで構成される）。

## ストレート裁断片から交差スタイルへ

[夜希日光版レシピ](../examples/hairlab/nyxie-daylight.json)は `recipe.dress` で裁断片と交差を指定する。上の `create` でレシピを差し替え新デザイン名で作成可能。以下は本機既存の `midnight` を閲覧する例（出力ファイル名は未使用名にする）。

```powershell
& $py -X utf8 -B scripts/run.py hair hair-studio inspect --design midnight --stage cut --lock A.R
& $py -X utf8 -B scripts/run.py hair hair-studio preview --design midnight --stage cut --only A.L A.R A.arc D.L1 D.R1 U1.03 --out strips.png
& $py -X utf8 -B scripts/run.py hair hair-studio preview --design midnight --stage straight --views front side --out comb.png
& $py -X utf8 -B scripts/run.py hair hair-studio preview --design midnight --stage styled --views front three side back --out dressed.png
& $py -X utf8 -B scripts/run.py hair hair-studio audit --design midnight
```

`cut` はローカル −Z 沿い無捻りのストレート束で各断面に左右幅と厚みを持つ。既定長はフィッティング前ガイドから推定され、造形変更時に長さを固定したい場合は `cuts_mm` に束 ID と mm 値を書く（日光版は `A.R` を 209 mm 固定）。`straight` は根と分岐を頭へ付け毛先を重力方向へ垂らし、`styled` は目標方向へ逐次曲げて同一断面で収束・着色する。`max_length_error_mm` は3段階の中心線長差のみ比較。Blender 実体・髪板の `HairCut`・`HairStraight` 頂点属性に前2段階のオブジェクト空間座標を保存（検査・二次変形用、物理シミュレーションなし）。

`crossings` の各項目は外側の `over` と、対向の `under` または層全体の `under_group` を指定する。下例は右前髪の末尾 31% を左前髪の前へ、後ろ髪細束を外層の上へ出す。

```json
[
  {"over":"A.R","under":"A.L","view":"front","start":0.69,"gap_mm":0.9},
  {"over":"D.L1","under_group":"veil","view":"back","start":0.53,"gap_mm":0.36}
]
```

依存順に遮蔽を計算し、`over` の指定区間で投影重複する断面段を探して視線沿いに深度を滑らか調整、区間長復元後に再計測する（`front` は −Y が外側、`back` は +Y が外側）。`measured_mm` は重複断面バウンディングボックス間の保守間隔（許容差 0.005 mm）。投影非重複は `null`、間隔不足・非重複・循環依存は適用拒否となる（他束は対象外）。`audit.tail_pair_count` は2束各自末尾 30% の面交差対数（意図的重ね分岐も含む）。

内層カール先が密すぎる場合は `curl_fork_spacing_mm` で分岐高をずらし、`curl_fork_scale` で露出分岐の太さを調整する。`temple_turn_mm` はもみあげの頬寄せ量、`guide_smooth_mm` はガイド平滑距離、`tier_spacing_mm` は内外層間隔。`finish.sun`・`rim`・`translucence` で受光暖色・リム光・毛先透け感を調整する。

## 原画からの毛流れと局所遮蔽の認識

`trace-reference` には Pillow・SciPy・NumPy が必要（結果読込と保存済みレシピ編集は NumPy のみ）。以下はローカル夜希 v3 からプレビュー提案を作る例（他デザインは日光版から作成し名称・版番号を置換、出力名と提案名は毎回新規）。

```powershell
$ref = 'artifacts/midnight-cat/Nyxie-V178-高清参考'
$out = 'artifacts/hair-studio/hair/midnight'
& $py -X utf8 -B scripts/run.py hair hair-studio trace-reference --design midnight --image "$ref/02-正背面.png" --guide examples/hairlab/nyxie-back-guide.json --out back-reading.json
& $py -X utf8 -B scripts/run.py hair hair-studio trace-reference --design midnight --image "$ref/04-斜后方.png" --guide examples/hairlab/nyxie-flank-guide.json --out flank-reading.json
& $py -X utf8 -B scripts/run.py hair hair-studio edit --design midnight --revision 3 --flow "$out/back-reading.json" --flank "$out/flank-reading.json" --change examples/hairlab/nyxie-swirl-change.json --plan back-flow
& $py -X utf8 -B scripts/run.py hair hair-studio check --design midnight --plan back-flow --lock G.S07
& $py -X utf8 -B scripts/run.py hair hair-studio preview --design midnight --plan back-flow --stage primary --views back --out broad.png
& $py -X utf8 -B scripts/run.py hair hair-studio preview --design midnight --plan back-flow --views back rear-three side front --out sweep.png
```

両 JSON 横の同名 HTML を開くと原画上に矢印を表示できる。番号クリックで向き、交点クリックで2辺を確認、流れ非表示で元図直視が可能（原画移動時は相対パス維持）。原画上の分け目点と頭頂最高点は別位置である点に注意。

- `part_px` が分け目点、`bounds_px` が探索範囲、`section` と `extra_sections` が横走査線の左端・Y・右端（左上原点）。走査線は探索域指定のみで、輝度谷から起点を取り局所方向へ両端追跡する（破線は画像根拠不足区間）。`sweep_px` は可視パス始終と顕著な横折れを記録。毛先へ下がる可視区間のみ追跡するため、跳ね返りと隠れ根元は造形推定になる。
- `selection` は被覆率・縦スパン・終端高で主要辺を選別し重複統合（複数交点支持があれば低視認局所辺も一部残す）。頭頂〜下縁高を `H = hem_y - crown_y` とし、終端高 `(y - crown_y) / H` が `liner_start` 以上を内層とする（2層ショート前提）。手動指定時は `selection` を `bundles` に置き換え辺番号で `kind`・`level`・`members`・`width` を指定する。
- `crossings` は交点両側の連続性と局所方向整合も記録し、双方一致かつ根拠十分時のみ `over`・`under` を書き込む。双方連続・弱線・矛盾時は `unresolved` 保持。双方採用かつ順序確定の交点のみ 3D 制約へ投入する（交点近傍のみ有効）。

背面は `u = (x - center_x) / H`、`v = (y - crown_y) / H`（横中心既定は分け目点）。頭部モデルの髪型高を L とすると背面メイン束の横座標 `part - L*u`、高さ `top - L*v`、深度は頭部楕円断面・層間隔・交点隆起で決まる。辺線は組全体の流れ参照、幅は隣接線間隔から推定。小束はメイン束へ追従し後段で分離する。`--flank` は同向き斜め後ろ参考がある耳裏用（任意、背面比 42° 配置、`F.` が可視側、`M.` が反対側ミラー）。両視点は独立領域で重複生成を防ぎ、三角測量は行わない。旧レシピの独立 D・W 束と対応ルールは本例変更ファイルで無効化している。

`layer_checks` は造形後実体断面へ平行投影レイを飛ばし、全束時とメイン束のみ時の最外組を照合する（対象欠落や他組遮蔽時は適用不可、指定交点のみ検証）。`check --lock G.S07` や `check --full` の `direction_checks` 内 `reversed_or_flat` は、原画で横移動が髪高 2.8% 超のサンプル段における投影反転・直線化数を示す（ガイド伝達指標であり、読取正否は原画照合、毛先交差は `audit` で見る）。Blender 実体の `hair_bundle` と `hair_primary` で認識結果と対応付けられる。

### 誤接続された髪束の補正

v5 は[背面ガイドパラメータ](../examples/hairlab/nyxie-back-lines.json)と[斜め後ろガイドパラメータ](../examples/hairlab/nyxie-flank-lines.json)で注釈を再現する。ガイド点は原画座標のため、拡縮や余白のあるスクリーンショットは原画へ位置合わせする。旧 v4 と初回認識結果2件もそのまま使える。

```powershell
& $py -X utf8 -B scripts/run.py hair hair-studio trace-reference --design midnight --image "$ref/02-正背面.png" --guide examples/hairlab/nyxie-back-lines.json --out ink-rear.json
& $py -X utf8 -B scripts/run.py hair hair-studio trace-reference --design midnight --image "$ref/04-斜后方.png" --guide examples/hairlab/nyxie-flank-lines.json --out ink-side.json
$settings = '{"recipe":{"dress":{"flow":{"nape_tuck_mm":21,"liner_inset_mm":17,"curl_relief_mm":14,"width_scale":1.01,"side_release_mm":31,"fan_mm":3.5}}}}'
& $py -X utf8 -B scripts/run.py hair hair-studio edit --design midnight --revision 4 --flow "$out/ink-rear.json" --flank "$out/ink-side.json" --change $settings --plan ink-guided
& $py -X utf8 -B scripts/run.py hair hair-studio check --design midnight --plan ink-guided --lock G.F.B1.S03
& $py -X utf8 -B scripts/run.py hair hair-studio preview --design midnight --plan ink-guided --views rear-three back --out ink-check.png
```

ガイドで `lineart: true` とすると HTML で原画と抽出線画を切替可能。`ribbons` キーは初回候補番号に対応するため走査線変更時は番号対応を再確認する。各要素の `via_px` は根側→毛先順、`width_px` は両辺探索の概算幅、`taper_start` で収束開始位置、`kind` で所属層、`parent` で背面局所分岐の親束を指定できる。HTML の修正箇所表示で淡色域を確認し、旧パス表示で誤接続と新パスの差を照合する。

ツールはガイド法線沿いに対エッジを探し連続断面間の中心・幅変化を拘束する。淡背景の暗髪では2辺間の背景空隙も検査する。両側根拠ありの断面のみで幅推定し途切れは同束補間。`tracks[id].ribbon` に両境界・ガイド点・元パスを記録（`paired_fraction` は両側根拠率であり精度ではない）。交差時 `contacts` に境界接触と支持方向を記録し、有効2件以上かつ方向一致時のみ採用。モデルの `widths` は髪高比の逐段幅。側面分岐は親束深度沿いに移動し斜め後ろはミラー前提。未ガイド域は既存単線法を使う。

### 五面図線画からの 3D 髪束調整

夜希 v6 は[線画注釈](../examples/hairlab/nyxie-atlas.json)と[3D 髪束対応表](../examples/hairlab/nyxie-atlas-weave.json)を入力とする。`atlas` 生成の `Nyxie-Atlas.json` が各視点可視段を記録し、`routes` で別角度の同一束を紐付け、`runs` に番号または `[番号, 開始行, 終了行]` を書く。遮蔽された根は頭部モデル曲面沿いに頭頂へ接続。両側外巻きは正背輪郭で幅高、側面流れで前後湾曲を決める。`mirror` は線画欠損側の反転用。

交差調整は `crossings` の上下順2番号を確認し、束長沿いに `relief` の mm オフセットを修正する。`taper` が収束開始、`hook` が半径と角度で巻き返しを制御する。遮蔽確認は背面・両斜め後ろ・上面を同時確認する。下例は v6 から新提案を作成（現行版保持）。

```powershell
$out = 'artifacts/hair-studio/hair/midnight'
& $py -X utf8 -B scripts/run.py hair hair-studio edit --design midnight --revision 6 --flow "$out/Nyxie-Atlas.json" --change examples/hairlab/nyxie-atlas-weave.json --plan weave-adjust
& $py -X utf8 -B scripts/run.py hair hair-studio preview --design midnight --plan weave-adjust --views back rear-three rear-three-left top --out weave-adjust.png
```

### 後頭部カーブの左右ペア調整

夜希 v7 は[左右ペア後ろ髪レシピ](../examples/hairlab/nyxie-paired-back.json)を使う。`edit --flow` 実行時は現行版・新レシピ・未使用提案名を指定する。`zone: pair` が `id` と `opposite` で左右束を紐付け、`arch` を1回直すだけで頭頂分け目基準に弧全体がミラーされる。斜め後ろ図で別番号を持つ同一束は `matches` へ登録する（例：耳裏 H22＝背面 B04。H06 遮蔽確認は斜め後ろ視点で行う）。

`root`・`turn`・`end` は髪型高比の下向き位置（根・最幅・毛先）、`span`・`inset` は最幅と毛先の正中距離（いずれも髪型高単位）。`pitch` が起弧傾斜、`sweep` が収尾傾斜、`relief` が前後階層の mm 制御。`check --full` の `pair_checks` で左右中心線のミラー偏差・正中越え・前 1/4 展開距離・毛先戻し距離を確認する（断面交差は別途 `audit`）。

## スタイルの記述方法

[ショートレシピ](../examples/hairlab/bob.json)・[局所修正](../examples/hairlab/eye-clearance.json)・[ミラー分岐](../examples/hairlab/fork.json)を参照。

| 範囲 | パラメータと役割 |
|---|---|
| 全体 | `recipe.style`: bob / layered_bob / long / wave / ponytail / twins / braid / bun / custom。後ろ4種のまとめ髪は簡易パス生成後に編集可能。custom は明示束のみ |
| 前髪 | `bangs`: sweep / parted / straight / airy / none。`fringe_count` 束数、`part` 分け目、`bang_offset_mm` 末端高（正で上） |
| 長さ・階層 | `length_offset_mm` 顎基準（正で下、階層・頬沿い・毛先ずらしで局所偏位あり）。`layers`・`count` 主束数、`nape` 襟足内層 |
| ボリューム・カール | `crown_volume_mm`・`side_volume_mm`・`curl_radius_mm`・`curl_angle_deg`（正で内巻き、負で外ハネ）。主束は円弧起点に横曲げと間隔補正を重畳 |
| ディテール | `wisps` 細毛数、`accents` 組別分岐数、`ahoge` 頭頂跳ね毛オンオフ。`seed` 乱数固定、`symmetry` ペア乱数差（厳密対称は `mirror`） |
| 出力 | `stations` 束沿いサンプル点数、`sides` 実体ループ分割数、`strokes` 表面細線数、`strands` ファイバー本数/束。`color`・`highlight` は 0〜1 リニア RGB |

`locks` は名称索引（A01 等＝前髪、B1.01 等＝階層主束、N01＝襟足内層、W01＝細毛、F01＝跳ね毛、.d1 等＝自動子束）。先に現行 ID を読み、束数変更後は参照を再確認する。

各束は下表から1種を選ぶ（単位 mm・度。第1列が比率の表は 0→1 厳密単調増加）。

| ソース | 入力形式 |
|---|---|
| 明示3Dパス | `points`: `[x,y,z]` 配列（パス長補間） |
| 正面＋深度 | `front`: `[t,x,z]`、`depth`: `[t,y]`（根→毛先の `t` 共有） |
| 頭皮沿い | `surface`: `[t, 方位角, 極角, 外押しmm]`（方位 0＝前、90＝+X、極角 0＝頭頂） |
| 分岐 | `parent` 親束、`at` 親弧長比、`root_across` 横位置（0＝中央、±1＝両端）。オフセットは 0 から滑らか展開 |
| ミラー | `mirror` 参照束（頭中心 X 平面ミラー、左右半幅入替・捻り角反転） |

断面 `profile` 各行は `[弧長比, 左半幅, 右半幅, 全厚, 捻り角]`。先端は既定で単一頂点マージ、`tip:"flat"` は末端幅厚とも正値必須。`axis` で根幅方向を指定し以後は平行移動フレーム。`width_scale`・`thickness_scale`・`roll_deg`・`tip_offset_mm` で個別上書き可能。`offset` は `[t,dx,dy,dz]`、`bend` は `[t,局所横移,局所法線変位]`。`fit:true` で頭皮サンプルと `clearance_mm` に基づく外押しを行う。

`project` は指定視点で中心線を固定する（front `[s,x,z]`、side `[s,y,z]`、top `[s,x,y]`）。2図の共有座標は一致必須（衝突時は軸と差を報告）。画像は同一平行投影 mm 座標へ事前換算する。単一画像では隠れ深度を一意決定できない。

## 制約・チェック・局所ソルブ

```json
{
  "rules": [
    {"kind":"cover","lock":"A06","other":"A07","view":"front","range":[0.55,0.9],"mm":1,"adjust":true,"preserve":"front","limit_mm":6},
    {"kind":"clearance","lock":"A06","mm":2,"adjust":true},
    {"kind":"eye","lock":"A04","eye":"参考 · 80 · Iris","mm":1,"adjust":true}
  ],
  "limits":{"max_peak_deg":20,"min_scalp_mm":0,"eyes_clear":true}
}
```

任意の設計条件。既定は検査のみ、`adjust:true` で指定束を移動し子束も再計算する。`cover` は指定視点の断面投影枠交差部のみ前後間隔比較（非重複は未覆い報告）。`gap` は2束サンプル断面の外接球距離推定、`eye` は目投影楕円、`clearance` は頭皮サンプルを使用。`range` で評価区間、`limit_mm` で変位上限を設定可能。循環や両立不能時は保護条件を自動緩和せず該当 ID と衝突を確認する。

`check` は中心線・断面・目サンプル・rules・limits を検証する。ピーク折角は隣接サンプル段の転向角のため異密度間では直接比較不可。`min_scalp_mm` は径方向推定。`audit` は Blender 三角面で頭部モデル接触・縮退・束間交差を検査（意図的重ね根・階層も含むため一律拒否はしない。完全内包・細毛・未指定装飾・動作衝突は対象外）。`fit-head` は接触主束の間隔を段階拡張して再検査し、予算超過時は残衝突を返す。髪板と実体は各自の出力モードで検査する。

局所平滑は共有深度変位で元弧長ベースの2階差分を最小化する（区間前後各2点固定、既定で正面投影と区間内パス平均長を固定し単一パス長変化上限も報告）。`--range 0.68 0.98` で密度非依存区間、`--knots 79 99`（両端含・0起点）で既存サンプル点指定。`--preserve side`／`top` で別平面固定、`--allow-shorten` で平均長拘束解除。平行投影座標不変でも可視遮蔽は変わり得る。

## 既存髪束の修正

```powershell
& $py -X utf8 -B scripts/run.py hair demo bind --design b03 --blend $src --head $head --object '纯发丝 · B03' --lock B03 --rows '206:265,414:456'
& $py -X utf8 -B scripts/run.py hair demo solve --design b03 --revision 1 --lock B03 --knots 79 99 --limit-mm 1 --preserve front --max-peak-deg 13 --plan soft
& $py -X utf8 -B scripts/run.py hair demo audit --design b03 --plan soft
& $py -X utf8 -B scripts/run.py hair demo sheet --design b03 --plan soft --lock B03 --out B03.html
& $py -X utf8 -B scripts/run.py hair demo apply --design b03 --revision 1 --plan soft
```

各バインドは1オブジェクトまたは1サブグループ対象、行指定は 0 起点半開区間。`CURVES`・`CURVE` は全パスの点数一致・6点以上必須（`CURVE` は制御点使用）。夜希 Fiber 系のサンプリング毛流れ・制御線・方向属性は対応関係で同期される。メッシュは `--guide` で単一ガイド線、`--group` または `--radius` で作用域を指定し、元ガイド変位で頂点とシェイプキーをトポロジ維持変形する（融合メッシュから全束自動逆推定はしない）。

`--npz <ファイル> --lock <キー名>` で形状 `[本数, サンプル点数, 3]` の mm 座標インポートも可能（選択データのみ保存）。バインドは `offset`・`tip_offset_mm`・`width_scale`・`taper_at`・`taper_ratio` に対応。バインド案件の `build` は元ファイル再オープン・完全別名保存のため元と同等サイズになり得る。差分確認のみなら `audit` で `binding.guide_error_mm` と `binding.evaluated` を確認する（頭部三角面未検査時は `audit.head_tested` が false）。

## 画面座標から髪束を特定する

```powershell
& $py -X utf8 -B scripts/run.py hair demo probe --design bob --views front --size 896 --pixel 445 452
& $py -X utf8 -B scripts/run.py hair demo probe --design bob --size 896 --lock A06 --at 0.83
```

`probe` は同一平行投影カメラ（左上原点）を使うため、版・提案・モード・サイズ・視点・`--only` を一致させる。`first` が最前面、`layers` がレイ距離順の各束初回ヒット（ワールド座標と弧長比付き）。背面束は頭部モデルに遮られ得る。髪板または実体を検出し、追加細毛・透過マテリアル・目装飾は無視する。バインド案件は既存の `run.py probe` が使える。

`sheet --lock ID` は既定で 2D 投影・展開幅・厚み・捻り・深度の数値表を出し、`--out <ファイル>.html` でオフラインスライダー比較ページを生成する。インポート細毛の幅はサンプリング由来で元捻り設計値は持たない。

## Blender 出力と手動微調整

`--mode` は solid / cards / fibers / hybrid（実体＋細線）。実体と髪板は Flow UV 付き（全束 0〜1 共有の毛流れ空間であり、プロシージャルマテリアル向け。非重複ベイクアトラスではない）。`--only A06 A06.1` で束限定、`--turntable 12` で12枚ターンテーブル静止画出力（多視点ファイル名は順と角度で自動区別）。

生成レシピ `.blend` を Blender で開き、テキストエディタから `scripts/hairlab_panel.py` を実行すると 3D ビュー側欄 HairLab が使える。束読込・単独表示・幅厚と毛先調整・ガイド線編集モードに対応。オブジェクトモードへ戻り「独立パスに変換」すると元生成関係が現パスへ置換される。局所修正で影響パーツが再構築されるが、最終メッシュ直接編集は設計パラメータへ反映されない。

プロジェクト内 `HairLab.json` に設計が保存される。パネル編集後は別名保存し、`edit --blend <修正後.blend> --revision <現バージョン> --plan <名称>` で CLI へ読み戻し、検査後に `apply` する。パネルは現セッションのみ登録（常駐不要）。既存カーブ／メッシュバインドは CLI で操作する。

## 頭頂と髪束境界のチェック

グレーモデルと断面で隣接束の高さと流れを確認する。局所断面を頭部全体の曲面へ戻して見、分け目・メイン束ボリューム・毛先分流を守る。ジオメトリ連続なのにライト変更で明暗段差が出るなら法線とマテリアルを調べる。

直接生成の三角メッシュは編集可能ガイドや断面を持たないことが多い。髪縁クリーンアップのみなら[生成モデル仕上げ](generated-models.md#バリギザギザと輪郭の修復)で対応する。

## 検証

`python -B tests/test_hairlab.py` がメモリ上で分岐接続・ミラー・平均長・固定投影・不能制約・収束を検証する。実 Blender 検証は対象デザインで `preview`・`audit`・`build` を実行する。他テンプレートや新キャラクターでも造形・目遮蔽・局所接触は独立検査する。
