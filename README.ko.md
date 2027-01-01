<!-- readme-header:start -->

<p align="center">
  <img src="./assets/readme/nyxie-logo.png" width="100" height="100" alt="character-3d">
</p>

<h1 align="center">character-3d</h1>

<p align="center">
  <strong>AI 도우미가 Blender에서 캐릭터 일러스트를 편집 가능한 3D 모델로 만들어 줍니다.</strong>
</p>

<p align="center">
  <a href="./README.md">日本語</a> · <a href="./README.zh.md">中文</a> · <a href="./README.en.md">English</a> · <strong>한국어</strong> | <a href="./SKILL.md">문서</a> | <a href="./CONTRIBUTING.md">기여</a> | <a href="https://github.com/maha0525/character-3d/issues">피드백</a>
</p>

<p align="center">
  <a href="https://x.com/0xCheshire" title="X"><img src="https://img.shields.io/badge/X-%400xCheshire-000000?logo=x&amp;logoColor=white" alt="X：@0xCheshire"></a>
  <a href="https://t.me/CheshireBTC" title="Telegram"><img src="https://img.shields.io/badge/Telegram-CheshireBTC-26A5E4?logo=telegram&amp;logoColor=white" alt="Telegram：CheshireBTC"></a>
  <a href="https://blog.blacknico.com/" title="Blog"><img src="https://img.shields.io/badge/Blog-blog.blacknico.com-2E7D32?logo=rss&amp;logoColor=white" alt="블로그：blog.blacknico.com"></a>
  <a href="https://blacknico.com/" title="Homepage"><img src="https://img.shields.io/badge/Home-blacknico.com-1F6FEB?logo=googlechrome&amp;logoColor=white" alt="홈페이지：blacknico.com"></a>
</p>

<p align="center">
  <a href="https://github.com/CheshireMew/character-3d/stargazers"><img src="https://img.shields.io/github/stars/CheshireMew/character-3d?style=flat" alt="GitHub Stars"></a>
  <a href="https://github.com/CheshireMew/character-3d/forks"><img src="https://img.shields.io/github/forks/CheshireMew/character-3d?style=flat" alt="GitHub Forks"></a>
  <a href="https://github.com/CheshireMew/character-3d/blob/main/LICENSE"><img src="https://img.shields.io/github/license/CheshireMew/character-3d?style=flat" alt="Repository License"></a>
</p>

<!-- readme-header:end -->

## 이 스킬로 무엇을 할 수 있나요?

`character-3d`를 설치하면 대화로 3D 캐릭터 제작과 수정을 요청할 수 있습니다. 일러스트를 보내거나 기존 모델의 파일 경로를 알려 주세요. AI 도우미가 내 컴퓨터의 Blender로 모델링하고 여러 각도의 렌더링 이미지를 보여 줍니다. 이미지를 보고 수정을 요청하거나 `.blend` 파일을 열어 직접 이어서 편집할 수 있습니다.

| 원하는 작업 | 도우미가 하는 일 |
| --- | --- |
| 일러스트를 3D 캐릭터로 만들기 | 처음부터 모델링하거나 기존 베이스 메시를 활용해 이목구비, 의상, 장신구를 만들고 재질을 설정한 뒤 Blender 프로젝트와 모델링 스크립트를 제공합니다. |
| 원화와 다른 점 찾기 | 같은 각도에서 렌더링한 모델에 원화 윤곽을 겹쳐 비율, 위치, 형태 차이를 표시합니다. |
| 기존 모델 수정 | 지정한 부분만 바꿔 새 버전으로 저장하고 같은 각도에서 전후를 비교합니다. |
| 캐릭터에 움직임 넣기 | 뼈대와 표정을 조정하고 눈 깜빡임과 말할 때의 입 모양 등을 만든 뒤 움직일 때 뒤틀리거나 서로 뚫고 나오는 부분을 확인합니다. |
| 모델링 자료 정리 | 참고 이미지에 짧은 설명을 달고 필요에 따라 부품도와 조립 설명을 추가합니다. 색인이 있는 PDF로도 만들 수 있습니다. |

### 모델링 예시 · Nyxie

<p align="center"><img src="./assets/readme/nyxie-art.png" width="30%" alt="Nyxie 원화"><img src="./assets/readme/nyxie-front.png" width="23%" alt="Nyxie의 Blender 모델 정면"><img src="./assets/readme/nyxie-side.png" width="23%" alt="모델 측면"><img src="./assets/readme/nyxie-back.png" width="23%" alt="모델 뒷면"></p>

맨 왼쪽은 원화이고 오른쪽 세 장은 동일한 Blender 모델을 앞, 옆, 뒤에서 렌더링한 이미지입니다.

## 사용 방법

Agent Skills를 지원하며 이미지를 보고 로컬 파일을 읽고 쓰고 명령을 실행할 수 있는 AI 도우미를 선택하세요. 모델링에는 Python 3과 Blender가 필요합니다. 참고 이미지와 설명만 정리한다면 Blender는 생략해도 됩니다. PDF로 내보낼 때는 [도구 안내](references/tools.md)에 따라 필요한 패키지를 설치하세요.

### 1. 스킬 설치

Node.js가 설치된 컴퓨터에서 터미널을 열고 다음 명령을 실행한 뒤 안내에 따라 AI 도우미를 선택하세요.

```sh
npx skills add CheshireMew/character-3d
```

### 2. 일러스트 한 장으로 참고 이미지 준비하기

도우미에게 일러스트를 보내세요. 옆모습과 뒷모습이 있다면 함께 보내도 됩니다. 먼저 기준이 될 정면 한 장을 고르고 빠진 각도를 보충합니다. 원화에서 보이지 않는 부분은 추정이라고 표시해 두세요.

> $character-3d로 이 일러스트를 바탕으로 전신 정면도, 측면도, 후면도를 완성하고 같은 정면도를 기준으로 머리도 여러 각도에서 그려 줘. 원화의 눈빛, 머리 모양, 의상을 유지하고 참고 이미지부터 보여 줘.

### 3. 모델링 방식 선택하기

#### A. 처음부터 모델링

먼저 [내 캐릭터를 위한 AI 모델링 가이드](#내-캐릭터를-위한-ai-모델링-가이드)를 만드는 것을 권장합니다. 참고 이미지로 바로 시작해도 됩니다. 도우미가 Blender에서 전신 비율을 먼저 잡고 얼굴, 머리카락, 의상, 재질을 만듭니다. 기존 몸체나 머리를 재사용하려면 [베이스 메시 라이브러리](references/bases.md)에서 골라 달라고 하세요.

> $character-3d로 내 캐릭터 가이드와 참고 이미지에 맞춰 처음부터 모델링해 줘. 먼저 재질을 입히기 전 전신 모델과 머리의 정면 및 측면을 보여 주고, 마지막에 편집 가능한 Blender 프로젝트와 렌더링 이미지를 줘.

#### B. AI로 모델을 생성한 뒤 도우미에게 다듬기 요청

[텐센트 Hunyuan 3D](https://3d.hunyuan.tencent.com/)를 이용해 보세요. 웹 버전에서는 현재 [하루 5회 무료 생성](https://developer.cloud.tencent.com/techpedia/2779)이 가능하며 실제 한도는 사이트 표시를 따릅니다. 다른 AI 3D 모델링 사이트도 사용할 수 있습니다.

1. **모델 생성.** 일러스트나 여러 각도의 참고 이미지를 사이트에 올려 캐릭터 모델을 만들고 비율과 윤곽이 원화에 가장 가까운 버전을 고르세요.
2. **부품 분리 및 내보내기.** 머리카락, 몸, 옷, 장신구 등을 개별 편집이 가능한 단위로 나눕니다. GLB 또는 FBX 등으로 내보내고 텍스처도 함께 보관하세요.
3. **다듬기 요청.** 분리된 모델, 텍스처, 원화의 파일 경로와 함께 [내 캐릭터 가이드](#내-캐릭터를-위한-ai-모델링-가이드)가 있다면 첨부하세요. 도우미가 베이스 메시 선택을 건너뛰고 원화와 가이드에 맞춰 이 모델의 형태와 재질을 수정합니다.

> $character-3d로 이 분리된 모델을 다듬어 줘. 몸의 비율과 의상은 유지하고 눈빛과 앞머리를 원화에 맞춰 줘. 새 버전으로 저장한 뒤 원화와 같은 각도의 렌더링 이미지를 나란히 보여 줘.

이미 모델이 있다면 바로 전달하고 수정할 부분과 유지할 부분을 알려 주세요. [AI 생성 모델 다듬기](references/generated-models.md)는 일체형과 분리형 모두에 적용됩니다. 머리카락의 얼룩을 지우면서 모양을 유지하거나 옷자락의 톱니 모양을 정리하면서 주름과 레이스를 살릴 수 있습니다.

## 내 캐릭터를 위한 AI 모델링 가이드

**내 캐릭터의 원화와 참고 이미지**로 짧은 가이드를 만들어 보세요. 이미지마다 한두 문장으로 캐릭터를 한눈에 알아볼 수 있는 특징과 모델링할 때 틀리기 쉬운 부분을 짚어 줍니다. 두 방식 모두에 도움이 되며 필요할 때만 만들면 됩니다. PDF로 편집할 필요도 없습니다.

| 항목 | 고를 이미지 | 옆에 적을 내용 |
| --- | --- | --- |
| 전체 모습 | 원화, 전신 앞·옆·뒷모습 | 기준 정면도, 머리와 몸의 비율, 윤곽, 주요 색상의 특징 |
| 얼굴과 인상 | 정면과 이목구비가 잘 보이는 사선 클로즈업 | 살짝 올라간 눈꼬리, 홍채를 일부 가리는 윗눈꺼풀 등 꼭 지킬 특징 |
| 머리 모양과 고유 특징 | 앞머리, 뒷머리, 동물 귀 등 특징이 잘 보이는 각도 | 가르마 방향, 머리끝 위치, 서로 가리는 부분 |
| 의상과 장신구 | 의상 세부 이미지와 필요시 레이어 구성도 | 분리할 부품, 겹치는 순서, 연결 위치, 색상과 재질 차이 |

캐릭터에 맞춰 항목을 조정하세요. 메카는 머리 모양 대신 헬멧을 넣고 안면 장갑의 개폐 방식을 그리면 됩니다. 비대칭 망토라면 앞뒷면 이미지와 함께 “망토는 캐릭터 기준 왼쪽 어깨에 고정되며 뒤에서 허리띠를 덮는다”라고 적으면 충분합니다. AI로 보충한 이미지에서 추정한 부분은 표시하세요. 기존 모델이 있다면 같은 각도의 스크린샷에 수정할 곳을 동그라미로 표시해도 됩니다.

이 단계도 도우미에게 맡길 수 있습니다.

> $character-3d로 내 일러스트와 삼면도를 참고해 짧은 AI 모델링 가이드를 만들어 줘. 특징이 가장 잘 드러나는 이미지 몇 장을 골라 유지해야 할 비율과 인상, 틀리기 쉬운 부품 간 관계를 표시해 줘. 보이지 않아 추정할 수밖에 없는 부분은 따로 표시해 줘.

[Nyxie AI 모델링 가이드](./examples/nyxie/nyxie-ai-modeling-guide.pdf)는 한 가지 예입니다. 여러 차례 수정과 동작 테스트를 거친 내용까지 담겨 있으므로 목차나 분량을 그대로 따를 필요는 없습니다. [PDF 다운로드(중국어, 129쪽, 약 35MB)](https://github.com/CheshireMew/character-3d/raw/refs/heads/main/examples/nyxie/nyxie-ai-modeling-guide.pdf) · [이미지 색인](./examples/nyxie/nyxie-ai-modeling-guide.index.json)

## 상세 문서

[머리·얼굴과 몸의 형태](references/modeling.md) · [머리카락 구획과 다듬기](references/hair.md) · [AI 생성 모델 다듬기](references/generated-models.md)

[도구 설치와 설정](references/tools.md) · [베이스 메시 다운로드와 조정](references/bases.md) · [원화와 모델 비교](references/alignment.md) · [모델링 가이드 만들기](references/model-guide.md) · [표정과 동작](references/motion.md) · [공개 모델링 튜토리얼](references/tutorials.md)

[체형 보정과 의상 교체 점검](references/body.md) · [얼굴형과 눈빛 수정](references/face-revision.md) · [동작과 화면 연출](references/performance.md)

## Star History

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/CheshireMew/character-3d/star-history/star-history-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/CheshireMew/character-3d/star-history/star-history.svg">
  <img alt="character-3d의 GitHub 스타 수 추이" src="https://raw.githubusercontent.com/CheshireMew/character-3d/star-history/star-history.svg">
</picture>

## 라이선스와 자료

이 저장소의 스킬과 스크립트, 관련 문서에는 [MPL-2.0](LICENSE)이 적용됩니다. Nyxie의 캐릭터 디자인, 원화, 렌더링 이미지와 예시 가이드는 프로젝트 시연용으로만 제공하며 이 라이선스에 포함되지 않습니다. 저장소에는 캐릭터 프로젝트, 원본 모델, 텍스처가 없습니다. 제3자 자료 출처는 [베이스 메시 목록](references/bases.json)에서 확인하고 사용 전에 각각의 이용 조건을 검토하세요.
