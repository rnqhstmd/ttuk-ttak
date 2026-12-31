"""커밋 준비가 마무리에서 빠진 기록을 알려 주고, 이번 커밋이 만든 작업 계획표 오류에서 멈추는지."""
import json
import time
import unittest

from test_aux_delivery import INDEX
from test_records_overview import REMOTE, build, commit, point
from test_records_scripts import MARK, RecordsFixture

PASSED = ("pipeline: tdd\nstatus: in_progress\nverify-status: passed\nrun-id: run-1\ngoal: 한도 추가\n"
          "stop-at: verify\nbranch: feat/a\nwork-id: W07\n")
HANDOFF = "## 바꾼 것\n한도 검사\n\n## 확인한 것\n경계값 테스트\n\n## 확인하지 못한 것\n없음\n"
HEAD = "# 작업 계획\n\n| ID | 작업 | 의존 | 작업 위치 | 상태 |\n|---|---|---|---|---|\n"
PLAN = HEAD + "| W07 | 한도 추가 | - | feat/a | 진행 |\n| W08 | 등급별 한도 | W07 | - | 대기 |\n"


class ClosingNoticeTests(RecordsFixture):
    def setUp(self):
        super().setUp()
        self.own()
        self.write(self.root, "dev/plan.md", PLAN)
        self.commit()

    def closing(self):
        return {item["id"]: item["state"] for item in self.index("prepare").get("closing", [])}

    def test_prepare_lists_what_is_left_to_close_after_verification(self):
        self.write(self.root, "dev/feat-a/state.md", PASSED)
        # 결정을 context에 옮길지는 판단할 일이라 커밋 준비에서는 묻지 않는다.
        self.write(self.root, "dev/feat-a/decisions.md", "# 의사결정 기록\n\n## 2026-12-30 10:00 · 한도\n**→** 10만원\n")
        self.assertEqual(self.closing(), {"handoff": "missing", "plan-row": "open"})

    def test_prepare_says_nothing_about_closing_before_verification(self):
        self.write(self.root, "dev/feat-a/state.md", PASSED.replace("verify-status: passed", "verify-status: pending"))
        self.assertNotIn("closing", self.index("prepare"))

    def test_prepare_says_nothing_when_the_records_are_in_place(self):
        self.write(self.root, "dev/feat-a/state.md", PASSED)
        self.write(self.root, "dev/feat-a/handoff.md", HANDOFF)
        self.write(self.root, "dev/plan.md", PLAN.replace("| 진행 |", "| 완료 |"))
        self.assertNotIn("closing", self.index("prepare"))

    def test_cancelled_work_is_not_asked_to_close(self):
        self.write(self.root, "dev/feat-a/state.md", PASSED.replace("status: in_progress", "status: cancelled"))
        self.assertNotIn("closing", self.index("prepare"))


class FoldableRowsTests(RecordsFixture):
    def setUp(self):
        super().setUp()
        self.own()
        self.write(self.root, "dev/plan.md", PLAN.replace("| 진행 |", "| 완료 |"))
        self.commit()
        self.git(self.root, "branch", "develop")

    def test_prepare_tells_how_many_finished_rows_can_move_to_the_archive(self):
        self.write(self.root, "app.txt", "changed\n")
        self.assertEqual(self.index("prepare")["foldableRows"], 1)

    def test_rows_are_not_offered_while_the_plan_is_being_changed(self):
        self.write(self.root, "dev/plan.md", PLAN.replace("| 진행 |", "| 완료 |").replace("| 대기 |", "| 진행 |"))
        self.assertNotIn("foldableRows", self.index("prepare"))


class OverlapNoticeTests(RecordsFixture):
    def test_prepare_names_recent_branches_that_change_the_same_files(self):
        now, base = int(time.time()), "refs/heads/feat/a^0"
        build(self.root, "".join([
            point(REMOTE + "develop", base),
            commit(REMOTE + "feat/other", {"app.txt": "other\n", "other.txt": "x\n"}, base=base, author="김", when=now - 3600),
            commit(REMOTE + "feat/apart", {"apart.txt": "x\n"}, base=base, when=now),
            # 오래 멈춘 브랜치까지 알리면 커밋마다 같은 알림이 쌓인다.
            commit(REMOTE + "feat/stale", {"app.txt": "stale\n"}, base=base, when=now - 40 * 86400)]))
        self.write(self.root, "app.txt", "changed\n")
        self.assertEqual([(item["ref"], item["author"], item["overlap"], item["overlap-count"]) for item in self.index("prepare")["overlap"]],
                         [("origin/feat/other", "김", ["app.txt"], 1)])


class PlanFormatTests(RecordsFixture):
    def setUp(self):
        super().setUp()
        self.own()

    def staged(self):
        return self.git(self.root, "diff", "--cached", "--name-only").stdout.split()

    def refused(self):
        return self.helper(INDEX, {"action": "prepare", "cwd": str(self.root)}, success=False)

    def test_prepare_stops_when_this_commit_breaks_the_plan(self):
        self.write(self.root, "dev/plan.md", PLAN)
        self.commit()
        self.write(self.root, "dev/plan.md", PLAN + "| W08 | 같은 번호를 또 씀 | - | - | 대기 |\n")
        proc = self.refused()
        self.assertIn("ID 중복: W08", proc.stderr + proc.stdout)
        self.assertIn("작업 계획표", proc.stderr + proc.stdout)
        self.assertEqual(self.staged(), [])

    def test_new_plan_with_an_error_is_stopped(self):
        self.commit()
        self.write(self.root, "dev/plan.md", HEAD + "| W07 | 한도 추가 | W99 | - | 대기 |\n")
        proc = self.refused()
        self.assertIn("W99", proc.stderr + proc.stdout)

    def test_errors_that_were_already_there_are_only_told(self):
        broken = PLAN.replace("| 진행 |", "| 진행중 |")
        self.write(self.root, "dev/plan.md", broken)
        self.commit()
        self.write(self.root, "dev/plan.md", broken.replace("등급별 한도", "등급별 한도 적용"))
        result = self.index("prepare")
        self.assertIn("dev/plan.md", [row["path"] for row in result["files"]])
        self.assertEqual(len(result["planWarnings"]), 1)
        self.assertIn("W07", result["planWarnings"][0])

    def test_a_new_error_stops_even_when_old_errors_remain(self):
        broken = PLAN.replace("| 진행 |", "| 진행중 |")
        self.write(self.root, "dev/plan.md", broken)
        self.commit()
        self.write(self.root, "dev/plan.md", broken + "| W09 | 없는 작업에 의존 | W77 | - | 대기 |\n")
        proc = self.refused()
        self.assertIn("W77", proc.stderr + proc.stdout)
        self.assertNotIn("진행중", proc.stderr + proc.stdout)

    def test_plan_that_could_not_be_read_before_is_not_blamed_on_this_commit(self):
        old = PLAN.replace("| 의존 |", "| 선행 |")
        self.write(self.root, "dev/plan.md", old)
        self.commit()
        # 열 이름만 고쳤다. 남은 오류(상태 칸)는 이 커밋이 만든 것이 아니다.
        self.write(self.root, "dev/plan.md", PLAN.replace("| 진행 |", "| 진행중 |"))
        result = self.index("prepare")
        self.assertEqual(len(result["planWarnings"]), 1)

    def test_commit_that_leaves_the_plan_alone_does_not_read_it(self):
        self.write(self.root, "dev/plan.md", PLAN.replace("| 진행 |", "| 진행중 |"))
        self.commit()
        self.write(self.root, "app.txt", "changed\n")
        self.assertNotIn("planWarnings", self.index("prepare"))

    def test_clean_plan_change_passes_quietly(self):
        self.write(self.root, "dev/plan.md", PLAN)
        self.commit()
        self.write(self.root, "dev/plan.md", PLAN.replace("| 대기 |", "| 진행 |"))
        result = self.index("prepare")
        self.assertNotIn("planWarnings", result)
        self.assertNotIn("overlap", result)
        self.assertIn("dev/plan.md", [row["path"] for row in result["files"]])

    def test_rows_in_the_archive_count_as_known_works(self):
        self.write(self.root, "dev/plan.md", HEAD + "| W08 | 등급별 한도 | W07 | - | 대기 |\n")
        self.write(self.root, "dev/plan-archive.md", "# 끝난 작업\n\n" + HEAD.split("\n\n", 1)[1]
                   + "| W07 | 한도 추가 | - | feat/a | 완료 |\n")
        self.commit()
        self.write(self.root, "dev/plan.md", HEAD + "| W08 | 등급별 한도 | W07 | feat/b | 진행 |\n")
        self.assertNotIn("planWarnings", self.index("prepare"))

    def test_legacy_plan_is_checked_the_same_way(self):
        (self.root / "dev/README.md").unlink()
        self.write(self.root, ".dev/plan.md", PLAN)
        self.commit()
        self.write(self.root, ".dev/plan.md", PLAN + "| W08 | 같은 번호를 또 씀 | - | - | 대기 |\n")
        proc = self.refused()
        self.assertIn("ID 중복: W08", proc.stderr + proc.stdout)


class UpgradeTests(RecordsFixture):
    """4.x로 .dev/에 기록을 쌓은 프로젝트가 5.0으로 올린 뒤의 커밋. .gitignore에는 예전 버전이 넣은 .dev가 있다."""

    def setUp(self):
        super().setUp()
        self.write(self.root, ".gitignore", ".dev\n")

    def old_plan(self, text):
        self.write(self.root, ".dev/plan.md", text)
        self.git(self.root, "add", "-f", ".dev/plan.md")
        self.commit("4.x에서 쌓은 계획표")

    def paths(self, result):
        return {row["path"]: row["status"] for row in result["files"]}

    def test_first_commit_moves_an_old_plan_without_blaming_this_commit(self):
        self.old_plan(PLAN.replace("| 의존 |", "| 선행 |"))
        self.write(self.root, "dev/feat-a/state.md", "pipeline: tdd\nstatus: in_progress\nbranch: feat/a\n")
        result = self.index("prepare")
        self.assertEqual((self.paths(result)[".dev/plan.md"], self.paths(result)["dev/plan.md"]), ("D", "A"))
        self.assertEqual(len(result["planWarnings"]), 1)
        self.assertIn("의존", result["planWarnings"][0])

    def test_plan_made_again_in_the_old_folder_is_told(self):
        # 아직 4.x를 쓰는 팀원은 dev/plan.md를 보지 못하고 옛 자리에 계획표를 새로 만든다.
        self.write(self.root, "dev/README.md", MARK)
        self.write(self.root, "dev/plan.md", PLAN)
        self.commit("계획표를 옮긴 저장소")
        self.write(self.root, "app.txt", "changed\n")
        self.assertNotIn("planWarnings", self.index("prepare"))
        self.old_plan(HEAD + "| W09 | 4.x에서 적은 작업 | - | - | 대기 |\n")
        self.write(self.root, "app.txt", "changed again\n")
        result = self.index("prepare")
        self.assertEqual(len(result["planWarnings"]), 1)
        self.assertIn(".dev/plan.md", result["planWarnings"][0])
        report = json.loads(self.run_script(".claude/skills/context/scripts/plan.py", "--project-root", str(self.root)).stdout)
        self.assertIn(result["planWarnings"][0], report["warnings"])

    def test_an_error_added_while_the_plan_moves_is_still_stopped(self):
        self.old_plan(PLAN)
        self.write(self.root, "dev/feat-a/state.md", "pipeline: tdd\nstatus: in_progress\nbranch: feat/a\n")
        self.write(self.root, ".dev/plan.md", PLAN + "| W09 | 없는 작업에 의존 | W77 | - | 대기 |\n")
        proc = self.helper(INDEX, {"action": "prepare", "cwd": str(self.root)}, success=False)
        self.assertIn("W77", proc.stderr + proc.stdout)

    def test_archive_made_by_folding_or_tidying_is_committed_next_to_the_plan(self):
        finished = PLAN.replace("| 진행 |", "| 완료 |")
        for command, text in (("fold", finished), ("tidy-plan", finished.replace("| 의존 |", "| 선행 |"))):
            with self.subTest(command=command):
                self.old_plan(text)
                self.git(self.root, "branch", "-f", "develop")
                applied = self.run_script("scripts/records.py", command, "--project-root", str(self.root), "--apply")
                self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
                files = self.paths(self.index("prepare"))
                self.assertEqual((files["dev/plan.md"], files["dev/plan-archive.md"], files[".dev/plan.md"]), ("A", "A", "D"))
                self.git(self.root, "reset", "-q", "--hard")
                self.git(self.root, "clean", "-qfdx", "dev", ".dev")

    def test_folding_removes_run_leftovers_that_were_committed_before(self):
        # 4.x에서 커밋된 로그·증거·diff 사본. 새로 담지는 않지만, 지운 것은 커밋해야 저장소에서 사라진다.
        leftovers = [".dev/feat-old/evidence/run.log", ".dev/feat-old/reports/t1-diff.txt"]
        for path in (".dev/feat-old/state.md", *leftovers, ".dev/feat-now/evidence/run.log"):
            self.write(self.root, path, PASSED.replace("feat/a", "feat/old") if path.endswith("state.md") else "x\n")
        self.git(self.root, "add", "-f", ".dev")
        self.commit("4.x에서 커밋한 부산물")
        self.git(self.root, "branch", "-f", "develop")
        applied = self.run_script("scripts/records.py", "fold", "--project-root", str(self.root), "--apply",
                                  "--work", "feat-old")
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.write(self.root, ".dev/feat-now/evidence/run.log", "고친 로그\n")
        shown = {row["path"]: row["included"] for row in self.index("preview")["files"]}
        result = self.index("prepare")
        files = self.paths(result)
        for path in leftovers:
            self.assertEqual((files.get(path), shown.get(path)), ("D", True), path)
        self.assertEqual((files.get(".dev/feat-now/evidence/run.log"), shown[".dev/feat-now/evidence/run.log"]), (None, False))
        # 사용자가 빼라고 적은 경로는 삭제도 담지 않는다.
        self.index("restore", snapshot=result["snapshot"])
        self.assertNotIn(leftovers[0], self.paths(self.index("prepare", excludes=[leftovers[0]])))

    def test_new_record_of_a_legacy_work_that_git_ignores_is_told(self):
        self.write(self.root, ".dev/feat-a/state.md", PASSED)
        self.git(self.root, "add", "-f", ".dev/feat-a/state.md")
        self.commit("4.x에서 시작한 작업")
        self.write(self.root, ".dev/feat-a/handoff.md", HANDOFF)
        self.write(self.root, "app.txt", "changed\n")
        self.assertEqual(self.index("prepare")["recordsHidden"], [".dev/feat-a/handoff.md"])
        self.git(self.root, "add", "-f", ".dev/feat-a/handoff.md")
        result = self.index("prepare")
        self.assertNotIn("recordsHidden", result)
        self.assertIn(".dev/feat-a/handoff.md", self.paths(result))


if __name__ == "__main__":
    unittest.main()
