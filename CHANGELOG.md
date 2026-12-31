# Changelog

## v5.0.0 (2026-12-31) — 작업 기록을 dev/로 옮겨 팀이 함께 읽고, 구현은 한 번에 하나씩 한다

작업 기록 폴더(`.dev/`)가 계속 불어나고, 예전 버전이 `.gitignore`에 넣은 줄 때문에 기록이 커밋에서 빠지고, 다른 사람이 무엇을 하는지 기록으로 알 수 없던 문제를 고쳤다. 구현을 에이전트 여러 개에 동시에 맡겨 테스트가 서로 기다리던 것과, `work`가 개발 말고는 거의 연결하지 못하던 것도 고쳤다. 따로 개발하던 4.2.0·4.3.0·5.0.0의 변경을 한 번에 반영했으므로 번호는 4.1.2에서 5.0.0으로 건너뛴다.

### 호환성 변경

- **새 작업 기록은 `dev/`에 만든다.** 진행 중이던 옛 작업은 `.dev/`에서 그대로 마무리하고, 폴더를 통째로 옮기지 않는다(여러 브랜치가 같은 파일을 옮기다 생기는 병합 충돌을 피한다). 프로젝트가 다른 용도로 쓰는 `dev/` 폴더가 있으면 건드리지 않고 `.dev/`를 계속 쓴다.
- **같은 저장소를 쓰는 팀은 함께 올린다.** 5.0.0으로 올린 사람이 새 작업을 시작하고 처음 커밋할 때 작업 계획표가 `.dev/plan.md`에서 `dev/plan.md`로 옮겨지고, 4.x는 옮겨진 계획표를 찾지 못한다. 4.x가 옛 자리에 계획표를 다시 만들면 커밋 준비와 `plan.py`가 두 계획표가 함께 있다고 알린다.
- **작업 폴더에서는 `state.md`·`decisions.md`·`handoff.md`만 커밋한다.** 역할 보고(`reports/`), diff, 로그, 캡처, 임의로 만든 폴더는 그 컴퓨터에만 남는다. 커밋 준비가 처음 커밋 때 `dev/README.md`와 `.gitignore`·`.gitattributes`의 `ttuk-records` 블록을 넣어 이 규칙을 git이 지키게 한다. 옛 폴더 `.dev/`의 기록은 종전대로 커밋된다.
- **커밋이 작업 계획표에 형식 오류를 새로 만들면 커밋 준비가 멈춘다**(같은 ID 두 번, 없는 작업에 의존, 네 낱말이 아닌 상태 등). 그 커밋 전부터 있던 오류는 `planWarnings`로 알리기만 한다.
- 작업 계획표의 완료·폐기 행은 접을 때 `plan-archive.md`로 옮겨진다. 새 작업 번호와 선행 작업 확인은 두 파일을 합쳐 판정한다.
- **`setup` 스킬을 없앴다.** 설정은 쓰는 스킬이 그 시점에 채운다. 설정을 보거나 바꾸려면 `work`에 "설정 보여줘", "테스트 명령 바꿔줘"처럼 요청하고, PR 알림(Google Chat) 연결은 `pull-request`에 요청한다. 등록할 때 테스트를 한 번 실행해 보던 확인, 권한 일괄 등록, gh·SVN CLI 설치 안내, JDK 확인도 함께 없어졌다. config의 `vcs`가 비어 있으면 읽는 쪽이 작업 사본에서 판별한다.
- **`visualize` 스킬을 없앴다.** 마지막으로 들어 있는 버전은 4.1.2다. 이미 만들어진 산출물(`.dev/architecture/`, `.dev/*/visual/`)은 지금처럼 커밋에서 뺀다. 스킬 수는 13개에서 11개가 된다.
- `tdd`의 실패 확인 단위를 동작에서 묶음으로 바꿨다. 묶음은 테스트 명령 한 번으로 확인할 수 있는 관련 동작들이고, 묶음마다 실패 한 번·통과 한 번을 확인한다. 실패를 먼저 보지 못한 동작은 "실패 미확인", 구현을 먼저 한 경우는 "순서 위반"으로 보고한다.
- 코드 수정과 테스트·타입 검사·빌드 실행은 한 번에 하나만 한다. 구현 역할을 동시에 여러 개 띄우지 않는다. 읽기 전용 조사·설계 비판·리뷰는 함께 맡겨도 된다.
- `implementer`가 맡은 묶음의 실패 테스트부터 구현·정리까지 한다. `red-writer`는 리뷰 반례를 재현할 때와 테스트를 따로 쓰게 해 달라고 할 때만 쓴다. `reviewer`의 기계 판정 블록(`spec_verdict`·`quality_verdict`)은 읽는 곳이 없어 없앴다.
- `humanizer`는 입력이 8,000자를 넘어도 strict로 자동 승급하지 않고 권하기만 한다. 대화에 붙여 넣은 글은 strict가 아니면 산출물을 저장하지 않고 답으로만 돌려준다.
- `context` 동기화에서 "건너뛰기"를 고르면 읽은 위치도 그대로 둔다. 전에는 위치를 앞으로 옮겨 건너뛴 구간의 커밋·PR을 다음 동기화가 다시 찾지 못했다. 원장을 바꾸지 않았고 작업 분할도 요청하지 않았으면 작업 계획을 새로 만들거나 고치지 않는다.
- `tech-debt`는 `./gradlew dependencies`·`cargo tree`를 실행하지 않는다. 몇 분씩 걸리는데 결과에 쓰지 않던 조회다.

### 추가

- **끝난 작업 접기**(`scripts/records.py fold`). 기준 브랜치에 들어간 작업 폴더를 `dev/done/{작업}.md` 한 파일(인계 요약과 결정)로 남기고 폴더와 로컬 부산물을 지운다. 커밋하지 않은 로컬 파일은 되돌릴 수 없으므로 지워질 파일 수와 크기를 먼저 알린다. 지금 브랜치의 작업, 머지되지 않은 커밋이 남은 브랜치의 작업, 커밋하지 않은 기록 변경이 있는 작업은 건너뛰고 이유를 알린다. 접는 일은 사용자가 정한다.
- **마무리 절차**(`tdd`의 `references/closing.md`)와 점검 도우미(`records.py closing`). 검증을 통과하면 인계 요약(`handoff.md`)을 쓰고 작업 계획표의 행·요구사항 원장·`context/` 반영을 맞춘다. 검증 도우미가 보고 직전에 남은 마무리를 알리고, 빠진 채 커밋하려 하면 커밋 준비가 한 번 더 알린다.
- **기존 계획표 정리**(`records.py tidy-plan`). 단계마다 나뉜 작업 표를 한 표로 합치고, 열 이름과 상태 값을 맞추고, 칸에 있던 설명은 `비고` 열로, 끝난 행과 표 밖 본문은 `plan-archive.md`로 옮긴다. 무슨 상태인지 알 수 없는 칸은 바꾸지 않고 알린다. 다시 실행해도 결과가 같다.
- **협업 조회**(`records.py overview`). "지금 누가 뭐 하고 있어?"에 답한다. 기준 브랜치에 아직 들어가지 않은 원격 브랜치마다 목표·상태·단계와 마지막 커밋 작성자·시각을 모으고, 지금 브랜치와 함께 고치는 파일을 알려 준다. 받아 온 원격 정보만 읽는다. 30일 넘게 멈춘 브랜치는 개수만 알린다.
- 커밋 준비가 이번 커밋의 파일을 함께 고치고 있는 다른 원격 브랜치(최근 30일)를 알린다. 커밋은 막지 않는다.
- 커밋 도우미가 메시지 끝의 AI 도구 꼬리표(`Co-Authored-By: Claude …`, "Generated with Claude Code" 등)를 지운다. 사람을 공동 작성자로 적은 줄은 그대로 둔다.
- 옛 폴더 `.dev/`에서 이어 가는 작업의 새 기록이 `.gitignore` 때문에 커밋에서 빠지면 커밋 준비가 알린다.

### 변경

- `work`의 연결 표를 요청 유형별로 다시 짰다. 윤문과 설정 확인·변경이 들어갔고, 단계가 여럿인 요청은 순서대로 잇고(조사 → 문서 → 개발 → 검증 → 커밋 → PR) 앞 단계의 결과를 다음 단계에 넘긴다.
- `tdd`에 `references/execution.md`(묶음과 순서, 직접 할지 맡길지)를 더했다. 설계 비판을 거친 변경은 구현 뒤 `reviewer` 리뷰를 건너뛰지 않는다.
- `reviewer`·`researcher`·`design-critic`은 전달받은 보고 파일 한 곳에만 쓴다. `implementer`·`red-writer`에는 현장 규칙(프로젝트 지침 읽기, git 상태를 바꾸는 명령 금지, 범위 밖 파일과 비밀 파일 금지)을 넣었다.
- 작업 계획표를 열 이름으로 읽는다. `ID`·`작업`·`의존`·`작업 위치`·`상태` 열이 있으면 열 순서가 다르거나 `담당`·`비고` 같은 열이 더 있어도 읽고, 단계마다 표를 나눠 쓴 계획표는 작업 표를 모두 읽는다.
- `humanizer`는 요청에서 모드를 알 수 있으면 묻지 않는다. `research`는 결과물 형식을 요청에서 알 수 없을 때만 묻고 깊이는 기본값으로 진행한다. `tech-debt`는 전체를 보라고 했으면 범위를 다시 묻지 않는다.
- 조사 스킬의 위임 상한을 맞췄다. `edge-cases`는 직접 조사하고 넓으면 `researcher`를 최대 3개, `tech-debt`는 읽기 전용 조사를 최대 3개까지 쓴다.
- 프로젝트가 자기 용도로 쓰는 `dev/` 문서를 작업 기록으로 잘못 보지 않도록, `pipeline` 값이 정확히 `tdd`일 때만 기록 폴더로 본다. Python 경로와 bash 경로가 같은 판정을 내는지 테스트한다.
- 커밋 준비가 파일이 많은 저장소에서 빨라졌다.

### 수정

- Windows의 `jq`가 줄바꿈을 CRLF로 내보낼 때 줄을 이어 쓴 커밋과 강제 푸시를 훅이 놓칠 수 있던 경우를 더 막았다. CR을 남긴 글자와 지우고 이은 글자를 둘 다 보고, 어느 쪽이든 걸리면 막는다.
- `context` 재스캔이 이미 있는 요구사항 원장을 빈 템플릿으로 덮어쓸 수 있던 지시를 고쳤다.
- 예전에 커밋된 로그·증거·diff 사본을 지워도 커밋 준비가 그 삭제를 빼서 저장소에 계속 남던 문제를 고쳤다.
- 파일 수백 개를 한꺼번에 커밋할 때 커밋 준비가 30초 제한에 걸리던 문제와, 되돌린 뒤에도 인덱스 백업 사본이 쌓이던 문제를 고쳤다.
- 컴퓨터가 바쁘거나 작업 기록이 길 때 커밋 전 훅이 기록에 있는 줄을 가끔 찾지 못하던 문제를 고쳤다. 검증을 통과한 기록이 있는데 아직 통과하지 않았다고 안내했고, Python이 없는 환경에서는 종료된 범위의 커밋을 드물게 놓칠 수 있었다.
- 조사 결과를 문서로 옮기라는 안내가 `/context`로 나오던 것을 `/ttuk-ttak:context`로 고쳤다. `/context`는 Claude Code의 기본 명령이라 스킬이 실행되지 않는다.
- 새 작업 기록(`dev/`)이 소개 페이지에 함께 올라가지 않게 했다.
- `humanizer-naturalness` 역할이 패턴 코드의 정의를 볼 수 없던 문제, `security-auditor`가 조회 도구 없이 알려진 CVE를 단정할 수 있던 문제, `research`가 일반 낱말을 신호 단어로 오인하던 문제를 고쳤다.

### 검증

- macOS에서 단위 테스트 전체, 훅 회귀 스크립트, 정합성 린트, Codex 리소스 검사를 통과했다.
- 실제 모델 시나리오는 개발(S1·S2·S4·S6), 연결·조회·계획표 정리(R2·R3·R5·R6), 커밋·접기(K1·K3·K5·K6)를 돌렸다. 이름이 같은 스킬을 가진 다른 플러그인이 함께 있어도 `ttuk-ttak` 스킬이 불렸다. S6은 동작이 모두 맞았지만 모델이 테스트 출력을 잘라 봐서 실패 확인 판정식 하나가 읽지 못했다. 실패를 먼저 본 순서는 실행 기록에서 확인했다.
- 임시 설정 폴더에서 Claude Code 2.1.358과 Codex CLI 0.162.1에 설치해 스킬 11개가 보이는지, Claude Code에서 4.1.2가 안내한 명령으로 5.0.0이 되는지 확인했다.
- 확인하지 못한 것: Windows 실행은 PR의 CI로 확인한다. Codex에서 실제 모델 세션은 돌리지 않았다.

---

## v4.1.2 (2026-12-27) — 개발 기록 정리

- 플러그인 사용에 필요 없는 옛 작업 기록, 설계 초안, 발표 자료를 저장소에서 뺐다.
- 테스트 예제의 패키지 이름을 일반 이름으로 바꿨다.
- README 제목에서 한국어 표기를 뺐다.
- 스킬과 훅의 동작은 4.1.1과 같다.

---

## v4.1.1 (2026-12-27) — README 새로 쓰기, 저장소 이름을 ttuk-ttak으로 변경

- 저장소가 `rnqhstmd/ttutak`에서 `rnqhstmd/ttuk-ttak`으로 바뀌었다. 옛 주소로 등록한 마켓플레이스는 GitHub가 새 주소로 넘겨 주므로 다시 등록하지 않아도 된다. 소개 페이지는 `https://rnqhstmd.github.io/ttuk-ttak/`로 옮겼고, 옛 페이지 주소는 열리지 않는다.
- README를 짧게 다시 썼다. 팀에서 쓸 때 달라지는 점, 실제 답변 예시, 스킬 구성을 앞에 두고 자세한 설명은 `docs/`로 넘겼다. 맨 위에는 도트 캐릭터와 소개 페이지 링크를 뒀다.
- 소개 페이지의 첫 문구도 README에 맞춰 바꿨다.
- 스킬과 훅의 동작은 4.1.0과 같다.

---

## v4.1.0 (2026-12-12) — 4.1.0 소스로 전면 교체

따로 개발하던 4.1.0 소스로 기존 뚝딱 소스를 모두 교체했다. 문서와 코드가 그 버전 번호(v3.x·v4.x)를 전제로 설명하므로 번호도 4.1.0으로 맞췄고, 3.x는 건너뛴다.

### 호환성 변경

- 스킬이 18개에서 13개로 바뀌었다.
  - 삭제: `dev`, `ralph`, `ralph-iterate`, `cross-review`, `red`, `green`, `refactor`, `test`
  - 추가: `work`(개발 요청의 기본 진입점), `edge-cases`, `visualize`
  - 교체: `commit`, `context`, `humanizer`, `lens`, `pull-request`, `research`, `setup`, `tdd`, `tech-debt`, `verify`
- `dev`로 하던 개발은 `work`나 `tdd`로, `cross-review`는 `edge-cases`로 요청한다. 무인 반복(`--ralph`)은 지원하지 않는다.
- 역할 에이전트가 17개에서 9개로 줄었다(architect, design-critic, humanizer-fidelity, humanizer-naturalness, implementer, red-writer, researcher, reviewer, security-auditor).
- 뚝딱에만 있던 Slack 알림, 세분화한 민감 파일 패턴, `tools/bump-version.sh`를 없앴다. 알림은 Google Chat만 지원한다. 민감 파일 패턴은 넓은 패턴(`credentials*`, `*secret*` 등)을 쓰므로 `secret-service.ts` 같은 일반 소스도 커밋에서 빠질 수 있다. 필요하면 프로젝트 `.claude/config.json`의 `sensitiveFilePatterns`를 조정한다.
- 2.0.0의 `dev`·`ralph`로 진행 중이던 `.dev/` 작업은 자동으로 이어가지 않는다. 기록은 지우지 않고 새 범위로 시작하도록 안내한다.

### 이름과 호환성

- 플러그인 이름은 `ttuk-ttak`을 유지하고 스킬 이름에서 접두어를 뗐다(`/ttuk-ttak:work`, `/ttuk-ttak:tdd`). 작업 기록의 `pipeline` 값도 2.0.0과 같은 `tdd`다. 스크립트·테스트·문서 파일 이름에서도 접두어를 뗐고(`scripts/work.py`, `scripts/verify-target.py`), CSS 클래스·문서 표식·환경변수처럼 떼면 다른 이름과 부딪히는 것은 `ttuk-`·`TTUK_`로 바꿨다. 2.0.0이 `context/*/status.md`에 남긴 옛 동기화 표식은 계속 읽는다.
- 커밋 전 훅과 정합성 린트가 macOS 기본 bash 3.2에서 실행 중 멈추던 문제를 고쳤다. 이전 훅은 bash 4 문법(`${변수,,}`)을 써서 macOS에서 보호 브랜치 커밋·강제 푸시를 막지 못했다.
- Windows에서 줄 이음(`\`와 줄바꿈)으로 쪼갠 커밋 명령을 훅이 놓치던 문제를 고쳤다. Windows의 `jq`가 줄바꿈을 `\r\n`으로 내보내는 것이 원인이었다.
- `--ralph` 지원 중단 안내는 `/ralph`처럼 명령으로 쓴 요청에만 나온다. 접두어를 떼면서 일반 단어 `ralph`까지 막히는 것을 피했다.

---

## v2.0.0 (2026-10-11) — Ttuk Ttak 이름 변경 + v1.33.0 통합

### Changed
- 표시 이름을 **Ttuk Ttak · 뚝딱**, 플러그인·마켓플레이스·명령 네임스페이스를 `ttuk-ttak`으로 변경. 저장소는 `rnqhstmd/ttutak` 유지.
- 따로 개발하던 v1.33.0 기준으로 스킬·에이전트·하네스·훅·회귀 검사를 통합.
- TDD, RED/GREEN/REFACTOR, verify, Ralph와 Codex 역할·설정·훅 어댑터를 제공.
- 기존 `test` 스킬, Slack 알림, 민감 파일 오탐 방지, 릴리스 버전 일치 검사를 보존.
- 설치·사용 문서와 홈페이지를 새 브랜드로 갱신. 기존 설치는 구형 플러그인을 제거한 후 이전.

### Validation
- 현재 버전의 검증 범위는 [이식 보고서](https://github.com/rnqhstmd/ttuk-ttak/blob/v2.0.0/docs/migration-2.0.0.md)에 기록. 이전 버전의 보고서는 이 버전의 검증으로 간주하지 않음.

---

## v1.4.0 (2026-05-14) — grill-me 순차 QA + Phase 0 공식 API 8종 + Jina Reader 재시도

### Features
- **research**: Phase 0 공식 API 8종 병행 호출 도입
  - 카탈로그: arXiv, GitHub, Hacker News, StackOverflow, npm, PyPI, Wikipedia(한국어 → 영어 fallback 1회), Google News(KR)
  - 키워드 정규화(lowercase + Unicode NFC) 후 신호어 substring 매칭
  - URL의 `{키워드}` URL-encode 처리
  - 모드 차등: 꼼꼼=매칭된 모든 카테고리, 빠르게=관련도 순 최대 2개
  - Phase 0 응답 실패 시 Jina 재시도하지 않고 즉시 ❓ 기록
- **research**: 차단 페이지 Jina Reader(`r.jina.ai`) 재시도 도입
  - 응답 검증 규칙: HTTP 4xx/5xx, 길이 < 500자, 차단 시그니처 키워드 7종(`checking your browser`, `ray id`, `captcha`, `access denied`, `verify you are human`, `attention required`, `request blocked`)
  - `cloudflare` 단독 키워드 미사용 (오탐 방지)
  - 호출 상한: 꼼꼼 5회 / 빠르게 3회 per 리서치
  - 서킷 브레이커: 429 또는 응답 `rate limit` 포함 시 즉시 ❓ + 추가 호출 중단
  - 채택 시 `via Jina Reader` 표기
- **context**: 모드 B-2(신규 도메인 Q&A)를 grill-me 패턴 순차 QA로 교체
  - 5개 프레임을 1개씩 순차 발사 (배치 발사 금지)
  - 모든 질문에 `(Recommended)` 권장 답변 라벨 강제 (주관 영역은 `예: {예시}` 옵션 대체 가능)
  - 답변 평가 5분기: 명확/모호/결정 의존성/코드베이스 답변 가능/모르겠음
  - Align 단계 신설: `Q번호: 답변` 요약 후 `맞습니다 / 수정 필요` 확인
  - 모드 C-3-3은 B-3 dangling 참조를 새 B-2 평가 분기로 재포인팅
- **dev**: phase-requirements / phase-design Q&A를 순차 1문 1답으로 교체
  - SKILL.md "에이전트 질문 → AskUserQuestion 변환 규칙" 강화
    - 모든 질문에 권장 답변 (Recommended) 강제
    - 질문 2개 이상이면 반드시 1개씩 순차 발사
    - 코드베이스로 답할 수 있는 질문은 직접 탐색 (Glob/Grep/Read)
    - 결정 의존성 분기 추가
  - 새 하위 절 "Align 단계 (순차 변환 종결)" 신설
  - phase-design의 design-critic 도전 사항도 동일 규칙 적용 (MUST-ADDRESS 묶음 표시 + 선택 항목 순차)

### Changed
- research SKILL 버전: 1.0.0 → 1.1.0
- context SKILL 버전: 1.0.0 → 1.1.0
- dev SKILL 버전: 1.1.0 → 1.2.0

## v1.3.0 (2026-05-04) — cross-review 스킬 추가 + agents 디렉토리 표준화

### Fixes
- **agents 디렉토리 위치 표준화**: 기존 `.claude-plugin/agents/`는 Claude Code 표준에서 벗어난 위치였다. 런타임이 플러그인 루트의 `agents/`만 스캔하므로 `Task(subagent_type="ttutak:coder")` 호출 시 "Agent type not found" 에러가 발생했다. 9개 에이전트 파일을 `agents/`(플러그인 루트)로 이동하여 정상 등록되도록 수정 (Claude Code 공식 문서: "Only `plugin.json` goes inside `.claude-plugin/`. All other directories must be at the plugin root level.").

### Features
- **cross-review**: dev 산출물(PRD/설계서/Trust Ledger) 기반 교차 검증 리뷰 스킬 추가
  - codex / claude 두 advisor 경로 지원 (선택 가능)
  - codex 경로: codex CLI + companion 스크립트로 다른 모델 관점의 교차 검증
  - claude 경로: qa-manager + security-auditor 병렬 호출 (cross-review 미션 contract)
  - 검증 미션: AC 충족 매트릭스 / 설계 범위 이탈 / 신규 위험 / references 위반
  - trust-ledger·self-check 기반 중복 보고 차단
  - 산출물 부재 시 fallback 모드 (일반 리뷰)
  - 발견 항목 일괄 처리 (전부/일부/직접 입력/건너뛰기)
  - 자동 수정 금지, 모든 수정은 사용자 승인 후 coder 위임

## v1.2.1 (2026-04-22) — 워크플로우 견고화 + 릴리스 자동화

### Fixes
- **훅 false positive/negative 제거**: `pre-tool-guard.sh`를 `jq` 기반 명령 추출 + 단어 경계 regex로 재작성하여 `git commitstats` 같은 substring 매칭 제거. `symbolic-ref` 실패 시 `rev-parse --verify HEAD`로 detached HEAD를 감지해 가드 우회 차단
- **훅 중복 실행 제거**: `settings.json`과 `plugin.json`에 중복 등록되어 있던 훅을 `plugin.json` 한 곳으로 통일
- **파이프라인 state 무결성**: `phase-setup` 재개 시 state.md의 브랜치/HEAD와 현재 상태를 비교해 외부 개입을 감지. state.md에 `last-known-head` 필드 추가
- **phase-review diff 공백 안전장치**: 사용자가 파이프라인 도중 수동 커밋을 끼워 넣어 `git diff --cached`가 비는 경우 브랜치 비교 diff로 전환하는 옵션 제공
- **phase-setup stash 자동 보호**: 베이스 브랜치 `checkout` / `pull` 전 미커밋 변경을 자동 stash하고 작업 브랜치 전환 후 복원. conflict 발생 시 사용자에게 선택 제시
- **config.json 부재 가드**: `commit` / `dev` 진입부에 `.claude/config.json` 존재 검증을 추가하여 조용한 기본값 동작을 차단. `setup` 스킬이 최초 실행 시 템플릿을 자동 복사하도록 개선
- **민감 파일 패턴 정확도**: `*secret*`, `credentials*` 같은 광범위 glob을 앵커된 패턴(`.env`, `.env.*`, `*.secret`, `credentials.json` 등)으로 교체하여 `secretary.md` 같은 무관한 파일의 false positive 제거
- **릴리스 버전 불일치 감지**: `release.yml`에 `plugin.json` / `marketplace.json` / `CHANGELOG.md` 세 곳의 버전 일치 검증 step 추가. 불일치 시 릴리스 생성 실패

### Enhancements
- **Hotfix 경량 보안 감사**: `--hotfix` 모드에 phase-implement 자기점검 이후 security-auditor 호출 단계 추가 (CRITICAL/HIGH만 보고). 결과를 Trust Ledger `### Hotfix 긴급 감사` 섹션에 기록하고 PR 본문의 Audit Summary에 반영
- **`tools/bump-version.sh`**: `plugin.json` / `marketplace.json` 버전 일괄 갱신 스크립트 추가. SemVer 검증 및 CHANGELOG 섹션 유무 경고 포함
- **`tools/test-pre-tool-guard.sh`**: pre-tool-guard 훅 단위 테스트(14개 케이스, 복합 명령 우회 검증 포함) 추가

## v1.2.0 (2026-03-29) — tech-debt 스킬 추가 + test 호출 위치 개선

### Features
- **tech-debt**: 코드베이스 기술 부채 분석 스킬 추가
  - 코드/아키텍처/의존성/테스트 4가지 유형별 부채 감지
  - Health Score (100점 만점, A~F 등급) 산출
  - 심각도 × 수정 용이성 × 영향 범위 기반 우선순위 로드맵
  - Java/Kotlin, Node, Python 의존성 분석 + 범용 모드
  - context/ 연동으로 의도된 아키텍처 vs 실제 구조 비교
  - 읽기 전용, 프로젝트 타입 무관

## v1.1.3 (2026-03-29) — test 스킬 호출 위치 개선

### Fixes
- **dev 파이프라인 test 호출 위치 이동**: phase-complete → phase-implement로 이동하여 리뷰가 테스트 코드까지 포함하도록 개선
- **자기점검 후 테스트 작성**: 자기점검으로 Critical 수정 완료 후 깨끗한 코드 기준으로 테스트 작성
- **state.md 추적**: implement 단계에 자기점검/테스트 작성 항목 추가, --resume 호환

## v1.1.2 (2026-03-25) — dev 산출물 브랜치별 분리 + test 스킬 Spring 전용화

### Fixes
- **dev 산출물 경로 분리**: `.dev/` → `.dev/{branch-slug}/` 브랜치별 폴더로 변경하여 기능별 개발 과정 보존
- **DEV_DIR 변수 도입**: 모든 Phase·스킬에서 일관된 산출물 경로 참조
- **--phase 단독 실행 버그**: implement/review/complete 단독 실행 시 DEV_DIR 미정의 수정
- **pull-request pr-context 탐색**: glob 패턴 대신 정확한 DEV_DIR 계산으로 변경

### Enhancements
- **test 스킬 Spring 전용 가드**: `java-spring`/`kotlin-gradle` 이외 프로젝트에서 안내 후 종료
- **research 스킬 인터뷰 질문**: 번호 선택지를 AskUserQuestion 구조화 형식으로 변환
- **히어로 설명 문구 개선**: README 및 index.html의 소개 문구 업데이트

## v1.1.1 (2026-03-21) — test 스킬 추가

### Features
- **test**: 도메인별 단위/통합/E2E 테스트 자동 작성 스킬 추가
  - 기존 테스트 구조·스타일 분석 후 동일 패턴으로 생성
  - PRD 수용 기준(AC) 기반 테스트 케이스 자동 도출
  - 커버리지 목표 설정 및 검증 (`--coverage N`)
  - `--type unit|integration|e2e|all` 옵션으로 유형 선택
- **dev 파이프라인 연동**: complete 단계에 테스트 작성(Step 1) 추가 — 구현 → 리뷰 → 테스트 → 커밋 → PR
- **자연어 트리거**: "테스트 작성해줘", "테스트 추가해줘" 등으로 호출 가능

## v1.0.1 (2026-03-21) — 스킬 호출 안정성 개선

### Fixes
- **dev phase-complete**: `Read()` 기반 스킬 실행을 `Skill` 도구 호출로 변경하여 allowed-tools 제한이 시스템 레벨에서 강제되도록 수정
- **스킬 교차 참조**: 모든 스킬 간 참조에 `ttutak:` prefix 적용하여 다른 플러그인과의 이름 충돌 방지
- **pull-request**: dev 파이프라인 컨텍스트 연동을 `.dev/pr-context.md` 파일 기반으로 재설계

### Enhancements
- **자연어 스킬 라우팅**: dev, context, lens 스킬의 자연어 트리거 추가

## v1.0.0 (2026-03-21) — 첫 정식 릴리즈

첫 정식 릴리즈. 8개 스킬 + 9개 에이전트 팀 기반 개발 자동화 플러그인.

### Features
- **dev**: PRD → 설계 → 구현 → 리뷰 → PR 전체 개발 사이클 자동화
- **context**: 도메인 지식 등록 및 관리
- **commit**: 브랜치 타입 기반 한국어 커밋 메시지 자동 생성
- **pull-request**: 커밋 히스토리 기반 PR 제목/본문 자동 생성
- **lens**: 코드 정책 분석 및 PO/PD 친화적 보고서
- **humanizer**: AI 글쓰기 패턴 감지 및 교정
- **research**: 웹 검색/문서 분석 기반 도메인 리서치
- **setup**: 프로젝트 초기 설정 자동화
- **references/**: 외부 규격 참조 기능
- **coder 배치 병렬화**: 독립적 구현 단계 병렬 처리
- **Slack 알림**: PR 생성 시 Slack 채널 자동 알림
