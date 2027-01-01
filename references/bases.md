# 利用可能なモデルとダウンロード先

4つのソース素材から5つの Blender プロジェクトを生成できる。Sick のフルキャラクターと独立頭部は同じダウンロードを共有する。BOOTH ページでは「無料ダウンロード」を選択し、ログインを求められた場合は自身のアカウントを使う。GitHub リンクは対象ファイルを直接ダウンロードできる。

| 配布元 | ダウンロード | 生成されるローカルプロジェクト | 適用用途 |
|---|---|---|---|
| Siroino Works · SiroinoSotai 1.0 | [SiroinoSotai_1.0.zip](https://booth.pm/ja/items/8268676) | `siroino.blend` | 日本系アニメ調 PC 向けボディ（頭部なし）。8,421 頂点、16,704 三角面、60 ボーン。Unity 腕ひねりコンストレイント未移行 |
| MITUBASINA · Sick v1.1 | [Sick_v1.1.zip](https://booth.pm/ja/items/8664885) | `sick.blend` / `sick-head.blend` | 純正ボディ・髪・トップス・スカート・靴下および衣装ボーン付き。独立頭部には変位を持つシェイプキーが 433 個（調整用キー含む） |
| pixiv · VRoid β Victoria Rubin | [Victoria_Rubin.vrm](https://raw.githubusercontent.com/madjin/vrm-samples/master/vroid/beta/Victoria_Rubin.vrm) | `victoria-head.blend` | やや丸顔、5母音、左右まばたき。独立した髪型と元アーマチュアを保持、変位ありキー 40 個 |
| Imprint · Iris | [imprint-iris.glb](https://raw.githubusercontent.com/alexandruleca/istaryo/main/imprint/ui/public/models/imprint-iris.glb) | `iris-head.blend` | 軽量な発話プレビュー用。jawOpen と blink のみ。左右同時まばたき、アーマチュアなし |

[ソース・インポート一覧](bases.json)に採用版の配布元ページ・ライセンス・ファイルハッシュ・パーツマッピングを記録している。Git には説明・一覧・ツールのみを保持する。モデル・テクスチャ・ローカル索引・プレビューは `assets/bases/` に配置され、`.gitignore` 対象となっている。ローカルライブラリがない場合は下記手順で再構築するか、原画から直接モデリングする。

## ローカルでの選定

ローカルでプレビュー生成済みなら、`assets/bases/` の `assembly.png`（ボディと純正衣装）および `heads.png`（頭部モデル）を確認できる。初回利用時は先に[再構築手順](#追加と再構築)で必要素材を準備する。`bases` はローカル素体ライブラリの予約名である。マスター版は `assets/bases/library.json` からのみ選び、変更は独立プロジェクトへ書き出す。SiroinoSotai を標準体型へ戻すときは調整用シェイプキーをゼロにする。Sick はフラットカラーテクスチャのため、対象ライティングに合わせて陰影と透過を設定し、ポーズ変更後に貫通を再確認する。元 FBX の Body は実際には顔であり、インポート時に Face へ改名される。Hair_Bace は後頭部を補うため、髪型変更時は側面と煽り視点を確認する。

独立頭部には必要な元アーマチュアが残り、未使用の身体ボーンが含まれる場合がある。純正の頭身セットが必要なときは直接 sick から始める。頭部差し替え時は首の切り口・頭ボーン・静止向き・スケールを先に揃え、次にスキニング・継ぎ目・髪ベース（ヘアキャップ）を確認する。異なる頭部モデル間でシェイプキー番号は共有されない。

以下のコマンドは Skill ディレクトリで実行する。プロジェクト名は独立させ、出力名が衝突する場合は新バージョン名にする。ファイル作成を明記したもの以外は JSON のみを返す。各入力仕様は `capabilities` で確認する。

```powershell
$p = (Get-Command python -CommandType Application -ErrorAction Stop).Source
$run = (Resolve-Path scripts/run.py).Path
$lib = (Resolve-Path assets/bases).Path
$r = (Resolve-Path references/recipes).Path
& $p -X utf8 -B $run base-select bases --target "$r\target.json"
& $p -X utf8 -B $run init my-character
& $p -X utf8 -B $run base-inspect my-character --source "$lib\sick.blend"
```

[目標サンプル](recipes/target.json)の比率はデモ用である。`ratios` の代わりに `pixels` を使える。正面裸頭（髪なし頭部）の耳込み幅 `width`、顎先から頭頂までの高さ `height`、両目中心距離 `eyes` を入力し、等比側面図があれば奥行き `depth` も追加する。正確に測れない目幅や奥行きは省略できる。モデル側は Face のワールド座標バウンディングボックスを使い、目幅は目ボーン中心を優先する。生え際・後頭部欠損・耳の大きさも数値へ影響する。指定比率の平均相対誤差の昇順で順位付けし、同点時は一覧順を維持する。入力は原画計測値であり、ツールが画像を自動認識するわけではない。

`role` には head・body・assembly を指定できる。`requires` で rig・uv・blink・vowels などの機能要件を指定する。索引は紐付けた各シェイプキーに実際の変位があるかを確認するが、動きの品質までは保証しない。計測値不足・機能不足・ファイルハッシュ不一致の候補は excluded に入る。候補を選んだら、まず正面・側面・斜めを原画と照合する。

## 形状調整と衣装

以下の例は互いに独立している。現在の要件に該当する分岐だけを実行する。編集は保存済み入力を用い、プロジェクトディレクトリに別名保存してから再オープンして確認する。`--expect` で参照元 SHA-256 を固定できる。`--protect` で変更禁止オブジェクトを宣言し、保護失敗した一時候補は納品しない。

```powershell
& $p -X utf8 -B $run face-fit my-character --blend "$lib\sick-head.blend" --version face1 --recipe "$r\sick-face.json"
& $p -X utf8 -B $run deform-check my-character --from-version face1 --baseline "$lib\sick-head.blend" --recipe "$r\sick-test.json" --sheet face1.png
& $p -X utf8 -B $run base-fit my-character --blend "$lib\sick.blend" --version medium --recipe "$r\body-keys.json" --protect Face
& $p -X utf8 -B $run base-fit my-character --blend "$lib\sick.blend" --version body1 --recipe "$r\body-sick.json" --protect Socks
& $p -X utf8 -B $run garment-fit my-character --from-version body1 --version socks1 --reference "$lib\sick.blend" --body SiroinoSotai_PC --garment Socks --max-gap 0.06 --weights --protect Face Skirt
& $p -X utf8 -B $run deform-check my-character --from-version socks1 --baseline "$lib\sick.blend" --recipe "$r\socks-test.json"
```

- [輪郭パラメータ](recipes/sick-face.json)の eye・mouth・nose は、-Y 向き・Z 上向きでの +X 側の目・口・鼻先のワールド座標である。モデル変更時は再計測する。face_width・jaw_width・chin_length・eye_distance・eye_width・eye_height・mouth_width は 1 が元値となる。eye_tilt は目頭・目尻の傾き変化、eye_level・mouth_level・nose_depth は頭高に対する相対変位である。元メッシュ・全シェイプキー・also 指定パーツ・目ボーンへ同一の空間変形を適用する。フル髪型は別途貫通を確認する。
- 純正衣装は[同名キー](recipes/body-keys.json)を優先利用する。follow_keys は存在するキーのみ同期する。比率変更時は[体型サンプル](recipes/siroino-fit.json)を使う。height は足裏から選択ボディおよび任意の head メッシュ最高点までのスパン（ワールド単位）である。肩幅・腰幅・脚長は局所変形係数であり、Hips・Neck の静止アーマチュア上でのみ使用する。比率変更は純正衣装の互換性に影響し得る。
- [個別フィット](recipes/body-sick.json)では exclude 指定の衣装が元位置を保つ。`garment-fit` は変形前後で同一トポロジのボディ表面変位を衣装へ転写し、現行プロジェクトの `--body` オブジェクトを自動保護する。その他の変更禁止パーツは `--protect` で指定する。[着せ替えチェック](garments.md#着せ替え時に素体を保護する)に従って脱衣状態も確認する。max-gap は初期距離上限を制限する。`--weights` は既存ボーンウェイトを置換するため、スキニング再構築が明確に必要な場合のみ使う。スカート裾や袖口に独立ボーンがある場合は元ウェイトを優先保持する。両脚間・指・ゆったり垂れる衣装の近傍では実フィットを必ず目視確認する。
- `shape-transfer my-character --from-version face1 --version face2 --object Face --donor "$lib\sick-head.blend" --keys mouthSmileLeft mouthSmileRight --replace` は、ドナー側相対キーのワールド空間変位をターゲット基準へ加算する。スケール・向き・頂点対応が一致する版同士にのみ適用可能である。既存キーの上書きはデフォルトで拒否され、リセットが必要な場合のみ `--replace` を使う。輪郭調整は既存表情をすでに同期しているため、自動上書きし直す必要はない。
- [関節](recipes/joints.json)、[Victoria](recipes/victoria-test.json)、[Iris](recipes/iris-test.json)それぞれにテストパラメータがある。関節角はボーンローカル XYZ 軸で単位は度。表情比較シートの各列は tests 順に並ぶ。計測はバックグラウンドの一時セッションで行い、ポーズは保存しない。

`deform-check` の passed は、全項目に実変位があり、かつ影響エッジの 99 パーセンタイル伸縮倍率が max_p99（デフォルト 3 は一次スクリーニング基準）を超えないことを要求する。`--baseline` は別途 regression_free を算出する。エッジごとに、基準線超えかつベースライン比 10% 超の悪化、元長 1% 未満への新規潰れ、ピーク変位の半減超をチェックする。アニメ調表情では予備の目・口パーツを頭内に収納することが多く、元の Sick でもまばたきや開口で絶対伸縮アラートが出る。両結果とも保持したうえで、閉じ目線・口角・視線・貫通を目視確認する。コマンド成功後も必ず JSON の計測値を読む。

## 追加と再構築

`base-inspect` は .blend・.fbx・.glb・.gltf・VRM 0.x に対応する。inventory 内のトポロジ要約、UV、ボーン、未ウェイト頂点、ウェイト和の偏差、空シェイプキー、欠損テクスチャを確認する。FBX はアニメーションを読み込まない。VRM 0.x は glTF 経由で読み込みシェイプキー名を復元するが、Unity や VRM の全シェーダー・物理設定までは復元しない。ライセンス未確認の場合は許可範囲内でのみ閲覧する。

`base-import my-character --source <絶対パス> --profile <マッピングファイル> --version source1` は、[一覧](bases.json)内の単一 profile オブジェクトをマッピングファイルとして使用する。only は元オブジェクト名指定、rename は絞り込み後に適用、colors は指定マテリアルをフラットカラーテクスチャへ変更、images は元ノードの画像再接続に使う。パスは入力モデル基準の相対パスである。シェイプ・マッピング・入力ハッシュは .blend の履歴と出典テキストへ記録される。外部画像はローカルのソースディレクトリを参照したままなので、移行時は必要に応じて再接続する。

### 新規マシンでの再構築

`assets/bases/library.json` がすでにある場合はそのまま選定する。初回再構築時は Skill 配下に `assets/bases/sources/` を作成し、上表の4つのダウンロードを下表の相対パス構成へ配置する。列挙したファイルだけで足りる。プロジェクトが相対パスで外部テクスチャを読むため、`sources/` は削除せず保持する。

| 配置先 | ダウンロードから取り出すファイル |
|---|---|
| `siroino/` | `SiroinoSotai.blend` と TEX 配下の `SiroinoSotaiNormal_PC_2k.png`、`SiroinoSotaiNormal_Mobile_2k.png`（3ファイルを同一階層に配置） |
| `sick/` | FBX 配下の `Sick.fbx`、Texture 配下の `Body_Color.png`、`Face_Color.png`、`Hair_Color.png`、`Cloth_Base_color.png`、`Socks_Base_color.png`、および下記の `Cloth.fbx` |
| `Victoria_Rubin.vrm` | ファイル名そのまま |
| `iris.glb` | `imprint-iris.glb` を `iris.glb` に改名 |

Sick v1.1 の衣装は `Sick_Package.unitypackage` 内にある。gzip 圧縮 tar として読み取り、`pathname` の内容が `Assets/Sick/中身/FBX/Cloth.fbx` であるディレクトリを見つけ、同ディレクトリの `asset` を `sick/Cloth.fbx` として保存する。Unity の起動は不要である。

Skill ルートディレクトリで以下を実行し、5つのプロジェクトとローカル索引を生成する。プレビュー画像はライブラリ構築には関与しない。

```powershell
$p = (Get-Command python -CommandType Application -ErrorAction Stop).Source
$run = (Resolve-Path scripts/run.py).Path
$src = (Resolve-Path assets/bases/sources).Path
$list = (Resolve-Path references/bases.json).Path
& $p -X utf8 -B $run base-index bases --catalog $list --prepare-from $src
```

`base-index` に `--prepare-from` を渡さない場合は、既存バージョンに対して索引のみ作成する。索引・プロジェクトはいずれも上書きされない。バージョン追加時は新しい `--index` ファイルを使い、選定時の `base-select` でも同じファイルを指定する。ダウンロードファイルが一覧のハッシュ値と一致しない場合は、まずバージョンを確認する。

SiroinoSotai と Sick のモデルは各配布ページの CC0 に従って利用する。VRoid は確認済みの β サンプルに限る。Iris の改変部分は Apache-2.0 のため、再配布時は必要なライセンスと変更表記を残す。サードパーティ SDK・ロゴ・シェーダーの権利は別途確認する。
