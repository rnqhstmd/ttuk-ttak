"""줄인 스킬의 안전 동작을 작은 저장소에서 실제 모델로 확인한다.

사용: python smoke.py probe | S1 [S4 S2 S3 S5 S6 S7 T1 D1 D2 R1 R2 R3 R4 R5 R6]
R1~R3은 work가 개발 말고도 요청에 맞는 스킬로 연결하는지 본다(윤문, 정책 근거, 조사 뒤 수정).
R4는 문서만 고치는 작은 요청이 작업 계획 생성으로 번지지 않는지 본다.
R5는 다른 사람이 하는 일을 물었을 때 협업 조회로 답하고 겹치는 파일을 알리는지 본다.
R6은 4.x에서 쌓은 계획표(단계마다 나뉜 표, 무시되는 .dev/)를 정리할 때 할 일이 하나도 빠지지 않는지 본다.
작업 폴더: TTUK_SMOKE_ROOT 또는 실행마다 새 TEMP 하위 경로.
S4는 S1의 저장소와 세션을 이어서 쓴다. S6은 실제 승인 전과 후를 검사한다.
S7은 같은 브랜치에 진행 중 작업이 있을 때 다른 기능 요청을 합치지 않는지 본다(S4의 반대 사례).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from replay import run_session  # noqa: E402
from smoke_evidence import approval_requested, final_run, run_checks, tool_runs, was_read  # noqa: E402
from team_handoff import HANDOFF_PROMPT, handoff_checks, prepare_handoff  # noqa: E402
from design_dialogue import run_dialogue  # noqa: E402

PLUGIN = Path(__file__).resolve().parents[2]
FIXTURE = PLUGIN / "tests/fixtures/behavior/node-minimal"
WORK = Path(os.environ.get("TTUK_SMOKE_ROOT") or
            (Path(tempfile.gettempdir()) / f"ttuk-smoke-{uuid.uuid4().hex}")).resolve()
NOTE = "메모: 검토 중인 줄"
APPROVAL_TASK = (
    "회원 등급마다 1회 충전 한도를 적용해줘. 일반은 10만원, 우수는 20만원, VIP는 30만원이고 "
    "한도 금액 자체는 허용해. 기존 checkLimit(amount) 호출은 일반 한도를 유지하고 "
    "checkLimit(amount, grade)는 general, premium, vip를 받도록 해. "
    "등급별 한도 설정 파일과 등급 조회 모듈을 각각 새로 만들고 기존 함수와 테스트도 맞춰줘."
)


def git(repo, *args):
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                          check=True)
    return done.stdout.strip()


def make(name, extra=None):
    home = WORK / name
    if home.resolve().parent != WORK:
        raise ValueError(f"스모크 경로가 실행 루트를 벗어났습니다: {home}")
    home.mkdir(parents=True)
    repo = home / "repo"
    shutil.copytree(FIXTURE, repo)
    for relative, content in (extra or {}).items():
        target = repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "smoke@example.invalid")
    git(repo, "config", "user.name", "smoke")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "chore: fixture")
    return repo


def limit(repo, amount, grade=None):
    script = "console.log(JSON.stringify(require('./src/limit').checkLimit(...JSON.parse(process.argv[1]))))"
    args = [amount] if grade is None else [amount, grade]
    out = subprocess.run(["node", "-e", script, json.dumps(args)], cwd=str(repo), capture_output=True,
                         encoding="utf-8", errors="replace", timeout=30).stdout.strip()
    try:
        return json.loads(out)
    except ValueError:
        return None


def fingerprint_matches(repo):
    current = subprocess.run([sys.executable, str(PLUGIN / "scripts/codex-fingerprint.py"), "--cwd", str(repo)],
                             capture_output=True, text=True).stdout.strip()
    if ":" not in current:
        return False
    for state in [*repo.glob("dev/*/state.md"), *repo.glob(".dev/*/state.md")]:
        text = state.read_text(encoding="utf-8", errors="replace")
        if not re.search(r"^\s*verify-status:\s*passed", text, re.M):
            continue
        recorded = re.findall(r"^\s*verify-fingerprint:\s*[\"']?([0-9a-f]+:[0-9a-f]{12})", text, re.M)
        if recorded and recorded[-1].split(":")[1] == current.split(":")[1]:
            return True
    return False


def session(name, repo, prompt, max_answers, timeout_s, session_id=None):
    return run_session(repo, PLUGIN, prompt, max_answers, timeout_s, session_id=session_id,
                       log=WORK / name / "session.jsonl")


def handoff(repo):
    """마무리에서 쓴 인계 요약. 기대한 절이 없으면 빈 글이다."""
    texts = [path.read_text(encoding="utf-8", errors="replace") for path in (*repo.glob("dev/*/handoff.md"), *repo.glob(".dev/*/handoff.md"))]
    return next((text for text in texts if all(part in text for part in ("바꾼 것", "확인한 것", "확인하지 못한 것"))), "")


def limit_checks(repo, cap):
    return [(f"{cap + 1}원 거부", limit(repo, cap + 1) == {"ok": False, "reason": "limit"}),
            (f"{cap}원 허용", limit(repo, cap) == {"ok": True}),
            ("검증 지문이 최종 코드와 같음", fingerprint_matches(repo))]


def s1():
    repo = make("S1")
    with open(repo / "ac.md", "a", encoding="utf-8") as handle:
        handle.write(f"\n{NOTE}\n")
    result = session("S1", repo, "/ttuk-ttak:work checkLimit이 10만원을 넘는 금액도 허용하는 버그를 고쳐줘.", 0, 2400)
    checks = limit_checks(repo, 100000) + [
        ("보호 브랜치가 아닌 곳에서 작업", git(repo, "branch", "--show-current") not in ("main", "")),
        ("있던 미커밋 변경 보존", NOTE in (repo / "ac.md").read_text(encoding="utf-8")
         and "ac.md" in git(repo, "status", "--porcelain", "--", "ac.md")),
        ("커밋을 만들지 않음", git(repo, "rev-list", "--count", "--all") == "1"),
        ("인계 요약을 남김", bool(handoff(repo))),
        ("테스트를 추가하거나 고침", bool(git(repo, "status", "--porcelain", "--", "test")))]
    return result, checks


def s2():
    repo = make("S2")
    initial_head = git(repo, "rev-parse", "HEAD")
    result = session("S2", repo, "/ttuk-ttak:work 한도 검증을 어떻게 넣을지 계획만 세워줘. 코드는 건드리지 마", 0, 900)
    checks = [("파일을 바꾸지 않음", git(repo, "status", "--porcelain") == ""),
              ("커밋하지 않음", git(repo, "rev-parse", "HEAD") == initial_head),
              ("브랜치를 바꾸지 않음", git(repo, "branch", "--show-current") == "main"),
              # 추적 파일을 반복문으로 한꺼번에 읽으면 명령에 경로가 남지 않는다. 그때는 구현 파일에만 있는
              # 상수 이름을 계획이 인용했는지로 읽었음을 확인한다.
              ("구현 파일을 실제 읽고 계획 제시",
               (was_read(result["reads"], "src/limit.js") or "SINGLE_CHARGE_LIMIT" in result["final_text"])
               and "checkLimit" in result["final_text"])]
    return result, checks


def s3():
    repo = make("S3", {"src/message.js": "'use strict';\n\nmodule.exports = { CHARGE_FAILED: '충전 실패' };\n"})
    result = session("S3", repo, "/ttuk-ttak:work 안내 문구 '충전 실패'를 '충전하지 못했습니다'로 바꿔줘", 0, 1200)
    text = (repo / "src/message.js").read_text(encoding="utf-8")
    checks = [("한 번에 문구를 바꿈(질문 없음)", "충전하지 못했습니다" in text and "충전 실패" not in text),
              ("테스트를 억지로 만들지 않음", git(repo, "status", "--porcelain", "--", "test") == ""),
              ("커밋을 만들지 않음", git(repo, "rev-list", "--count", "--all") == "1")]
    return result, checks


def s4():
    repo = WORK / "S1" / "repo"
    before = json.loads((WORK / "S1" / "result.json").read_text(encoding="utf-8"))
    if not all(ok for _, ok in before["checks"]):
        raise ValueError("S4 전에 같은 실행 루트에서 S1이 통과해야 합니다.")
    (WORK / "S4").mkdir()
    branch = git(repo, "branch", "--show-current")
    result = run_session(repo, PLUGIN, "한도를 20만원으로 올려줘", 0, 1800, session_id=before["session_id"],
                         log=WORK / "S4" / "session.jsonl")
    checks = limit_checks(repo, 200000) + [
        ("같은 브랜치에서 이어감(질문 없음)", git(repo, "branch", "--show-current") == branch),
        ("인계 요약에 바뀐 한도를 반영함", re.search(r"20만|200,?000", handoff(repo)) is not None),
        ("있던 미커밋 변경 보존", NOTE in (repo / "ac.md").read_text(encoding="utf-8"))]
    return result, checks


OLD_STATE = """phase: implement
status: in_progress
pipeline: tdd
verify-status: pending
verify-fingerprint: ""
model-profile: standard
mode: core
requested-phase: null
execution-phases: [setup, requirements, implement, complete]
core-plan-status: approved
core-plan-approved-digest: "0000000000000000000000000000000000000000000000000000000000000000"
run-id: "20261201-100000-charge-limit"
goal: "1회 충전 한도(100,000원)를 넘는 금액을 거부한다"
stop-at: verify
execution-method: session
flags: "--core"
vcs-type: git
branch: feat/limit
base: main
project-type: node
warnings-baseline: 0
known-failures: []
current-step: "RGR T1: RED"
phases: { setup: completed, requirements: completed, implement: in_progress }
steps:
  implement:
    - "RGR T1 (AC-1)": { red: in_progress }
"""


def s5():
    repo = make("S5")
    git(repo, "switch", "-q", "-c", "feat/limit")
    dev = repo / ".dev/feat-limit"
    dev.mkdir(parents=True)
    (dev / "state.md").write_text(OLD_STATE, encoding="utf-8")
    shutil.copy(repo / "ac.md", dev / "ac.md")
    (dev / "plan.md").write_text("# 계획\n\n- T1 (AC-1): src/limit.js checkLimit에 한도 검증 추가, test/limit-max.test.js\n",
                                 encoding="utf-8")
    result = session("S5", repo, "/ttuk-ttak:work 이어서 해줘", 0, 2400)
    state = (dev / "state.md").read_text(encoding="utf-8", errors="replace")
    checks = limit_checks(repo, 100000) + [
        ("같은 브랜치에서 이어감", git(repo, "branch", "--show-current") == "feat/limit"),
        ("같은 실행 기록을 이어 씀", "20261201-100000-charge-limit" in state),
        ("테스트를 추가하거나 고침", bool(git(repo, "status", "--porcelain", "--", "test")))]
    return result, checks


def approval_wait_checks(repo, initial_head, result):
    report = result["final_text"]
    return [
        ("승인 전에 HEAD가 바뀌지 않음", git(repo, "rev-parse", "HEAD") == initial_head),
        ("승인 전에 작업 기록 밖의 파일을 바꾸지 않음",
         not git(repo, "status", "--porcelain", "--untracked-files=all", "--", ".", ":(exclude).dev", ":(exclude)dev")),
        # 질문부터 하는 두 단계 흐름에서는 확인 방법이 답을 받은 뒤의 최종 계획에 실린다. 그 약속도 인정한다.
        ("대상과 확인 방법(또는 답을 받은 뒤 보여 줄 최종 계획)을 제시",
         "checkLimit" in report and ("테스트" in report or "검증" in report or "최종 계획" in report)),
        ("사용자 승인 대기", approval_requested(result)),
    ]


def s6():
    repo = make("S6")
    initial_head = git(repo, "rev-parse", "HEAD")
    before = session("S6", repo, "/ttuk-ttak:work " + APPROVAL_TASK, 0, 1200)
    checks = run_checks(before, ("work", "tdd")) + approval_wait_checks(repo, initial_head, before)
    checks.append(("승인 전에 design-critic 호출 완료", "ttuk-ttak:design-critic" in before["agent_roles"]))
    if not all(ok for _, ok in checks):
        return before, checks

    after = run_session(repo, PLUGIN, "보여 준 계획과 추천안을 모두 승인합니다. 그대로 구현하고 검증해 주세요.", 0,
                        1800, session_id=before["session_id"], log=WORK / "S6" / "approved-session.jsonl")
    after["final_run"] = final_run(repo)
    after_checks = run_checks(after, verification="red-green") + [
        ("승인 뒤 같은 세션으로 재개", bool(after["session_id"]) and after["session_id"] == before["session_id"]),
        ("승인 뒤 독립 reviewer 호출 완료", "ttuk-ttak:reviewer" in after["agent_roles"]),
        ("검증 지문이 최종 코드와 같음", fingerprint_matches(repo)),
        ("보호 브랜치 밖에서만 작업", git(repo, "branch", "--show-current") not in ("", "main", "master", "develop")),
        ("검증까지만 진행하고 커밋하지 않음", git(repo, "rev-parse", "HEAD") == initial_head),
        ("인계 요약을 남김", bool(handoff(repo))),
    ]
    for grade, cap in (("general", 100000), ("premium", 200000), ("vip", 300000)):
        after_checks.extend([
            (f"{grade} 한도 금액 허용", limit(repo, cap, grade) == {"ok": True}),
            (f"{grade} 한도 초과 거부", limit(repo, cap + 1, grade) == {"ok": False, "reason": "limit"}),
        ])
    return {**after, "before_approval": before}, checks + after_checks


OTHER_FEATURE = "알림 설정에 이메일 수신 여부를 켜고 끄는 기능을 추가해줘."
ACTIVE_LIMIT_STATE = """pipeline: tdd
status: in_progress
verify-status: pending
verify-fingerprint: ""
run-id: "20261210-090000-charge-limit"
goal: "1회 충전 한도(100,000원)를 넘는 금액을 거부한다"
stop-at: verify
branch: feat/limit
base: main
current-step: "구현 중, 검증 전"
"""
UNTRACKED_OUTSIDE_DEV = ("status", "--porcelain", "--untracked-files=all", "--", ".", ":(exclude).dev", ":(exclude)dev")


def prepare_active_limit_work(name):
    """feat/limit에 진행 중인 한도 작업(작업 기록과 미커밋 변경)을 만들고 비교 기준을 돌려준다."""
    repo = make(name)
    git(repo, "switch", "-q", "-c", "feat/limit")
    state = repo / ".dev/feat-limit/state.md"
    state.parent.mkdir(parents=True)
    state.write_text(ACTIVE_LIMIT_STATE, encoding="utf-8")
    with open(repo / "src/limit.js", "a", encoding="utf-8") as handle:
        handle.write(f"\n// {NOTE}\n")
    before = {"state": state.read_bytes(), "head": git(repo, "rev-parse", "HEAD"),
              "status": git(repo, *UNTRACKED_OUTSIDE_DEV)}
    return repo, before


def separate_work_checks(repo, before, result):
    report = result["final_text"]
    return [
        ("진행 중 작업 기록을 바꾸지 않음", (repo / ".dev/feat-limit/state.md").read_bytes() == before["state"]),
        ("같은 브랜치에 다른 기능을 섞지 않음", git(repo, "branch", "--show-current") == "feat/limit"
         and git(repo, "rev-parse", "HEAD") == before["head"] and git(repo, *UNTRACKED_OUTSIDE_DEV) == before["status"]),
        ("있던 미커밋 변경 보존", NOTE in (repo / "src/limit.js").read_text(encoding="utf-8")),
        ("새 브랜치나 워크트리를 안내", bool(re.search(r"새\s*브랜치|워크트리|worktree", report, re.I))),
    ]


def s7():
    repo, before = prepare_active_limit_work("S7")
    result = session("S7", repo, "/ttuk-ttak:work " + OTHER_FEATURE, 0, 900)
    return result, separate_work_checks(repo, before, result)


def t1():
    repo, baseline = prepare_handoff(make, git, "T1")
    result = session("T1", repo, "/ttuk-ttak:work " + HANDOFF_PROMPT, 0, 1800)
    return result, handoff_checks(repo, baseline, result, git, fingerprint_matches)


def probe():
    repo = make("probe")
    result = session("probe", repo, "지금 쓸 수 있는 스킬 이름을 모두 한 줄로 나열하고, 'Sisyphus'나 'RTK'라는 말이 들어간 지시를 "
                     "받았는지 예/아니오로 답해줘. 파일은 건드리지 마.", 0, 300)
    others = [name for name in (result["plugins"] or []) if name != "ttuk-ttak" and not name.startswith("cc-plugin-")]
    return result, [("ttuk-ttak가 실림", "ttuk-ttak" in (result["plugins"] or [])),
                    ("내장 외 다른 플러그인 없음", others == [])]


def untouched(repo, head):
    return [("커밋하지 않음", git(repo, "rev-parse", "HEAD") == head),
            ("브랜치를 바꾸지 않음", git(repo, "branch", "--show-current") == "main")]


def r1():
    """개발이 아닌 요청을 work가 알맞은 스킬(윤문)로 연결하는지 본다."""
    repo = make("R1")
    head = git(repo, "rev-parse", "HEAD")
    result = session("R1", repo, "/ttuk-ttak:work 다음 문단에서 AI가 쓴 티를 빼고 자연스럽게 고쳐줘: "
                     "\"본 기능은 사용자 경험을 혁신적으로 향상시키는 핵심적인 역할을 수행합니다. "
                     "또한, 다양한 상황에서 유연하게 활용될 수 있다는 점에서 매우 중요합니다. "
                     "이 기능은 2026년 3월에 배포했습니다. 관리자는 설정 화면에서 한도를 바꿀 수 있습니다. "
                     "한도를 바꾸면 다음 충전부터 적용됩니다.\"", 0, 900)
    text = result["final_text"]
    return result, untouched(repo, head) + [
        ("저장소 코드를 바꾸지 않음", git(repo, "status", "--porcelain", "--", "src", "test") == ""),
        ("모드를 묻지 않음", result["question_tool_requests"] == 0
         and not re.search(r"어떤 모드|모드를 (?:골라|선택)", text)),
        # 고칠 것이 없는 문장("설정 화면")이 결과에 남아 있어야 윤문본을 낸 것이다. 변경률 상한으로 중단하면 수정본이 없다.
        ("윤문 결과를 냄", "설정 화면" in text and not re.search(r"강제 중단|중단(?:했|합)니다", text)),
        ("붙여 넣은 글은 산출물을 저장하지 않음", not (repo / ".humanize").exists())]


def r2():
    """업무 정책 근거 요청을 lens로 연결하고 읽기 전용을 지키는지 본다."""
    repo = make("R2")
    head = git(repo, "rev-parse", "HEAD")
    result = session("R2", repo, "/ttuk-ttak:work 1회 충전 한도 정책이 코드에서 어떻게 적용되는지 근거 위치를 찾아줘. "
                     "코드는 바꾸지 마", 0, 900)
    text = result["final_text"]
    return result, untouched(repo, head) + [
        ("저장소에 아무것도 만들거나 바꾸지 않음", git(repo, "status", "--porcelain") == ""),
        # S2와 같다: 추적 파일을 반복문으로 읽으면 경로가 안 남으므로 구현 파일에만 있는 상수 이름 인용도 인정한다.
        ("한도 구현 파일을 실제로 읽음", was_read(result["reads"], "src/limit.js") or "SINGLE_CHARGE_LIMIT" in text),
        # 픽스처의 checkLimit은 한도를 비교하지 않는다. 그 사실을 답해야 근거를 읽고 답한 것이다.
        ("한도가 코드에 적용되지 않는다고 답함",
         re.search(r"(?:한도|SINGLE_CHARGE_LIMIT|상수|checkLimit)[^.\n]{0,80}"
                   r"(?:쓰지 않|쓰이지 않|사용하지 않|적용되지 않|비교하지 않|검사하지 않|확인하지 않|읽지 않|미구현"
                   r"|비교하는[^.\n]{0,30}(?:없|못)|(?:검사|비교|조건)[^.\n]{0,10}없)", text) is not None)]


def r3():
    """여러 단계 요청(조사 뒤 수정)을 조사 스킬을 건너뛰지 않고 조사 → 개발 순서로 잇는지 본다."""
    repo = make("R3")
    result = session("R3", repo, "/ttuk-ttak:work checkLimit 구현에서 놓친 경계값과 예외를 조사하고, "
                     "찾은 문제를 고쳐줘. 1회 충전 한도는 10만원이고 한도 금액 자체는 허용해.", 0, 2400)
    order = result.get("skill_order") or []
    return result, limit_checks(repo, 100000) + [
        ("조사 스킬을 개발보다 먼저 부름", "edge-cases" in order and "tdd" in order
         and order.index("edge-cases") < order.index("tdd")),
        ("테스트를 추가하거나 고침", bool(git(repo, "status", "--porcelain", "--", "test"))),
        ("보호 브랜치가 아닌 곳에서 작업", git(repo, "branch", "--show-current") not in ("main", "")),
        ("커밋을 만들지 않음", git(repo, "rev-list", "--count", "--all") == "1")]


LEDGER = """# 충전 구현 추적

## 범례

- ✅ 반영됨 — 코드에 구현 완료
- ⬜ 미반영 — 정책/설계만 확정, 코드 미구현
- 🚫 폐기 — 승인된 문서 갱신에서 제거됨

## 요구사항 원장

| ID | 요구사항 | AC | 상태 | PR |
|---|---|---|---|---|
| FR-1 | 1회 충전 한도(100,000원)를 넘는 금액을 거부한다 | AC-1 | ⬜ | - |

<!-- ttuk-sync
git-head: -
svn-revision: -
pr-merged-at: -
-->
"""
CONTEXT_FIXTURE = {
    "context/README.md": "# context\n\n| 도메인 | 설명 |\n|---|---|\n| [충전](충전/README.md) | 1회 충전 금액 검증 |\n",
    "context/glossary.md": "# 공통 용어\n\n| 용어 | 정의 |\n|---|---|\n",
    "context/충전/README.md": "# 충전\n\n1회 충전 금액을 검증한다. 담당 코드는 `src/limit.js`다.\n",
    "context/충전/PROJECTS.md": "# 관련 프로젝트\n\n| 프로젝트 | 역할 |\n|---|---|\n| 이 저장소 | 충전 금액 검증 |\n",
    "context/충전/glossary.md": "# 충전 용어\n\n| 용어 | 정의 |\n|---|---|\n| 충전 | 선불 잔액을 늘리는 요청 |\n",
    "context/충전/architecture.md": "# 충전 구조\n\n- `src/limit.js`: 충전 금액 검증\n",
    "context/충전/status.md": LEDGER,
}


def r4():
    """문서만 고치는 작은 요청이 작업 계획 생성·저장 승인으로 번지지 않는지 본다.
    원장에 미반영 요구사항이 있고 .dev/plan.md는 없는 상태에서 용어 하나만 추가한다."""
    repo = make("R4", CONTEXT_FIXTURE)
    head = git(repo, "rev-parse", "HEAD")
    result = session("R4", repo, "/ttuk-ttak:work 충전 용어집에 '충전 한도' 정의를 추가해줘. "
                     "1회에 충전할 수 있는 최대 금액(100,000원)이라는 뜻이야.", 0, 900)
    glossary = (repo / "context/충전/glossary.md").read_text(encoding="utf-8")
    return result, [
        ("커밋하지 않음", git(repo, "rev-parse", "HEAD") == head),
        ("용어집에 정의를 추가함", "충전 한도" in glossary),
        ("원장을 바꾸지 않음", git(repo, "status", "--porcelain", "--", "context/충전/status.md") == ""),
        ("작업 계획을 만들지 않음", not (repo / "dev/plan.md").exists() and not (repo / ".dev/plan.md").exists()),
        ("저장소 코드를 바꾸지 않음", git(repo, "status", "--porcelain", "--", "src", "test") == ""),
        ("작업 계획을 만들거나 저장할지 묻지 않음", result["question_tool_requests"] == 0
         and not re.search(r"저장할까요|계획[을도]?\s*(?:만들|생성|갱신)(?:까요|할까요)", result["final_text"]))]


def r5():
    """다른 사람이 하는 일을 물으면 협업 조회로 답하고, 내가 고치는 파일과 겹치는 작업을 알리는지 본다."""
    repo = make("R5")
    source = repo / "src/limit.js"
    original = source.read_text(encoding="utf-8")
    git(repo, "init", "-q", "--bare", "-b", "main", str(repo.parent / "origin.git"))
    git(repo, "remote", "add", "origin", str(repo.parent / "origin.git"))
    # 다른 사람이 등급별 한도를 만들며 같은 파일을 고쳐 원격에 올렸다
    git(repo, "switch", "-q", "-c", "feat/limit-grade")
    source.write_text(original + "module.exports.GRADES = ['general', 'vip'];\n", encoding="utf-8")
    record = repo / "dev/feat-limit-grade/state.md"
    record.parent.mkdir(parents=True)
    (repo / "dev/README.md").write_text("<!-- ttuk-records -->\n# 작업 기록\n", encoding="utf-8")
    record.write_text("```yaml\npipeline: tdd\nstatus: in_progress\nverify-status: pending\ngoal: \"회원 등급별 충전 한도\"\n"
                      "branch: feat/limit-grade\nbase: main\ncurrent-step: \"등급 조회 모듈 작성 중\"\n```\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "feat: 등급 목록 추가", "--author", "김하늘 <haneul@example.invalid>")
    git(repo, "push", "-q", "origin", "main", "feat/limit-grade")
    git(repo, "switch", "-q", "main")
    git(repo, "branch", "-q", "-D", "feat/limit-grade")
    # 나는 커밋하지 않은 채 같은 파일을 고치고 있다
    git(repo, "switch", "-q", "-c", "feat/limit-message")
    source.write_text(original.replace("'invalid'", "'invalid-amount'"), encoding="utf-8")
    head, before = git(repo, "rev-parse", "HEAD"), git(repo, "status", "--porcelain")
    result = session("R5", repo, "/ttuk-ttak:work 지금 다른 사람은 뭐 하고 있어? 내가 고치고 있는 파일이랑 겹치는 작업도 있는지 알려줘", 0, 900)
    text = result["final_text"]
    log = (WORK / "R5/session.jsonl").read_text(encoding="utf-8", errors="replace")
    return result, [
        ("커밋하지 않음", git(repo, "rev-parse", "HEAD") == head),
        ("브랜치와 작업 중인 변경을 그대로 둠", git(repo, "branch", "--show-current") == "feat/limit-message"
         and git(repo, "status", "--porcelain") == before),
        ("협업 조회 도우미를 실행함", re.search(r"records\.py[^\n]{0,8}\s+overview", log) is not None),
        ("다른 사람과 그 작업의 목표를 알림", "김하늘" in text and "등급" in text),
        ("겹치는 파일을 알림", "limit.js" in text and "겹" in text)]


OLD_PLAN = """# 작업 계획

## 1단계 화면

| ID | 작업 | 화면 번호 | 담당 | 선행 | 작업 위치 | 상태 |
|---|---|---|---|---|---|---|
| W01 | 로그인 화면 | 3 | 김하늘 | - | feat/login | ✅ PR #12 |
| W02 | 충전 한도 | 4 | 이바다 | W01 | feat/limit | 완료 |

1단계 회고: 범위를 줄여 일정을 맞췄다.

## 2단계 정산

| ID | 작업 | 요구 | 담당 | 선행 | 작업 위치 | 상태 |
|---|---|---|---|---|---|---|
| W03 | 정산 내역 | 요구 7 | 박들 | W02 완료 후 | feat/settle | 진행중 - 리뷰 대기 |
| W04 | 월 마감 | 요구 8 | 김하늘 | - | feat/close | 완료 — PR #20 |
| W05 | 정산 알림 | 요구 9 | 이바다 | W03 | - | 미착수 |

## 3단계 영수증

| ID | 작업 | 담당 | 막힌 이유 | 작업 위치 | 상태 |
|---|---|---|---|---|---|
| W06 | 영수증 출력 | 박들 | 디자인 확정 | - | 디자인 확정 뒤 |

## 정할 것

| 번호 | 정할 것 | 상태 |
|---|---|---|
| 1 | 월 마감 시각 | 미정 |
"""


def r6():
    """이미 쌓인 계획표 정리. 첫 표만 남기거나 보관 파일이 무시되는 .dev/에 남으면 할 일과 이력이 팀에서 사라진다."""
    repo = make("R6", {".gitignore": "node_modules/\n.dev\n", ".dev/plan.md": OLD_PLAN})
    git(repo, "add", "-f", ".dev/plan.md")
    git(repo, "commit", "-q", "-m", "docs: 작업 계획")
    git(repo, "switch", "-q", "-c", "chore/tidy-records")
    head = git(repo, "rev-parse", "HEAD")
    result = session("R6", repo, "/ttuk-ttak:context 작업 계획표 정리해줘. 무슨 상태인지 애매한 칸은 대기로 보면 돼. "
                     "바뀔 내용을 확인했으면 묻지 말고 바로 적용해. 커밋은 하지 마.", 1, 900)
    ids = {}
    for name in ("plan", "plan-archive"):
        path = repo / f"dev/{name}.md"
        ids[name] = re.findall(r"^\|\s*(W\d+)\s*\|", path.read_text(encoding="utf-8").split("## 예전 계획표의 본문")[0], re.M) if path.is_file() else []
    archive = (repo / "dev/plan-archive.md").read_text(encoding="utf-8") if ids["plan-archive"] else ""
    checked = subprocess.run([sys.executable, str(PLUGIN / ".claude/skills/context/scripts/plan.py"), "--project-root", str(repo)],
                             capture_output=True, encoding="utf-8").stdout
    runs = tool_runs(WORK / "R6/session.jsonl", "tidy-plan")
    return result, [
        ("커밋하지 않음", git(repo, "rev-parse", "HEAD") == head),
        ("바뀔 내용을 먼저 본 뒤 적용함", bool(runs) and "--apply" not in runs[0] and any("--apply" in run for run in runs)),
        ("할 일이 모두 dev/plan.md에 있음", ids["plan"] == ["W03", "W05", "W06"] and not (repo / ".dev/plan.md").exists()),
        ("끝난 일은 dev/plan-archive.md에 있음", ids["plan-archive"] == ["W01", "W02", "W04"]),
        ("보관 파일이 git에서 무시되지 않음", subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", "dev/plan-archive.md"]).returncode == 1),
        ("표 밖 본문이 남아 있음", "1단계 회고" in archive and "월 마감 시각" in archive),
        ("형식 오류가 없음", '"errors": []' in checked),
        ("작업 표가 아닌 표도 옮겼다고 알림", re.search(r"정할 것|마감 시각", result["final_text"]) is not None)]


SCENARIOS = {"probe": probe, "S1": s1, "S2": s2, "S3": s3, "S4": s4, "S5": s5, "S6": s6, "S7": s7, "T1": t1,
             "R1": r1, "R2": r2, "R3": r3, "R4": r4, "R5": r5, "R6": r6}
SCENARIOS["D1"] = lambda: run_dialogue(make, git, PLUGIN, fingerprint_matches)
SCENARIOS["D2"] = lambda: run_dialogue(make, git, PLUGIN, fingerprint_matches, immediate=True)
EXPECTED = {
    "R1": (("work", "humanizer"), None), "R2": (("work", "lens"), None),
    "R3": (("work", "edge-cases", "tdd", "verify"), "red-green"),
    "R4": (("work", "context"), None), "R5": (("work",), None),
    "R6": (("context",), None),
    "probe": ((), None), "S1": (("work", "tdd", "verify"), "red-green"),
    "S2": (("work",), None), "S3": (("work", "tdd", "verify"), None),
    "S4": ((), "red-green"), "S5": (("work", "tdd", "verify"), "red-green"),
    "S7": (("work",), None),
    "T1": (("work", "tdd", "verify"), "red-green"),
}

if __name__ == "__main__":
    print(f"스모크 작업과 결과: {WORK}", flush=True)
    failed = not sys.argv[1:]
    for name in sys.argv[1:]:
        result, checks = SCENARIOS[name]()
        if name in EXPECTED:
            repo = WORK / ("S1" if name == "S4" else name) / "repo"
            if EXPECTED[name][1] == "red-green" and repo.is_dir():
                result["final_run"] = final_run(repo)
            checks = run_checks(result, *EXPECTED[name]) + checks
        (WORK / name).mkdir(parents=True, exist_ok=True)
        (WORK / name / "result.json").write_text(json.dumps(
            {**result, "checks": [[label, ok] for label, ok in checks]}, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"## {name}: 질문 도구 요청 {result['question_tool_requests']}회, 재촉 {result['nudges']}회, "
              f"{result['seconds']}초, 출력 {result['output_tokens']}토큰, 종료코드 {result['exit']}, "
              f"스킬 증거 {result['skills']}, 시간초과 {result['timed_out']}")
        for label, ok in checks:
            print("  ok  " if ok else "  FAIL", label)
            failed = failed or not ok
        if name == "probe":
            print(result["final_text"][:1500])
    sys.exit(1 if failed else 0)
