<!-- readme-header:start -->

<p align="center">
  <img src="./assets/readme/nyxie-logo.png" width="100" height="100" alt="character-3d">
</p>

<h1 align="center">character-3d（日本語版）</h1>

<p align="center">
  <strong>キャラクターの立ち絵をもとに、AI アシスタントが Blender で編集できる 3D モデルを作ります。</strong>
</p>

<p align="center">
  <strong>日本語</strong> · <a href="https://github.com/CheshireMew/character-3d/blob/main/README.md">中文 (Upstream)</a> · <a href="./README.en.md">English</a> · <a href="./README.ko.md">한국어</a> | <a href="./SKILL.md">スキル定義</a> | <a href="./CONTRIBUTING.md">貢献</a> | <a href="https://github.com/maha0525/character-3d/issues">フィードバック</a>
</p>

<p align="center">
  <a href="https://github.com/maha0525/character-3d/stargazers"><img src="https://img.shields.io/github/stars/maha0525/character-3d?style=flat" alt="GitHub Stars"></a>
  <a href="https://github.com/maha0525/character-3d/forks"><img src="https://img.shields.io/github/forks/maha0525/character-3d?style=flat" alt="GitHub Forks"></a>
  <a href="https://github.com/maha0525/character-3d/blob/main/LICENSE"><img src="https://img.shields.io/github/license/maha0525/character-3d?style=flat" alt="Repository License"></a>
</p>

<!-- readme-header:end -->

> [!NOTE]
> このリポジトリは [CheshireMew/character-3d](https://github.com/CheshireMew/character-3d) の **日本語版フォーク** です。
> AI アシスタントへ読み込ませた際に中国語が通常会話へ混入するのを防ぐため、`SKILL.md`、`agents/openai.yaml`、`references/` 配下の全リファレンス、`assets/TODO.md`、および `scripts/` 配下の CLI ヘルプ・エラーメッセージ・UI 文字列を日本語化しています（ライセンスは上流と同じ MPL-2.0）。
> 作例 PDF（`examples/nyxie/nyxie-ai-modeling-guide.pdf`）および夜希モデル固有のプリセットデータのみ上流のまま保持しています。

## このスキルでできること

`character-3d` は、AI アシスタントにインストールして使うキャラクターモデリング用のスキルです。立ち絵を添えて作りたいものを伝えると、アシスタントが手元のパソコンで Blender を動かし、制作したモデルをさまざまな角度から見せてくれます。画像を見ながらチャットで修正を頼むことも、受け取った `.blend` ファイルを自分で編集することもできます。

| やりたいこと | 依頼できる作業 |
| --- | --- |
| 立ち絵を 3D モデルにする | 一から作ることも、手持ちの素体を使うこともできます。衣装や小物を作り、マテリアルを設定します。編集可能な Blender ファイルと制作スクリプトを受け取れます |
| 原画との違いを確かめる | 同じ角度からレンダリングした画像に原画の輪郭を重ね、形や位置、比率のずれを示します |
| 手持ちのモデルを直す | 顔立ち、髪型、衣装、配色などを調整し、別名で保存。同じ角度で修正前後を見比べられます |
| キャラクターを動かす | ボーンや表情を調整し、まばたきや発話時の口の形を作成。動かしたときの形の崩れや衣装のめり込みも確認できます |
| モデリング資料をまとめる | 参考画像に短い説明を加えます。必要に応じてパーツの分解図や組み立て方を補い、索引付きの PDF にもできます |

### 制作例 · 夜希（Nyxie）

<p align="center"><img src="./assets/readme/nyxie-art.png" width="30%" alt="夜希（Nyxie）の原画"><img src="./assets/readme/nyxie-front.png" width="23%" alt="Blender モデルの正面"><img src="./assets/readme/nyxie-side.png" width="23%" alt="側面"><img src="./assets/readme/nyxie-back.png" width="23%" alt="背面"></p>

左端が原画です。右の3枚は同じ Blender モデルを正面、側面、背面からレンダリングしたものです。

## 使い方

Agent Skills に対応し、画像の読み取り、ローカルファイルの操作、コマンド実行ができる AI アシスタントを使います。モデリングには Python 3 と Blender が必要です。資料の整理だけなら Blender は不要です。PDF を出力するときだけ[設定手順](references/tools.md)に沿って必要なライブラリをインストールしてください。

### 1. スキルをインストールする

Node.js が入っているパソコンでターミナルを開き、次のコマンドを実行して使うアシスタントを選びます。

```sh
npx skills add maha0525/character-3d
```

### 2. 立ち絵1枚から参考画像をそろえる

立ち絵をチャットに添付します。側面図や背面図があれば一緒に送ります。基準にする正面図を1枚決め、足りない角度を補います。原画に写っていない部分は推測だとわかるようにしておきます。

> $character-3d でこの立ち絵をもとに全身の正面図、側面図、背面図をそろえてください。同じ正面図を基準に、頭部もいくつかの角度から描いてください。原画の目つき、髪型、衣装を保ち、まず参考画像を見せてください。

### 3. モデルの作り方を選ぶ

#### A. 一からモデリングする

[自分のキャラクター用の AI モデリングガイド](#自分のキャラクター用の-ai-モデリングガイドの作り方)を作っておくと便利です。参考画像だけでも始められます。アシスタントは Blender で全身の比率を決めてから、顔、髪、衣装を作り、マテリアルを設定します。体や頭部を流用したい場合は、[素体ライブラリ](references/bases.md)から選んでもらうこともできます。

> $character-3d で私のキャラクター用のガイドと参考画像をもとに一からモデリングしてください。まず全身のグレーモデルと頭部の正面・側面を見せてください。最後に編集できる Blender ファイルとレンダリング画像を渡してください。

#### B. AI でモデルを生成し、仕上げをアシスタントに頼む

例えば [Tencent Hunyuan 3D](https://3d.hunyuan.tencent.com/) の Web 版では、現在[1日5回まで無料で生成](https://developer.cloud.tencent.com/techpedia/2779)できます。利用可能な回数はサイトでご確認ください。ほかの 3D 生成サービスも使えます。

1. **モデルを生成する。** 立ち絵や複数の角度から描いた参考画像をアップロードし、原画に最も近い体型とシルエットのモデルを選びます。
2. **パーツに分けて書き出す。** 髪、体、衣装、小物などを個別に編集できるように分け、GLB や FBX などで書き出します。付属のテクスチャも保存します。
3. **仕上げを頼む。** パーツ分けしたモデル、テクスチャ、原画のファイルパスを伝えます。[自分のキャラクター用のガイド](#自分のキャラクター用の-ai-モデリングガイドの作り方)があれば一緒に渡します。アシスタントは素体選びを省き、受け取ったモデルの形やマテリアルを原画やガイドに合わせて調整します。

> $character-3d でこのパーツ分け済みのモデルを仕上げてください。体型と衣装はそのままに、目つきと前髪を原画に近づけてください。別名で保存し、原画と同じ角度のレンダリング画像を並べて見せてください。

すでにモデルがある場合は、そのままアシスタントに渡して、直したい部分と残したい部分を伝えてください。[AI 生成モデルの仕上げ方](references/generated-models.md)は一体型とパーツ分け済みの両方に対応しています。髪型を保ちながら色むらを消す方法や、ひだやレースを残して裾のギザギザを整える方法を紹介しています。

## 自分のキャラクター用の AI モデリングガイドの作り方

**自分のキャラクターの原画や参考画像**を使い、ひと目でそのキャラクターだとわかる特徴や、作るときに間違えやすい部分を各画像に一、二文で書き添えます。どちらの方法でもガイドは任意です。画像とメモだけで使えるので、PDF にまとめる必要はありません。

| 項目 | 選ぶ画像 | 書き添えること |
| --- | --- | --- |
| 全体のデザイン | 原画と全身の正面図、側面図、背面図 | 基準にする正面図、頭身、シルエット、主な色 |
| 顔立ちと表情 | 正面と斜め前から見た顔のアップ | 少し上がった目尻や、上まぶたが虹彩にかかる具合など、必ず残したい特徴 |
| 髪型や独自の特徴 | 前髪、後ろ髪、獣耳などがよく見える角度の絵 | 分け目の位置、毛先の長さ、どの部分が何を隠すか |
| 衣装と小物 | 各部の拡大図、必要に応じて重ね着の順序がわかる図 | 分けておくパーツ、重なる順序、取り付け位置、色や素材の違い |

キャラクターに合う項目を選んでください。例えばメカなら、髪型の項目をヘルメットに変えて、顔を覆う装甲の開閉を図で示します。左右非対称のマントなら、正面図と背面図に「本人の左肩で留め、背中側はベルトを覆う」と添えます。AI で補った画像には、推測した部分を明記します。すでにモデルがあれば、同じ角度の画像で直したい箇所を丸で囲むと伝わります。

ガイド作りをアシスタントに頼むこともできます。

> $character-3d で私の立ち絵と三面図から短い AI モデリングガイドを作ってください。キャラクターの特徴が伝わる画像を選び、残したい体の比率や表情、間違えやすいパーツの重なりや取り付け方を書き添えてください。推測した部分は明記してください。

[『夜希 Nyxie AI モデリングガイド』](./examples/nyxie/nyxie-ai-modeling-guide.pdf)は作例です。夜希の修正過程や動作テストも含むため、同じ章立てや分量にする必要はありません。[PDF をダウンロード（中国語作例、129ページ、約35 MB）](https://github.com/maha0525/character-3d/raw/refs/heads/main/examples/nyxie/nyxie-ai-modeling-guide.pdf) · [図版索引](./examples/nyxie/nyxie-ai-modeling-guide.index.json)

## 詳しい手順

[頭部と体のモデリング](references/modeling.md) · [髪のブロック分けと調整](references/hair.md) · [AI 生成モデルの仕上げ](references/generated-models.md)

[ツールの設定](references/tools.md) · [素体の入手と調整](references/bases.md) · [原画との比較](references/alignment.md) · [モデリングガイドの作成](references/model-guide.md) · [表情とアニメーション](references/motion.md) · [公開チュートリアル](references/tutorials.md)

[体型の調整と衣装の確認](references/body.md) · [輪郭とまなざしの修正](references/face-revision.md) · [動きと映像出演](references/performance.md)

## ライセンスと素材

スキル、スクリプト、付属文書には [MPL-2.0](LICENSE) を適用します（原著作：[CheshireMew/character-3d](https://github.com/CheshireMew/character-3d)、Copyright (c) 2026 CheshireMew）。夜希のキャラクターデザイン、原画、レンダリング画像、サンプルのガイドは作例として掲載しており、このライセンスの対象外です。キャラクターのプロジェクト、元のモデル、テクスチャは同梱していません。[素体の一覧](references/bases.json)には入手先と読み込み設定を記載しています。第三者の素材を使う際は、それぞれの利用条件を確認してください。
