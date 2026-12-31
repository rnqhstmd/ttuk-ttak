"""협업 조회: 다른 브랜치에서 진행 중인 작업의 기록과, 내가 고치는 파일을 함께 고치는 브랜치를 알려 준다.

저장소 하나를 만들어 한 번 조회하고 시험마다 그 결과를 본다. 조회는 아무것도 바꾸지 않으므로 나눠 쓸 수 있다.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import records  # noqa: E402

MARK = records.MARKER + "\n# 작업 기록\n"
PLAN = "| ID | 작업 | 의존 | 작업 위치 | 상태 |\n|---|---|---|---|---|\n| W07 | 한도 화면 | - | - | %s |\n"
DEVELOP, MINE, REMOTE = "refs/heads/develop", "refs/heads/feat/mine", "refs/remotes/origin/"
START = int(time.time()) - 86400


def git(root, *args, data=None):
    return subprocess.run(["git", *args], cwd=root, input=data and data.encode("utf-8"), check=True, capture_output=True).stdout


def commit(ref, files, base=None, merges=(), author="나", when=START, mark=None):
    """fast-import에 넘길 커밋 하나. base가 없으면 그 ref에 이어 쓴다. 내용이 None인 파일은 지운다."""
    who = f"{author} <someone@example.invalid> {when} +0900"
    lines = [f"commit {ref}", *([f"mark :{mark}"] if mark else []), f"author {who}", f"committer {who}", "data 1", "x",
             *([f"from {base}"] if base else []), *(f"merge {name}" for name in merges)]
    for path, text in files.items():
        lines += [f"D {path}"] if text is None else [f"M 100644 inline {path}", f"data {len(text.encode('utf-8'))}", text]
    return "\n".join(lines) + "\n\n"


def point(ref, target):
    return f"reset {ref}\nfrom {target}\n\n"


def build(root, stream):
    """이력을 한 번에 넣는다. 커밋마다 명령을 부르지 않아 빠르고, 남의 브랜치를 받아 온(fetch) 뒤와 같은 상태가 된다."""
    git(root, "-c", "core.fsync=none", "-c", "fastimport.unpackLimit=1", "fast-import", "--quiet", "--done", data=stream + "done\n")


def repository(root, stream):
    root.mkdir()
    git(root, "init", "-q", "--template=", "-b", "develop")
    with open(root / ".git/config", "a", encoding="utf-8", newline="\n") as config:
        config.write("[user]\n\tname = 나\n\temail = me@example.invalid\n[core]\n\tautocrlf = false\n")
    build(root, stream)
    git(root, "checkout", "-q", "-f", "feat/mine")


def state(branch, goal, extra=""):
    return ("```yaml\npipeline: tdd\nstatus: in_progress\nverify-status: pending\ngoal: \"" + goal + "\"\nbranch: " + branch
            + "\nbase: develop\ncurrent-step: \"구현 중\"\n" + extra + "```\n")


def team(root):
    """develop에서 여러 브랜치가 갈라졌고, 그중 일부는 이미 들어갔고, 나는 feat/mine에서 한도를 고치고 있다."""
    def other(name, files, minute, base=":1", author="김", **options):
        return commit(REMOTE + name, files, base=base, author=author, when=START + minute * 60, **options)

    landed = {"src/flip.js": "new\n", "src/drift.js": "drift\n", "src/merged.js": "merged\n", "src/bare.js": "bare\n", "src/squashed.js": "들어간 뒤 더 고침\n",
              "src/folded.js": "folded\n", "src/base.js": "base\n", "dev/plan.md": PLAN % "완료",
              "dev/feat-squashed/state.md": state("feat/squashed", "스쿼시"), "dev/done/feat-folded.md": MARK}
    repository(root, "".join([
        commit(DEVELOP, {"src/limit.js": "limit\n", "src/report.js": "report\n", "src/view.js": "view\n", "src/flip.js": "old\n",
                         "dev/README.md": MARK, "dev/plan.md": PLAN % "대기"}, mark=1),
        other("feat/limit-ui", {"src/limit.js": "ui\n", "src/view.js": "ui\n",
                                "dev/feat-limit-ui/state.md": state("feat/limit-ui", "한도 화면", "work-id: W07\n")}, 50),
        other("feat/report", {"src/report.js": "new\n", "dev/plan.md": PLAN % "진행",
                              "dev/feat-report/state.md": state("feat/report", "보고서")}, 40),
        other("feat/stack-2", {"src/stack.js": "stack\n"}, 45, base=REMOTE + "feat/report"),
        other("feat/plain", {"src/view.js": "plain\n", "src/deep/한글 이름.js": "deep\n"}, 30, author="박"),
        other("feat/old", {"src/old.js": "old\n", ".dev/feat-old/state.md": state("feat/old", "옛 폴더 작업")}, 20),
        other("feat/claimed", {"dev/plan.md": PLAN % "진행"}, 15),
        other("feat/removes", {"src/limit.js": None}, 10),
        # 한 달 넘게 멈춘 브랜치
        other("feat/paused", {"src/limit.js": "paused\n"}, -60 * 24 * 40),
        # 기록 없이 스쿼시로 들어간 뒤 기준 브랜치에서 같은 파일을 더 고친 브랜치
        other("feat/drift", {"src/drift.js": "drift\n"}, 8),
        # 이미 들어간 브랜치: 머지, 기록 없이 스쿼시, 스쿼시 뒤 기준 브랜치에서 더 고침, 스쿼시 뒤 접힘
        other("feat/merged", {"src/merged.js": "merged\n"}, 5),
        other("feat/bare", {"src/bare.js": "bare\n"}, 4),
        other("feat/squashed", {"src/squashed.js": "squashed\n", "dev/plan.md": PLAN % "진행",
                                "dev/feat-squashed/state.md": state("feat/squashed", "스쿼시")}, 6),
        other("feat/folded", {"src/folded.js": "folded\n", "dev/feat-folded/state.md": state("feat/folded", "접힘")}, 7),
        # develop에는 아직 없지만 main에 들어간 브랜치
        other("feat/hotfix", {"src/hotfix.js": "hotfix\n"}, 9),
        commit(REMOTE + "main", {"src/hotfix.js": "hotfix\n"}, base=":1", merges=[REMOTE + "feat/hotfix"], when=START + 600),
        # 기준 브랜치와 이력이 다른 브랜치
        commit(REMOTE + "gh-pages", {"index.html": "<html>\n"}, when=START + 480),
        commit(DEVELOP, landed, merges=[REMOTE + "feat/merged"], when=START + 3600),
        # 기준 브랜치를 자기 쪽으로 합친 브랜치
        other("feat/synced", {"src/synced.js": "synced\n"}, 61),
        other("feat/synced", landed, 62, base=None, merges=[DEVELOP]),
        # 기준 브랜치의 예전 내용으로 되돌리는 브랜치. 그 내용이 예전에 있었다고 이미 들어간 것은 아니다
        other("feat/flip-back", {"src/flip.js": "old\n"}, 61, base=DEVELOP),
        commit(DEVELOP, {"src/drift.js": "drift 뒤에 고침\n"}, when=START + 3800),
        commit(MINE, {"src/limit.js": "mine\n", "dev/plan.md": PLAN % "진행"}, base=DEVELOP, when=START + 4200),
        commit("refs/heads/feat/local", {"src/local.js": "local\n"}, base=DEVELOP),
        point(REMOTE + "develop", DEVELOP), point(REMOTE + "feat/mine", MINE)]))
    (root / ".git/refs/remotes/origin/HEAD").write_text("ref: refs/remotes/origin/develop\n", encoding="utf-8", newline="\n")


class SharedRepository(unittest.TestCase):
    @classmethod
    def repository_root(cls):
        temporary = tempfile.TemporaryDirectory(prefix="ttuk 협업 조회 ")
        cls.addClassCleanup(temporary.cleanup)
        return Path(temporary.name).resolve() / "저장소"


@unittest.skipUnless(shutil.which("git"), "Git 필요")
class OverviewTests(SharedRepository):
    @classmethod
    def setUpClass(cls):
        cls.root = cls.repository_root()
        team(cls.root)
        cls.result = records.overview(cls.root)
        cls.works = {item["branch"]: item for item in cls.result["works"]}

    def test_branches_that_touch_my_files_come_first_and_then_the_most_recent(self):
        self.assertEqual(list(self.works), ["feat/limit-ui", "feat/removes", "feat/synced", "feat/flip-back", "feat/stack-2",
                                            "feat/report", "feat/plain", "feat/old", "feat/claimed"])

    def test_landed_branches_my_branch_and_local_branches_are_left_out(self):
        for name in ("feat/merged", "feat/hotfix", "feat/bare", "feat/drift", "feat/squashed", "feat/folded", "feat/mine", "feat/local",
                     "develop", "main"):
            self.assertNotIn(name, self.works)

    def test_work_is_read_from_the_record_on_its_branch(self):
        work = self.works["feat/limit-ui"]
        self.assertEqual({key: work[key] for key in ("ref", "record", "goal", "status", "work-id", "current-step", "author")},
                         {"ref": "origin/feat/limit-ui", "record": "dev/feat-limit-ui/state.md", "goal": "한도 화면",
                          "status": "in_progress", "work-id": "W07", "current-step": "구현 중", "author": "김"})
        self.assertRegex(work["updated"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$")

    def test_files_changed_or_removed_on_both_sides_are_named(self):
        self.assertEqual(self.works["feat/limit-ui"]["overlap"], ["src/limit.js"])
        self.assertEqual(self.works["feat/removes"]["overlap"], ["src/limit.js"])

    def test_records_are_not_counted_as_changed_or_overlapping_files(self):
        # 나와 feat/report가 모두 계획표를 고쳤지만 계획표는 원래 함께 고치는 파일이다.
        self.assertEqual([self.works["feat/report"]["files"], self.works["feat/report"]["overlap"]], [1, []])

    def test_branch_without_a_record_still_shows_who_and_how_much(self):
        work = self.works["feat/plain"]
        self.assertEqual([work["record"], work["goal"], work["author"], work["files"]], [None, None, "박", 2])

    def test_record_in_the_legacy_folder_is_read(self):
        work = self.works["feat/old"]
        self.assertEqual([work["goal"], work["record"], work["files"]], ["옛 폴더 작업", ".dev/feat-old/state.md", 1])

    def test_branch_that_only_claimed_a_work_is_listed(self):
        self.assertEqual(self.works["feat/claimed"]["files"], 0)

    def test_stacked_branch_shows_only_its_own_files_and_what_it_stands_on(self):
        self.assertEqual([self.works["feat/stack-2"]["files"], self.works["feat/stack-2"]["on"]], [1, "origin/feat/report"])
        self.assertIsNone(self.works["feat/report"]["on"])

    def test_files_that_came_from_the_base_are_not_the_work_of_a_branch(self):
        self.assertEqual(self.works["feat/synced"]["files"], 1)

    def test_branch_with_an_unrelated_history_is_reported_not_hidden(self):
        self.assertEqual([item["ref"] for item in self.result["skipped"]], ["origin/gh-pages"])

    def test_result_names_the_base_and_my_branch(self):
        self.assertEqual([self.result["base"], self.result["branch"], self.result["fetched"], self.result["omitted"]],
                         ["develop", "feat/mine", None, 0])

    def test_branches_that_stopped_long_ago_are_only_counted(self):
        self.assertNotIn("feat/paused", self.works)
        self.assertEqual([self.result["days"], self.result["stale"]], [30, 1])

    def test_files_and_folders_i_plan_to_change_count_as_mine(self):
        proc = subprocess.run([sys.executable, str(ROOT / "scripts/records.py"), "overview", "--project-root", str(self.root),
                               "--path", "./src/report.js", "--path", "src\\deep\\"], capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        overlap = {item["branch"]: item["overlap"] for item in json.loads(proc.stdout.decode("utf-8"))["works"] if item["overlap"]}
        self.assertEqual(overlap, {"feat/limit-ui": ["src/limit.js"], "feat/removes": ["src/limit.js"],
                                   "feat/report": ["src/report.js"], "feat/plain": ["src/deep/한글 이름.js"]})

    def test_older_branches_are_shown_on_request_and_long_lists_are_cut(self):
        result = records.overview(self.root, days=60, limit=3)
        self.assertEqual([[item["branch"] for item in result["works"]], result["omitted"], result["stale"]],
                         [["feat/limit-ui", "feat/removes", "feat/paused"], 7, 0])

    def test_long_file_lists_are_cut_and_counted(self):
        self.assertEqual(records.few(["b", "a", "c"]), {"overlap": ["a", "b", "c"], "overlap-count": 3})
        many = [f"f{number:02}" for number in range(records.OVERLAP_SHOWN + 5)]
        self.assertEqual(records.few(many), {"overlap": many[:records.OVERLAP_SHOWN], "overlap-count": records.OVERLAP_SHOWN + 5})
        self.assertEqual(self.works["feat/limit-ui"]["overlap-count"], 1)

    def test_unknown_base_is_told(self):
        self.assertIn("기준 브랜치", records.overview(self.root, base="no-such-branch")["note"])


@unittest.skipUnless(shutil.which("git"), "Git 필요")
class IntegrationBranchTests(SharedRepository):
    """팀이 main이 아닌 next에 머지하는 저장소. 나는 next에서 갈라졌고, 누군가 내 브랜치 위에 쌓았다."""

    @classmethod
    def setUpClass(cls):
        cls.root = cls.repository_root()
        first, second, after = {"src/a.js": "first\n"}, {"src/b.js": "second\n"}, START + 60
        repository(cls.root, "".join([
            commit("refs/heads/main", {"src/a.js": "a\n", "src/b.js": "b\n", "dev/README.md": MARK}),
            commit(REMOTE + "feat/first", first, base="refs/heads/main", when=after),
            commit(REMOTE + "next", first, base="refs/heads/main", merges=[REMOTE + "feat/first"], when=after + 60),
            commit(REMOTE + "feat/second", second, base=REMOTE + "next", when=after + 120),
            commit(REMOTE + "next", second, merges=[REMOTE + "feat/second"], when=after + 180),
            commit(MINE, {"src/a.js": "mine\n"}, base=REMOTE + "next", when=after + 240),
            commit(REMOTE + "feat/upon-mine", {"src/up.js": "up\n"}, base=MINE, when=after + 300),
            # 내가 갈라져 나온 뒤 next에서 같은 파일이 또 바뀌었다
            commit(REMOTE + "next", {"src/a.js": "later\n"}, when=after + 360),
            point(REMOTE + "main", "refs/heads/main"), point(REMOTE + "feat/mine", MINE)]))
        cls.guessed = {item["branch"]: item for item in cls.result_of(base="main")["works"]}

    @classmethod
    def result_of(cls, **options):
        return records.overview(cls.root, **options)

    def test_branches_merged_into_another_branch_are_grouped_under_it(self):
        self.assertEqual(sorted(self.guessed), ["feat/upon-mine", "next"])
        self.assertEqual(sorted(self.guessed["next"]["merged"]), ["origin/feat/first", "origin/feat/second"])

    def test_branch_that_gathered_others_is_suggested_as_the_base(self):
        self.assertIn("--base next", self.result_of(base="main")["note"])

    def test_only_what_changed_after_we_parted_overlaps(self):
        # feat/first가 고친 src/a.js는 이미 내 브랜치에 있다. 겹치는 것은 그 뒤 next에서 바뀐 것뿐이다.
        self.assertEqual(self.guessed["next"]["overlap"], ["src/a.js"])

    def test_branch_built_on_mine_does_not_overlap_with_me(self):
        work = self.guessed["feat/upon-mine"]
        self.assertEqual([work["on"], work["files"], work["overlap"]], ["origin/feat/mine", 1, []])

    def test_base_written_in_my_record_is_used(self):
        folder = self.root / "dev/feat-mine"
        folder.mkdir()
        self.addCleanup(shutil.rmtree, folder)
        (folder / "state.md").write_text(state("feat/mine", "내 작업").replace("base: develop", "base: next"), encoding="utf-8")
        result = self.result_of()
        self.assertEqual([result["base"], [item["branch"] for item in result["works"]]], ["next", ["feat/upon-mine"]])


@unittest.skipUnless(shutil.which("git"), "Git 필요")
class WorkingTreeTests(SharedRepository):
    """커밋하지 않은 변경이 있고, 기록 폴더는 다른 사람의 브랜치에만 있는 저장소."""

    @classmethod
    def setUpClass(cls):
        cls.root = cls.repository_root()
        repository(cls.root, "".join([
            commit(DEVELOP, {"src/report.js": "report\n", "src/view.js": "view\n"}, mark=1),
            commit(REMOTE + "feat/report", {"src/report.js": "new\n", "src/new.js": "new\n", "src/view.js": "new\n",
                                            "dev/README.md": MARK, "dev/feat-report/state.md": state("feat/report", "보고서")},
                   base=":1"),
            point(REMOTE + "develop", DEVELOP), point(MINE, DEVELOP)]))
        (cls.root / "src/report.js").write_text("고치는 중\n", encoding="utf-8")
        (cls.root / "src/new.js").write_text("새 파일\n", encoding="utf-8")
        git(cls.root, "fetch", "-q", ".", "develop")
        cls.result = records.overview(cls.root)

    def test_uncommitted_and_new_files_count_as_mine(self):
        self.assertEqual(self.result["works"][0]["overlap"], ["src/new.js", "src/report.js"])

    def test_record_folder_that_only_the_other_branch_has_is_not_code(self):
        self.assertEqual([self.result["works"][0]["goal"], self.result["works"][0]["files"]], ["보고서", 3])

    def test_time_of_the_last_fetch_is_told(self):
        self.assertRegex(self.result["fetched"], r"^\d{4}-\d{2}-\d{2}T")

    def test_repository_without_remote_branches_has_nothing_to_show(self):
        copy = self.root.with_name("원격 없음")
        shutil.copytree(self.root, copy)
        shutil.rmtree(copy / ".git/refs/remotes")
        # 받아 오다 실패하면 git이 빈 FETCH_HEAD를 남긴다. 그 시각을 받아 온 시각으로 말하지 않는다.
        (copy / ".git/FETCH_HEAD").write_text("", encoding="utf-8")
        result = records.overview(copy)
        self.assertEqual([result["base"], result["works"], result["fetched"]], ["develop", [], None])


@unittest.skipUnless(shutil.which("git"), "Git 필요")
class RemovedRunnerRecordTests(SharedRepository):
    def test_records_left_by_removed_runners_still_tell_what_the_branch_is_for(self):
        # 없앤 실행기의 기록은 이어서 실행하지 않지만, 누가 무엇을 하는지 알리는 데는 쓴다.
        def record(name, folder):
            text = state("feat/" + name, name + " 작업").replace("pipeline: tdd", "pipeline: " + name)
            return commit(REMOTE + "feat/" + name, {f"src/{name}.js": "x\n", f"{folder}/feat-{name}/state.md": text}, base=":1")

        root = self.repository_root()
        repository(root, "".join([commit(DEVELOP, {"src/a.js": "a\n"}, mark=1), record("ralph", ".dev"), record("dev", ".dev"),
                                  record("deploy", "dev"), point(REMOTE + "develop", DEVELOP), point(MINE, DEVELOP)]))
        self.assertEqual({item["branch"]: [item["record"], item["goal"]] for item in records.overview(root)["works"]},
                         {"feat/ralph": [".dev/feat-ralph/state.md", "ralph 작업"], "feat/dev": [".dev/feat-dev/state.md", "dev 작업"],
                          "feat/deploy": [None, None]})


if __name__ == "__main__":
    unittest.main()
