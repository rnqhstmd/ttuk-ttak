# 프로젝트 타입 형식

`.claude/config.json`의 `projectTypes`는 프로젝트의 빌드·테스트 명령을 담는다. **정본은 config에 등록된 값**이고 [힌트 카탈로그](project-type-hints.md)는 제안용이다. verify가 찾은 명령을 저장할 때와 사용자가 설정 변경을 요청했을 때 이 형식을 따른다. 미리 등록해 둘 필요는 없다.

## 필드

| 필드 | 뜻 |
|---|---|
| `detect` | 이 타입을 감지하는 파일. `/`가 든 값(`frontend/package.json`)은 그 파일의 디렉토리에서 명령을 실행한다 |
| `roots` | 실행 위치를 고정할 디렉토리 목록. 저장소 루트에서 도는 복합 명령은 `["."]` |
| `test` | 테스트 명령 |
| `focusedTest` | 선택. 특정 테스트만 실행하는 명령 템플릿. `{files}`(테스트 파일 경로, 공백 구분) 또는 `{pattern}`(파일명에서 유도한 클래스 글롭) 플레이스홀더를 쓴다. `{files}`는 명령이 도는 디렉토리 기준이다 |
| `buildOnly` | 테스트를 포함하지 않는 빌드 명령 |
| `build` | 빌드 명령. 테스트를 제외하지 않은 custom `build`만 있고 `buildOnly`가 없으면 config 오류다 |
| `artifacts` | 빌드 산출물 경로 |

`focusedTest`가 없으면 verify가 `test` 명령과 프로젝트 `CLAUDE.md`·빌드 파일에서 관련 테스트만 실행할 방법을 찾고, 범위를 좁힐 수 없을 때만 이유를 알린 뒤 전체 `test`를 실행한다.

## 기록 규칙

- 확정한 필드만 `{"projectTypes":{"<타입키>":{…}}}`로 config helper(`<TTUK_PLUGIN_ROOT>/scripts/codex-project-config.py --cwd "<PROJECT_ROOT>" --updates -`)에 넘겨, 기존 타입의 다른 필드와 사용자 정의 필드를 보존한다. 빈 값은 필드를 생략한다.
- `detect`·`roots`·`artifacts` 같은 배열은 통째로 바뀐다. 기존 값을 읽어 남길 항목까지 넣은 전체 배열을 보낸다.
- 같은 디렉토리로 들어가는 앞의 `cd`는 helper가 벗긴다. 다른 디렉토리로 가는 `cd`는 config 오류이므로 도구의 디렉토리 옵션(`pnpm --dir`, `npm --prefix`, `make -C`)을 쓴다.
- 근거 없는 명령을 지어내지 않는다. 프로젝트 `CLAUDE.md`, 빌드 스크립트, CI 설정에서 확인한 명령만 기록한다.

## 여러 스택이 한 저장소에 있을 때

- 한쪽이 도구용일 뿐 테스트 대상이 아니면(문서 사이트용 `package.json` 등) 주 타입 하나만 등록한다.
- 양쪽 모두 소스와 테스트가 있으면(풀스택 모노레포) 한 타입 키에 양쪽을 `&&`로 이은 복합 명령과 `roots: ["."]`를 등록하거나, 레이어별 타입으로 나눈다. 하나만 등록하면 나머지 레이어는 검증에서 실행되지 않는다. 조합 규칙은 힌트 카탈로그의 "복합 타입" 절을 따른다.
- 어느 쪽인지 코드로 알 수 없을 때만 사용자에게 묻는다.

## 등록한 타입이 감지되는지 확인 (git)

타입을 새로 등록하거나 바꿨으면 실제 파일로 감지되는지 확인한다: `python "<TTUK_PLUGIN_ROOT>/scripts/test-plan.py" plan --cwd "<PROJECT_ROOT>" --base HEAD --run-id ttuk-type-detect --full` (Bash는 `python3`). 명령은 실행하지 않고 JSON만 출력하며 파일을 쓰지 않는다.

- 출력 `entries[].project`(`타입:디렉토리`)에 그 타입이 있으면 감지된 것이다.
- exit 1의 `no project types detected`·`configured project root not detected`, 그 타입이 `entries`에 없음, 그 밖의 config 오류(`cd`·`buildOnly`·test 명령 누락)는 감지 실패다. 원인과 현재 `detect`·`roots`·명령을 보여 주고 고칠 값(파일명 marker로 바꾸기, 실제 저장소 상대 경로로 고치기, 루트 복합 명령의 `roots: ["."]`, 다른 디렉토리로 가는 `cd` 제거, `buildOnly` 추가 중 해당하는 것)을 제안한다.
- 커밋이 없어 `HEAD`가 없거나 SVN이면 확인을 건너뛰고 그렇게 알린다.
