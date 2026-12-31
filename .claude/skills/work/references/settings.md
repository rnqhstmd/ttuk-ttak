# 설정 확인과 변경

설정은 프로젝트 `.claude/config.json`에 있다. 미리 채울 필요는 없다 — 값이 없으면 쓰는 스킬이 그 시점에 찾아 저장한다(테스트·빌드 명령은 verify, PR 대상 브랜치는 pull-request). 사용자가 설정을 보여 달라거나 바꿔 달라고 할 때만 아래를 한다. 설정 전용 스킬(`setup`)은 v5.0.0에서 없앴다.

플러그인 루트는 work `SKILL.md` 기준 `../../..`이다. Windows는 `python`, 그 밖에는 `python3`를 쓴다.

## 보기

- `.claude/config.json`을 읽어 요청한 항목을 알려 준다. 파일이 없으면 없다고 알리고 만들지 않는다.
- 웹훅 주소(`notifications.googleChat.webhookUrl`) 같은 비밀 값은 가려서 보여 준다.
- 키의 뜻과 기본값은 [설정 템플릿](config.template.json)을 본다. 템플릿의 `projectTypes`는 형식 예시이며 검증된 명령이 아니다.
- "설정 진단"이면 `python <플러그인 루트>/scripts/setup-scan.py --cwd <프로젝트 루트>`로 저장소의 빌드 파일과 등록된 타입을 대조해, 등록되지 않은 빌드 파일을 알려 준다. 이 명령은 아무것도 쓰지 않는다.

## 바꾸기

- 바꿀 키와 값이 요청에 있으면 다시 묻지 않는다. 바꿀 키만 담은 JSON을 `python <플러그인 루트>/scripts/codex-project-config.py --cwd <프로젝트 루트> --updates -`에 표준 입력으로 준다. 파일이 없으면 그 키만 담아 만든다.
- 객체는 경로별로 합쳐지지만, 배열과 그 밖의 값은 통째로 바뀌므로 배열을 바꿀 때는 남길 항목까지 넣은 전체를 보낸다. 설정 파일을 `Write`·`Edit`로 통째로 다시 쓰지 않는다.
- 테스트·빌드 명령(`projectTypes`)의 형식은 [프로젝트 타입 형식](../../verify/references/project-types.md)을 따른다. 바꾼 명령을 여기서 실행해 보지 않는다 — 다음 검증에서 verify가 실행한다.
- PR 알림(Google Chat) 연결은 [알림 연결](../../pull-request/references/google-chat.md)을 따른다.
- 작업 기록 공유 방식(작업 계획과 기록을 커밋에 넣을지)을 바꿔 달라는 요청은 방향에 따라 다르다. 새 기록 폴더 `dev/`는 커밋 도우미가 공유 규칙을 직접 갖추므로 따로 할 일이 없다.
  - 옛 폴더 `.dev/`의 기록을 커밋에 넣게 하려면(지금 `.dev`가 git에서 무시되고 있다): 저장된 `devSharing`을 빈 값으로 되돌린 뒤 [.dev 무시 확인](dev-ignore-check.md)을 수행해 `.gitignore`까지 맞춘다. 이 경우에는 work가 그 절차를 직접 수행한다.
  - 커밋에서 빼려면: `devArtifacts`를 `"local"`로 기록한다. 커밋 도우미가 작업 기록(`dev/`, `.dev/`)을 커밋 대상에서 뺀다. 작업 계획표는 계속 커밋한다. `.gitignore`는 고치지 않는다.
- 바꾼 키와 값을 한 줄로 알린다. 요청하지 않은 항목은 묻거나 바꾸지 않는다.
