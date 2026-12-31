"""스크립트와 훅이 새 기록 폴더(dev/)와 옛 폴더(.dev/)를 함께 읽는지, 프로젝트의 dev/ 폴더는 건드리지 않는지."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from test_aux_delivery import DIFF, INDEX, DeliveryFixture
from test_aux_hook_target import PENDING, HookTargetFixture

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import records  # noqa: E402

MARK = records.MARKER + "\n# 작업 기록\n"
STATE = ("pipeline: tdd\nstatus: in_progress\nverify-status: pending\nverify-fingerprint: \"\"\n"
         "run-id: run-1\ngoal: 기존 목표\nstop-at: verify\nbranch: feat/a\n")
PLAN = ("# 작업 계획\n\n| ID | 작업 | 도메인 | 요구사항 | 의존 | 작업 위치 | 상태 |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n| W07 | 현재 작업 | 결제 | FR-1 | - | - | 대기 |\n")


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, REPO / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RecordsFixture(DeliveryFixture):
    """feat/a 브랜치의 Git 저장소. own()을 부르면 dev/가 Ttuk Ttak 기록 폴더가 된다."""

    def own(self):
        self.write(self.root, "dev/README.md", MARK)

    def commit(self, message="기록"):
        self.git(self.root, "add", "-A")
        self.git(self.root, "commit", "-qm", message)

    def run_script(self, relative, *args, stdin=None):
        return subprocess.run([sys.executable, str(REPO / relative), *args], input=stdin, cwd=self.root,
                              capture_output=True, encoding="utf-8", env=self.env)


class WorkRouteTests(RecordsFixture):
    def setUp(self):
        super().setUp()
        self.work = load("ttuk_work_records", "scripts/work.py")
        self.write(self.root, ".claude/config.json",
                   json.dumps({"projectTypes": {"python": {"detect": ["pyproject.toml"]}}}))
        self.write(self.root, "pyproject.toml", "")

    def test_route_resumes_a_work_recorded_in_the_new_folder(self):
        self.own()
        state = self.write(self.root, "dev/feat-a/state.md", STATE)
        value = self.work.route(self.root, "resume", goal="이어서")
        self.assertEqual((value["action"], Path(value["state-file"])), ("resume", state))

    def test_route_still_finds_a_legacy_record_after_the_new_folder_exists(self):
        self.own()
        state = self.write(self.root, ".dev/feat-a/state.md", STATE)
        value = self.work.route(self.root, "resume", goal="이어서")
        self.assertEqual((value["action"], Path(value["state-file"])), ("resume", state))

    def test_route_tells_where_the_records_of_this_work_go(self):
        self.assertEqual(self.work.route(self.root, "implement", goal="새 기능")["work-dir"], "dev/feat-a")
        self.write(self.root, ".dev/feat-a/state.md", STATE)
        self.assertEqual(self.work.route(self.root, "resume", goal="이어서")["work-dir"], ".dev/feat-a")

    def test_route_keeps_the_legacy_folder_when_the_project_owns_dev(self):
        self.write(self.root, "dev/docker/compose.yml", "services: {}\n")
        value = self.work.route(self.root, "implement", goal="새 기능")
        self.assertEqual(value["work-dir"], ".dev/feat-a")
        self.assertTrue(any("dev/" in notice and ".dev/" in notice for notice in value["notices"]), value["notices"])

    def test_route_finds_in_progress_work_of_another_branch_in_the_new_folder(self):
        self.own()
        self.git(self.root, "branch", "feat/b")
        self.write(self.root, "dev/feat-b/state.md", STATE.replace("feat/a", "feat/b"))
        value = self.work.route(self.root, "resume", goal="이어서")
        self.assertEqual(value["action"], "resume-elsewhere", value)


class VerifyTargetTests(RecordsFixture):
    def check(self, target="index"):
        result = self.run_script("scripts/verify-target.py", "--cwd", str(self.root), "check", "--target", target)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_gate_reads_the_state_in_the_new_folder(self):
        self.own()
        self.write(self.root, "dev/feat-a/state.md", STATE)
        self.assertEqual(self.check()["gate"], "required")

    def test_gate_reads_a_legacy_state_when_both_folders_exist(self):
        self.own()
        self.write(self.root, ".dev/feat-a/state.md", STATE)
        self.assertEqual(self.check()["gate"], "required")

    def test_records_in_the_new_folder_do_not_change_the_code_fingerprint(self):
        fingerprint = load("ttuk_fingerprint_records", "scripts/codex-fingerprint.py")
        self.own()
        self.commit()
        before = fingerprint.tree_digest(self.root, "worktree")
        self.write(self.root, "dev/feat-a/state.md", STATE)
        self.write(self.root, "dev/feat-a/notes.txt", "작업 중 메모")
        self.assertEqual(fingerprint.tree_digest(self.root, "worktree"), before)
        self.git(self.root, "add", "-A")
        self.assertEqual(fingerprint.tree_digest(self.root, "index"), before)

    def test_code_in_a_project_folder_named_dev_changes_the_fingerprint(self):
        fingerprint = load("ttuk_fingerprint_project", "scripts/codex-fingerprint.py")
        self.write(self.root, "dev/tools/seed.py", "print('seed')\n")
        self.commit("프로젝트의 dev 폴더")
        before = fingerprint.tree_digest(self.root, "worktree")
        self.write(self.root, "dev/tools/seed.py", "print('changed')\n")
        self.assertNotEqual(fingerprint.tree_digest(self.root, "worktree"), before)

    def test_worktree_status_skips_records_but_keeps_project_dev_code(self):
        target = load("ttuk_verify_target_records", "scripts/verify-target.py")
        self.write(self.root, "dev/tools/seed.py", "print('seed')\n")
        self.assertIn("dev/tools/seed.py", [path for _, path in target.worktree_status(self.root)])
        self.own()
        self.write(self.root, "dev/feat-a/state.md", STATE)
        self.assertEqual([path for _, path in target.worktree_status(self.root)], [])


class CommitIndexTests(RecordsFixture):
    def test_runtime_files_in_the_new_folder_are_not_staged(self):
        self.own()
        self.write(self.root, "dev/feat-a/state.md", STATE)
        self.write(self.root, "dev/feat-a/pending-question.json", "{}")
        self.write(self.root, "dev/feat-a/logs/run.log", "log")
        self.write(self.root, "dev/architecture/index.html", "<html></html>")
        staged = [row["path"] for row in self.index("prepare")["files"]]
        self.assertEqual(staged, [".gitattributes", ".gitignore", "dev/README.md", "dev/feat-a/state.md"])

    def test_first_commit_with_records_sets_up_the_sharing_rules(self):
        self.write(self.root, "dev/feat-a/state.md", STATE)
        self.write(self.root, "dev/feat-a/reports/review.md", "리뷰 보고")
        self.write(self.root, "dev/feat-a/diff.txt", "diff 덤프")
        self.write(self.root, "app.txt", "changed\n")
        result = self.index("prepare")
        self.assertEqual(result["recordsSetup"], [".gitattributes", ".gitignore", "dev/README.md"])
        self.assertEqual([row["path"] for row in result["files"]],
                         [".gitattributes", ".gitignore", "app.txt", "dev/README.md", "dev/feat-a/state.md"])
        self.assertNotIn("recordsLocal", result)
        self.assertTrue((self.root / "dev/feat-a/reports/review.md").is_file())

    def test_second_commit_does_not_touch_the_sharing_rules_again(self):
        self.write(self.root, "dev/feat-a/state.md", STATE)
        self.index("prepare")
        self.commit()
        self.write(self.root, "app.txt", "changed\n")
        result = self.index("prepare")
        self.assertNotIn("recordsSetup", result)
        self.assertEqual([row["path"] for row in result["files"]], ["app.txt"])

    def test_files_that_are_not_shared_records_are_left_out_when_the_rules_are_overridden(self):
        self.write(self.root, "dev/feat-a/state.md", STATE)
        self.index("prepare")
        self.commit()
        with open(self.root / ".gitignore", "a", encoding="utf-8", newline="\n") as stream:
            stream.write("!/dev/*/*\n!/dev/*/reports/**\n")
        self.write(self.root, "dev/feat-a/reports/review.md", "리뷰 보고")
        self.write(self.root, "dev/feat-a/handoff.md", "인계 요약")
        result = self.index("prepare")
        self.assertEqual(result["recordsLocal"], ["dev/feat-a/reports/review.md"])
        self.assertEqual([row["path"] for row in result["files"]], [".gitignore", "dev/feat-a/handoff.md"])

    def test_selected_paths_still_carry_the_first_setup(self):
        self.write(self.root, "dev/feat-a/state.md", STATE)
        self.write(self.root, "app.txt", "changed\n")
        result = self.index("prepare", paths=["app.txt"])
        self.assertEqual([row["path"] for row in result["files"]],
                         [".gitattributes", ".gitignore", "app.txt", "dev/README.md"])

    def test_prepare_tells_how_many_finished_works_can_be_folded(self):
        self.own()
        self.write(self.root, "dev/feat-old/state.md", STATE.replace("feat/a", "feat/old"))
        self.commit()
        self.git(self.root, "branch", "develop")
        self.write(self.root, "app.txt", "changed\n")
        self.assertEqual(self.index("prepare")["foldable"], 1)

    def test_prepare_says_nothing_when_no_work_can_be_folded(self):
        self.own()
        self.write(self.root, "dev/feat-a/state.md", STATE)
        self.commit()
        self.git(self.root, "branch", "develop")
        self.write(self.root, "app.txt", "changed\n")
        self.assertNotIn("foldable", self.index("prepare"))

    def test_prepare_tells_when_another_rule_keeps_the_records_out_of_git(self):
        self.write(self.root, "dev/feat-a/state.md", STATE)
        self.index("prepare")
        self.commit()
        with open(self.root / ".gitignore", "a", encoding="utf-8", newline="\n") as stream:
            stream.write("/dev/\n")
        self.write(self.root, "app.txt", "changed\n")
        result = self.index("prepare")
        self.assertIn("/dev/", result["recordsIgnored"])
        self.assertIn(".gitignore", result["recordsIgnored"])

    def test_legacy_only_project_is_staged_as_before(self):
        self.write(self.root, ".dev/feat-a/state.md", STATE)
        self.write(self.root, ".dev/feat-a/reports/review.md", "리뷰 보고")
        result = self.index("prepare")
        self.assertEqual([row["path"] for row in result["files"]],
                         [".dev/feat-a/reports/review.md", ".dev/feat-a/state.md"])
        self.assertNotIn("recordsSetup", result)

    def test_local_only_records_keep_the_plan_in_the_new_folder(self):
        self.own()
        self.write(self.root, "dev/plan.md", PLAN)
        self.write(self.root, "dev/feat-a/state.md", STATE)
        result = self.index("prepare", devArtifacts="local")
        self.assertEqual([row["path"] for row in result["files"]], [".gitattributes", ".gitignore", "dev/plan.md"])
        self.assertEqual(result["devExcluded"], ["dev/README.md", "dev/feat-a/state.md"])

    def test_files_in_a_project_folder_named_dev_are_staged_as_code(self):
        self.write(self.root, "dev/tools/logs/run.log", "프로젝트가 쓰는 파일")
        staged = [row["path"] for row in self.index("prepare", devArtifacts="local")["files"]]
        self.assertEqual(staged, ["dev/tools/logs/run.log"])


class ReviewDiffTests(RecordsFixture):
    def diff(self):
        output = self.parent / "review.txt"
        result = self.helper(DIFF, {"cwd": str(self.root), "base": "HEAD", "output": str(output)})
        return result["files"]

    def test_records_in_the_new_folder_are_left_out_of_the_review_diff(self):
        self.own()
        self.write(self.root, "dev/feat-a/state.md", STATE)
        self.write(self.root, "app.txt", "changed\n")
        self.assertEqual(self.diff(), ["app.txt"])

    def test_code_in_a_project_folder_named_dev_is_reviewed(self):
        self.write(self.root, "dev/tools/seed.py", "print('seed')\n")
        self.assertEqual(self.diff(), ["dev/tools/seed.py"])


class HistoryTests(RecordsFixture):
    def search(self, *extra):
        result = self.run_script("scripts/history.py", "search", "--project-root", str(self.root),
                                 "--term", "한도", "--ref", "HEAD", *extra)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_search_reads_committed_decisions_from_both_folders(self):
        self.own()
        self.write(self.root, "dev/feat-a/decisions.md", "## 결정\n한도는 10만원으로 한다\n")
        self.write(self.root, ".dev/feat-old/decisions.md", "## 결정\n한도는 등급별로 둔다\n")
        self.commit()
        paths = sorted(match["path"] for match in self.search()["matches"])
        self.assertEqual(paths, [".dev/feat-old/decisions.md", "dev/feat-a/decisions.md"])

    def test_state_path_accepts_a_state_in_the_new_folder(self):
        self.own()
        self.write(self.root, "dev/feat-a/state.md", STATE + "\n## 결정\n- 결정: 한도는 10만원\n")
        self.commit()
        value = self.search("--state-path", "dev/feat-a/state.md")
        self.assertEqual(value["source"]["state_path"], "dev/feat-a/state.md")

    def test_documents_in_a_project_folder_named_dev_are_not_searched(self):
        self.write(self.root, "dev/notes/decisions.md", "한도 회의 메모\n")
        self.commit()
        self.assertEqual(self.search()["matches"], [])


class TeamWorkTests(RecordsFixture):
    def setUp(self):
        super().setUp()
        self.team = load("ttuk_team_work_records", "scripts/team-work.py")

    def test_plan_is_read_from_the_new_folder(self):
        self.own()
        self.write(self.root, "dev/plan.md", PLAN)
        self.assertIn("W07", self.team.read_plan(self.root))
        self.commit()
        self.assertFalse(self.team.plan_is_dirty(self.root))
        self.write(self.root, "dev/plan.md", PLAN.replace("대기", "진행"))
        self.assertTrue(self.team.plan_is_dirty(self.root))

    def test_plan_is_still_read_from_the_legacy_folder(self):
        self.write(self.root, ".dev/plan.md", PLAN)
        self.assertIn("W07", self.team.read_plan(self.root))

    def test_committed_plan_is_found_in_either_folder(self):
        self.own()
        self.write(self.root, "dev/plan.md", PLAN)
        self.commit()
        self.assertIn("W07", self.team.committed_plan(self.root, "HEAD"))
        self.git(self.root, "mv", "dev/plan.md", ".dev-plan.tmp")
        self.write(self.root, ".dev/plan.md", PLAN)
        (self.root / ".dev-plan.tmp").unlink()
        self.commit("옛 위치")
        self.assertIn("W07", self.team.committed_plan(self.root, "HEAD"))

    def test_current_run_is_read_from_the_new_folder(self):
        self.own()
        self.write(self.root, "dev/feat-a/state.md", STATE + "work-id: W07\n")
        fields = self.team.existing_run(self.root, "feat/a", "W07", "run-1")
        self.assertEqual(fields.get("status"), "in_progress")


class TestPlanTests(RecordsFixture):
    def test_records_do_not_select_tests_but_project_dev_code_does(self):
        plan = load("ttuk_test_plan_records", "scripts/test-plan.py")
        self.assertTrue(plan.selection_excluded(".dev/feat-a/state.md", (".dev",)))
        self.assertFalse(plan.selection_excluded("dev/tools/seed.py", (".dev",)))
        self.assertTrue(plan.selection_excluded("dev/feat-a/state.md", ("dev", ".dev")))
        self.assertTrue(plan.selection_excluded("context/billing/policy.md", ("dev", ".dev")))


class ContextPlanTests(RecordsFixture):
    def test_plan_helper_reads_the_plan_in_the_new_folder(self):
        self.own()
        self.write(self.root, "dev/plan.md", PLAN)
        result = self.run_script(".claude/skills/context/scripts/plan.py", "--project-root", str(self.root))
        self.assertIn("W07", result.stdout, result.stderr)
        self.assertNotIn("찾지 못했습니다", result.stdout)


class QuestionWorkspaceTests(RecordsFixture):
    def setUp(self):
        super().setUp()
        self.question = load("ttuk_question_records", "scripts/codex-question.py")

    def test_workspace_accepts_the_new_folder_when_it_is_ours(self):
        self.own()
        self.assertEqual(self.question.workspace(self.root, "dev/feat-a"), self.root / "dev" / "feat-a")
        self.assertEqual(self.question.workspace(self.root, ".dev/feat-old"), self.root / ".dev" / "feat-old")

    def test_first_record_in_a_new_project_marks_the_new_folder(self):
        directory = self.question.workspace(self.root, "dev/feat-a")
        self.assertEqual(directory, self.root / "dev" / "feat-a")
        with self.question.locked(directory):
            pass
        self.assertTrue(records.owned(self.root))

    def test_workspace_refuses_a_project_folder_named_dev(self):
        self.write(self.root, "dev/tools/seed.py", "print('seed')\n")
        with self.assertRaises(ValueError):
            self.question.workspace(self.root, "dev/feat-a")


class DecisionCaptureTests(RecordsFixture):
    def capture(self):
        payload = {"tool_name": "AskUserQuestion", "cwd": str(self.root),
                   "tool_input": {"questions": [{"question": "어느 방식으로 할까요?", "header": "방식",
                                                 "options": [{"label": "A안", "description": "설명"}]}]},
                   "tool_response": {"answers": {"어느 방식으로 할까요?": "A안"}}}
        env = {**self.env, "CLAUDE_PROJECT_DIR": str(self.root)}
        result = subprocess.run([sys.executable, str(REPO / ".claude/hooks/capture_decision.py")],
                                input=json.dumps(payload), cwd=self.root, capture_output=True, encoding="utf-8", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_decision_is_written_to_the_new_folder_when_it_is_ours(self):
        self.own()
        self.capture()
        self.assertTrue((self.root / "dev/feat-a/decisions.md").is_file())
        self.assertFalse((self.root / ".dev").exists())

    def test_first_decision_in_a_new_project_goes_to_dev(self):
        self.capture()
        self.assertTrue((self.root / "dev/feat-a/decisions.md").is_file())
        self.assertTrue(records.owned(self.root))
        self.assertFalse((self.root / ".dev").exists())

    def test_decision_stays_out_of_a_project_folder_named_dev(self):
        self.write(self.root, "dev/docker/compose.yml", "services: {}\n")
        self.capture()
        self.assertTrue((self.root / ".dev/feat-a/decisions.md").is_file())
        self.assertFalse((self.root / "dev/feat-a").exists())

    def test_decision_follows_an_existing_legacy_work_folder(self):
        self.own()
        self.write(self.root, ".dev/feat-a/state.md", STATE)
        self.capture()
        self.assertTrue((self.root / ".dev/feat-a/decisions.md").is_file())
        self.assertFalse((self.root / "dev/feat-a").exists())


class HookRecordsTests(HookTargetFixture):
    """가드 훅이 새 기록 폴더의 작업 기록으로 커밋을 판정한다. Python이 있을 때와 없을 때 모두."""

    def own(self, root=None):
        readme = (root or self.root) / "dev/README.md"
        readme.parent.mkdir(parents=True, exist_ok=True)
        readme.write_text(MARK, encoding="utf-8")

    def state(self, text, folder="dev"):
        path = self.root / folder / "feat-a/state.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def without_python(self):
        shims = self.parent / "no-python"
        shims.mkdir()
        for name in ("python3", "python"):
            (shims / name).write_text("#!/bin/sh\nexit 1\n", encoding="utf-8", newline="\n")
            (shims / name).chmod(0o755)
        return {**self.env, "PATH": str(shims) + os.pathsep + self.env["PATH"]}

    def passed(self):
        fingerprint = self.check(self.root, "index")["fingerprint"]
        return f"pipeline: tdd\nstatus: in_progress\nverify-status: passed\nverify-fingerprint: {fingerprint}\n"

    def test_pending_work_in_the_new_folder_asks_before_commit(self):
        self.own()
        self.state(PENDING)
        self.assertEqual(self.decision("git commit -m x"), "ask")
        self.assertEqual(self.decision("git commit -m x", env=self.without_python()), "ask")

    def test_work_state_alone_marks_the_new_folder_on_both_paths(self):
        # 표식 README가 없어도 작업 기록이 있으면 기록 폴더다. Python 경로와 bash 경로의 판정이 같아야 한다.
        self.state(PENDING)
        self.assertEqual(self.decision("git commit -m x"), "ask")
        self.assertEqual(self.decision("git commit -m x", env=self.without_python()), "ask")

    def test_other_pipeline_words_in_a_project_folder_are_not_work_records(self):
        bare = self.without_python()
        for value in ("deploy", "tdd.yml", "tdd 야간 빌드"):
            with self.subTest(pipeline=value):
                self.state(f"pipeline: {value}\nstatus: in_progress\n")
                self.assertEqual(self.decision("git commit -m x"), "PASS")
                self.assertEqual(self.decision("git commit -m x", env=bare), "PASS")

    def test_quoted_or_commented_pipeline_value_is_still_a_work_record(self):
        bare = self.without_python()
        for value in ('"tdd"', "tdd   # 실행 방식"):
            with self.subTest(pipeline=value):
                self.state(PENDING.replace("pipeline: tdd", f"pipeline: {value}"))
                self.assertEqual(self.decision("git commit -m x"), "ask")
                self.assertEqual(self.decision("git commit -m x", env=bare), "ask")

    def test_verified_work_in_the_new_folder_passes(self):
        self.own()
        self.state(PENDING)
        self.state(self.passed())
        self.assertEqual(self.decision("git commit -m x"), "PASS")
        # Python 없이 bash가 계산한 지문도 기록 폴더를 빼므로 같은 값이 나온다.
        self.assertEqual(self.decision("git commit -m x", env=self.without_python()), "PASS")

    def test_legacy_work_is_still_judged_after_the_new_folder_exists(self):
        self.own()
        self.state(PENDING, folder=".dev")
        self.assertEqual(self.decision("git commit -m x"), "ask")
        self.assertEqual(self.decision("git commit -m x", env=self.without_python()), "ask")

    def test_detached_head_sees_in_progress_work_in_the_new_folder(self):
        self.own()
        self.state(PENDING)
        self.git(self.root, "checkout", "-q", "--detach")
        decision, reason = self.guard("git commit -m x")
        self.assertEqual(decision, "deny")
        self.assertIn("dev/feat-a/state.md", reason)

    def test_project_folder_named_dev_is_not_read_as_a_work_record(self):
        # 프로젝트가 쓰는 dev/feat-a/state.md(파이프라인 표식 없음)는 작업 기록이 아니다.
        self.state("이 문서는 기능 A의 상태를 설명한다\n")
        self.assertEqual(self.decision("git commit -m x"), "PASS")
        self.assertEqual(self.decision("git commit -m x", env=self.without_python()), "PASS")

    def test_code_change_in_a_project_folder_named_dev_reopens_the_gate(self):
        tool = self.root / "dev/tools/seed.py"
        tool.parent.mkdir(parents=True)
        tool.write_text("print('seed')\n", encoding="utf-8")
        self.state(PENDING, folder=".dev")
        self.state(self.passed(), folder=".dev")
        self.assertEqual(self.decision("git commit -m x"), "PASS")
        tool.write_text("print('changed')\n", encoding="utf-8")
        self.git(self.root, "add", "-A")
        self.assertEqual(self.decision("git commit -m x"), "ask")
        self.assertEqual(self.decision("git commit -m x", env=self.without_python()), "ask")


if __name__ == "__main__":
    unittest.main()
