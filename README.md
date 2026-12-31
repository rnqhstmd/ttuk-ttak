<div align="center">

<img src="docs/assets/mascot.svg" width="180" alt="뿔이 나고 방망이를 든 도트 캐릭터">

# Ttuk Ttak

### AI로 개발은 다들 하는데, 협업은 좀 어렵지 않나요?

[![소개 페이지](https://img.shields.io/badge/GitHub%20Pages-%EC%86%8C%EA%B0%9C%20%ED%8E%98%EC%9D%B4%EC%A7%80-D97757?style=for-the-badge&logo=github&logoColor=white)](https://rnqhstmd.github.io/ttuk-ttak/)

</div>

각자 AI에게 시키면 코드는 빨리 나옵니다. 그런데 내 AI는 동료가 지난달에 뭘 왜 정했는지 모릅니다. 누가 무엇부터 할지도 결국 사람이 따로 맞춰야 합니다.

뚝딱은 Claude Code와 Codex에서 쓰는 개발 플러그인입니다. 프로젝트 지식과 할 일, 결정을 코드와 같은 저장소에 커밋해 두고, 누구의 AI든 그걸 먼저 읽고 시작하게 합니다.

## 설치

Python 3.10 이상이 필요하고, Windows는 Git Bash도 있어야 합니다.

Claude Code

```text
/plugin marketplace add rnqhstmd/ttuk-ttak
/plugin install ttuk-ttak@ttuk-ttak
```

Codex

```text
codex plugin marketplace add rnqhstmd/ttuk-ttak
codex plugin add ttuk-ttak@ttuk-ttak
```

설치하면 바로 쓸 수 있습니다. Claude Code에서는 `/ttuk-ttak:work 로그인 버그 고쳐줘`, Codex에서는 `ttuk-ttak:work로 로그인 버그 고쳐줘`처럼 시키면 됩니다.

4.x를 쓰던 팀은 함께 올려 주세요. 5.0.0부터 새 작업 기록이 `.dev/`가 아니라 `dev/`에 남고, 4.x는 옮겨진 작업 목록을 읽지 못합니다. [올리는 방법](docs/onboarding-guide.md#4x에서-500으로)

## 이렇게 씁니다

`/ttuk-ttak:work` 뒤에 이렇게 적습니다.

| 말하면 | 하는 일 |
|---|---|
| "이 기획서로 작업 나눠줘" | 용어와 요구사항을 프로젝트 위키(`context/`)에 정리하고, 할 일을 W01, W02처럼 순서대로 나눠 보여 줍니다 |
| "W03 시작해줘" | 앞 작업이 끝났는지, 누가 먼저 잡았는지 확인하고 브랜치를 따서 개발합니다 |
| "환불 기간 14일로 늘려줘" | 지난 결정과 다르면 누가 언제 왜 정했는지 보여 주고 먼저 묻습니다 |
| "PR까지 올려줘" | 테스트를 통과하면 커밋하고 PR 글을 써서 올립니다. `gh` 로그인이 필요합니다 |
| "지금 누가 뭐 하고 있어?" | 아직 합치지 않은 브랜치마다 목표와 진행 단계, 내가 고치는 파일과 겹치는 곳을 보여 줍니다 |

커밋이나 PR을 시키지 않으면 테스트로 확인하고 보고하는 데서 멈춥니다.

동료가 환불 기간을 7일로 정해 둔 저장소에서 "14일로 늘려줘"라고 했을 때 실제로 받은 답입니다. 길어서 줄였습니다.

```text
아직 코드는 바꾸지 않았습니다. 팀에서 이미 정한 환불 정책과 부딪힙니다.

  2026-03-12 환불 기간: 7일 (Git에 저장한 사람: 김민수)
  판매자 정산이 결제 8일째에 나간다. 그 뒤에 환불하면 이미 준 돈을 돌려받아야 한다.

어떤 경우인가요?
  1. 정산 일정이 바뀌었다
  2. 정산은 그대로 두고 회수 부담을 감수한다
  3. 일부 상품만 14일로 한다
  4. 기존 결정을 모르고 한 요청이었다
```

## 어떻게 돌아가나

```text
work                    요청을 받아 맞는 스킬로 넘긴다
├─ context              기획서를 위키에 정리하고 작업으로 나눈다
├─ tdd                  위키와 지난 결정을 읽고 계획부터 보여 준다
│  ├─ @design-critic    계획의 빈틈을 찾는다
│  ├─ @implementer      실패하는 테스트부터 쓰고 통과시킨다. 한 번에 하나씩 한다
│  ├─ @reviewer         오류를 내는 입력, 권한 문제, 데이터 노출을 찾는다
│  └─ @red-writer       리뷰에서 나온 문제를 실패하는 테스트로 재현한다
├─ verify               테스트와 빌드를 돌린다. 통과 못 하면 커밋하지 않는다
├─ commit               시켰을 때만 커밋한다
└─ pull-request         시켰을 때만 PR을 올린다
```

`@`는 필요할 때 따로 부르는 에이전트입니다. 만드는 쪽과 따지는 쪽을 나눴고, 따지는 쪽(`@design-critic`, `@reviewer`)은 코드를 읽기만 하고 고치지 않습니다.

한두 파일짜리 분명한 수정은 계획만 보여 주고 바로 합니다. 애매하거나 권한, 저장 데이터, 공개 API를 건드리는 작업이면 한 에이전트가 세운 계획을 `@design-critic`이 따져 보고, 승인을 받은 뒤 코드를 바꿉니다. 다 만들면 `@reviewer`도 거칩니다.

저장소에는 이런 파일이 남습니다.

```text
context/          프로젝트 위키(LLM 위키). 지금의 용어, 정책, 요구사항
dev/plan.md       작업 목록. 순서, 맡은 브랜치, 상태
dev/<branch>/     진행 중인 작업. 어디까지 했고, 누가 언제 왜 그렇게 정했는지
dev/done/         끝난 작업을 한 파일씩 접어 둔 것
```

로그나 리뷰 보고처럼 다시 볼 일이 없는 파일은 커밋하지 않고 내 컴퓨터에만 둡니다. 작업을 마치면 다음 사람이 이어받을 요약을 쓰고, 합쳐진 작업이 쌓이면 커밋할 때 물어본 뒤 한 파일로 접습니다.

## 따로 부르는 스킬

| 스킬 | 하는 일 |
|---|---|
| `edge-cases` | 다 만든 기능에서 빠진 예외 찾기 |
| `lens` | 정책을 바꾸면 어디가 영향받는지 보기 |
| `research` | 자료를 조사해 출처와 함께 정리 |
| `tech-debt` | 기술 부채와 고칠 순서 뽑기 |
| `humanizer` | 글에서 AI 티 빼기 |

설정부터 하고 시작할 필요는 없습니다. 테스트 명령은 처음 검증할 때 찾아서 저장하고, 바꾸고 싶으면 "테스트 명령 바꿔줘"라고 하면 됩니다. PR을 올릴 때 Google Chat으로 알리려면 "PR 알림 연결해줘"라고 하세요.

## 문서

[사용 가이드](docs/guide.md) · [4.x에서 올릴 때](docs/onboarding-guide.md#이전-버전에서-넘어올-때) · [Codex 가이드](docs/codex-guide.md) · [테스트가 없는 프로젝트라면](docs/test-harness-guide.md) · [변경 이력](CHANGELOG.md)
