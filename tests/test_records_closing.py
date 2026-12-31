"""마무리 점검: 인계 요약, 계획표 행, 원장, context 반영 가운데 빠진 것을 알려 준다."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import records  # noqa: E402

MARK = records.MARKER + "\n# 작업 기록\n"
STATE = ("```yaml\npipeline: tdd\nstatus: in_progress\nverify-status: passed\ngoal: \"한도 추가\"\n"
         "branch: feat/limit\nbase: develop\nwork-id: W07\n```\n")
HANDOFF = "## 바꾼 것\n한도 검사\n\n## 확인한 것\n경계값 테스트\n\n## 확인하지 못한 것\n없음\n\n## 남은 일과 주의할 점\n없음\n"
PLAN = ("# 작업 계획\n\n| ID | 작업 | 도메인 | 요구사항 | 의존 | 작업 위치 | 상태 |\n|---|---|---|---|---|---|---|\n"
        "| W07 | 한도 추가 | 결제 | FR-1~2 | - | feat/limit | 진행 |\n")
LEDGER = ("## 요구사항 원장\n\n| ID | 요구사항 | AC | 상태 | PR |\n|---|---|---|---|---|\n"
          "| FR-1 | 한도 검사 | - | ✅ | - |\n| FR-2 | 등급별 한도 | - | ⬜ | - |\n")


@unittest.skipUnless(shutil.which("git"), "Git 필요")
class ClosingCase(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory(prefix="ttuk 마무리 ")
        self.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name).resolve()
        self.git("init", "-q", "-b", "develop")
        self.git("config", "user.name", "Ttuk Ttak fixture")
        self.git("config", "user.email", "ttuk@example.invalid")
        self.write("app.txt", "first\n")
        self.write("dev/README.md", MARK)
        self.write("dev/plan.md", PLAN)
        self.write("context/결제/status.md", LEDGER)
        self.save("기초")
        self.git("switch", "-q", "-c", "feat/limit")
        self.write("dev/feat-limit/state.md", STATE)

    def git(self, *args):
        return subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=self.root, check=True,
                              capture_output=True, encoding="utf-8")

    def save(self, message):
        self.git("add", "-A")
        self.git(*("com" + "mit -qm").split(), message)

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def todo(self):
        return {item["id"]: item["state"] for item in records.closing(self.root)["todo"]}


class ClosingTests(ClosingCase):
    def test_everything_missing_is_listed(self):
        self.write("dev/feat-limit/decisions.md", "# 의사결정 기록\n\n## 2026-12-30 10:00 · 한도\n**→** 10만원\n")
        self.assertEqual(self.todo(), {"handoff": "missing", "plan-row": "open", "ledger": "open", "decisions": "review"})

    def test_nothing_is_left_when_the_records_are_in_place(self):
        self.write("dev/feat-limit/handoff.md", HANDOFF)
        self.write("dev/feat-limit/decisions.md", "# 의사결정 기록\n\n## 2026-12-30 10:00 · 한도\n**→** 10만원\n")
        self.write("dev/plan.md", PLAN.replace("| 진행 |", "| 완료 |"))
        self.write("context/결제/status.md", LEDGER.replace("| ⬜ |", "| ✅ |"))
        self.write("context/결제/policy.md", "한도는 등급별로 둔다\n")
        result = records.closing(self.root)
        self.assertEqual(result["todo"], [])
        self.assertEqual(result["folder"], "dev/feat-limit")

    def test_handoff_without_the_expected_sections_is_incomplete(self):
        self.write("dev/feat-limit/handoff.md", "## 바꾼 것\n한도 검사\n")
        self.assertEqual(self.todo()["handoff"], "incomplete")

    def test_open_ledger_items_are_named(self):
        self.write("dev/feat-limit/handoff.md", HANDOFF)
        details = {item["id"]: item["detail"] for item in records.closing(self.root)["todo"]}
        self.assertIn("FR-2", details["ledger"])
        self.assertNotIn("FR-1", details["ledger"])
        self.assertIn("W07", details["plan-row"])

    def test_work_without_a_plan_row_skips_plan_and_ledger(self):
        self.write("dev/feat-limit/state.md", STATE.replace("work-id: W07\n", ""))
        self.write("dev/feat-limit/handoff.md", HANDOFF)
        self.assertEqual(self.todo(), {})

    def test_unverified_work_is_told_to_verify_first(self):
        self.write("dev/feat-limit/state.md", STATE.replace("verify-status: passed", "verify-status: pending"))
        self.assertEqual(self.todo().get("verify"), "pending")

    def test_cancelled_work_has_nothing_to_close(self):
        self.write("dev/feat-limit/state.md", STATE.replace("status: in_progress", "status: cancelled"))
        result = records.closing(self.root)
        self.assertEqual(result["todo"], [])
        self.assertIn("취소", result["note"])

    def test_branch_without_a_work_record_has_nothing_to_close(self):
        (self.root / "dev/feat-limit/state.md").unlink()
        result = records.closing(self.root)
        self.assertEqual(result["todo"], [])
        self.assertIn("작업 기록", result["note"])

    def test_command_line_prints_json(self):
        proc = subprocess.run([sys.executable, str(ROOT / "scripts/records.py"), "closing", "--project-root",
                               str(self.root)], capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["work"], "feat-limit")


if __name__ == "__main__":
    unittest.main()
