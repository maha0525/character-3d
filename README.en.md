<!-- readme-header:start -->

<p align="center">
  <img src="./assets/readme/nyxie-logo.png" width="100" height="100" alt="character-3d">
</p>

<h1 align="center">character-3d</h1>

<p align="center">
  <strong>Give your AI assistant a character illustration and get a 3D model you can edit in Blender.</strong>
</p>

<p align="center">
  <a href="./README.md">日本語</a> · <a href="./README.zh.md">中文</a> · <strong>English</strong> · <a href="./README.ko.md">한국어</a> | <a href="./SKILL.md">Skill</a> | <a href="./CONTRIBUTING.md">Contributing</a> | <a href="https://github.com/maha0525/character-3d/issues">Issues</a>
</p>

<p align="center">
  <a href="https://x.com/0xCheshire" title="X"><img src="https://img.shields.io/badge/X-%400xCheshire-000000?logo=x&amp;logoColor=white" alt="X：@0xCheshire"></a>
  <a href="https://t.me/CheshireBTC" title="Telegram"><img src="https://img.shields.io/badge/Telegram-CheshireBTC-26A5E4?logo=telegram&amp;logoColor=white" alt="Telegram：CheshireBTC"></a>
  <a href="https://blog.blacknico.com/" title="Blog"><img src="https://img.shields.io/badge/Blog-blog.blacknico.com-2E7D32?logo=rss&amp;logoColor=white" alt="Blog: blog.blacknico.com"></a>
  <a href="https://blacknico.com/" title="Homepage"><img src="https://img.shields.io/badge/Home-blacknico.com-1F6FEB?logo=googlechrome&amp;logoColor=white" alt="Homepage: blacknico.com"></a>
</p>

<p align="center">
  <a href="https://github.com/CheshireMew/character-3d/stargazers"><img src="https://img.shields.io/github/stars/CheshireMew/character-3d?style=flat" alt="GitHub Stars"></a>
  <a href="https://github.com/CheshireMew/character-3d/forks"><img src="https://img.shields.io/github/forks/CheshireMew/character-3d?style=flat" alt="GitHub Forks"></a>
  <a href="https://github.com/CheshireMew/character-3d/blob/main/LICENSE"><img src="https://img.shields.io/github/license/CheshireMew/character-3d?style=flat" alt="Repository License"></a>
</p>

<!-- readme-header:end -->

## What can I do with it?

`character-3d` is a skill you install in your AI assistant. Send the assistant a drawing and describe the character you want to make. It runs Blender on your computer and shows you renders from different angles. You can ask for changes in the same chat or open the `.blend` file and keep working on it yourself.

| Your goal | What the assistant can do |
| --- | --- |
| Turn a drawing into a 3D character | Build from scratch or adapt your base mesh, model the outfit and accessories, set up materials and deliver the Blender project and scripts |
| Check the likeness | Overlay the drawing’s outline on a render from the same angle to pinpoint differences in shape, placement and proportion |
| Revise an existing model | Adjust the face, hair, outfit or colors, save a separate version and show both versions from the same angles |
| Animate the character | Adjust the rig, create blinks and speech shapes, and check for distortion and clipping during movement |
| Prepare a modeling guide | Annotate a few reference images, add part diagrams and assembly notes where helpful, or make an indexed PDF |

### Example · Nyxie

<p align="center"><img src="./assets/readme/nyxie-art.png" width="30%" alt="Nyxie character artwork"><img src="./assets/readme/nyxie-front.png" width="23%" alt="Nyxie in Blender, front view"><img src="./assets/readme/nyxie-side.png" width="23%" alt="Side view"><img src="./assets/readme/nyxie-back.png" width="23%" alt="Back view"></p>

The original illustration is on the left. The front, side and back renders on the right come from the same Blender model.

## Getting started

Your AI assistant needs to support Agent Skills, read images, work with local files and run commands. Install Python 3 and Blender for modeling. You can organize references without Blender. Install the [PDF dependencies](references/tools.md) only if you want a PDF.

### 1. Install the skill

With Node.js installed, run this command in a terminal and select your assistant.

```sh
npx skills add CheshireMew/character-3d
```

### 2. Prepare reference views from one illustration

Send the assistant your drawing and any side or back views you have. Pick one front view to guide the other angles. Flag any details hidden in the original as estimates.

> Use $character-3d to fill in the missing front, side and back views of this character. Use the same front view to draw the head from several angles. Keep the expression, hairstyle and outfit from the illustration. Show me the references first.

### 3. Choose how to build the model

#### A. Build from scratch

We recommend [making an AI modeling guide for your character](#how-to-make-an-ai-modeling-guide-for-your-character). You can also start with the images alone. The assistant establishes the proportions in Blender, then models the face, hair and outfit and sets up materials. If you want to reuse a body or head, ask it to check the [base mesh library](references/bases.md).

> Use $character-3d to build this character from scratch using my character guide and reference images. Show me the untextured body and front and side views of the head first. Deliver an editable Blender project and renders.

#### B. Generate a model with AI and have the assistant refine it

One option is [Tencent Hunyuan 3D](https://3d.hunyuan.tencent.com/). Its web app currently offers [5 free generations per day](https://developer.cloud.tencent.com/techpedia/2779). Check the site for your available quota. You can also use another AI 3D generator.

1. **Generate a model.** Upload the illustration or multiple views. Pick the result that best matches the original proportions and silhouette.
2. **Separate the parts and export.** Split the hair, body, clothing and accessories into individually editable parts. Export the model as a GLB or FBX, for example, and keep any accompanying textures.
3. **Hand it to the assistant.** Share the paths to the model, textures and original artwork. Include [your character’s guide](#how-to-make-an-ai-modeling-guide-for-your-character) if you have one. The assistant skips base mesh selection and uses your references to refine the shape and materials of the model you supplied.

> Use $character-3d to refine this model with separate parts. Match the gaze and bangs to the artwork. Keep the body proportions and outfit. Save a new version and show the artwork next to a render from the same angle.

Already have a model? Send it straight to the assistant and specify what to change and what to keep. The [guide to refining AI-generated models](references/generated-models.md) (in Chinese) covers whole models and separate parts, including how to clean blotchy hair without changing its shape and smooth jagged hems while preserving folds and trim.

## How to make an AI modeling guide for your character

Start with **your character’s own artwork and reference views**. Add a sentence or two to each image about what makes the character recognizable and what a modeler might get wrong. The guide is optional for both routes, and you can use the annotated images directly without making a PDF.

| Subject | Images to use | What to point out |
| --- | --- | --- |
| Overall design | Original artwork and full-body front, side and back views | Which front view to follow, head-to-body ratio, silhouette and main colors |
| Face and expression | Front and three-quarter close-ups | Features to preserve, such as slightly upturned eyes or how much of the iris the upper lid covers |
| Hair and distinctive features | Views that show the bangs, back of the hair, ears or other defining features | Where the hair parts, how far the ends reach and what overlaps |
| Clothing and accessories | Close-ups and a layer diagram if needed | Which parts stay separate, what covers what, where pieces attach, colors and materials |

Pick what matters for your character. For a mech, replace the hair section with helmet views showing how the faceplate opens. For an asymmetric cape, add front and back views with a note like “Fastens at the character’s left shoulder and covers the belt at the back.” Mark any guesses in AI-generated views. If you already have a model, add a screenshot from the same angle and circle the area to change.

You can also ask the assistant to put the guide together.

> Use $character-3d to make a short AI modeling guide from my illustration and turnaround sheet. Pick the views that best show my character’s distinctive features. Mark proportions and expressions to preserve, explain tricky overlaps and attachments, and flag any details you had to infer.

The [Nyxie AI Modeling Guide](./examples/nyxie/nyxie-ai-modeling-guide.pdf) is a case study. It includes revisions and motion tests specific to Nyxie. Your guide can skip those chapters and be much shorter. [Download the PDF (Chinese, 129 pages, about 35 MB)](https://github.com/CheshireMew/character-3d/raw/refs/heads/main/examples/nyxie/nyxie-ai-modeling-guide.pdf) · [Figure index](./examples/nyxie/nyxie-ai-modeling-guide.index.json)

## Detailed guides

[Head and body modeling](references/modeling.md) · [Hair sections and refinement](references/hair.md) · [Refining AI-generated models](references/generated-models.md) (in Chinese)

[Tool setup](references/tools.md) · [Base meshes and fitting](references/bases.md) · [Compare the model with the artwork](references/alignment.md) · [Modeling guides](references/model-guide.md) · [Expressions and animation](references/motion.md) · [Public tutorials](references/tutorials.md) (in Chinese)

[Body proportions and clothing fit](references/body.md) · [Face and gaze revisions](references/face-revision.md) · [Motion and presentation](references/performance.md) (in Chinese)

## Star History

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/CheshireMew/character-3d/star-history/star-history-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/CheshireMew/character-3d/star-history/star-history.svg">
  <img alt="GitHub Star History for character-3d" src="https://raw.githubusercontent.com/CheshireMew/character-3d/star-history/star-history.svg">
</picture>

## License and assets

The skill, scripts and documentation are licensed under [MPL-2.0](LICENSE). Nyxie’s design, artwork, renders and sample guide are provided for demonstration and are excluded from that license. The repository does not include the character project, source meshes or textures. The [base mesh manifest](references/bases.json) lists sources and import settings. Check the terms for each third-party asset before use.
