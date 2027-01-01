# Windows ツール・入手先とコマンド

素体入口は[利用可能モデル・入手先と適合方法](bases.md)。ローカルの `base-import` は VRM 0.x について glTF メッシュ・マテリアル・基本アーマチュア・識別可能シェイプキーのみ読み込む。完全な VRM 設定・スプリングボーン・VRM 1.0 には専用インポーターが必要。

## まず確認してから不足を補う

`python -X utf8 -B scripts/run.py capabilities` でコマンド・引数・出力を確認し、今回必要な依存だけ用意する。

任意ディレクトリからホスト Python で起動する。例はインストール済み Skill 入口を使い、`$art` は原画・ガイド原稿ディレクトリの例。ソース直利用なら `$run` を同配下 `scripts\run.py` の絶対パスに替える。プロジェクト名・バージョン・フレーム・オブジェクト名・素材パスは実値へ置換する。

```powershell
$p = (Get-Command python -CommandType Application -ErrorAction Stop).Source
$run = Join-Path $HOME '.agents\skills\character-3d\scripts\run.py'
$info = & $p -X utf8 -B $run tools | ConvertFrom-Json
$art = Join-Path $HOME 'Art'
$info
```

`tools` は実ルート・設定パス・ホスト Python・各ツール有無を返す（ファイル存在確認のみ）。互換性確認は `& $info.tools.blender --version` や `& $info.tools.ffmpeg -version` で行う。成功時は JSON、失敗時は標準エラーと終了コードを見る。任意アドオン欠如で全作業を止めない。

| タスク | 必要ツールと入手先 | スキップ条件 |
| --- | --- | --- |
| スクリプト入口 | [Python 3 Windows](https://www.python.org/downloads/windows/)（3.10+ 推奨）。標準ライブラリのみ | 既存ホスト Python 流用 |
| [AI モデリングガイドの組版と画像差し替え](model-guide.md#縦長組版と画像差し替え) | 原稿自身の環境優先。新規は[PDF テンプレート](../assets/guide/build_guide.py)と[索引モジュール](../assets/guide/guide_index.py)を複製（ReportLab・Pillow・pypdf・CJK フォント要）。頁確認は Poppler 等 | 画像生成/評価のみなら不要。Blender 非依存でモデリング依存不変 |
| モデリング・再オープン・静止プレビュー | [Blender 公式](https://www.blender.org/download/)（ポータブル ZIP 可）。既存互換版優先。同梱 Python と `bpy` 使用 | 文書整理・既存動画抽出のみなら不要。ホスト pip に bpy 不可 |
| 抽出・原画重ね・結合・MP4 | [FFmpeg 公式](https://ffmpeg.org/download.html) Windows builds（`ffmpeg.exe`・`ffprobe.exe`、`libx264` 要） | 静止原図のモデリング/単体プレビューのみなら不要。`ffprobe` はメタデータ確認用 |
| 自動人型リグ | Blender の Rigify 可否を確認。必要時 `build --rigify`。欠如時は対応版配布物・拡張を確認 | 自作/既存リグ・静止造形は不要 |
| [スタイライズド髪束とつむじ](hair.md#オプションの-hairmesh-髪束モデリング) | 任意：[HairMesh リリース](https://github.com/riel-gab/hairmesh/releases)（1.2.0 は Blender 5.1+）。導入済み流用、未導入時は[手順](https://github.com/riel-gab/hairmesh/blob/main/docs/getting-started.md#1-install)で ZIP 導入 | ネイティブカーブ・通常メッシュ・変換済み描画のみなら不要。自動導入なし |
| VRM 入出力 | 互換の [VRM Add-on for Blender](https://github.com/saturday06/VRM-Addon-for-Blender/releases) または既存エクスポーター。VRM 版と受け側一致を確認 | `.blend` 納品のみなら不要。既存ツールは実 import 先を事前確認 |
| リアルタイム読戻・検証・削減 | スクリプト利用時のみ [Node.js](https://nodejs.org/en/download) 導入し `package.json`/ロックから復元。[three-vrm](https://github.com/pixiv/three-vrm)+`three`、[glTF Validator](https://github.com/KhronosGroup/glTF-Validator)、[meshoptimizer](https://github.com/zeux/meshoptimizer) | [export・reduce・check-runtime](exchange.md) 向け。再生検証は `pngjs` 要。必要時のみ |
| 画像計測・専用線画 | 既存 Python スクリプト用のみ NumPy・OpenCV。一部オフライン SVG は PySide6、Node PNG 読込は `pngjs` | `overlay` は標準+FFmpeg、`projection`/`topology` は Blender Python。ローカル生成モデル不要 |
| 素体の学習・流用 | 許諾素材確認（例：[VRoid 公式利用条件](https://vroid.pixiv.help/hc/en-us/articles/4402614652569)）。配布頁・ライセンス・商用・改変・再配布・署名を個別確認 | 不要なら未取得。無料 DL は流用納品許諾ではない。未確認時は観察研究のみ |

`local.json` と PATH を優先利用する。ファイル未作成や未記入項目は実行ファイル名で PATH 検索する。誤パス指定時は該当項目を修正する。`install_root` は配置先メモのみで自動取得・導入しない。下例を実絶対パスに書き換え、共有ソースには含めない。

```json
{
  "blender": "D:/Apps/Blender/blender.exe",
  "ffmpeg": "D:/Apps/ffmpeg/bin/ffmpeg.exe",
  "ffprobe": "D:/Apps/ffmpeg/bin/ffprobe.exe",
  "install_root": "D:/Apps",
  "node": "D:/Tools/node.exe",
  "modules": "D:/Tools/avatar-runtime",
  "vrm_addon": "D:/Tools/VRM_Addon_for_Blender"
}
```

設定済みツール・キャッシュ・指定先を優先。取得前に容量・展開サイズ・空き領域を確認し、1回 1 GB 超の見込みなら理由と概算を先に示し、空き不足時は大容量追加を止める。許諾済み必須要素だけ補う。Blender はバックグラウンド・ファクトリー設定・自動実行無効で起動し GUI 手動アドオンに依存しない。カスタムスクリプトは必要モジュールを明示ロードする。

## ガイド索引の作成と検索

新テンプレートの PDF 出力時は同名 `.index.json` が生成されるためそのまま検索する。未製本時は `guide-index` で `book.json` から図位置を読める（ページ番号は表紙込み予定順）。モデリング原図と説明は[ガイド](model-guide.md#索引から図を引く)に従い登録する。索引のない旧 PDF のみ初回作成する。旧 PDF 読込のみ `pypdf` が必要で、検索と JSON 索引化に外部ライブラリは不要。上文の `$run`・`$p` を使い実絶対パスへ置換する。

```powershell
$bookPy = $p  # PDF 読込時は pypdf 導入済みインタプリタを選択
$pdf = "$art\mio\dist\Mio · AI モデリングガイド.pdf"
$index = "$art\mio\guide.index.json"
& $bookPy -X utf8 -B $run guide-index --source $pdf --out $index
& $p -X utf8 -B $run guide-find --index $index 分岐 肌露出 --limit 3
& $p -X utf8 -B $run guide-find --index $index --page 12
# 作業版がまだ PDF 化されていない場合
& $p -X utf8 -B $run guide-index --source "$art\mio\book.json" --out "$art\mio\work.index.json"
& $p -X utf8 -B $run guide-find --index "$art\mio\work.index.json" --id ear.fur
```

複数語は AND 一致、ページタイトルとキーワード優先。`total`・`hits`・版ハッシュを返す。PDF の `url` は一致ページ、`figures` は根拠ある図位置を指す。新テンプレートの `file` は原稿 `assets/` 相対、`row`・`column` は 1 始まり、`crop` は元画像左上基準のピクセル範囲。旧 PDF はしおりと本文のみ検索し、`needs_visual` に本文未抽出ページを列挙する。`figures` 空は未登録を意味し図なしを意味しない。ヒットしない場合は類義語・しおり・関連章を確認し、目視後に別名を `tags` へ記す。

旧ガイドの頻用図位置は独立した注釈 JSON で保存できる。前回 `guide-index` が返した PDF の完全 SHA-256 を入れ、実物理ページごとに確認済みフィールドを記入する（下例は構造のみ）。

```json
{
  "sha256": "元 PDF の完全ダイジェストへ置換",
  "edition": "r02",
  "pages": [
    {"page": 2, "id": "views", "tags": ["全身", "三面図"], "figures": [
      {"id": "body.front", "row": 1, "column": 1, "view": "正面", "role": "主正面",
       "scope": "顔比率・髪型・表情", "status": "有効", "file": "assets/front.png"}
    ]}
  ]
}
```

索引作成コマンドに `--labels "$art\mio\labels.json" --replace` を付けて更新する（デフォルトは上書き拒否）。原稿・PDF・注釈が変わると検索時に再構築を促す。改版時は新 PDF で注釈を再照合し、ハッシュだけ差し替えて旧ページ番号を流用しない。独立原図や外部修正の変更は原本も確認する。索引のためだけに旧ガイドを再組版しない。

## 参考画像から再オープン可能なバージョンへ

トポロジ・モーション・UV アトラス・クロス・ベイク・納品は[制作ツール索引](production-tools.md)から呼ぶ。任意の `modules` は `node_modules` の親、`vrm_addon` は `__init__.py` を含むアドオンディレクトリを指定し、現行 Blender セッションのみ有効化する。

```powershell
& $p -X utf8 -B $run init mio
# 既存プロジェクトで再 init しない。返却ディレクトリに model.py を書く
& $p -X utf8 -B $run build mio --version head01 --ref "$art\front.png" --ref "$art\side.png"
```

`init` はプロジェクトディレクトリと `TODO.md` を作り `todo` と入口パスを返す。既存プロジェクト引き継ぎ時は元 TODO を復元し、無い場合のみ[テンプレート](../assets/TODO.md)で補い再初期化しない。[造形例](modeling.md)を参考に `def build(project, refs):` を定義する。`project` はディレクトリ `Path`、`refs` は `--ref` 順の `Path` リスト。同ディレクトリからモジュールを import でき、`scripts/studio.py` が空シーンで実行し `head01.blend` を保存する。カラーレンダリングにはマテリアル・ワールド・ライトを設定する。`--script head_build.py` で別入口も指定可。新規・パッチとも実行順とプロジェクト内 Python ソースを `.blend` 内テキストに記録するが、元入力と外部依存も別途保持する（[再構築と保護](#元プロジェクトを保って局所修正する)）。

### 必要時に HairMesh を有効化する

スクリプトが拡張を呼ぶときだけ `--hairmesh` を付ける。現行バックグラウンドプロセスのみで導入済み拡張を有効化し、ユーザー設定は変えず自動生成もしない。新規と修正で二択。

```powershell
& $p -X utf8 -B $run build mio --version hair01 --script hair_build.py --hairmesh
& $p -X utf8 -B $run patch mio --from-version hair01 --version hair02 --script fix_hair.py --hairmesh
```

`bpy.ops.hairmesh` で呼ぶ（[髪束モデリング手順](hair.md#オプションの-hairmesh-髪束モデリング)）。成功時は戻り値と履歴の `hairmesh` にモジュール名とバージョンを記録する。依存欠如エラー時は `tools` が指す Blender とファクトリー設定下の拡張ライブラリを確認する。拡張検証を指示された際に通常メッシュで代用してはならない。

## 同一画角を使い回して構造と完成品を見比べる

```powershell
$base = & $p -X utf8 -B $run preview mio --version head01 --style clay --shots front:1 quarter:1 side:1 back:1 --sheet head01-clay.png | ConvertFrom-Json
$box = @($base.box)
& $p -X utf8 -B $run preview mio --version head01 --style line --shots front:1 quarter:1 --box @box --hide 'Fringe*' --label bare --sheet head01-bare.png
& $p -X utf8 -B $run preview mio --version head01 --shots front:1 --box @box --beside "$art\front.png" --sheet head01-match.png
# 既存プロジェクト修正時は指定ファイルを直接読み、プレビューのみ mio へ保存（元ファイル非上書き）
& $p -X utf8 -B $run preview mio --blend "$art\current.blend" --shots front:0 side:0 --label before
```

- `preview` は毎回ディスクから開き直す。`--version` と `--blend` は択一。返却 `blend` パスを確認する。`--shots` のコロン後はフレーム番号。`front`・`quarter`・`other`・`side`・`left`・`back` は平行投影 0°・+45°・−45°・+90°・−90°・180°。任意角は `yaw35:1`・`yaw-65:1`（−180°〜180°、正面 0°）。`scene` は既存カメラ、`--size` は幅ピクセル。
- 同一バッチの平行投影は選択フレームで画角を共有する。`--box X Y Z SPAN` はワールド中心と正方形辺長。比較時はまず全オブジェクト・必要全角度で枠を取り、返った4数値を他バージョンや層別へ流用する。背景が大きい場合は `--only` で除外するか手動指定する。`scene` は `--box` 非使用。
- `--only` と `--hide` は大文字小文字区別のオブジェクト名ワイルドカード複数指定で非表示優先。`--style clay` はクレイ、`line` は外輪郭、`projection` は可視幾何境界と折れ角、既定 `render` は本番レンダリング。
- [`--style topology`](topology.md#実メッシュの頭部トポロジを確認する)は `--only` で1メッシュを選び実ポリゴン線画と面数統計を出す。`--mesh-slot` で肌とアウトラインを分離、`--loop-edge` で閉ループ強調、`--deformed` でトポロジ不変の表情フレーム表示。`--baseline` 併用時はスロット範囲と変形設定を揃え、ループ起点は版ごとに取る。
- `--sheet` は既定で横1行結合。`--beside` は参考や旧版を左側へ並べ、返却 `columns` に順序を示す。等高スケールのみでアンカー・角度は自動補正しない。前後比較は同一カメラ・スタイルを保つ。同版同角の区別は `--label` を変える。同名ファイルは上書きせず保持する。

### 上段に参考、下段に現行版

```powershell
$refs = @("$art\front.png","$art\quarter.png","$art\side.png")
$head = & $p -X utf8 -B $run preview mio --version head01 --style clay --size 640 --box @box --label match --shots front:1 quarter:1 side:1 --above @refs --sheet match.png | ConvertFrom-Json
```

`--above` と `--beside` は択一。各平行投影に同数の上段参考を対応させ、`rows` で順を確認する。等比縮小・余白グレー埋めで頭高や角度は自動調整されないため事前に画角と比率を揃える。斜め原図が無い場合は実際の第3角度に替える。結合シートは確認用で、計測には `previews` 内の原寸単体図を使う。

### 再構築前のプレビューを固定する

[比較起点](alignment.md#再構築前のバージョンを固定する)確認後、この `preview` の完全 JSON と各単体 PNG を保存し、既存記録があれば再利用する。下例は初回のみ着手前実物を記録し、以後は候補版と出力名だけ変えて同一 `--baseline` を渡す。

```powershell
$views = @('--style','render','--size','640','--shots','front:1','back:1')
$record = Join-Path $info.root 'artifacts\mio\before-hair.json'
if (-not (Test-Path -LiteralPath $record)) {
    $before = & $p -X utf8 -B $run preview mio --version original --label hair-start @views
    if ($LASTEXITCODE -ne 0) { throw '再構築前のプレビューを取得できなかった' }
    $before | Out-File -LiteralPath $record -Encoding utf8 -NoClobber -ErrorAction Stop
}
& $p -X utf8 -B $run preview mio --version candidate --label review @views --baseline $record --above "$art\front.png" "$art\back.png" --sheet hair-review.png
```

`--baseline` は記録 JSON の絶対パスを取り `--sheet` と併用する。旧単体図と `box` を同順流用し、平行投影・フレーム・順・解像度・スタイル・`--only`・`--hide` を照合する。既定2段は再構築前・現行で、`--above` 併用時は参考が最上段になる（`--beside` 併用不可）。`baseline.blend`・`row_roles`・`rows` でファイルと行順を確認する。`compare` はデータ差分用で造形確認は画像で行う。

記録は元ファイル参照のみ。前回候補の出力で起点を置き換えない。記録の項目不足・角度変更・新輪郭見切れ時は元プロジェクトから共通条件で取り直す。旧画像のみなら `--above` で手動比較し画角制約を注記する。シーンカメラ・実表示・ライト・ポーズ・参考位置合わせは別途確認する。

### 原画カーブを現在のグレーモデルに重ねる

[読図方法](alignment.md)に従い原画からトレースし、プロジェクトへ `front-guide.json` を保存して同一カメラで跨版再利用する（別角度は別ファイル）。下例座標は書式デモ。

```json
{
  "source": "三面図正面、原図切抜 800×800、左上原点",
  "size": [640,640],
  "anchors": {
    "画面左瞳中心": [[300,430],[240,344]],
    "画面右瞳中心": [[500,430],[400,344]],
    "鼻先": [[400,480],[320,384]]
  },
  "curves": {
    "左副毛先内縁": {"color":"#B52161","axis":"x+","points":[[340,305],[342,344],[370,380],[385,397]]},
    "左副毛先外縁": {"color":"#167584","points":[[320,305],[327,349],[366,392],[385,397]]}
  },
  "marks": {"分岐":[340,305],"肌露出":[353,353],"収束":[385,397]}
}
```

`size` は対象モデル画像の幅高、`anchors` 各値は `[原図点, 基準モデル図点]`。離れた安定点2対以上で向き保存相似変換を求め、全曲線・目印へ共通の等比スケール・平行移動・画面回転を適用する。前髪修正のみなら例示アンカーでよいが、目間計測時は別安定点を選ぶ。全座標は単体画像ピクセル（右下正）。曲線と目印は原図座標系で、始点の後に2ハンドル＋終点を繋ぐ。`marks` 省略可。任意の `axis` は位置合わせ後の単調方向（`x+`/`x-`/`y+`/`y-`）で、意図的折り返しは区間分割する。

```powershell
$im = $head.previews[0]
$r = & $p -X utf8 -B $run overlay mio --guide front-guide.json --image $im --out head01-guides.png | ConvertFrom-Json
$r.registration
$r.marks
# 定量偏差が必要な場合は下の本版サンプルを用意する
& $p -X utf8 -B $run overlay mio --guide front-guide.json --image $im --samples head01-edge.json --out head01-checked.png
```

`overlay` はホスト Python 標準ライブラリ＋FFmpeg のみ使用。単体 PNG 絶対パスを受け、原画ベジェ曲線と目印円を重ねる（自動トレース・同名束探索・モデル編集はしない）。`registration.anchor_error_px`・`two_points_only`・`guide_sha256` を確認し、同サイズでも実アングルを確かめる。出力画像は原画線だけを描き、実測線で実エッジを隠さない。

定量評価が必要な場合、担当者が同アングルの可視輪郭または評価メッシュ投影から同名・同向き・同区間で採点し、他版混用防止のため `$r.image_sha256` を `image_sha256` へ入れる。

```json
{
  "image_sha256": "本版単体画像のハッシュへ置換",
  "curves": {"左副毛先内縁":[[272,244],[275,258],[278,271],[291,294],[304,310],[308,318]]},
  "marks": {"肌露出":[284,285]}
}
```

十分な点密度があれば `curves` の `difference` が弧長等分 101 対で平均/最大偏差・該当弧長位置・最大位置ピクセル差（モデル−参考）を算出する。`reverse_px` は指定方向の最大逆戻り、`max_turn_deg` は隣接区間の最大折れ角。同密度で比較し、毛先局所は生エッジも見る。点不足・ノイズ・遮蔽は数値へ影響する。目印の `delta_px` で肌露出の早遅を個別判定する。未採点項目は参考値のみで合格扱いしない。両縁・隣接余白・横深度は個別確認する。

### 同アングルで参考線画と Blender ジオメトリ投影を比較する

投影で実可視エッジを確認し、上の原画重ねと補完し合う。検証済み静止角の原画と線画を用意し、上文の `$box` を流用する（名前が違えば置換、`Fringe*` は[例](modeling.md)の `Fringe.L` 相当。統合メッシュ内の髪束はオブジェクト名では個別非表示できない）。

```powershell
& $p -X utf8 -B $run preview mio --version head01 --style projection --shots front:1 --box @box --beside "$art\front.png" "$art\front-lines.png" --sheet head01-front-check.png
# 45° 付近に疑点があるときだけ隣接静止角を補う
& $p -X utf8 -B $run preview mio --version head01 --style projection --shots yaw35:1 quarter:1 yaw55:1 --box @box --label cheek --sheet head01-cheek.png
```

`scripts/visible_lines.py` は指定フレームで変形・モディファイア評価後の可視ジオメトリへカメラレイを飛ばし、最前面から輪郭・オブジェクト境界・明確な折れ角・深度急変を抽出する（透視・平行投影両対応）。現行ビュー層のメッシュを不透明面として扱うため、透過髪板・テクスチャアイライン・マテリアル境界・緩いひだ・レンダー限定モディファイアは層別・クレイ・完成品で補う。小解像度静止フレームと対象パーツに絞り全フレーム一括実行しない。[逐線照合方法](review.md)でシートを目視する。

### 補助カメラアングルとマテリアル診断

平行投影は `top:1`（真上、正面が画面下向き）、`high:1`（水平 45°・俯角 40°）、`yaw135up30:1`、`yaw-35down15:1` も対応（水平 ±180°、俯仰 ±90°）。つむじや頭頂確認に使い、比較カメラは固定したまま長髪見切れ時だけ展示画角を分ける。モデルが小さすぎるときは無関係オブジェクトや離れた部品を除いて余白を確認する。

```powershell
$v = & $p -X utf8 -B $run preview mio --version head01 --shots front:1 high:1 top:1 --style layers --size 640 | ConvertFrom-Json
$box = @($v.box)
& $p -X utf8 -B $run preview mio --version head01 --shots front:1 high:1 --style alpha --size 640 --box @box
& $p -X utf8 -B $run preview mio --version head01 --shots high:1 top:1 --style checker --size 640 --box @box
```

3スタイルはバックグラウンドで一時 Cycles を使い、元ファイルへ書き戻さない。`layers` はオブジェクト色分け（リニア RGB 出力）、`alpha` は均一中立色。両者は標準的な Principled Alpha と Transparent ミックスを再現するが、全ノードグループ・ガラス屈折・ボリューム・エンジン固有透過・コンポジットまでは再現しないため `diagnostic.warnings` と本番レンダリングを確認する。`checker` は現行レンダー UV を表示し未設定はマゼンタ。全命名 UV を自動出力はしない。ジオメトリ投影はネイティブヘアーを描画しないため `diagnostic.skipped_hair` を確認し色分けと完成品で補う。

### 画面上の1点を追跡する

```powershell
& $p -X utf8 -B $run probe mio --version head01 --shot high:1 --size 640 --box @box --pixel 310 238
& $p -X utf8 -B $run inspect mio --version head01 --frame 1 --only 'Fringe*' --clearance-to Head
& $p -X utf8 -B $run check-uv mio --version head01 --frame 1 --only 'Fringe*' --tiles 1001 --stretch 4
```

- `probe` は単体プレビュー左上原点の `(x, y)` と同一バージョン・フレーム・幅・画角・表示設定を渡す（既存カメラは `--shot scene:1`）。`sha256` と `resolution` を確認し、`hits` を手前から順にオブジェクト・評価面番号・ワールド座標・距離・補間 UV・画像サンプリングまで読む。空ヒットはそのピクセル中心に検査対象三角形が無い意味なので `skipped` も確認する。細毛・AA・コンポジット・レンダー限定変形は完成色を変え得る。平面 UV の通常画像は近傍ピクセルを返すが、複雑座標・タイル・プロシージャルは空になり得る。`alpha_hint` は直結 Alpha/定数の概算のみで最終透明度ではない。
- `inspect` は指定フレーム（省略時は保存フレーム）のオブジェクト・モディファイア・マテリアルスロット・画像ソース・カーブ・履歴を返す。画像は出力ノードから辿るが混合ウェイトと有効層は別途確認する。距離検査には `--only` とターゲットメッシュ名が必要。メッシュ/変換可能曲面は評価頂点から対象面への最近接距離、ネイティブヘアーは制御点距離−変換後半径上限を測り、ワールド単位・最小点インデックス・計測数・接触候補数を返す。負値は接触候補。符号付き内外判定はなく補間や自己交差すべてを網羅しない。
- `check-uv` は各評価 UV の三角形数と例示面番号を返す（既定タイル 1001、複数タイルは明示指定）。タイル跨ぎと端はみ出しを別報告する。局所伸縮比はワールド面から正規化 UV 平面への主方向伸縮の最大/最小比（1 が等比）。閾値超過は再確認の手掛かりであり視覚品質そのものではない。`missing_uv`・`skipped`・`measured` を確認し、計測 0 件を合格にしない。

### 別アングルから同一表面点を特定する

`probe` の各ヒットは `triangle_vertices`（評価メッシュの3頂点番号、順厳守）と `barycentric`（同順3重み）を持ち、三角面内の1点を固定する。バージョン・フレーム・オブジェクト・インスタンス・カメラ・元ヒットと一緒に保存する。カメラ変更だけなら `world` をそのまま投影し、新アングルで手前に遮蔽がないか確認する。正面2層目が側面1層目になるため常に `hits[0]` と比較してはならない。

Blender スクリプトで位置を復元する際、`hit` は選択ヒット完全レコード、`instance` は depsgraph 上の該当オブジェクト/インスタンスとする。元バージョン・フレームを踏襲し評価状態・インスタンス・トポロジ一致を先に確認する。

```python
from character_audit import evaluated_mesh
from character_probe import resolve_hit_local

with evaluated_mesh(instance.object, graph) as mesh:
    local = resolve_hit_local(mesh, hit)
    world = instance.matrix_world @ local
```

オブジェクトローカル座標を返し、面番号・頂点順・重み不一致時は拒否する。番号一致だけでは同一メッシュの証明にならない。別プロジェクト・リトポ・細分割変更・ブラウザ簡易メッシュ切替時は対応付けか再特定が必要。評価面を元制御ケージとして直接書き換えない。[3D 注釈](hair-revision.md#blender-なしで修正箇所を指定する)では点座標とユーザーが変えたい関係性を区別する。隙間判定は両側髪面も調べ、頭皮ヒット点を開口位置と混同しない。

### 元プロジェクトを保って局所修正する

入力がユーザーの残したいディスク版か確認する。バックグラウンドは GUI 未保存編集を見られない。手動編集中や保存直後は指定入力を再取得し同時保存を避ける。最新状態を取れなければ欠損を伝え、ウィンドウ操作や旧版上書きをしない。

```powershell
$src = "$art\current.blend"
$before = & $p -X utf8 -B $run inspect mio --blend $src | ConvertFrom-Json
# オブジェクト名・共有ユーザー・現行版を確認。計画明確かつ本ラウンド用スクリプト配置後に次を実行。
& $p -X utf8 -B $run patch mio --blend $src --expect $before.sha256 --version hair02 --script fix_hair.py --protect 'Head' 'Eye*'
& $p -X utf8 -B $run compare mio --blend $src --against hair02 --protect 'Head' 'Eye*'
```

`patch` は絶対パス `--blend` かプロジェクト内 `--from-version` の択一。スクリプトはプロジェクト直下の信頼済み Python で `patch(project)` を定義し、開いたシーン上で修正する（独自ロード・保存・外部書出・旧全体再構築をしない）。ネイティブ実行のため保護検査はスクリプト自身のファイル操作を隔離しない。補助モジュールの import 経路とトップレベル処理を確認する。再オープン後は必ず名前でオブジェクトを再取得し、複数ユーザー共有マテリアルの片方だけ変えるなら先にシングルユーザー化する。

出力は常に新バージョン名。`--expect` は元ハッシュ検証。`--protect` の各名前/ワイルドカードは元オブジェクト一致が必須で、変更前後と候補再オープン後に検証し、保護対象に変化があればリリースしない。異常中断時は対象と `.pending-*.blend` を確認し未確認ファイルを正式版扱いせず、直近承認版から再開する。

[着せ替え](garments.md#着せ替え時に素体を保護する)では `garment-fit` が `--body` を自動保護し、`patch` は毎回渡す `--protect` で保護する。`inspect.history` の `protect` と `options.protect` を確認し引き継ぎ時に TODO と照合して再指定する。保護対象はメッシュの命名 float/3D ベクトル属性（`attributes`、肌の投影座標等）も比較し、マテリアルノードのカーブ制御点変化も `materials` へ計上する。同パス外部画像の上書きはカバーしないため[マテリアル確認](textures.md#着せ替え後も肌に残る影)で共有ベースカラーを確認する。

`compare` は `--version`/`--blend` を基準に `--against`（バージョン名か絶対パス）を読み取り専用比較し、`diff.added/removed/changed/violations` を返す（差分検出自体は失敗終了しない）。オブジェクト名基準のため改名は削除＋追加になる。頂点列・トポロジ・UV・カラー・マテリアルとノード・変換・モディファイア・リグ・シェイプキー・主要アニメーションを比較する。各ファイルは自身の保存フレームを使うためフレーム差によるポーズ違いを先に除く。トポロジや頂点順が変わった場合は同アングル投影と輪郭で類似性を判断する。差分サマリだけではカスタムノード・キャッシュ・外部画像・最終画の一致は保証されない。透過・変位・ライト・共有リソース変化は影響する完成画を見る。

`inspect.history` で基準・実行順・スクリプトパス・元ハッシュを確認できる。`.blend` 内 `character-3d.history.json` と読み取り専用テキストスナップショットは入口とプロジェクト内 import モジュールを保持する。外部入力・アドオン・共通ツール・動的実行ファイル・手動基準は別途保管する。記録通り元基準から順再構築し、再オープン比較して初めて再構築成功と言える。履歴のない旧ファイルは指定ディスクファイルを起点とする。

`capabilities` で引数・排他群・出力・終了コードを確認する。成功時は標準出力 JSON、失敗時は標準エラーの `kind`・`error` と終了コードで停止判断する。ビルド失敗・保護違反・未生成時に旧版画像を今回結果として出してはならない。診断タイムアウト時は元プロセスと出力を確認し重複投入を避ける。同版の無影響結果は再利用可。

バーチャル出演は先に[最新モデルを先に確認する](presenter.md#最新モデルを先に確認する)。適合プリセットがあれば [`presenter`](presenter.md#既存プリセットで素早く出演する) へ確定ドライ音声と口パクタイミング、またはフレーム別ポーズを渡し、`--window` 複数指定で必要区間だけレンダリングする。透過連番と各区間の元タイムコードを返し、`--reuse` は既存カットを読み取り専用で参照する。

## 動画と納品

新規キャラクターは静止確認後に必要に応じモーションへ進む。[既存モデルのモーション修正](motion.md#動画に合わせて既存キャラクターを修正する)は着手時から参考を見て抽出方式を択一する。新リグ確認時は `preview` と `animate` で別名保存した同一ファイルを指す。

```powershell
& $info.tools.ffprobe -v error -show_streams -show_format -of json "$art\turn.mp4"
& $p -X utf8 -B $run reference mio "$art\turn.mp4" --label turn --at 0 0.6 1.2
& $p -X utf8 -B $run reference mio "$art\turn.mp4" --label pose --frames 1 18 30
# プロジェクトにカメラ・FPS・解像度・モーションを設定し、まずキーフレーム確認
& $p -X utf8 -B $run preview mio --version wave --shots scene:1 scene:60 scene:180 --sheet wave-test.png
& $p -X utf8 -B $run animate mio --version wave --start 1 --end 180 --stream
# ユーザーが外部納品先を指定した場合のみ実行
& $p -X utf8 -B $run deliver mio head01-match.png (Join-Path $HOME 'Delivery')
```

`reference` は秒指定か 1 始まりフレーム番号の択一抽出。`animate` はプロジェクトのカメラと FPS で両端フレーム込み出力。既定は PNG 連番後エンコード、`--stream` は一時 PNG 1枚を使い回し逐次エンコード（単フレーム不要・再実行可向け）。どちらも無音 `<バージョン名>.mp4` で上書き拒否。テストと本番は別名にし、再開は[分割レンダリングと中断復旧](rendering.md#分割レンダリングと中断復旧)、透過や音声合わせは[バーチャル出演と解説動画](presenter.md)を使用。左右比較や字幕は別途合成し[モーションと納品](motion.md)で検査する。

プロジェクトディレクトリはスクリプト実位置基準。予約名 `bases` は `assets/bases/`、通常は `artifacts/<プロジェクト名>/`、抽出フレームは `references/`、一時領域は `artifacts/.temp/`。カレントリポジトリや素材フォルダへ書出さない。`deliver` はプロジェクト直下1ファイルを複製し既存上書き拒否。文書保守時は `& $p -X utf8 -B $run budget` を実行。
