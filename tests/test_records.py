"""작업 기록 폴더(dev/, 옛 이름 .dev/)의 위치 판정."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import records  # noqa: E402


class RecordsCase(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name).resolve()

    def tearDown(self):
        self._temp.cleanup()

    def write(self, relative, text=""):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path


class OwnedTests(RecordsCase):
    def test_missing_dev_is_not_owned(self):
        self.assertFalse(records.owned(self.root))

    def test_file_named_dev_is_not_owned(self):
        self.write("dev", "not a directory")
        self.assertFalse(records.owned(self.root))

    def test_readme_marker_owns_the_folder(self):
        self.write("dev/README.md", records.MARKER + "\n# 작업 기록\n")
        self.assertTrue(records.owned(self.root))

    def test_plan_table_owns_the_folder(self):
        self.write("dev/plan.md", "# 작업 계획\n\n| ID | 작업 | 의존 | 작업 위치 | 상태 |\n|---|---|---|---|---|\n")
        self.assertTrue(records.owned(self.root))

    def test_work_state_owns_the_folder(self):
        self.write("dev/feat-x/state.md", "```yaml\npipeline: tdd\nstatus: in_progress\n```\n")
        self.assertTrue(records.owned(self.root))

    def test_other_pipeline_words_do_not_own_a_project_folder(self):
        # 기록의 pipeline 값(tdd)은 흔한 낱말이다. 프로젝트가 쓰는 dev/ 문서의 다른 pipeline 값까지 기록으로 보지 않는다.
        for value in ("deploy", "dev", "tdd-nightly", "tddx", "tdd.yml", "tdd/extra", "tdd 야간 빌드", "tdd#1", "\n  tdd"):
            with self.subTest(pipeline=value):
                self.write("dev/release/state.md", f"pipeline: {value}\nstatus: in_progress\n")
                self.assertFalse(records.owned(self.root))

    def test_pipeline_value_is_read_like_the_commit_check_reads_it(self):
        # 커밋 판정은 따옴표와 뒤의 주석을 벗기고 읽는다. 폴더 판정이 더 엄하면 진행 중인 작업을 놓친다.
        for value in ("tdd", "tdd   # 실행 방식", '"tdd"', "'tdd'  # 실행 방식", "tdd\r"):
            with self.subTest(pipeline=value):
                self.write("dev/feat-x/state.md", f"pipeline: {value}\nstatus: in_progress\n")
                self.assertTrue(records.owned(self.root))

    def test_done_record_owns_the_folder(self):
        self.write("dev/done/feat-x.md", records.MARKER + "\n# feat-x\n")
        self.assertTrue(records.owned(self.root))

    def test_project_folder_named_dev_is_left_alone(self):
        self.write("dev/README.md", "# 개발 환경 스크립트\n")
        self.write("dev/docker/compose.yml", "services: {}\n")
        self.write("dev/tools/state.md", "이 문서는 도구 상태를 설명한다\n")
        self.write("dev/plan.md", "다음 분기 계획 메모\n")
        self.assertFalse(records.owned(self.root))


class HomeTests(RecordsCase):
    def test_project_without_records_uses_the_default_name(self):
        self.assertEqual(records.home(self.root), records.DEFAULT)

    def test_new_records_go_to_dev(self):
        self.assertEqual(records.DEFAULT, "dev")
        self.assertEqual(records.home(self.root), "dev")

    def test_new_work_in_a_legacy_only_project_starts_in_the_new_folder(self):
        self.write(".dev/feat-old/state.md", "pipeline: tdd\n")
        self.assertEqual(records.home(self.root), "dev")
        self.assertEqual(records.work_dir(self.root, "feat-new"), self.root / "dev" / "feat-new")
        self.assertEqual(records.work_dir(self.root, "feat-old"), self.root / ".dev" / "feat-old")

    def test_owned_dev_is_home(self):
        self.write("dev/README.md", records.MARKER + "\n")
        self.write(".dev/old/state.md", "pipeline: tdd\n")
        self.assertEqual(records.home(self.root), "dev")

    def test_project_folder_named_dev_keeps_the_legacy_name(self):
        self.write("dev/docker/compose.yml", "services: {}\n")
        self.assertEqual(records.home(self.root), ".dev")

    def test_names_put_the_new_folder_first_and_always_keep_the_legacy_one(self):
        self.assertEqual(records.names(self.root), (".dev",))
        self.write("dev/README.md", records.MARKER + "\n")
        self.assertEqual(records.names(self.root), ("dev", ".dev"))


class LookupTests(RecordsCase):
    def test_work_dir_finds_an_existing_legacy_record(self):
        self.write("dev/README.md", records.MARKER + "\n")
        self.write(".dev/feat-old/state.md", "pipeline: tdd\n")
        self.assertEqual(records.work_dir(self.root, "feat-old"), self.root / ".dev" / "feat-old")

    def test_work_dir_prefers_the_new_folder_when_both_have_the_work(self):
        self.write("dev/feat-x/state.md", "pipeline: tdd\n")
        self.write(".dev/feat-x/state.md", "pipeline: tdd\n")
        self.assertEqual(records.work_dir(self.root, "feat-x"), self.root / "dev" / "feat-x")

    def test_new_work_goes_to_home(self):
        self.write("dev/README.md", records.MARKER + "\n")
        self.write(".dev/feat-old/state.md", "pipeline: tdd\n")
        self.assertEqual(records.work_dir(self.root, "feat-new"), self.root / "dev" / "feat-new")

    def test_new_work_in_a_legacy_only_project_follows_home(self):
        self.write(".dev/feat-old/state.md", "pipeline: tdd\n")
        self.assertEqual(records.work_dir(self.root, "feat-new"), self.root / records.home(self.root) / "feat-new")

    def test_plan_path_prefers_new_then_legacy_then_home(self):
        self.assertEqual(records.plan_path(self.root), self.root / records.DEFAULT / "plan.md")
        self.write(".dev/plan.md", "| ID | 작업 | 의존 | 작업 위치 | 상태 |\n")
        self.assertEqual(records.plan_path(self.root), self.root / ".dev" / "plan.md")
        self.write("dev/plan.md", "| ID | 작업 | 의존 | 작업 위치 | 상태 |\n")
        self.assertEqual(records.plan_path(self.root), self.root / "dev" / "plan.md")

    def test_work_dirs_lists_both_folders_and_skips_reserved_names(self):
        self.write("dev/README.md", records.MARKER + "\n")
        self.write("dev/feat-a/state.md", "pipeline: tdd\n")
        self.write("dev/done/feat-z.md", records.MARKER + "\n")
        self.write(".dev/feat-b/state.md", "pipeline: tdd\n")
        self.write(".dev/architecture/index.html", "<html></html>")
        self.write(".dev/worktrees/w1/file.txt", "x")
        found = [path.relative_to(self.root).as_posix() for path in records.work_dirs(self.root)]
        self.assertEqual(found, ["dev/feat-a", ".dev/feat-b"])


class PathTests(RecordsCase):
    def test_legacy_paths_are_always_records(self):
        names = records.names(self.root)
        self.assertTrue(records.is_record(".dev", names))
        self.assertTrue(records.is_record(".dev/feat-x/state.md", names))
        self.assertFalse(records.is_record(".development/x", names))
        self.assertFalse(records.is_record("src/.dev/x", names))

    def test_dev_paths_are_records_only_when_the_folder_is_ours(self):
        self.write("dev/docker/compose.yml", "services: {}\n")
        self.assertFalse(records.is_record("dev/docker/compose.yml", records.names(self.root)))
        self.write("dev/README.md", records.MARKER + "\n")
        names = records.names(self.root)
        self.assertTrue(records.is_record("dev", names))
        self.assertTrue(records.is_record("dev/feat-x/state.md", names))
        self.assertFalse(records.is_record("developer/notes.md", names))

    def test_exclude_pathspecs_cover_every_records_folder(self):
        self.assertEqual(records.exclude_pathspecs(self.root), [":(top,exclude).dev"])
        self.write("dev/README.md", records.MARKER + "\n")
        self.assertEqual(records.exclude_pathspecs(self.root), [":(top,exclude)dev", ":(top,exclude).dev"])

    def test_slug_of_a_record_path(self):
        names = ("dev", ".dev")
        self.assertEqual(records.slug_of("dev/feat-x/state.md", names), "feat-x")
        self.assertEqual(records.slug_of(".dev/feat-y/reports/a.md", names), "feat-y")
        self.assertIsNone(records.slug_of("dev/plan.md", names))
        self.assertIsNone(records.slug_of("src/app.py", names))


class EnsureHomeTests(RecordsCase):
    def test_creates_a_marked_readme_so_the_new_folder_is_ours(self):
        self.assertEqual(records.ensure_home(self.root), self.root / "dev")
        self.assertTrue(records.owned(self.root))
        readme = (self.root / "dev/README.md").read_text(encoding="utf-8")
        self.assertTrue(readme.startswith(records.MARKER))
        for name in ("plan.md", "plan-archive.md", "state.md", "decisions.md", "handoff.md", "done/"):
            self.assertIn(name, readme)

    def test_keeps_an_existing_readme(self):
        self.write("dev/README.md", records.MARKER + "\n팀이 고친 안내\n")
        records.ensure_home(self.root)
        self.assertIn("팀이 고친 안내", (self.root / "dev/README.md").read_text(encoding="utf-8"))

    def test_adds_a_readme_to_a_folder_that_is_ours_without_one(self):
        self.write("dev/feat-x/state.md", "pipeline: tdd\n")
        records.ensure_home(self.root)
        self.assertIn(records.MARKER, (self.root / "dev/README.md").read_text(encoding="utf-8"))

    def test_leaves_a_project_folder_named_dev_alone(self):
        self.write("dev/docker/compose.yml", "services: {}\n")
        self.assertEqual(records.ensure_home(self.root), self.root / ".dev")
        self.assertFalse((self.root / "dev/README.md").exists())
        self.assertFalse((self.root / ".dev").exists())


class SharedTests(RecordsCase):
    def test_only_named_records_are_shared(self):
        names = ("dev", ".dev")
        for path in ("dev/README.md", "dev/plan.md", "dev/plan-archive.md", "dev/feat-x/state.md",
                     "dev/feat-x/decisions.md", "dev/feat-x/handoff.md", "dev/done/feat-x.md", ".dev/plan.md",
                     ".dev/feat-y/state.md"):
            self.assertTrue(records.is_shared(path, names), path)
        for path in ("dev/feat-x/reports/review.md", "dev/feat-x/diff.txt", "dev/feat-x/capture/a.png",
                     "dev/notes.md", "dev/done/feat-x/extra.md", "dev/done/raw.txt", "dev/architecture/index.html",
                     ".dev/feat-y/r4/STATUS.md", "dev/main/decisions.md", ".dev/develop/decisions.md"):
            self.assertFalse(records.is_shared(path, names), path)

    def test_paths_outside_the_records_folder_are_not_judged(self):
        self.assertIsNone(records.is_shared("src/app.py", ("dev", ".dev")))
        self.assertIsNone(records.is_shared("dev/tools/seed.py", (".dev",)))


@unittest.skipUnless(shutil.which("git"), "Git 필요")
class SetupTests(RecordsCase):
    def setUp(self):
        super().setUp()
        subprocess.run(["git", "init", "-q", "-b", "feat/x", str(self.root)], check=True, capture_output=True)

    def ignored(self, path):
        result = subprocess.run(["git", "-C", str(self.root), "check-ignore", "-q", "--no-index", path],
                                capture_output=True)
        return result.returncode == 0

    def test_setup_writes_the_readme_and_the_sharing_rules(self):
        self.write("dev/feat-x/state.md", "pipeline: tdd\n")
        changed = records.setup(self.root)
        self.assertEqual(changed, [".gitattributes", ".gitignore", "dev/README.md"])
        for path in ("dev/feat-x/state.md", "dev/feat-x/decisions.md", "dev/feat-x/handoff.md", "dev/plan.md",
                     "dev/plan-archive.md", "dev/README.md", "dev/done/feat-old.md"):
            self.assertFalse(self.ignored(path), path)
        for path in ("dev/feat-x/reports/review.md", "dev/feat-x/diff.txt", "dev/feat-x/capture/a.png",
                     "dev/feat-x/pending-question.json", "dev/architecture/index.html", "dev/worktrees/w1",
                     "dev/main/decisions.md", "dev/done/feat-old/extra.md"):
            self.assertTrue(self.ignored(path), path)
        attributes = (self.root / ".gitattributes").read_text(encoding="utf-8")
        self.assertIn("/dev/**/decisions.md merge=union", attributes)
        self.assertIn("/dev/plan-archive.md merge=union", attributes)

    def test_setup_is_idempotent_and_keeps_existing_rules_and_line_endings(self):
        (self.root / ".gitignore").write_bytes(b"node_modules/\r\n*.log\r\n")
        self.write("dev/feat-x/state.md", "pipeline: tdd\n")
        records.setup(self.root)
        first = (self.root / ".gitignore").read_bytes()
        self.assertTrue(first.startswith(b"node_modules/\r\n*.log\r\n"))
        self.assertNotIn(b"\n", first.replace(b"\r\n", b""))
        self.assertEqual(records.setup(self.root), [])
        self.assertEqual((self.root / ".gitignore").read_bytes(), first)

    def test_setup_wins_over_earlier_rules_that_ignore_the_folder(self):
        for earlier in ("dev/\n", "dev/*\n", "/dev\n", "dev\n"):
            with self.subTest(rule=earlier.strip()):
                (self.root / ".gitignore").write_text("node_modules/\n" + earlier, encoding="utf-8", newline="\n")
                self.write("dev/feat-x/state.md", "pipeline: tdd\n")
                records.setup(self.root)
                for path in ("dev/feat-x/state.md", "dev/feat-x/handoff.md", "dev/plan.md", "dev/README.md",
                             "dev/done/feat-old.md"):
                    self.assertFalse(self.ignored(path), path)
                self.assertTrue(self.ignored("dev/feat-x/reports/review.md"))

    def test_ignored_reports_a_later_rule_that_hides_the_records(self):
        self.write("dev/feat-x/state.md", "pipeline: tdd\n")
        records.setup(self.root)
        self.assertIsNone(records.ignored_by(self.root))
        with open(self.root / ".gitignore", "a", encoding="utf-8", newline="\n") as stream:
            stream.write("/dev/\n")
        found = records.ignored_by(self.root)
        self.assertIn(".gitignore", found)
        self.assertIn("/dev/", found)

    def test_setup_moves_the_legacy_plan_into_the_new_folder(self):
        plan = "| ID | 작업 | 의존 | 작업 위치 | 상태 |\n|---|---|---|---|---|\n| W01 | 첫 작업 | - | - | 대기 |\n"
        self.write(".dev/plan.md", plan)
        self.write("dev/feat-x/state.md", "pipeline: tdd\n")
        changed = records.setup(self.root)
        self.assertIn("dev/plan.md", changed)
        self.assertFalse((self.root / ".dev/plan.md").exists())
        self.assertEqual((self.root / "dev/plan.md").read_text(encoding="utf-8"), plan)

    def test_setup_moves_the_legacy_archive_too_even_after_the_plan_moved(self):
        head = "| ID | 작업 | 의존 | 작업 위치 | 상태 |\n|---|---|---|---|---|\n"
        self.write("dev/plan.md", head + "| W02 | 둘째 작업 | W01 | - | 대기 |\n")
        self.write(".dev/plan-archive.md", head + "| W01 | 첫 작업 | - | - | 완료 |\n")
        self.assertIn("dev/plan-archive.md", records.setup(self.root))
        self.assertFalse((self.root / ".dev/plan-archive.md").exists())
        self.assertIn("첫 작업", (self.root / "dev/plan-archive.md").read_text(encoding="utf-8"))

    def test_setup_does_nothing_for_a_project_folder_named_dev(self):
        self.write("dev/docker/compose.yml", "services: {}\n")
        self.assertEqual(records.setup(self.root), [])
        self.assertFalse((self.root / ".gitignore").exists())

    def test_setup_does_nothing_before_any_record_exists(self):
        self.assertEqual(records.setup(self.root), [])
        self.assertFalse((self.root / "dev").exists())


if __name__ == "__main__":
    unittest.main()
