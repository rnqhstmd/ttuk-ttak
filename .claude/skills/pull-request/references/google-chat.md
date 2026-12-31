# Google Chat 알림 연결

사용자가 PR 알림 연결·변경·해제를 요청했을 때만 한다. PR을 만들면서 먼저 권하지 않는다. 연결하지 않은 상태에서는 알림을 보내지 않을 뿐 따로 안내하지 않는다. 소비 프로젝트 경로는 호출한 스킬의 값을 유지한다.

**svn인 경우** → PR이 없으므로 지원하지 않는다고 알리고 끝낸다.

**git인 경우:**

1. `.claude/config.json`의 `notifications.googleChat`을 확인한다.
   - `webhookUrl`이 이미 있으면 연결돼 있다고 알린다(주소는 가려서 보여 준다). 바꾸려는 요청이면 2번으로, 끄려는 요청이면 `{"notifications":{"googleChat":{"enabled":false}}}`를 기록하고 끝낸다.
   - `.claude/config.json`이 git에 추적되고 있으면(`git ls-files --error-unmatch .claude/config.json`이 성공) 웹훅 주소가 저장소에 함께 올라간다고 먼저 알리고, 그래도 저장할지 확인한다.

2. 웹훅 URL 생성 방법을 보여 준 뒤 URL을 받는다.

   ```
   Google Chat 웹훅 URL 생성 방법

   1. Google Chat에서 알림을 받을 스페이스를 엽니다.
      (스페이스가 없으면 '+ 새 스페이스'로 먼저 생성하세요)
   2. 스페이스 상단의 스페이스 이름을 클릭합니다.
   3. '앱 및 통합' 탭을 선택합니다.
   4. '+ 웹훅 추가'를 클릭합니다.
   5. 웹훅 이름(예: 'Claude Code')을 입력하고 '저장'을 누릅니다.
   6. 생성된 웹훅 URL을 복사합니다.
   ```

   ```
   AskUserQuestion(
     questions: [{
       header: "웹훅 URL 입력",
       question: "위 방법으로 생성한 Google Chat 웹훅 URL을 입력해주세요.",
       multiSelect: false,
       options: [
         { label: "Other로 입력", description: "Other로 이동해서 웹훅 URL을 붙여넣어주세요" },
         { label: "건너뛰기", description: "나중에 설정합니다" }
       ]
     }]
   )
   ```

   - "건너뛰기" → config를 바꾸지 않고 끝낸다. 나중에 다시 요청하면 된다.
   - URL 입력 → `https://chat.googleapis.com/`로 시작하는지 확인한다. 아니면 한 번 다시 받고, 그래도 아니면 저장하지 않고 끝낸다.
   - 유효하면 `python <플러그인 루트>/scripts/codex-project-config.py --cwd <프로젝트 루트> --updates -`에 `{"notifications":{"googleChat":{"enabled":true,"webhookUrl":"<확정 URL>"}}}`를 표준 입력으로 주어 기록하고(플러그인 루트는 pull-request `SKILL.md` 기준 `../../..`, Windows는 `python`, 그 밖에는 `python3`), 연결됐다고 알린다.
