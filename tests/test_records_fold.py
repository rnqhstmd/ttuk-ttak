"""끝난 작업 폴더를 done/{작업}.md 한 파일로 접는다. 기준 브랜치에 들어간 작업만, 진행 중인 작업은 건드리지 않는다."""
import json
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import records  # noqa: E402

MARK = records.MARKER + "\n# 작업 기록\n"


def state(branch, status="completed", goal="한도 추가", extra=""):
    return ("```yaml\npipeline: tdd\nstatus: " + status + "\nverify-status: passed\ngoal: \"" + goal + "\"\n"
            "branch: " + branch + "\nwork-id: W07\n```\n\n## 계획\n- 한도 검사를 넣는다\n" + extra)


@unittest.skipUnless(shutil.which("git"), "Git 필요")
class FoldCase(unittest.TestCase):
    """develop에 feat/done이 머지된 저장소. 지금은 develop에서 갈라진 feat/now에 있다."""

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory(prefix="ttuk 접기 ")
        self.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name).resolve() / "저장소"
        self.root.mkdir()
        self.git("init", "-q", "-b", "develop")
        self.git("config", "user.name", "Ttuk Ttak fixture")
        self.git("config", "user.email", "ttuk@example.invalid")
        self.git("config", "core.autocrlf", "false")
        self.write("app.txt", "first\n")
        self.write("dev/README.md", MARK)
        self.commit("기초")
        self.finished("feat/done", folder="dev")
        self.git("switch", "-q", "-c", "feat/now")
        self.write("dev/feat-now/state.md", state("feat/now", status="in_progress"))
        self.commit("진행 중인 작업")

    def git(self, *args, check=True):
        return subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=self.root, check=check,
                              capture_output=True, encoding="utf-8")

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        return path

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def finished(self, branch, folder="dev", handoff=True, merge=True):
        """branch에서 작업 기록을 남기고(merge면 develop에 머지하고) develop으로 돌아온다."""
        slug = branch.replace("/", "-")
        self.git("switch", "-q", "-c", branch, "develop")
        self.write(f"{folder}/{slug}/state.md", state(branch))
        self.write(f"{folder}/{slug}/decisions.md", "# 결정 기록\n\n## 2026-12-29 10:00 · 한도\n**→** 10만원\n")
        if handoff:
            self.write(f"{folder}/{slug}/handoff.md", "## 바꾼 것\n한도 검사를 넣었다.\n\n## 확인한 것\n경계값 테스트 통과\n")
        self.write("app.txt", f"{branch}\n")
        self.commit(f"{branch} 작업")
        self.git("switch", "-q", "develop")
        if merge:
            self.git("merge", "-q", "--no-ff", "-m", f"{branch} 머지", branch)
            self.git("branch", "-q", "-d", branch)

    def works(self, result, key="candidates"):
        return [item["work"] for item in result[key]]


class CandidateTests(FoldCase):
    def test_a_merged_work_is_a_candidate_and_the_current_work_is_not(self):
        result = records.fold(self.root, base="develop")
        self.assertEqual(self.works(result), ["feat-done"])
        self.assertEqual(result["candidates"][0]["done"], "dev/done/feat-done.md")
        self.assertEqual(result["folded"], [])
        self.assertTrue((self.root / "dev/feat-done/state.md").is_file())

    def test_a_work_that_is_not_in_the_base_branch_is_left_alone(self):
        self.git("switch", "-q", "develop")
        self.finished("feat/stacked", merge=False)
        self.git("switch", "-q", "feat/now")
        self.git("merge", "-q", "-m", "쌓은 브랜치", "feat/stacked")
        self.assertEqual(self.works(records.fold(self.root, base="develop")), ["feat-done"])

    def test_a_work_whose_branch_still_has_unmerged_commits_is_skipped(self):
        self.git("switch", "-q", "-c", "feat/done", "develop")
        self.write("app.txt", "후속 수정\n")
        self.commit("머지 뒤 이어서 작업")
        self.git("switch", "-q", "feat/now")
        result = records.fold(self.root, base="develop")
        self.assertEqual(self.works(result), [])
        self.assertEqual(self.works(result, "skipped"), ["feat-done"])
        self.assertIn("머지되지 않은", result["skipped"][0]["reason"])

    def test_a_work_with_uncommitted_record_changes_is_skipped(self):
        self.write("dev/feat-done/state.md", state("feat/done") + "\n손으로 고친 줄\n")
        result = records.fold(self.root, base="develop")
        self.assertEqual(self.works(result, "skipped"), ["feat-done"])
        self.assertIn("커밋하지 않은", result["skipped"][0]["reason"])

    def test_a_work_changed_on_this_branch_after_the_base_is_skipped(self):
        self.write("dev/feat-done/decisions.md", "# 결정 기록\n\n이 브랜치에서 고친 결정\n")
        self.commit("끝난 작업의 기록을 이 브랜치에서 고침")
        result = records.fold(self.root, base="develop")
        self.assertEqual(self.works(result, "skipped"), ["feat-done"])
        self.assertIn("기준 브랜치", result["skipped"][0]["reason"])

    def test_a_folder_that_holds_a_git_worktree_is_never_removed(self):
        (self.root / "dev/feat-done/.git").write_text("gitdir: elsewhere\n", encoding="utf-8")
        result = records.fold(self.root, base="develop", apply=True)
        self.assertEqual(self.works(result, "skipped"), ["feat-done"])
        self.assertTrue((self.root / "dev/feat-done/state.md").is_file())

    def test_base_branch_comes_from_the_project_config_when_not_given(self):
        self.git("branch", "main", "feat/now")
        self.write(".claude/config.json", json.dumps({"conventions": {"baseBranch": "develop"}}))
        result = records.fold(self.root)
        self.assertEqual((result["base"], self.works(result)), ("develop", ["feat-done"]))

    def test_counting_candidates_can_skip_measuring_local_files(self):
        candidate = records.fold(self.root, base="develop", measure=False)["candidates"][0]
        self.assertNotIn("local-files", candidate)
        self.assertEqual(candidate["tracked"], 3)

    def test_unknown_base_branch_folds_nothing(self):
        result = records.fold(self.root, base="release")
        self.assertIsNone(result["base"])
        self.assertEqual(result["candidates"], [])
        self.assertIn("release", result["note"])

    def test_base_branch_may_be_written_with_the_remote_name(self):
        self.git("update-ref", "refs/remotes/origin/develop", "develop")
        for name in ("origin/develop", "refs/remotes/origin/develop", "refs/heads/develop"):
            result = records.fold(self.root, base=name)
            self.assertEqual((result["base"], self.works(result)), ("develop", ["feat-done"]), name)

    def test_folder_without_records_is_folded_only_when_named(self):
        self.git("switch", "-q", "develop")
        self.write(".dev/tools/README.md", "# 도구\n")
        self.write(".dev/tools/run.sh", "echo\n")
        self.commit("기록이 아닌 폴더")
        self.git("switch", "-q", "feat/now")
        self.git("merge", "-q", "-m", "기준 합치기", "develop")
        result = records.fold(self.root, base="develop")
        self.assertEqual(self.works(result), ["feat-done"])
        self.assertEqual(self.works(result, "skipped"), ["tools"])
        self.assertIn("작업 기록", result["skipped"][0]["reason"])
        result = records.fold(self.root, base="develop", apply=True, works=["tools", "없는-폴더", "feat-now"])
        self.assertEqual(result["folded"], ["dev/done/tools.md"])
        self.assertEqual(sorted(self.works(result, "skipped")), ["feat-now", "없는-폴더"])
        self.assertTrue((self.root / "dev/feat-done/state.md").is_file())
        done = (self.root / "dev/done/tools.md").read_text(encoding="utf-8")
        self.assertIn("인계 요약도 작업 기록(state.md)도 없이", done)
        self.assertIn('git log --all --stat -- ".dev/tools"', done)
        self.assertIn("- README.md\n- 그 밖의 파일 1개", done)

    def test_recent_branch_without_a_finished_record_is_left_alone(self):
        for status, folded in (("in_progress", []), ("completed", ["feat-live"])):
            with self.subTest(status=status):
                self.git("switch", "-q", "develop")
                self.write("dev/feat-live/state.md", state("feat/live", status=status))
                self.commit(f"아직 쓰는 브랜치 {status}")
                self.git("branch", "-f", "feat/live", "develop")
                self.git("switch", "-q", "feat/now")
                self.git("merge", "-q", "-m", "기준 합치기", "develop")
                result = records.fold(self.root, base="develop")
                self.assertEqual([work for work in self.works(result) if work != "feat-done"], folded)
        self.git("switch", "-q", "develop")
        self.write("dev/feat-live/state.md", state("feat/live", status="in_progress"))
        self.commit("다시 진행")
        self.git("branch", "-f", "feat/live", "develop")
        self.git("switch", "-q", "feat/now")
        self.git("merge", "-q", "-m", "기준 합치기", "develop")
        self.assertEqual(self.works(records.fold(self.root, base="develop", works=["feat-live"])), ["feat-live"])
        # 30일 넘게 커밋이 없는 브랜치는 멈춘 작업으로 보고 접는다.
        with mock.patch.object(records.time, "time", return_value=time.time() + 40 * 86400):
            self.assertIn("feat-live", self.works(records.fold(self.root, base="develop")))


class ApplyTests(FoldCase):
    def test_apply_writes_one_file_and_removes_the_folder_with_local_leftovers(self):
        self.write("dev/feat-done/reports/review.md", "이 PC에만 있던 보고")
        self.write("dev/feat-done/capture/a.txt", "x" * 100)
        result = records.fold(self.root, base="develop", apply=True)
        self.assertEqual(result["folded"], ["dev/done/feat-done.md"])
        self.assertEqual(result["candidates"][0]["local-files"], 2)
        self.assertFalse((self.root / "dev/feat-done").exists())
        done = (self.root / "dev/done/feat-done.md").read_text(encoding="utf-8")
        self.assertTrue(done.startswith(records.MARKER))
        for text in ("feat/done", "W07", "한도 추가", "한도 검사를 넣었다.", "경계값 테스트 통과", "**→** 10만원"):
            self.assertIn(text, done)
        self.assertNotIn("이 PC에만 있던 보고", done)
        # 진행 중인 작업과 코드는 그대로다.
        self.assertTrue((self.root / "dev/feat-now/state.md").is_file())
        self.assertEqual(self.git("status", "--porcelain", "--", "app.txt").stdout, "")

    def test_folding_is_deterministic_so_two_people_produce_the_same_file(self):
        first = records.done_text("feat-done", state("feat/done"), "인계", "결정")
        self.assertEqual(first, records.done_text("feat-done", state("feat/done"), "인계", "결정"))
        records.fold(self.root, base="develop", apply=True)
        once = (self.root / "dev/done/feat-done.md").read_bytes()
        self.git("checkout", "-q", "--", "dev/feat-done")
        (self.root / "dev/done/feat-done.md").unlink()
        records.fold(self.root, base="develop", apply=True)
        self.assertEqual((self.root / "dev/done/feat-done.md").read_bytes(), once)

    def test_a_work_without_a_handoff_keeps_its_state_body(self):
        self.git("switch", "-q", "develop")
        self.finished("feat/old", handoff=False)
        self.git("switch", "-q", "feat/now")
        self.git("merge", "-q", "-m", "기준 합치기", "develop")
        records.fold(self.root, base="develop", apply=True)
        done = (self.root / "dev/done/feat-old.md").read_text(encoding="utf-8")
        self.assertIn("인계 요약 없이 끝난 작업", done)
        self.assertIn("한도 검사를 넣는다", done)

    def test_a_legacy_work_is_folded_into_the_new_folder(self):
        self.git("switch", "-q", "develop")
        self.finished("feat/legacy", folder=".dev")
        self.git("switch", "-q", "feat/now")
        self.git("merge", "-q", "-m", "기준 합치기", "develop")
        result = records.fold(self.root, base="develop", apply=True)
        self.assertIn("dev/done/feat-legacy.md", result["folded"])
        self.assertFalse((self.root / ".dev/feat-legacy").exists())
        self.assertFalse((self.root / ".dev").exists())

    def test_done_record_names_the_committed_documents_it_replaced(self):
        self.git("switch", "-q", "develop")
        self.finished("feat/docs", handoff=False)
        self.write("dev/feat-docs/design.md", "# 설계\n")
        self.write("dev/feat-docs/reports/t1.md", "보고\n")
        self.commit("예전 방식의 문서")
        self.git("switch", "-q", "feat/now")
        self.git("merge", "-q", "-m", "기준 합치기", "develop")
        # 내 컴퓨터에만 있는 파일은 적지 않는다. 사람마다 결과가 달라지면 두 사람이 접을 때 충돌한다.
        self.write("dev/feat-docs/local.md", "나만 가진 메모\n")
        records.fold(self.root, base="develop", apply=True)
        done = (self.root / "dev/done/feat-docs.md").read_text(encoding="utf-8")
        self.assertIn("## 함께 지운 파일", done)
        self.assertIn("- design.md\n- 그 밖의 파일 1개", done)
        self.assertNotIn("local.md", done)

    def test_two_folders_with_the_same_name_do_not_overwrite_each_other(self):
        self.git("switch", "-q", "develop")
        self.write(".dev/feat-done/state.md", state("feat/done", goal="옛 폴더의 기록"))
        self.commit("같은 이름의 옛 기록")
        self.git("switch", "-q", "feat/now")
        self.git("merge", "-q", "-m", "기준 합치기", "develop")
        result = records.fold(self.root, base="develop", apply=True)
        self.assertEqual(result["folded"], ["dev/done/feat-done.md"])
        self.assertIn("같은 이름", result["skipped"][0]["reason"])
        self.assertTrue((self.root / ".dev/feat-done/state.md").is_file())

    def test_an_existing_done_record_is_not_overwritten(self):
        self.write("dev/done/feat-done.md", MARK + "먼저 접힌 기록\n")
        self.commit("이미 접힌 기록")
        result = records.fold(self.root, base="develop", apply=True)
        self.assertEqual(result["folded"], [])
        self.assertEqual(self.works(result, "skipped"), ["feat-done"])
        self.assertIn("먼저 접힌 기록", (self.root / "dev/done/feat-done.md").read_text(encoding="utf-8"))

    def test_command_line_prints_the_same_result_as_json(self):
        proc = subprocess.run([sys.executable, str(ROOT / "scripts/records.py"), "fold", "--project-root",
                               str(self.root), "--base", "develop"], capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual([item["work"] for item in json.loads(proc.stdout)["candidates"]], ["feat-done"])


PLAN = """# 작업 계획

| ID | 작업 | 의존 | 담당 | 작업 위치 | 상태 |
|---|---|---|---|---|---|
| W07 | 한도 추가 | - | 홍길동 | feat/done | 완료 |
| W08 | 한도 알림 | W07 | - | - | 대기 |
| W09 | 옛 배치 | - | - | - | 폐기 |

## 의존 근거
- W08 → W07: 알림이 한도 판정을 쓴다
"""


class PlanArchiveTests(FoldCase):
    def setUp(self):
        super().setUp()
        self.git("switch", "-q", "develop")
        self.write("dev/plan.md", PLAN)
        self.commit("작업 계획")
        self.git("switch", "-q", "feat/now")
        self.git("merge", "-q", "-m", "기준 합치기", "develop")

    def plan_ids(self, name):
        text = (self.root / "dev" / name).read_text(encoding="utf-8")
        return [line.split("|")[1].strip() for line in text.splitlines() if line.startswith("| W")]

    def test_listing_shows_the_rows_without_changing_files(self):
        result = records.fold(self.root, base="develop")
        self.assertEqual(result["plan-rows"], ["W07", "W09"])
        self.assertEqual(self.plan_ids("plan.md"), ["W07", "W08", "W09"])
        self.assertFalse((self.root / "dev/plan-archive.md").exists())

    def test_apply_moves_finished_and_discarded_rows_to_the_archive(self):
        result = records.fold(self.root, base="develop", apply=True)
        self.assertEqual(result["archived-rows"], ["W07", "W09"])
        self.assertEqual(self.plan_ids("plan.md"), ["W08"])
        self.assertEqual(self.plan_ids("plan-archive.md"), ["W07", "W09"])
        plan_text = (self.root / "dev/plan.md").read_text(encoding="utf-8")
        self.assertIn("## 의존 근거", plan_text)
        archive = (self.root / "dev/plan-archive.md").read_text(encoding="utf-8")
        self.assertIn("| ID | 작업 | 의존 | 담당 | 작업 위치 | 상태 |", archive)
        self.assertIn("| W07 | 한도 추가 | - | 홍길동 | feat/done | 완료 |", archive)
        # 옮긴 뒤에도 선행 확인은 두 파일을 합쳐서 통과한다.
        proc = subprocess.run([sys.executable, str(ROOT / ".claude/skills/context/scripts/plan.py"),
                               "--project-root", str(self.root)], capture_output=True, encoding="utf-8")
        report = json.loads(proc.stdout)
        self.assertEqual((report["errors"], report["ready"]), ([], ["W08"]), proc.stdout)

    def test_folding_again_appends_to_the_existing_archive(self):
        records.fold(self.root, base="develop", apply=True)
        self.commit("접기")
        self.git("switch", "-q", "develop")
        self.git("merge", "-q", "-m", "접은 것 합치기", "feat/now")
        self.write("dev/plan.md", (self.root / "dev/plan.md").read_text(encoding="utf-8").replace(
            "| W08 | 한도 알림 | W07 | - | - | 대기 |", "| W08 | 한도 알림 | W07 | 김철수 | feat/alarm | 완료 |"))
        self.commit("W08 완료")
        self.git("switch", "-q", "feat/now")
        self.git("merge", "-q", "-m", "기준 합치기", "develop")
        result = records.fold(self.root, base="develop", apply=True)
        self.assertEqual(result["archived-rows"], ["W08"])
        self.assertEqual(self.plan_ids("plan-archive.md"), ["W07", "W09", "W08"])
        self.assertEqual(self.plan_ids("plan.md"), [])

    def test_rows_of_every_work_table_move_to_the_archive(self):
        self.git("switch", "-q", "develop")
        self.write("dev/plan.md", PLAN + "\n## 2단계\n\n| ID | 작업 | 의존 | 작업 위치 | 상태 | 비고 |\n|---|---|---|---|---|---|\n"
                                         "| W10 | 정산 | - | feat/x | 완료 | PR #9 |\n| W11 | 마감 | W10 | - | 대기 | |\n")
        self.commit("단계별 표")
        self.git("switch", "-q", "feat/now")
        self.git("merge", "-q", "-m", "기준 합치기", "develop")
        result = records.fold(self.root, base="develop", apply=True)
        self.assertEqual(result["archived-rows"], ["W07", "W09", "W10"])
        self.assertEqual(self.plan_ids("plan.md"), ["W08", "W11"])
        self.assertEqual(self.plan_ids("plan-archive.md"), ["W07", "W09", "W10"])
        self.assertIn("PR #9", (self.root / "dev/plan-archive.md").read_text(encoding="utf-8"))

    def test_rows_finished_only_on_this_branch_stay_in_the_plan(self):
        self.write("dev/plan.md", PLAN.replace("| W08 | 한도 알림 | W07 | - | - | 대기 |",
                                                "| W08 | 한도 알림 | W07 | 나 | feat/now | 완료 |"))
        self.commit("이 브랜치에서 끝낸 작업")
        result = records.fold(self.root, base="develop", apply=True)
        self.assertEqual(result["archived-rows"], ["W07", "W09"])
        self.assertEqual(self.plan_ids("plan.md"), ["W08"])

    def test_plan_with_uncommitted_changes_is_left_alone(self):
        self.write("dev/plan.md", PLAN + "\n손으로 고치는 중\n")
        result = records.fold(self.root, base="develop", apply=True)
        self.assertEqual(result["archived-rows"], [])
        self.assertIn("커밋하지 않은", result["plan-skipped"])
        self.assertEqual(self.plan_ids("plan.md"), ["W07", "W08", "W09"])


if __name__ == "__main__":
    unittest.main()
