#!/usr/bin/env python3
"""Ttuk Ttak 작업 기록 폴더의 위치와 이름 규칙을 한 곳에서 정한다.

새 기록 폴더는 dev/, 4.x까지의 기록 폴더는 .dev/다. 둘이 함께 있으면 새 폴더를 먼저 본다.
프로젝트가 다른 용도로 쓰는 dev/ 폴더는 기록 폴더로 보지 않는다. 그런 프로젝트는 .dev/를 계속 쓴다.
"""
import argparse
from collections import Counter
from datetime import datetime
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

NAME = "dev"
LEGACY = ".dev"
# 새 기록을 만들 폴더 이름. 옛 기록(.dev/)만 있는 프로젝트도 새 작업은 여기서 시작한다.
DEFAULT = NAME
# dev/README.md와 dev/done/*.md의 첫머리에 두는 표식. 이 표식이 있으면 그 폴더는 Ttuk Ttak 기록 폴더다.
MARKER = "<!-- ttuk-records -->"
PLAN = "plan.md"
ARCHIVE = "plan-archive.md"
DONE = "done"
README = "README.md"
ACTIVE = ".active"
# 작업 폴더에서 팀과 공유하는 파일. 나머지는 그 컴퓨터에만 둔다.
SHARED = ("state.md", "decisions.md", "handoff.md")
# 기록 폴더 바로 아래에 있지만 작업 폴더가 아닌 이름.
RESERVED = frozenset({DONE, "architecture", "worktrees"})
# 보호 브랜치·trunk에서 물은 질문의 기록은 작업 브랜치를 만들기 전의 것이라 공유하지 않는다.
UNSHARED_WORKS = frozenset({"main", "master", "develop", "trunk"})

README_TEXT = MARKER + """
# 작업 기록

개발 작업의 계획·진행 상태·결정을 팀이 함께 보는 폴더다. 사람이 읽어도 되고, AI 도구는 작업을 시작하기 전에 읽는다.

## 무엇이 어디 있나

| 경로 | 내용 |
|---|---|
| `plan.md` | 할 일 표. 대기·진행 중인 작업과 선행 작업 |
| `plan-archive.md` | 끝난 작업과 폐기한 작업의 행 |
| `{작업}/state.md` | 진행 중인 작업 하나의 목표·계획·단계. `{작업}`은 브랜치 이름의 `/`를 `-`로 바꾼 값이다 |
| `{작업}/decisions.md` | 그 작업에서 확정한 결정과 이유 |
| `{작업}/handoff.md` | 작업을 마칠 때 쓰는 인계 요약. 무엇을 왜 바꿨나, 확인한 것과 못 한 것, 남은 일 |
| `done/{작업}.md` | 끝난 작업의 인계 요약과 결정을 한 파일로 접은 것 |

작업 폴더의 다른 파일(보고, diff, 로그, 캡처)은 그 컴퓨터에만 두고 커밋하지 않는다.

## 읽는 순서

1. `plan.md`에서 진행 중인 작업과 내가 할 작업의 선행 작업을 본다.
2. 다른 사람이 진행 중인 작업은 그 브랜치에 있다. `git fetch` 뒤 `git show origin/<브랜치>:dev/<작업>/state.md`로 읽는다. Ttuk Ttak 플러그인이 있으면 "지금 누가 뭐 하고 있어?"라고 물어 한 번에 볼 수 있다.
3. 과거에 정한 것은 `done/`과 프로젝트의 `context/` 문서에서 찾는다.

## 고칠 때

- 자기 작업의 폴더와 `plan.md`의 자기 행만 고친다.
- `plan.md`의 상태는 `대기`·`진행`·`완료`·`폐기` 중 하나만 쓴다. 설명은 `비고` 열에 짧게 쓴다.
- `plan.md`에는 표와 `## 의존 근거` 절만 둔다. 경과와 메모는 자기 작업의 `state.md`·`handoff.md`에 쓴다.
- 끝난 행을 손으로 `plan-archive.md`에 옮기지 않는다. 작업이 기준 브랜치에 들어간 뒤 접을 때 옮겨진다.
- 다음 작업에도 적용할 규칙은 `context/`에 옮긴다. 이 폴더의 작업 기록은 작업이 끝나면 접힌다.
"""

# .gitignore와 .gitattributes에 넣는 블록의 시작·끝 표식. 다시 실행하면 표식 사이만 맞춘다.
BLOCK_BEGIN = "# >>> ttuk-records"
BLOCK_END = "# <<< ttuk-records"
IGNORE_BLOCK = (
    BLOCK_BEGIN + " (Ttuk Ttak 작업 기록: 작업 폴더에서는 state.md·decisions.md·handoff.md만 공유한다)",
    # 앞쪽에 dev/를 통째로 무시하는 규칙이 있어도 기록 폴더와 그 바로 아래는 다시 보이게 한다.
    # 무시된 폴더 안의 파일은 예외 규칙으로 되살릴 수 없으므로 폴더부터 되살린다.
    "!/dev/",
    "!/dev/*",
    "/dev/*/*",
    "!/dev/*/state.md",
    "!/dev/*/decisions.md",
    "!/dev/*/handoff.md",
    "!/dev/done/*.md",
    "/dev/main/",
    "/dev/master/",
    "/dev/develop/",
    BLOCK_END,
)
ATTRIBUTES_BLOCK = (
    BLOCK_BEGIN + " (Ttuk Ttak 작업 기록: 여러 사람이 끝에 덧붙이는 파일은 양쪽 줄을 모두 살린다)",
    "/dev/**/decisions.md merge=union",
    "/dev/plan-archive.md merge=union",
    BLOCK_END,
)

def _pipeline(names):
    """pipeline 값 전체가 names 중 하나인 줄. 커밋 판정처럼 따옴표와 뒤의 주석은 벗기고 읽는다."""
    return re.compile(rf"""^[^\S\n]*pipeline:[^\S\n]*(["']?)(?:{names})\1(?:[^\S\n]+#[^\n]*)?[^\S\n]*$""", re.M)


# dev/에 기록을 남기는 실행은 tdd뿐이다. 값에 접두어가 없으므로 값이 정확히 tdd일 때만 기록 폴더로 본다(훅과 같은 규칙).
_PIPELINE = _pipeline("tdd")
# 협업 조회는 없앤 실행기가 남긴 기록(dev, ralph)도 읽는다. 이어서 실행하지는 않는다.
_ANY_PIPELINE = _pipeline("tdd|dev|ralph")
_PLAN_HEADER = re.compile(r"^\s*\|\s*ID\s*\|[^\n]*작업[^\n]*\|[^\n]*상태", re.M)


def _head(path, limit=4096):
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as stream:
            return stream.read(limit)
    except OSError:
        return ""


def owned(root):
    """dev/가 Ttuk Ttak 기록 폴더인지. 표식 있는 README, 작업 계획표, 작업 기록, 접힌 기록 중 하나가 있으면 그렇다."""
    base = Path(root) / NAME
    if not base.is_dir():
        return False
    if MARKER in _head(base / README) or _PLAN_HEADER.search(_head(base / PLAN)):
        return True
    try:
        children = sorted(child for child in base.iterdir() if child.is_dir())
    except OSError:
        return False
    for child in children:
        if child.name == DONE:
            try:
                done = sorted(child.glob("*.md"))
            except OSError:
                done = []
            if any(MARKER in _head(path, 256) for path in done):
                return True
        elif _PIPELINE.search(_head(child / "state.md")):
            return True
    return False


def names(root):
    """기록 폴더로 다루는 최상위 이름. 새 폴더가 Ttuk Ttak 것이면 먼저 오고, 옛 이름은 항상 들어간다."""
    return (NAME, LEGACY) if owned(root) else (LEGACY,)


def home(root):
    """새 기록을 둘 폴더 이름."""
    root = Path(root)
    if owned(root):
        return NAME
    # 프로젝트가 다른 용도로 쓰는 dev/가 있으면 옛 이름을 쓴다.
    return LEGACY if (root / NAME).exists() else DEFAULT


def work_dir(root, slug):
    """그 작업의 기록 폴더. 이미 있는 기록(새 폴더 먼저)을 찾고, 없으면 새 기록을 둘 자리다."""
    root = Path(root)
    for name in names(root):
        if (root / name / slug).is_dir():
            return root / name / slug
    return root / home(root) / slug


def plan_path(root):
    """작업 계획표. 있는 파일(새 폴더 먼저)을 찾고, 없으면 새로 만들 자리다."""
    root = Path(root)
    for name in names(root):
        if (root / name / PLAN).is_file():
            return root / name / PLAN
    return root / home(root) / PLAN


def work_dirs(root):
    """모든 기록 폴더의 작업 폴더. 새 폴더가 먼저고, 각 폴더 안에서는 이름순이다."""
    root = Path(root)
    found = []
    for name in names(root):
        base = root / name
        if not base.is_dir():
            continue
        try:
            children = sorted(child for child in base.iterdir() if child.is_dir())
        except OSError:
            continue
        found.extend(child for child in children if child.name not in RESERVED)
    return found


def is_record(path, record_names):
    """저장소 상대경로(/ 구분)가 기록 폴더이거나 그 아래인지. record_names는 names(root)의 결과다."""
    return any(path == name or path.startswith(name + "/") for name in record_names)


def slug_of(path, record_names):
    """기록 폴더 아래 작업 폴더의 경로면 그 작업 이름, 아니면 None."""
    parts = path.split("/")
    if len(parts) < 3 or parts[0] not in record_names or parts[1] in RESERVED:
        return None
    return parts[1]


def exclude_pathspecs(root):
    """기록 폴더 전체를 빼는 git pathspec. 지문·diff 계산에서 기록 변경이 코드 변경으로 잡히지 않게 한다."""
    return [":(top,exclude)" + name for name in names(root)]


def is_shared(path, record_names):
    """기록 폴더 아래 경로가 팀과 공유하는 기록인지. 기록 폴더 밖의 경로는 판정하지 않고 None이다.

    공유하는 것은 README.md, plan.md, plan-archive.md, {작업}/state.md·decisions.md·handoff.md, done/{작업}.md뿐이다.
    """
    parts = path.split("/")
    if len(parts) < 2 or parts[0] not in record_names:
        return None
    inner = parts[1:]
    if len(inner) == 1:
        return inner[0] in (README, PLAN, ARCHIVE)
    if len(inner) != 2:
        return False
    if inner[0] == DONE:
        return inner[1].endswith(".md")
    return inner[0] not in RESERVED and inner[0] not in UNSHARED_WORKS and inner[1] in SHARED


def ensure_home(root):
    """새 기록을 둘 폴더. dev/를 쓰는 프로젝트면 표식 있는 README를 만들어 그 폴더가 Ttuk Ttak 기록 폴더임을 남긴다."""
    root = Path(root)
    base = root / home(root)
    readme = base / README
    if base.name == NAME and not readme.exists():
        base.mkdir(parents=True, exist_ok=True)
        with open(readme, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(README_TEXT)
    return base


def _replace_block(path, block):
    """표식 사이의 블록을 block으로 맞춘다. 파일에 있던 다른 줄과 줄바꿈 방식은 그대로 둔다. 바꿨으면 True."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        raw = b""
    bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
    text = raw[len(bom):].decode("utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.replace("\r\n", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    begin = next((index for index, line in enumerate(lines) if line.startswith(BLOCK_BEGIN)), None)
    end = next((index for index, line in enumerate(lines) if line.strip() == BLOCK_END), None)
    if begin is not None and end is not None and begin < end:
        updated = lines[:begin] + list(block) + lines[end + 1:]
    else:
        updated = lines + list(block)
    if updated == lines:
        return False
    path.write_bytes(bom + (newline.join(updated) + newline).encode("utf-8"))
    return True


def _ignore_rule(root, relative, *options):
    """그 경로를 무시하는 규칙('출처:줄:패턴'). 무시되지 않으면 None이다."""
    # -v는 예외 규칙이 맞아 무시되지 않을 때도 0을 돌려주므로 판정은 -q로 한다.
    if _git(root, "check-ignore", "-q", *options, "--", relative)[0]:
        return None
    detail = _git(root, "check-ignore", "-v", *options, "--", relative)[1]
    return detail.split("\t", 1)[0].strip() or "규칙 위치를 확인하지 못함"


def ignored_by(root):
    """dev/의 공유 기록이 git에서 무시되면 그 규칙('출처:줄:패턴'), 아니면 None. dev/를 기록 폴더로 쓰지 않아도 None이다.

    setup이 넣는 블록 뒤에 다른 규칙이 추가됐거나 dev/ 안에 따로 둔 .gitignore가 있으면 무시될 수 있다.
    """
    root = Path(root)
    if not owned(root):
        return None
    rules = (_ignore_rule(root, probe, "--no-index") for probe in (f"{NAME}/ttuk-ignore-probe/state.md", f"{NAME}/{PLAN}"))
    return next(filter(None, rules), None)


def hidden_records(root):
    """옛 폴더(.dev/)에서 진행 중인 지금 작업의 공유 기록 가운데, 새로 만들었는데 git이 무시해 커밋에 담기지 않는 파일.

    예전 버전이 .gitignore에 .dev를 넣은 프로젝트에서는 이미 추적하던 state.md는 커밋되고 새로 쓴 handoff.md만 조용히 빠진다.
    """
    root = Path(root)
    status, head = _git(root, "symbolic-ref", "--quiet", "HEAD")
    if status or not head.startswith("refs/heads/"):
        return []
    folder = work_dir(root, head.strip()[len("refs/heads/"):].replace("/", "-"))
    if folder.parent.name != LEGACY:
        return []
    found = [(folder / name).relative_to(root).as_posix() for name in SHARED if (folder / name).is_file()]
    return [path for path in found if _ignore_rule(root, path)]


def setup(root):
    """dev/를 기록 폴더로 쓰는 프로젝트에 README와 공유 규칙을 갖춘다. 바꾼 경로(저장소 상대)를 돌려준다.

    기록이 아직 없거나 dev/가 다른 용도의 폴더면 아무것도 하지 않는다. 다시 실행해도 결과가 같다.
    - dev/README.md: 폴더 안내. 없을 때만 만든다.
    - 옛 작업 계획표와 보관 파일(.dev/plan.md·plan-archive.md)을 dev/로 옮긴다. 새 파일이 이미 있으면 그대로 둔다.
    - Git 저장소면 .gitignore와 .gitattributes에 기록 폴더 블록을 넣는다.
    """
    root = Path(root)
    if not owned(root):
        return []
    changed = []
    readme = root / NAME / README
    if not readme.exists():
        ensure_home(root)
        changed.append(f"{NAME}/{README}")
    for name in (PLAN, ARCHIVE):
        legacy, moved = root / LEGACY / name, root / NAME / name
        if legacy.is_file() and not legacy.is_symlink() and not moved.exists():
            os.replace(legacy, moved)
            changed += [f"{LEGACY}/{name}", f"{NAME}/{name}"]
    if (root / ".git").exists():
        if _replace_block(root / ".gitignore", IGNORE_BLOCK):
            changed.append(".gitignore")
        if _replace_block(root / ".gitattributes", ATTRIBUTES_BLOCK):
            changed.append(".gitattributes")
    return sorted(changed)


STRAY_PLAN = (f"옛 계획표 {LEGACY}/{PLAN}가 함께 있습니다. {NAME}/{PLAN}만 읽으므로 옛 계획표에 적은 작업은 보이지 않습니다. "
              f"이전 버전을 쓰는 팀원이 만들었을 수 있습니다. 그 행을 {NAME}/{PLAN}로 옮기고 옛 계획표를 지웁니다")


def stray_plan(root):
    """계획표를 dev/로 옮긴 뒤에 옛 폴더에도 계획표가 있으면 알릴 말, 아니면 None. 이전 버전은 옛 자리만 읽고 거기에 새로 만든다."""
    root = Path(root)
    return STRAY_PLAN if owned(root) and all((root / name / PLAN).is_file() for name in (NAME, LEGACY)) else None


def _settle_home(root):
    """계획표를 고치거나 작업을 접기 전에 dev/를 갖춘다(안내 README, 공유 규칙, 옛 계획표와 보관 파일 옮기기).

    바꾼 경로(저장소 상대)를 돌려준다. 옛 폴더에 보관 파일을 새로 만들면 안 된다. .gitignore에 .dev가 있는 프로젝트에서는
    계획표에서 행이 빠진 것만 커밋되고, 옮긴 행이 담긴 보관 파일은 빠진다.
    """
    root = Path(root)
    if home(root) != NAME:
        return []
    created = not (root / NAME / README).exists()
    ensure_home(root)
    return sorted({*setup(root), *([f"{NAME}/{README}"] if created else [])})


# ---------------------------------------------------------------------------
# 끝난 작업 접기: 기준 브랜치에 들어간 작업 폴더를 done/{작업}.md 한 파일로 남기고 폴더를 지운다.

_STATE_KEYS = (("브랜치", "branch"), ("작업 ID", "work-id"), ("목표", "goal"), ("상태", "status"), ("검증", "verify-status"))
_STATE_FIELD = re.compile(r"^\s*([a-z][a-z-]*):\s*(.*?)\s*$")
# 인계 요약 없이 끝난 옛 작업은 state.md 본문을 대신 싣는다. 너무 길면 여기서 자른다.
_STATE_BODY_LIMIT = 20000
# 접힌 기록에 이름을 남기는 문서 수. 나머지는 수만 적는다.
_REMOVED_SHOWN = 30


def _git_bytes(root, *args, data=None):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        env.pop(key, None)
    try:
        result = subprocess.run(["git", "-c", f"safe.directory={Path(root).as_posix()}", *args], cwd=root, env=env,
                                input=None if data is None else data.encode("utf-8"), capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return 128, b""
    return result.returncode, result.stdout


def _git(root, *args, data=None):
    status, output = _git_bytes(root, *args, data=data)
    return status, output.decode("utf-8", errors="replace")


def state_header(text, wanted=None):
    """state.md의 머리 값. wanted를 주지 않으면 접힌 기록에 싣는 것만 읽는다. 같은 키가 여러 번 나오면 첫 값을 쓴다."""
    wanted = set(wanted) if wanted else {key for _, key in _STATE_KEYS}
    fields = {}
    for line in text.splitlines():
        match = _STATE_FIELD.match(line)
        if not match or match.group(1) not in wanted or match.group(1) in fields:
            continue
        value = match.group(2)
        quoted = re.match(r"^([\"'])(.*?)\1", value)
        fields[match.group(1)] = quoted.group(2) if quoted else re.sub(r"\s+#.*$", "", value)
    return fields


def done_text(slug, state_text, handoff_text, decisions_text, folder=None, removed=()):
    """접힌 기록의 본문. 입력이 같으면 결과도 같다. 두 사람이 같은 작업을 각자 접어도 충돌하지 않게 하기 위해서다.

    removed는 폴더와 함께 지우는 커밋된 파일(folder 기준 상대경로)이다. 문서 이름을 남겨 git 이력에서 찾을 수 있게 한다.
    """
    fields = state_header(state_text or "")
    lines = [MARKER, f"# {slug}"]
    values = [f"| {label} | {fields[key].replace('|', '&#124;')} |" for label, key in _STATE_KEYS if fields.get(key)]
    if values:
        lines += ["", "| 항목 | 값 |", "|---|---|", *values]
    lines += ["", "## 인계 요약", ""]
    if handoff_text and handoff_text.strip():
        lines.append(handoff_text.strip())
    elif not (state_text or "").strip():
        lines.append("인계 요약도 작업 기록(state.md)도 없이 끝난 작업이다.")
    else:
        lines.append("인계 요약 없이 끝난 작업이다. 아래는 접기 전 작업 기록(state.md)이다.")
        body = (state_text or "").strip()
        if len(body) > _STATE_BODY_LIMIT:
            body = body[:_STATE_BODY_LIMIT].rstrip() + "\n\n(이하 생략. 전체는 git 이력에서 본다.)"
        if body:
            lines += ["", body]
    lines += ["", "## 결정", ""]
    lines.append(decisions_text.strip() if decisions_text and decisions_text.strip() else "기록된 결정 없음.")
    if removed:
        documents = sorted(name for name in removed if "/" not in name and name.lower().endswith(".md"))[:_REMOVED_SHOWN]
        rest = len(removed) - len(documents)
        lines += ["", "## 함께 지운 파일", "", f'내용은 git 이력에서 본다: `git log --all --stat -- "{folder}"`', ""]
        lines += [f"- {name}" for name in documents]
        lines += [f"- {'그 밖의 ' if documents else ''}파일 {rest}개"] if rest else []
    return "\n".join(lines) + "\n"


def configured_base(root):
    """프로젝트 설정(.claude/config.json)의 conventions.baseBranch. 없거나 읽지 못하면 None."""
    try:
        with open(Path(root) / ".claude/config.json", encoding="utf-8-sig") as stream:
            value = json.load(stream).get("conventions", {}).get("baseBranch")
    except (OSError, ValueError, AttributeError):
        return None
    return value if isinstance(value, str) and value and not value.startswith("-") else None


def _work_base(root):
    """지금 브랜치의 작업 기록(state.md)에 적힌 기준 브랜치. 없으면 None."""
    status, head = _git(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    if status:
        return None
    try:
        text = (work_dir(root, head.strip().replace("/", "-")) / "state.md").read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
    return state_header(text, ("base",)).get("base")


def base_ref(root, base=None):
    """끝난 작업이 들어가는 기준 브랜치. 원격 추적 참조를 먼저 쓰고(네트워크 조회 없음) 없으면 로컬 브랜치다. (이름, 커밋) 또는 (None, None).

    base를 주지 않으면 지금 작업의 기록, 프로젝트 설정, 원격 기본 브랜치, develop, main, master 순으로 찾는다.
    origin/develop처럼 원격 이름을 붙여 적은 값도 받는다.
    """
    def guesses():
        yield _work_base(root)
        yield configured_base(root)
        status, head = _git(root, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
        yield head.strip().split("/", 1)[1] if not status and "/" in head else None
        yield from ("develop", "main", "master")

    for name in filter(None, [base] if base else guesses()):
        name = re.sub(r"^(?:refs/heads/|(?:refs/)?(?:remotes/)?origin/)", "", name)
        for ref in ("refs/remotes/origin/" + name, "refs/heads/" + name):
            status, oid = _git(root, "rev-parse", "--verify", "--quiet", ref + "^{commit}")
            if not status and oid.strip():
                return name, oid.strip()
    return None, None


def _branch_refs(root):
    """작업 이름(브랜치 이름의 /를 -로 바꾼 값) → 그 이름의 로컬·원격 추적 브랜치 (참조, 마지막 커밋 시각) 목록."""
    status, listing = _git(root, "for-each-ref", "--format=%(committerdate:unix) %(refname)", "refs/heads", "refs/remotes")
    refs = {}
    for line in listing.splitlines() if not status else ():
        when, ref = line.split(" ", 1)
        if ref.startswith("refs/heads/"):
            branch = ref[len("refs/heads/"):]
        else:
            parts = ref.split("/", 3)
            if len(parts) < 4 or parts[3] == "HEAD":
                continue
            branch = parts[3]
        refs.setdefault(branch.replace("/", "-"), []).append((ref, int(when or 0)))
    return refs


def _plan_module():
    """작업 계획표 파서(context의 plan.py). 계획표의 열 규칙을 두 곳에 두지 않으려고 그 파일을 그대로 쓴다."""
    target = Path(__file__).resolve().parents[1] / ".claude/skills/context/scripts/plan.py"
    spec = importlib.util.spec_from_file_location("ttuk_records_plan", target)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _table_line(header, row):
    return "| " + " | ".join(row.get(name, "") for name in header) + " |"


def _table_head(header, newline):
    return [_table_line(header, {name: name for name in header}) + newline, "|" + "---|" * len(header) + newline]


def _archive_with(plan, archive_file, header, moved_rows, newline, notes=()):
    """보관 파일에 행을 더한 내용을 돌려준다. 파일이 없으면 새로 만든 내용이다. notes는 파일 끝에 붙일 본문 줄이다."""
    if archive_file.is_file():
        with open(archive_file, encoding="utf-8-sig", newline="") as stream:
            lines = stream.read().splitlines(keepends=True)
        text = "".join(lines)
        start, archive_header, body = plan.plan_table(text)
        end = start + 2 + len(body)
        if not lines[end - 1].endswith("\n"):
            lines[end - 1] += newline
        missing = [name for name in header if name not in archive_header]
        if missing:
            # 계획표에 열이 늘었다. 보관 파일의 표를 넓혀 옮긴 행의 값이 빠지지 않게 한다.
            wide = [*archive_header, *missing]
            existing = plan.table_rows(archive_header, body)
            lines[start:end] = [*_table_head(wide, newline),
                                *(_table_line(wide, row) + newline for row in [*existing, *moved_rows])]
        else:
            lines[end:end] = [_table_line(archive_header, row) + newline for row in moved_rows]
    else:
        lines = ["# 끝난 작업" + newline, newline, *_table_head(header, newline),
                 *(_table_line(header, row) + newline for row in moved_rows)]
    if notes:
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += newline
        if not any(line.strip() == "## " + plan.ARCHIVE_NOTES for line in lines):
            lines += [newline, "## " + plan.ARCHIVE_NOTES + newline]
        lines += [newline, *(line + newline for line in notes)]
    return "".join(lines)


# ---------------------------------------------------------------------------
# 기존 계획표 정리: 예전 형식으로 쌓인 계획표를 지금 형식으로 맞춘다. 사람이 정해야 하는 칸은 그대로 두고 알린다.

# 예전 계획표에서 쓰던 열 이름
PLAN_ALIASES = {"선행": "의존", "선행 작업": "의존", "선행작업": "의존"}
NOTE_COLUMN = "비고"
# 상태 칸이 이 말로 시작하고 뒤에 다른 낱말이 바로 이어지지 않을 때만 그 상태로 본다("완료 예정"은 사람이 정한다).
_STATE_WORDS = (("완료", r"완료(?:됨|함)?"), ("폐기", r"폐기|취소"), ("진행", r"진행\s*중?|작업\s*중|착수"),
                ("대기", r"대기\s*중?|미착수|예정"))
_NO_DEPENDENCY = {"", "-", "–", "—", "없음", "none", "n/a"}
_WORK_ID = re.compile(r"(?<![A-Za-z0-9])W[0-9]{2,}(?![A-Za-z0-9])")


def _tidy_state(cell, states):
    """자유롭게 쓴 상태 칸을 (상태, 남은 설명)으로 나눈다. 알 수 없으면 (None, "")."""
    value = cell.strip()
    if value in states:
        return value, ""
    checked = value.startswith("✅")  # 요구사항 원장과 같은 완료 표시
    value = re.sub(r"^[^\w]+", "", value)
    for state, pattern in _STATE_WORDS:
        match = re.match(pattern, value)
        if not match:
            continue
        rest = value[match.end():].strip()
        if re.match(r"\w", rest):
            return None, ""
        rest = rest.lstrip("-–—:·,/ ").strip()
        return state, rest if re.search(r"\w", rest) else ""
    return ("완료", value) if checked else (None, "")


def _tidy_dependency(cell, plan):
    """의존 칸에 작업 ID만 남긴다. (의존 칸, 비고에 옮길 원래 글)."""
    value = cell.strip()
    if value.lower() in _NO_DEPENDENCY:
        return "-", ""
    parts = [part.strip() for part in re.split(r"[,·]", value) if part.strip()]
    if parts and all(plan.ID_RE.match(part) for part in parts):
        return value, ""
    found = list(dict.fromkeys(_WORK_ID.findall(value)))
    return (", ".join(found) or "-"), "선행: " + value


def _work_tables(lines, plan):
    """예전 형식까지 포함한 작업 표의 (머리 줄, 끝 줄, 원래 열 이름) 목록과, 작업 표가 아닌 표의 같은 목록.

    ID·작업·상태 열이 있고 작업 번호(W01) 행이 있는 표가 작업 표다. 그런 표가 없으면 열 이름만 맞는 첫 표를 쓴다.
    """
    fenced = plan.fenced_lines(lines)
    tables, number = [], 0
    while number < len(lines):
        if number in fenced or not lines[number].strip().startswith("|"):
            number += 1
            continue
        end = number
        while end < len(lines) and lines[end].strip().startswith("|"):
            end += 1
        tables.append((number, end, plan.cells(lines[number])))
        number = end

    def numbered(table):
        first, last, header = table
        place = header.index("ID")
        return any(plan.ID_RE.match(value) for line in lines[first + 2:last] for value in plan.cells(line)[place:place + 1])

    named = [table for table in tables if {"ID", "작업", "상태"} <= set(table[2])]
    works = [table for table in named if numbered(table)] or named[:1]
    return works, [table for table in tables if table not in works]


def _merged_header(headers):
    """여러 표의 열을 한 표로 모은 순서. 첫 표의 순서를 지키고, 뒤 표에만 있는 열은 상태 열 앞에 넣는다."""
    merged = list(headers[0])
    for header in headers[1:]:
        for name in header:
            if name not in merged:
                merged.insert(merged.index("상태"), name)
    return merged


def tidy_plan(root, apply=False):
    """예전 형식의 작업 계획표를 지금 형식으로 정리한다. apply가 아니면 바뀔 내용만 알린다.

    단계별로 나뉜 작업 표를 한 표로 합치고, 열 이름을 규약에 맞추고(선행 → 의존), 없는 핵심 열을 더하고,
    자유롭게 쓴 상태·의존 칸을 규약 값으로 바꾼다. 칸에 있던 설명은 비고 열로 옮긴다.
    완료·폐기 행, 표 밖 본문, 작업 표가 아닌 표는 보관 파일(plan-archive.md)로 옮긴다.
    무슨 상태인지 알 수 없는 칸과 두 번 나오는 번호는 바꾸지 않고 manual에 넣어 사람이 정하게 한다.
    옛 폴더에 있던 계획표는 dev/로 옮긴다. 다시 실행해도 결과가 같다.
    """
    root = Path(root).resolve()
    plan_file = plan_path(root)
    result = {"plan": None, "archive": None, "tables": 0, "renamed": {}, "added-columns": [], "states": [],
              "dependencies": [], "manual": [], "archived-rows": [], "moved-lines": 0, "moved-tables": [],
              "errors": [], "changed": False, "applied": False}
    if not plan_file.is_file():
        result["note"] = "작업 계획표가 없습니다"
        return result
    folder = root / home(root)
    result.update({"plan": (folder / PLAN).relative_to(root).as_posix(),
                   "archive": (folder / ARCHIVE).relative_to(root).as_posix()})
    if folder != plan_file.parent:
        result["moved-from"] = plan_file.relative_to(root).as_posix()
    plan = _plan_module()
    with open(plan_file, encoding="utf-8-sig", newline="") as stream:
        raw = stream.read()
    newline = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.splitlines()

    tables, others = _work_tables(lines, plan)
    if not tables:
        result["errors"].append("작업 계획표를 찾지 못했습니다. ID·작업·상태 열이 있는 표가 필요합니다")
        return result
    result["tables"] = len(tables)
    rows, headers = [], {}
    for first, last, original in tables:
        header = [PLAN_ALIASES.get(name, name) for name in original]
        if len(set(header)) != len(header):
            result["errors"].append("이름을 맞추면 같은 열이 두 번 생깁니다. 한쪽 열을 먼저 정리해야 합니다: " + ", ".join(original))
            continue
        separator = plan.cells(lines[first + 1]) if first + 1 < last else []
        if len(separator) != len(header) or not all(re.fullmatch(r":?-+:?", cell) for cell in separator):
            result["errors"].append(f"표 헤더 다음 구분선이 없거나 잘못되었습니다({first + 1}번째 줄)")
            continue
        for number in range(first + 2, last):
            values = plan.cells(lines[number])
            if len(values) != len(original):
                result["errors"].append(f"{values[0] if values else '?'}: 칸 수가 표 머리와 다릅니다({number + 1}번째 줄). "
                                        "칸 안의 세로줄(|)은 \\|로 적어야 합니다")
                continue
            rows.append({None: first, **dict(zip(header, values))})  # None: 이 행이 있던 표의 머리 줄
        result["renamed"].update({old: new for old, new in zip(original, header) if old != new})
        headers[first] = header
    if result["errors"]:
        return result

    added = []
    for header in headers.values():
        absent = [name for name in plan.CORE if name not in header]
        header[header.index("상태"):header.index("상태")] = absent
        added += [name for name in absent if name not in added]
    seen = Counter(row["ID"] for row in rows)
    twice = {identifier for identifier, count in seen.items() if count > 1}
    for identifier in sorted(twice):
        result["manual"].append({"id": identifier, "column": "ID", "value": identifier,
                                 "reason": f"같은 번호의 행이 {seen[identifier]}개입니다. 어느 행을 남길지 정해야 합니다"})
    noted = False
    for row in rows:
        row.update({name: "-" for name in plan.CORE if name not in row})
        notes = []
        dependency, moved = _tidy_dependency(row["의존"], plan)
        if dependency != row["의존"]:
            result["dependencies"].append({"id": row["ID"], "from": row["의존"], "to": dependency})
            row["의존"] = dependency
            notes += [moved] if moved else []
        state, rest = _tidy_state(row["상태"], plan.STATES)
        if state is None:
            result["manual"].append({"id": row["ID"], "column": "상태", "value": row["상태"],
                                     "reason": "대기·진행·완료·폐기 중 무엇인지 알 수 없습니다"})
        elif state != row["상태"]:
            result["states"].append({"id": row["ID"], "from": row["상태"], "to": state})
            row["상태"] = state
            notes += [rest] if rest else []
        if notes:
            noted = True
            row[NOTE_COLUMN] = " / ".join(part for part in [row.get(NOTE_COLUMN, ""), *notes] if part)

    # 번호가 겹친 행은 끝난 것이라도 계획표에 남겨 사람이 나란히 보고 정하게 한다.
    finished = [row for row in rows if row["상태"] in ("완료", "폐기") and row["ID"] not in twice]
    open_rows = [row for row in rows if row not in finished]
    result["manual"] += [{"id": row["ID"], "column": "ID", "value": row["ID"],
                          "reason": "작업 번호는 W와 두 자리 이상 숫자입니다"}
                         for row in open_rows if not plan.ID_RE.match(row["ID"])]
    result["archived-rows"] = [row["ID"] for row in finished]

    def columns(chosen):
        """그 행들이 있던 표의 열. 끝난 표에만 있던 열은 계획표에 남기지 않는다."""
        used = {row[None] for row in chosen}
        header = _merged_header([names for first, names in headers.items() if first in used] or list(headers.values())[:1])
        return header if NOTE_COLUMN in header or not any(row.get(NOTE_COLUMN) for row in chosen) else [*header, NOTE_COLUMN]

    if noted and not any(NOTE_COLUMN in header for header in headers.values()):
        added.append(NOTE_COLUMN)
    result["added-columns"] = added

    # 표 밖 본문: 맨 위 제목과 '의존 근거' 절만 계획표에 남긴다(plan.py의 layout_warnings와 같은 기준).
    start = tables[0][0]
    inside = {number: first for first, last, _ in tables for number in range(first, last)}
    other_heads = {first: (last, header) for first, last, header in others}
    before, after, moved_text, in_notes, target = [], [], [], False, None
    for number, line in enumerate(lines):
        if number in inside:
            if inside[number] == number and target is moved_text and len(tables) > 1:
                # 옮기는 본문 가운데 있던 표의 자리에는 어떤 작업이 있었는지만 남긴다.
                moved_text += ["(작업 표: " + ", ".join(row["ID"] for row in rows if row[None] == number) + ")", ""]
            target = None
            continue
        stripped = line.strip()
        keep_side = before if number < start else after
        if not stripped:
            (moved_text if target is moved_text else keep_side).append("")
            continue
        if stripped.startswith("#"):
            in_notes = stripped.lstrip("#").strip() == plan.NOTES_HEADING
            keep = in_notes or (number < start and stripped.startswith("# "))
        else:
            keep = in_notes
        target = keep_side if keep else moved_text
        target.append(line)
        if not keep:
            result["moved-lines"] += 1
            if number in other_heads:
                last, header = other_heads[number]
                result["moved-tables"].append({"line": number + 1, "columns": header, "rows": max(0, last - number - 2)})

    def trimmed(block):
        block = list(block)
        while block and not block[0]:
            block.pop(0)
        while block and not block[-1]:
            block.pop()
        return [line for index, line in enumerate(block) if line or block[index - 1]]

    result["changed"] = bool(result["renamed"] or added or result["states"] or result["dependencies"]
                             or finished or result["moved-lines"] or len(tables) > 1)

    def hidden():
        """보관 파일이 git에서 무시되는 자리에 생기면 옮긴 행이 커밋에서 빠진다. 그런 자리면 오류로 알린다."""
        rule = _ignore_rule(root, result["archive"]) if finished or result["moved-lines"] else None
        if rule:
            result["errors"].append(f"보관 파일({result['archive']})이 git에서 무시되어 정리할 수 없습니다. 규칙: {rule}")
        return rule

    # dev/는 아래에서 공유 규칙을 갖춘 뒤에 본다.
    if not result["changed"] or folder.name == LEGACY and hidden() or not apply:
        return result
    settled = _settle_home(root)
    if settled:
        result["setup"] = settled
    if folder.name == NAME and hidden():
        return result
    plan_file, archive_file = folder / PLAN, folder / ARCHIVE

    def lined(chosen):
        header = columns(chosen)
        for row in chosen:
            row.update({name: "" if name == NOTE_COLUMN else "-" for name in header if name not in row})
        return header

    header = lined(open_rows)
    table = [text.rstrip("\r\n") for text in _table_head(header, "\n")] + [_table_line(header, row) for row in open_rows]
    parts = [block for block in (trimmed(before), table, trimmed(after)) if block]
    body = []
    for block in parts:
        body += ([""] if body else []) + block
    if finished or moved_text:
        updated_archive = _archive_with(plan, archive_file, lined(finished), finished, newline, trimmed(moved_text))
        with open(archive_file, "w", encoding="utf-8", newline="") as stream:
            stream.write(updated_archive)
    with open(plan_file, "w", encoding="utf-8", newline="") as stream:
        stream.write(newline.join(body) + newline)
    result["applied"] = True
    return result


def archive_plan_rows(root, oid, apply=False):
    """기준 브랜치에서 이미 완료·폐기인 계획표 행을 보관 파일(plan-archive.md)로 옮긴다.

    fold의 결과에 들어갈 plan-rows(옮길 행), archived-rows(옮긴 행), plan-skipped(옮기지 않은 이유),
    setup(dev/를 갖추며 바꾼 파일)을 돌려준다. 뒤의 둘은 있을 때만 넣는다.
    이 브랜치에서만 완료로 바꾼 행은 옮기지 않는다. 아직 기준 브랜치에 들어가지 않은 작업일 수 있다.
    """
    root = Path(root)
    result = {"plan-rows": [], "archived-rows": []}
    plan_file = plan_path(root)
    if not plan_file.is_file():
        return result
    plan = _plan_module()
    text = plan_file.read_text(encoding="utf-8-sig")
    try:
        tables = plan.plan_tables(text)
        rows = plan.parse_plan(text, allow_empty=True)
    except ValueError as error:
        return {**result, "plan-skipped": f"계획표를 읽지 못해 행을 옮기지 않았습니다: {error}"}
    if not any(row["상태"] in ("완료", "폐기") for row in rows):
        return result
    shown = (_git(root, "show", f"{oid}:{name}/{PLAN}") for name in (NAME, LEGACY))
    base_text = next((answer for status, answer in shown if not status), None)
    if base_text is None:
        return result
    try:
        base_states = {row["ID"]: row["상태"] for row in plan.parse_plan(base_text, allow_empty=True)}
    except ValueError as error:
        return {**result, "plan-skipped": f"기준 브랜치의 계획표를 읽지 못해 행을 옮기지 않았습니다: {error}"}
    places = [(first + 2 + index, header) for first, header, body in tables for index in range(len(body))]
    movable = [(row, *place) for row, place in zip(rows, places)
               if row["상태"] in ("완료", "폐기") and base_states.get(row["ID"]) == row["상태"]]
    if not movable:
        return result
    result["plan-rows"] = [row["ID"] for row, _, _ in movable]

    def hidden(folder):
        """보관 파일이 git에서 무시되는 자리면 옮긴 행이 커밋에서 빠진다. 옮기지 않을 이유를 돌려준다."""
        relative = (folder / ARCHIVE).relative_to(root).as_posix()
        rule = _ignore_rule(root, relative)
        return {"plan-skipped": f"보관 파일({relative})이 git에서 무시되어 행을 옮기지 않았습니다. 규칙: {rule}"} if rule else {}

    status, dirty = _git(root, "status", "--porcelain=v1", "-z", "--", plan_file.relative_to(root).as_posix(),
                         plan_file.with_name(ARCHIVE).relative_to(root).as_posix())
    if status or dirty.strip("\0"):
        return {**result, "plan-skipped": "계획표에 커밋하지 않은 변경이 있어 행을 옮기지 않았습니다"}
    folder = root / home(root)
    # dev/는 아래에서 공유 규칙을 갖춘 뒤에 본다.
    blocked = hidden(folder) if folder.name == LEGACY else {}
    if blocked or not apply:
        return {**result, **blocked}
    settled = _settle_home(root)
    if settled:
        result["setup"] = settled
    blocked = hidden(folder)
    if blocked:
        return {**result, **blocked}
    plan_file, archive_file = folder / PLAN, folder / ARCHIVE

    with open(plan_file, encoding="utf-8-sig", newline="") as stream:
        lines = stream.read().splitlines(keepends=True)
    newline = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    moved_lines = {number for _, number, _ in movable}
    kept = [line for number, line in enumerate(lines) if number not in moved_lines]
    header = _merged_header([names for _, _, names in movable])
    updated_archive = _archive_with(plan, archive_file, header, [row for row, _, _ in movable], newline)
    with open(archive_file, "w", encoding="utf-8", newline="") as stream:
        stream.write(updated_archive)
    with open(plan_file, "w", encoding="utf-8", newline="") as stream:
        stream.write("".join(kept))
    return {**result, "archived-rows": result["plan-rows"]}


def fold(root, base=None, apply=False, measure=True, works=()):
    """끝난 작업 폴더를 찾고, apply면 done/{작업}.md로 접은 뒤 폴더를 지운다. 계획표의 완료·폐기 행도 보관 파일로 옮긴다.

    접는 대상은 기준 브랜치에 이미 들어간 작업 폴더다. 지금 브랜치의 작업, 같은 이름의 브랜치에 머지되지 않은 커밋이 남은 작업,
    커밋하지 않은 기록 변경이 있는 작업, 이 브랜치의 기록이 기준 브랜치와 다른 작업은 건너뛰고 이유를 알린다.
    작업 기록 파일이 하나도 없는 폴더와, 최근까지 쓴 브랜치가 남아 있는데 끝났다는 기록이 없는 작업도 건너뛴다.
    works에 폴더 이름을 적으면 그 폴더만 접는다. 앞 줄의 두 가지는 이름을 적으면 접는다.
    접을 때 그 폴더에 있던 로컬 파일(보고·diff·캡처)도 함께 지운다. 커밋은 하지 않는다.
    measure가 False면 로컬 파일 수와 크기를 세지 않는다(커밋할 때 대상 수만 알릴 때 쓴다).
    """
    root = Path(root).resolve()
    name, oid = base_ref(root, base)
    result = {"base": name, "candidates": [], "skipped": [], "folded": [], "plan-rows": [], "archived-rows": []}
    if oid is None:
        result["note"] = f"기준 브랜치를 찾지 못했습니다{': ' + base if base else ''}"
        return result
    # 계획표의 끝난 행. 작업 폴더가 하나도 없어도 옮길 수 있다. 접을 폴더를 골라 적었으면 계획표는 건드리지 않는다.
    if not works:
        result.update(archive_plan_rows(root, oid, apply))
    folders = work_dirs(root)
    known = {folder.name for folder in folders}
    result["skipped"] += [{"work": work, "folder": None, "reason": "그런 작업 폴더가 없습니다"} for work in works if work not in known]
    if not folders:
        return result
    status, head = _git(root, "symbolic-ref", "--quiet", "HEAD")
    current = head.strip()[len("refs/heads/"):].replace("/", "-") if not status and head.startswith("refs/heads/") else None
    record_names = names(root)

    # 작업 폴더마다 git을 부르지 않고, 기록 폴더 전체를 한 번씩 조회해 폴더별로 나눈다.
    def by_work(listing):
        grouped = {}
        for path in listing.split("\0"):
            slug = slug_of(path, record_names) if path else None
            if slug:
                grouped.setdefault(path.split("/", 1)[0] + "/" + slug, set()).add(path)
        return grouped

    status, listing = _git(root, "ls-tree", "-r", "--name-only", "-z", oid, "--", *record_names)
    tracked = by_work(listing) if not status else {}
    if not tracked:
        return result
    status, listing = _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=no", "--no-renames", "--", *record_names)
    dirty = by_work("\0".join(entry[3:] for entry in listing.split("\0") if len(entry) > 3)) if not status else None
    status, listing = _git(root, "diff", "--name-only", "--no-renames", "-z", "HEAD", oid, "--", *record_names)
    differing = by_work(listing) if not status else None
    refs = _branch_refs(root)
    status, listing = _git(root, "for-each-ref", "--no-merged", oid, "--format=%(refname)", "refs/heads", "refs/remotes")
    unmerged = set(listing.splitlines()) if not status else {ref for found in refs.values() for ref, _ in found}
    recent = time.time() - RECENT_DAYS * 86400
    done_dir, taken = root / home(root) / DONE, set()
    for folder in folders:
        slug, relative = folder.name, folder.relative_to(root).as_posix()
        if slug == current or slug in UNSHARED_WORKS or relative not in tracked or works and slug not in works:
            continue
        # 폴더 바로 아래의 커밋된 기록 파일. 이름의 대소문자가 다른 것도 같은 기록으로 읽는다.
        record_files = {path.rsplit("/", 1)[1].lower(): path for path in sorted(tracked[relative])
                        if path.count("/") == 2 and path.rsplit("/", 1)[1].lower() in SHARED}

        def skip(reason):
            result["skipped"].append({"work": slug, "folder": relative, "reason": reason})

        if folder.is_symlink() or (folder / ".git").exists():
            skip("git 워크트리나 링크가 들어 있어 지우지 않습니다")
            continue
        if any(ref in unmerged for ref, _ in refs.get(slug, [])):
            skip("같은 이름의 브랜치에 아직 머지되지 않은 커밋이 있습니다")
            continue
        if dirty is None or relative in dirty:
            skip("커밋하지 않은 기록 변경이 있습니다")
            continue
        if differing is None or relative in differing:
            skip("이 브랜치의 기록이 기준 브랜치와 다릅니다. 기준 브랜치를 먼저 합치세요")
            continue
        done = done_dir / (slug + ".md")
        if done.exists() or slug in taken:
            skip("이미 접힌 기록(done/)이 있습니다" if done.exists() else "같은 이름의 작업 폴더가 하나 더 있습니다. 하나씩 접으세요")
            continue
        if not works and not record_files:
            skip("작업 기록(" + "·".join(SHARED) + ")이 없는 폴더입니다. 지워도 되는지 확인하고 이름을 적어 접으세요")
            continue
        if not works and any(when > recent for _, when in refs.get(slug, [])):
            state = root / record_files["state.md"] if "state.md" in record_files else None
            status = state_header(state.read_text(encoding="utf-8-sig", errors="replace"), ("status",)).get("status") if state else None
            if status not in ("completed", "cancelled"):
                skip(f"최근 {RECENT_DAYS}일 안에 커밋한 브랜치가 남아 있고 끝났다는 기록이 없습니다. 끝난 작업이면 이름을 적어 접으세요")
                continue
        taken.add(slug)
        candidate = {"work": slug, "folder": relative, "done": done.relative_to(root).as_posix(),
                     "tracked": len(tracked[relative]), "records": sorted(record_files)}
        if measure:
            local = [path for path in folder.rglob("*")
                     if path.is_file() and path.relative_to(root).as_posix() not in tracked[relative]]
            candidate.update({"local-files": len(local), "local-bytes": sum(path.stat().st_size for path in local)})
        result["candidates"].append(candidate)
    answered = {item["work"] for item in [*result["candidates"], *result["skipped"]]}
    result["skipped"] += [{"work": work, "folder": None, "reason": "지금 브랜치의 작업이거나 기준 브랜치에 아직 없는 폴더입니다"}
                          for work in works if work not in answered]
    if not apply or not result["candidates"]:
        return result
    settled = {*result.get("setup", []), *_settle_home(root)}
    if settled:
        result["setup"] = sorted(settled)
    for candidate in result["candidates"]:
        folder = root / candidate["folder"]
        files = {path[len(candidate["folder"]) + 1:] for path in tracked[candidate["folder"]]}
        kept = {name.lower(): name for name in sorted(files) if name.lower() in SHARED}

        def read(name):
            path = folder / kept.get(name, name)
            return path.read_text(encoding="utf-8-sig", errors="replace") if path.is_file() else ""

        text = done_text(candidate["work"], read("state.md"), read("handoff.md"), read("decisions.md"),
                         candidate["folder"], files - set(kept.values()))
        done = root / candidate["done"]
        done.parent.mkdir(parents=True, exist_ok=True)
        with open(done, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        shutil.rmtree(folder)
        if folder.parent.name == LEGACY and not any(folder.parent.iterdir()):
            folder.parent.rmdir()
        result["folded"].append(candidate["done"])
    return result


def _plan_errors(plan_text, archive_text):
    """계획표 한 벌의 (읽었는지, 형식 오류 목록). 읽지 못하면 그 이유 하나를 돌려준다."""
    plan = _plan_module()
    try:
        archived = plan.parse_plan(archive_text, allow_empty=True) if archive_text is not None else []
        rows = plan.parse_plan(plan_text, allow_empty=archive_text is not None)
    except ValueError as error:
        return False, [str(error)]
    return True, plan.check(rows, archived)


def staged_plan_errors(root, staged):
    """이번 커밋에 담긴 작업 계획표의 형식 오류를 (이번 커밋이 만든 것, 원래 있던 것)으로 나눈다.

    staged는 커밋에 담긴 경로다. 계획표나 보관 파일이 거기 없으면 읽지 않는다.
    직전 커밋의 계획표를 읽을 수 없었다면 남은 오류를 이번 커밋이 만든 것으로 보지 않는다.
    옛 폴더의 계획표를 dev/로 옮기는 커밋이면 옛 자리의 내용과 견준다.
    """
    root, staged = Path(root), set(staged)

    def shown(revision, relative):
        status, text = _git(root, "show", f"{revision}:{relative}")
        return None if status else text.lstrip("\ufeff")

    created, existing = [], []
    for name in names(root):
        plan_file, archive_file = f"{name}/{PLAN}", f"{name}/{ARCHIVE}"
        if not {plan_file, archive_file} & staged:
            continue
        after_plan = shown("", plan_file)
        if after_plan is None:
            continue  # 계획표를 지우는 커밋
        _, after = _plan_errors(after_plan, shown("", archive_file))
        before_plan, before_archive = shown("HEAD", plan_file), shown("HEAD", archive_file)
        if before_plan is None and name == NAME:
            before_plan, before_archive = shown("HEAD", f"{LEGACY}/{PLAN}"), shown("HEAD", f"{LEGACY}/{ARCHIVE}")
        readable, before = (True, []) if before_plan is None else _plan_errors(before_plan, before_archive)
        for message in after:
            (created if readable and message not in before else existing).append(message)
    return created, existing


# ---------------------------------------------------------------------------
# 마무리 점검: 작업을 끝낼 때 빠뜨리기 쉬운 기록을 알려 준다. 고치지는 않는다.

# 인계 요약에 있어야 하는 절. 남은 일 절은 없을 수도 있어 강제하지 않는다.
HANDOFF_SECTIONS = ("바꾼 것", "확인한 것", "확인하지 못한 것")


def closing(root, base=None, since=None):
    """지금 브랜치의 작업에서 마무리가 덜 된 항목. since(초)를 주면 그보다 먼저 쓴 인계 요약은 고쳐 쓸 것으로 본다.

    items의 각 항목은 id(verify·handoff·plan-row·ledger·decisions), state(ok가 아니면 할 일), detail이다.
    todo는 state가 ok가 아닌 항목이다. 작업 기록이 없는 브랜치는 할 일이 없다.
    """
    root = Path(root).resolve()
    result = {"work": None, "folder": None, "items": [], "todo": []}
    status, head = _git(root, "symbolic-ref", "--quiet", "HEAD")
    if status or not head.startswith("refs/heads/"):
        result["note"] = "브랜치를 확인하지 못했습니다"
        return result
    slug = head.strip()[len("refs/heads/"):].replace("/", "-")
    folder = work_dir(root, slug)
    result.update({"work": slug, "folder": folder.relative_to(root).as_posix()})
    state_file = folder / "state.md"
    if not state_file.is_file():
        result["note"] = "이 브랜치에는 작업 기록(state.md)이 없습니다"
        return result

    def read(path):
        try:
            return path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            return ""

    def add(identifier, state, detail):
        result["items"].append({"id": identifier, "state": state, "detail": detail})

    fields = state_header(read(state_file), ("verify-status", "work-id", "base", "status"))
    if fields.get("status") == "cancelled":
        result["note"] = "취소한 작업입니다"
        return result
    if fields.get("verify-status") != "passed":
        add("verify", "pending", "검증을 아직 통과하지 않았습니다. 마무리는 검증을 통과한 뒤에 합니다")

    handoff = read(folder / "handoff.md")
    if not handoff.strip():
        add("handoff", "missing", f"인계 요약이 없습니다. {result['folder']}/handoff.md에 다음 절로 씁니다: " + ", ".join(HANDOFF_SECTIONS))
    else:
        absent = [name for name in HANDOFF_SECTIONS if not re.search(r"^#+\s*" + re.escape(name), handoff, re.M)]
        if absent:
            add("handoff", "incomplete", "인계 요약에 다음 절이 없습니다: " + ", ".join(absent))
        elif since and (folder / "handoff.md").stat().st_mtime < since:
            add("handoff", "stale", f"{result['folder']}/handoff.md가 이번 검증 전에 쓴 것입니다. 이번에 바뀐 내용을 반영해 고쳐 씁니다")
        else:
            add("handoff", "ok", "인계 요약이 있습니다")

    work_id = fields.get("work-id")
    if work_id:
        plan = _plan_module()
        plan_file = plan_path(root)
        row = None
        try:
            rows = plan.parse_plan(read(plan_file), allow_empty=True) if plan_file.is_file() else []
            archive = plan_file.with_name(ARCHIVE)
            archived = plan.parse_plan(read(archive), allow_empty=True) if archive.is_file() else []
            row = next((item for item in [*rows, *archived] if item["ID"] == work_id), None)
        except ValueError as error:
            add("plan-row", "unreadable", f"작업 계획표를 읽지 못했습니다: {error}")
        else:
            if row is None:
                add("plan-row", "missing", f"작업 계획표에 {work_id} 행이 없습니다")
            elif row["상태"] != "완료":
                add("plan-row", "open", f"작업 계획표의 {work_id} 행이 '{row['상태']}'입니다. "
                                        "전체 범위를 마쳤고 인수 기준의 근거가 있으면 완료로 바꿉니다")
            else:
                add("plan-row", "ok", f"작업 계획표의 {work_id} 행이 완료입니다")
        if row is not None and all(name in row for name in plan.LEDGER_COLUMNS):
            index = {}
            for ledger in sorted((root / "context").glob("*/status.md")):
                try:
                    items = plan.parse_table(read(ledger), plan.LEDGER_HEADER, allow_empty=True)
                except ValueError:
                    continue
                index.update({(ledger.parent.name, item["ID"]): item["상태"] for item in items})
            try:
                refs = plan.requirement_refs(row, {domain for domain, _ in index})
            except ValueError as error:
                add("ledger", "unreadable", f"{work_id} 행의 요구사항을 읽지 못했습니다: {error}")
            else:
                waiting = [f"{domain}:{identifier}" for domain, identifier in refs if index.get((domain, identifier)) == "⬜"]
                if waiting:
                    add("ledger", "open", "요구사항 원장에서 아직 미완료(⬜)인 항목: " + ", ".join(waiting)
                        + ". 인수 범위 전체를 충족한 항목만 완료로 바꿉니다")
                else:
                    add("ledger", "ok", "이 작업의 요구사항이 원장에서 미완료로 남아 있지 않습니다")

    decisions = len(re.findall(r"^## ", read(folder / "decisions.md"), re.M))
    if decisions:
        _, oid = base_ref(root, base or fields.get("base"))
        changed = ""
        if oid:
            changed = _git(root, "diff", "--name-only", f"{oid}...HEAD", "--", "context")[1]
        changed += _git(root, "status", "--porcelain=v1", "--", "context")[1]
        if changed.strip():
            add("decisions", "ok", f"이 작업에서 기록한 결정 {decisions}건, 이 브랜치에서 context/ 문서도 고쳤습니다")
        else:
            add("decisions", "review", f"이 작업에서 기록한 결정이 {decisions}건 있고 이 브랜치에서 context/ 문서는 고치지 않았습니다. "
                                       "다음 작업에도 적용할 규칙·용어가 있으면 해당 context 문서에 옮깁니다")
    result["todo"] = [item for item in result["items"] if item["state"] != "ok"]
    return result


# ---------------------------------------------------------------------------
# 협업 조회: 기준 브랜치에 아직 들어가지 않은 다른 브랜치의 작업과, 같은 파일을 함께 고치는 브랜치를 알려 준다.
# 이미 받아 온(fetch) 원격 추적 참조만 읽는다. 네트워크를 쓰지 않고 아무것도 고치지 않는다.

# 한 번에 보여 주는 브랜치 수. 넘는 수는 omitted로 알린다.
OVERVIEW_LIMIT = 20
# 마지막 커밋이 이 날수 안인 브랜치만 본다. 지우지 않고 남은 옛 브랜치까지 읽으면 느리고, 멈춘 작업이 진행 중처럼 보인다.
RECENT_DAYS = 30
# 겹치는 파일을 보여 주는 수. 전체 수는 overlap-count로 알린다.
OVERLAP_SHOWN = 10
_OVERVIEW_KEYS = ("goal", "status", "work-id", "current-step")
_TREE_PAIR = re.compile(r"[0-9a-f]{40,64} [0-9a-f]{40,64}\n")


def _iso(seconds):
    return datetime.fromtimestamp(seconds).astimezone().isoformat(timespec="seconds")


def few(paths):
    paths = sorted(paths)
    return {"overlap": paths[:OVERLAP_SHOWN], "overlap-count": len(paths)}


def _object_ids(root, names):
    """git 객체 이름("커밋:경로")마다 그 객체의 ID. 그 커밋에 파일이 없으면 None이다. git을 한 번만 부른다."""
    names = [name for name in dict.fromkeys(names) if "\n" not in name]
    status, answer = _git(root, "cat-file", "--batch-check=%(objectname)", data="".join(name + "\n" for name in names))
    lines = answer.split("\n")[:-1]
    if status or len(lines) != len(names):
        raise ValueError("다른 브랜치를 기준 브랜치와 대조하지 못했습니다")
    return {name: None if line.endswith(" missing") else line for name, line in zip(names, lines)}


def _changes(root, pairs):
    """(트리, 트리) 쌍마다 바뀐 경로와 바뀐 뒤 파일의 ID(지웠으면 None). git을 한 번만 부른다."""
    pairs = list(dict.fromkeys(pairs))
    status, output = _git(root, "diff-tree", "--stdin", "-r", "-z", "--raw", "--no-abbrev", "--no-renames",
                          data="".join(f"{old} {new}\n" for old, new in pairs))
    found, blob = [], None
    for token in output.split("\0"):
        # 쌍마다 "트리 트리" 줄이 먼저 나오고 ":모드 모드 ID ID 상태"와 경로가 번갈아 이어진다. 다른 곳이 없으면 그 줄만 나온다.
        while match := _TREE_PAIR.match(token):
            found.append({})
            token = token[match.end():]
        if token.startswith(":") and blob is None:
            blob = token.split()[3]
        elif blob is not None:
            found[-1][token] = blob if blob.strip("0") else None
            blob = None
    if status or len(found) != len(pairs):
        raise ValueError("다른 브랜치의 변경을 읽지 못했습니다")
    return dict(zip(pairs, found))


def _past_contents(root, settled, since):
    """settled가 since(초) 뒤에 한 번이라도 가졌던 내용: {(경로, 파일 ID 또는 지웠으면 None): 마지막으로 그 내용이 된 시각}"""
    # 본줄기만 따라가고 머지는 합쳐진 결과를 본다. 합쳐지기 전 브랜치 안의 중간 내용은 기준 브랜치가 가졌던 것이 아니다.
    status, output = _git(root, "-c", "log.showSignature=false", "log", "--stdin", "--first-parent", "-m", "-z", "--raw", "--no-abbrev",
                          "--no-renames", f"--since={int(since)}", "--format=%x01%ct", data="".join(tip + "\n" for tip in settled))
    if status:
        raise ValueError("기준 브랜치의 이력을 읽지 못했습니다")
    past, when, blob = {}, 0, None
    for token in output.split("\0"):
        token = token.lstrip("\n")
        if token.startswith("\x01"):
            when = int(token[1:])
        elif token.startswith(":") and blob is None:
            blob = token.split()[3]
        elif blob is not None:
            key = (token, blob if blob.strip("0") else None)
            past[key], blob = max(when, past.get(key, 0)), None
    return past


def _blob_texts(root, names):
    """"커밋:경로" 이름마다 그 파일의 본문. 그 커밋에 파일이 없으면 결과에 넣지 않는다."""
    status, output = _git_bytes(root, "cat-file", "--batch", data="".join(name + "\n" for name in names))
    if status:
        raise ValueError("다른 브랜치의 작업 기록을 읽지 못했습니다")
    texts, position = {}, 0
    for name in names:
        end = output.index(b"\n", position)
        header, position = output[position:end], end + 1
        if header.endswith(b" missing"):
            continue
        size = int(header.rsplit(b" ", 1)[1])
        texts[name] = output[position:position + size].decode("utf-8-sig", errors="replace")
        position += size + 1
    return texts


def _position(root):
    """(지금 브랜치 또는 None, 지금 커밋, 원격을 마지막으로 받아 온 시각 또는 None)."""
    status, shown = _git(root, "rev-parse", "--git-common-dir", "HEAD", "--symbolic-full-name", "HEAD")
    if status:
        raise ValueError("지금 브랜치를 확인하지 못했습니다")
    common_dir, head, full_name = shown.splitlines()[:3]
    # 워크트리마다 따로 남으므로 가장 최근 것을 쓴다. 받아 오다 실패하면 빈 파일이 남으므로 세지 않는다.
    folder = Path(root) / common_dir
    stamps = [file.stat() for file in (folder / "FETCH_HEAD", *folder.glob("worktrees/*/FETCH_HEAD")) if file.is_file()]
    fetched = max((stamp.st_mtime for stamp in stamps if stamp.st_size), default=None)
    return (full_name[len("refs/heads/"):] if full_name.startswith("refs/heads/") else None, head,
            _iso(fetched) if fetched else None)


def _unlanded(root, tips, settled):
    """tips에서 settled에 닿기 전까지의 커밋: {커밋: (트리, 시각, 부모들)}. 닿은 커밋은 부모를 None으로 두고 함께 담는다."""
    status, output = _git(root, "rev-list", "--stdin", "--boundary", "--format=%T %ct %P",
                          data="".join(tip + "\n" for tip in tips) + "".join(f"^{tip}\n" for tip in settled))
    if status:
        raise ValueError("다른 브랜치의 이력을 읽지 못했습니다")
    history, lines = {}, output.splitlines()
    for header, line in zip(lines[::2], lines[1::2]):
        commit, (tree, when, *parents) = header.split()[1], line.split()
        history[commit.lstrip("-")] = (tree, int(when), None if commit.startswith("-") else parents)
    return history


def _open_works(root, oid, days):
    """기준 브랜치(oid)에 아직 들어가지 않은 원격 브랜치의 작업. 최근에 커밋된 순서다. 브랜치 수와 관계없이 git을 여섯 번만 부른다.

    works의 각 항목은 branch·ref·tip·author·updated와 아래를 갖는다. skipped는 바뀐 파일을 알 수 없는 브랜치, stale은 days일 넘게
    멈춰 보지 않은 브랜치의 수다. main·develop처럼 오래 쓰는 브랜치에 들어간 것도 끝난 작업으로 본다.
    - changed: 그 브랜치가 고친 경로. 다른 열린 브랜치 위에 쌓았으면(on) 그 위에서 고친 것만, 기준 브랜치와 내용이 같은 것은 빼고 센다
    - merged: 머지로 그 브랜치에 들어간 다른 열린 브랜치. 이들은 따로 내지 않는다
    - theirs·ours: 나와 갈라진 뒤 그쪽과 내 브랜치가 각각 커밋한 경로. 둘이 함께 가진 커밋은 겹침이 아니므로 뺀다
    """
    current, head, fetched = _position(root)
    result = {"branch": current, "fetched": fetched, "works": [], "skipped": [], "stale": 0}
    status, listing = _git(root, "for-each-ref", "--sort=-committerdate", "--no-merged", oid,
                           "--format=%(objectname)%00%(refname)%00%(committerdate:unix)%00%(authorname)", "refs/remotes")
    if status:
        raise ValueError("원격 브랜치 목록을 읽지 못했습니다")
    works, settled, own_refs = [], [oid], {}
    for line in listing.splitlines():
        tip, ref, updated, author = line.split("\0")
        parts = ref.split("/", 3)
        if len(parts) < 4 or parts[3] == "HEAD":
            continue
        if parts[3] in UNSHARED_WORKS:
            settled.append(tip)
        elif parts[3] == current:
            own_refs[tip] = "/".join(parts[2:])
        elif int(updated) < time.time() - days * 86400:
            result["stale"] += 1
        else:
            works.append({"branch": parts[3], "ref": "/".join(parts[2:]), "tip": tip, "author": author, "when": int(updated),
                          "updated": _iso(int(updated)), "on": None, "merged": []})
    if not works:
        return result

    history = _unlanded(root, [*(work["tip"] for work in works), *own_refs, head], settled)

    def walk(tip):
        """(tip에서 내려가며 만나는 아직 들어가지 않은 커밋, 그 아래에서 처음 만난 들어간 커밋)"""
        opened, met, waiting = set(), set(), [tip]
        while waiting:
            commit = waiting.pop()
            if commit in opened or commit not in history:
                continue
            parents = history[commit][2]
            if parents is None:
                met.add(commit)
            else:
                opened.add(commit)
                waiting += parents
        return opened, met

    def newest(commits):
        return max(commits, key=lambda commit: history[commit][1])

    def main_line(tip):
        """머지로 들어온 것을 뺀, 그 브랜치에서 이어 온 커밋(첫 부모만 따라간다)"""
        line = set()
        while tip in history and history[tip][2] is not None:
            line.add(tip)
            tip = next(iter(history[tip][2]), None)
        return line

    for work in works:
        work["opened"], work["met"] = walk(work["tip"])
        work["line"] = main_line(work["tip"])
    works = [work for work in works if work["opened"]]
    result["skipped"] = [{"ref": work["ref"], "reason": "기준 브랜치와 이어진 이력이 없어 바뀐 파일을 알 수 없습니다"}
                         for work in works if not work["met"]]
    works = [work for work in works if work["met"]]

    # 머지로 다른 열린 브랜치에 들어간 브랜치는 받아들인 쪽에 묶는다. 후보가 여럿이면 가장 많이 받아들인 쪽이다.
    def holds(other, work):
        return work["tip"] in other["opened"] and work["tip"] not in other["line"]

    taken = {work["ref"]: sum(holds(work, other) for other in works) for work in works}
    holder = {}
    for work in works:
        holders = [other for other in works if holds(other, work)]
        if holders:
            holder[work["ref"]] = max(holders, key=lambda other: (taken[other["ref"]], -len(other["opened"])))
    for work in works:
        if work["ref"] in holder:
            top = holder[work["ref"]]
            while top["ref"] in holder:
                top = holder[top["ref"]]
            top["merged"].append(work["ref"])
    works = [work for work in works if work["ref"] not in holder]
    if not works:
        return result

    mine, my_met = walk(head)
    pairs = {}
    for work in works:
        below = {other["tip"]: other["ref"] for other in works if other["tip"] in work["opened"]} | {
            tip: ref for tip, ref in own_refs.items() if tip in work["opened"]}
        below.pop(work["tip"], None)
        start = newest(below or work["met"])
        work["on"] = below.get(start)
        shared = work["opened"] & mine
        fork = newest(shared) if shared else None
        tree = history[work["tip"]][0]
        pairs[work["ref"]] = ((history[start][0], tree), (history[fork or start][0], tree),
                              (history[fork or newest(my_met)][0], history[head][0]) if mine and (fork or my_met) else None)
    changes = _changes(root, [pair for three in pairs.values() for pair in three if pair])

    # 스쿼시로 들어간 작업은 커밋으로는 알 수 없으므로 내용과 기록으로 가린다.
    def own_records(work):
        slug = work["branch"].replace("/", "-")
        return [(f"{name}/{DONE}/{slug}.md", f"{name}/{slug}/state.md") for name in (NAME, LEGACY)]

    asked = []
    for work in works:
        own = [path for pair in own_records(work) for path in pair]
        asked += [f"{oid}:{path}" for path in changes[pairs[work["ref"]][0]]]
        asked += [f"{commit}:{path}" for commit in (*settled, work["tip"]) for path in own]
    ids = _object_ids(root, asked)
    record_names = names(root)
    for work in works:
        whole, theirs, ours = pairs[work["ref"]]
        # 기준 브랜치의 지금 내용과 같은 파일은 합칠 것이 없다.
        work["changed"] = {path for path, blob in changes[whole].items() if ids.get(f"{oid}:{path}") != blob}
        work["theirs"] = changes[theirs].keys()
        work["ours"] = set(changes[ours]) if ours else set()
        # 작업 기록이 기준 브랜치에 그대로 있으면 그 뒤 코드가 달라졌어도 들어간 작업이다. 접힌 기록이 있으면 코드 차이가 없을 때만 그렇게 본다.
        # 착수만 하고 아직 코드가 없는 브랜치는 어느 쪽도 아니므로 남는다.
        landed = any(ids[f"{base}:{state}"] and ids[f"{base}:{state}"] == ids[f"{work['tip']}:{state}"]
                     for base in settled for _, state in own_records(work))
        folded = any(ids[f"{base}:{done}"] for base in settled for done, _ in own_records(work))
        if work["changed"] and not landed and (not folded or any(not is_record(path, record_names) for path in work["changed"])):
            result["works"].append(work)
    if not result["works"]:
        return result
    # 작업 기록이 없는 브랜치도 스쿼시로 들어갔을 수 있다. 브랜치의 마지막 커밋 뒤에 기준 브랜치가 똑같은 내용을 가진 적이 있으면
    # 그 파일은 들어간 것이다. 그보다 앞서 있던 내용은 세지 않는다(예전 내용으로 되돌리는 브랜치). 두 PC의 시계 차이로 10분은 봐준다.
    slack = 600
    past = _past_contents(root, settled, min(work["when"] for work in result["works"]) - slack)
    for work in result["works"]:
        blobs = changes[pairs[work["ref"]][0]]
        work["changed"] = {path for path in work["changed"] if past.get((path, blobs[path]), 0) < work["when"] - slack}
        work["theirs"] = work["changed"] & work["theirs"]
    result["works"] = [work for work in result["works"] if work["changed"]]
    return result


def overview(root, base=None, paths=(), days=RECENT_DAYS, limit=OVERVIEW_LIMIT):
    """기준 브랜치에 아직 들어가지 않은 원격 브랜치마다 작업 기록의 요점과, 나와 함께 고치는 파일(overlap)을 모은다.

    paths는 앞으로 고칠 파일이나 폴더다. 지금 브랜치에서 이미 고친 파일과 합쳐 겹침을 본다.
    기록 폴더의 파일은 겹침으로 세지 않는다. 작업 기록이 없는 브랜치도 바뀐 파일은 알려 준다.
    fetched는 원격을 마지막으로 받아 온 시각이다. 그 뒤에 올라온 것과 아직 올리지 않은 작업은 보이지 않는다.
    """
    root = Path(root).resolve()
    name, oid = base_ref(root, base)
    result = {"base": name, "branch": None, "fetched": None, "works": [], "omitted": 0, "days": days, "stale": 0, "skipped": []}
    if oid is None:
        result["note"] = "기준 브랜치를 찾지 못했습니다"
        return result
    found = _open_works(root, oid, days)
    works = found.pop("works")
    result.update(found)
    if not works:
        return result
    record_names = names(root)
    planned = [path.replace("\\", "/").removeprefix("./").rstrip("/") for path in paths]
    status, pending = _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames", "--", ".",
                           *exclude_pathspecs(root))
    if status:
        raise ValueError("지금 브랜치에서 고친 파일을 읽지 못했습니다")
    uncommitted = {entry[3:] for entry in pending.split("\0") if entry} | set(planned)
    for work in works:
        work["overlap"] = sorted(path for path in work["theirs"] if not is_record(path, record_names) and (
            path in uncommitted or path in work["ours"] or any(path.startswith(folder + "/") for folder in planned)))
    # 함께 고치는 파일이 있는 브랜치가 먼저다. 그 안에서는 최근에 커밋된 순서가 그대로 남는다.
    works.sort(key=lambda work: not work["overlap"])
    gathering = max(works, key=lambda work: len(work["merged"]))
    if len(gathering["merged"]) > 1:
        result["note"] = (f"{gathering['ref']}에 다른 브랜치 {len(gathering['merged'])}개가 머지돼 있습니다. "
                          f"이 브랜치가 실제 기준 브랜치면 --base {gathering['branch']}로 다시 조회하세요")
    result["omitted"] = max(0, len(works) - limit)
    works = works[:limit]

    def candidates(work):
        slug = work["branch"].replace("/", "-")
        return [(f"{work['tip']}:{folder}/{slug}/state.md", f"{folder}/{slug}/state.md") for folder in (NAME, LEGACY)]

    texts = _blob_texts(root, [asked for work in works for asked, _ in candidates(work)])
    for work in works:
        record, fields = next(((path, state_header(texts[asked], _OVERVIEW_KEYS)) for asked, path in candidates(work)
                               if _ANY_PIPELINE.search(texts.get(asked, ""))), (None, {}))
        # 그 브랜치가 dev/에 기록을 두기 시작했으면, 내 쪽에 아직 dev/가 없어도 그 폴더를 기록으로 본다.
        folders = {*record_names, record.split("/", 1)[0]} if record else record_names
        result["works"].append({
            "branch": work["branch"], "ref": work["ref"], "record": record,
            **{key: fields.get(key) for key in _OVERVIEW_KEYS}, "author": work["author"], "updated": work["updated"],
            "on": work["on"], "merged": work["merged"],
            "files": sum(not is_record(path, folders) for path in work["changed"]), **few(work["overlap"])})
    return result


def overlapping(root, paths, base=None):
    """paths를 함께 고치고 있는 다른 원격 브랜치. 커밋할 때 알리는 용도다."""
    root = Path(root).resolve()
    record_names = names(root)
    mine = {path for path in paths if not is_record(path, record_names)}
    _, oid = base_ref(root, base) if mine else (None, None)
    if oid is None:
        return []
    return [{"ref": work["ref"], "author": work["author"], "updated": work["updated"], **few(mine & work["theirs"])}
            for work in _open_works(root, oid, RECENT_DAYS)["works"] if mine & work["theirs"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (("fold", "끝난 작업 폴더를 done/{작업}.md로 접는다. --apply가 없으면 대상만 보여 준다"),
                       ("closing", "지금 작업에서 마무리가 덜 된 기록(인계 요약·계획표 행·원장·결정)을 알려 준다"),
                       ("tidy-plan", "예전 형식의 작업 계획표를 지금 형식으로 정리한다. --apply가 없으면 바뀔 내용만 보여 준다"),
                       ("overview", "다른 브랜치에서 진행 중인 작업과, 내가 고치는 파일을 함께 고치는 브랜치를 알려 준다"),
                       ("setup", "dev/ 기록 폴더의 README와 공유 규칙을 갖춘다")):
        command = commands.add_parser(name, help=text)
        command.add_argument("--project-root", required=True, type=Path)
    for name in ("fold", "closing", "overview"):
        commands.choices[name].add_argument("--base", help="기준 브랜치 (기본: 지금 작업 기록의 base, 프로젝트 설정, 원격 기본 브랜치, develop, main, master 순)")
    commands.choices["fold"].add_argument("--apply", action="store_true", help="실제로 접고 폴더를 지운다")
    commands.choices["fold"].add_argument("--work", action="append", default=[],
                                          help="이 이름의 작업 폴더만 접는다. 여러 번 쓸 수 있다. 작업 기록이 없는 폴더는 이름을 적어야 접는다")
    commands.choices["tidy-plan"].add_argument("--apply", action="store_true", help="계획표와 보관 파일을 실제로 고친다")
    commands.choices["overview"].add_argument("--path", action="append", default=[],
                                              help="앞으로 고칠 파일이나 폴더(프로젝트 상대경로). 여러 번 쓸 수 있다")
    commands.choices["overview"].add_argument("--days", type=int, default=RECENT_DAYS,
                                              help=f"마지막 커밋이 이 날수 안인 브랜치만 본다 (기본 {RECENT_DAYS})")
    args = parser.parse_args()
    try:
        root = args.project_root.resolve(strict=True)
        if args.command == "fold":
            result = fold(root, args.base, args.apply, works=args.work)
        elif args.command == "closing":
            result = closing(root, args.base)
        elif args.command == "tidy-plan":
            result = tidy_plan(root, args.apply)
        elif args.command == "overview":
            result = overview(root, args.base, args.path, args.days)
        else:
            result = {"changed": setup(root)}
    except (OSError, ValueError) as error:
        result = {"error": str(error)}
    sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False) + "\n").encode("utf-8"))
    return 2 if "error" in result else 0


if __name__ == "__main__":
    raise SystemExit(main())
