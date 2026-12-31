"""작업 계획표: 열을 이름으로 찾고, 끝난 작업의 보관 파일(plan-archive.md)을 합쳐서 판정한다."""
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MARK = "<!-- ttuk-records -->\n# 작업 기록\n"


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, REPO / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


plan = load("ttuk_plan_table", ".claude/skills/context/scripts/plan.py")

STANDARD = """# 작업 계획

| ID | 작업 | 도메인 | 요구사항 | 의존 | 작업 위치 | 상태 |
|----|------|--------|----------|------|-----------|------|
| W01 | 이력 조회 | 재고 | FR-1 | - | feat/history | 진행 |
| W02 | 분류 규칙 | 재고 | FR-2 | W01 | - | 대기 |
"""

TEAM = """# 작업 계획

## 진행 방향

| ID | 방향 | 내용 | 시점 |
|---|---|---|---|
| D1 | 화면 우선 | 조회 화면부터 | 9월 |

## 작업표

| ID | 작업 | 시트 No | 담당 | 의존 | 작업 위치 | 상태 | 비고 |
|---|---|---|---|---|---|---|---|
| W10 | 건물 목록 | 12 | 홍길동 | - | feat/bld-list | 진행 | PR 리뷰 중 |
| W11 | 건물 상세 | 13 | - | W10 | - | 대기 | |
"""


def rows_of(text):
    return plan.parse_plan(text)


class ParsePlanTests(unittest.TestCase):
    def test_standard_columns_parse_as_before(self):
        rows = rows_of(STANDARD)
        self.assertEqual([row["ID"] for row in rows], ["W01", "W02"])
        self.assertEqual(rows[0], {"ID": "W01", "작업": "이력 조회", "도메인": "재고", "요구사항": "FR-1",
                                   "의존": "-", "작업 위치": "feat/history", "상태": "진행"})

    def test_columns_are_found_by_name_so_extra_columns_and_order_do_not_matter(self):
        rows = rows_of(TEAM)
        self.assertEqual([row["ID"] for row in rows], ["W10", "W11"])
        self.assertEqual(rows[0]["담당"], "홍길동")
        self.assertEqual(rows[0]["시트 No"], "12")
        self.assertEqual(rows[0]["비고"], "PR 리뷰 중")
        self.assertEqual(plan.check(rows), [])

    def test_a_table_without_the_core_columns_is_not_the_plan(self):
        # TEAM의 첫 표(ID·방향·내용·시점)는 건너뛰고 작업표를 찾는다.
        self.assertEqual(rows_of(TEAM)[0]["작업"], "건물 목록")

    def test_missing_core_column_names_what_is_missing(self):
        renamed = TEAM.replace("| 의존 |", "| 선행 |")
        with self.assertRaises(ValueError) as caught:
            rows_of(renamed)
        self.assertIn("의존", str(caught.exception))

    def test_text_without_any_table_is_rejected(self):
        with self.assertRaises(ValueError):
            rows_of("# 작업 계획\n\n아직 표가 없다\n")

    def test_row_with_wrong_cell_count_is_rejected(self):
        with self.assertRaises(ValueError):
            rows_of(STANDARD + "| W03 | 열이 모자란 행 | 재고 |\n")

    def test_status_must_be_one_of_the_four_values(self):
        rows = rows_of(TEAM.replace("| 진행 | PR 리뷰 중 |", "| 완료 (PR 머지, 검증 끝) | |"))
        self.assertTrue(any("W10" in error and "상태" in error for error in plan.check(rows)))


class ArchiveTests(unittest.TestCase):
    ARCHIVE = """# 끝난 작업

| ID | 작업 | 도메인 | 요구사항 | 의존 | 작업 위치 | 상태 |
|---|---|---|---|---|---|---|
| W00 | 기초 스키마 | 공통 | 재고:FR-0 | - | feat/base | 완료 |
| W05 | 옛 배치 | 재고 | FR-9 | - | - | 폐기 |
"""

    def test_dependency_on_an_archived_finished_work_is_satisfied(self):
        rows = rows_of(STANDARD.replace("| FR-1 | - |", "| FR-1 | W00 |"))
        archived = rows_of(self.ARCHIVE)
        self.assertEqual(plan.check(rows, archived), [])
        self.assertTrue(any("W00" in error for error in plan.check(rows)))

    def test_dependency_on_an_archived_discarded_work_is_an_error(self):
        rows = rows_of(STANDARD.replace("| FR-1 | - |", "| FR-1 | W05 |"))
        self.assertTrue(any("폐기" in error for error in plan.check(rows, rows_of(self.ARCHIVE))))

    def test_an_id_used_in_both_files_is_a_duplicate(self):
        archived = rows_of(self.ARCHIVE.replace("| W00 |", "| W01 |"))
        self.assertTrue(any("중복" in error and "W01" in error for error in plan.check(rows_of(STANDARD), archived)))

    def test_the_archive_holds_only_finished_or_discarded_rows(self):
        archived = rows_of(self.ARCHIVE.replace("| 완료 |", "| 진행 |"))
        self.assertTrue(any("보관" in error and "W00" in error for error in plan.check(rows_of(STANDARD), archived)))

    def test_next_id_counts_both_files(self):
        self.assertEqual(plan.next_id(rows_of(STANDARD), rows_of(self.ARCHIVE)), "W06")
        self.assertEqual(plan.next_id(rows_of(STANDARD)), "W03")
        self.assertEqual(plan.next_id([]), "W01")

    def test_ready_work_counts_archived_predecessors_and_skips_archived_rows(self):
        rows = rows_of(STANDARD.replace("| FR-2 | W01 |", "| FR-2 | W00 |"))
        ledger = [{"domain": "재고", "id": f"FR-{n}", "text": "요구", "status": "✅" if n == 0 else "⬜"} for n in (0, 1, 2)]
        ledger.append({"domain": "재고", "id": "FR-9", "text": "없앤 요구", "status": "🚫"})
        result = plan.analyze(rows, ledger, rows_of(self.ARCHIVE))
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["ready"], ["W02"])
        self.assertEqual(result["blocked"], [])


class LedgerColumnsTests(unittest.TestCase):
    def test_plan_without_ledger_columns_still_reports_ready_and_blocked(self):
        rows = rows_of(TEAM.replace("| 진행 | PR 리뷰 중 |", "| 완료 | |"))
        result = plan.analyze(rows, [{"domain": "건물", "id": "FR-1", "text": "요구", "status": "⬜"}])
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["ready"], ["W11"])
        self.assertEqual(result["unassigned"], [])
        self.assertIn("도메인", result["ledger-check"])

    def test_blocked_work_names_the_unfinished_predecessor(self):
        result = plan.analyze(rows_of(TEAM), [])
        self.assertEqual(result["blocked"], [{"id": "W11", "dependencies": ["W10"]}])

    def test_plan_with_ledger_columns_is_checked_against_the_ledger(self):
        result = plan.analyze(rows_of(STANDARD), [{"domain": "재고", "id": "FR-1", "text": "요구", "status": "⬜"}])
        self.assertTrue(any("FR-2" in error for error in result["errors"]))
        self.assertNotIn("ledger-check", result)


SPLIT = STANDARD + """
## 2단계

| ID | 작업 | 도메인 | 요구사항 | 의존 | 작업 위치 | 상태 | 비고 |
|----|------|--------|----------|------|-----------|------|------|
| W03 | 마감 | 정산 | FR-3 | W02 | - | 대기 | |
"""


class SplitPlanTests(unittest.TestCase):
    """단계마다 표를 나눠 쓴 계획표."""

    def test_rows_of_every_work_table_are_read(self):
        self.assertEqual([row["ID"] for row in rows_of(SPLIT)], ["W01", "W02", "W03"])

    def test_next_id_does_not_repeat_a_number_used_in_a_later_table(self):
        self.assertEqual(plan.next_id(rows_of(SPLIT)), "W04")

    def test_split_tables_are_told_as_a_warning(self):
        self.assertTrue(any("2개로 나뉘어" in warning for warning in plan.layout_warnings(SPLIT)))

    def test_work_table_with_other_column_names_is_told_not_skipped_quietly(self):
        text = SPLIT.replace("| W03 | 마감 |", "| W03 | 마감 |").replace(
            "| ID | 작업 | 도메인 | 요구사항 | 의존 | 작업 위치 | 상태 | 비고 |",
            "| ID | 작업 | 도메인 | 요구사항 | 막힌 이유 | 작업 위치 | 상태 | 비고 |")
        self.assertEqual([row["ID"] for row in rows_of(text)], ["W01", "W02"])
        self.assertTrue(any("의존 열이 없어 읽지 않았습니다" in warning for warning in plan.layout_warnings(text)))

    def test_tables_inside_the_archived_body_are_not_rows(self):
        archive = STANDARD.replace("| 진행 |", "| 완료 |").replace("| 대기 |", "| 폐기 |") + (
            "\n## 예전 계획표의 본문\n\n" + SPLIT.split("## 2단계\n\n")[1].replace("| 대기 | |", "| 대기 | | 넘치는 칸 |"))
        self.assertEqual([row["ID"] for row in rows_of(archive)], ["W01", "W02"])

    def test_example_table_in_a_code_block_is_not_read(self):
        example = "\n```\n" + SPLIT.split("## 2단계\n\n")[1].replace("| W03 |", "| W99 |") + "```\n"
        self.assertEqual([row["ID"] for row in rows_of(example + STANDARD + example)], ["W01", "W02"])
        # 닫지 않은 코드 블록 때문에 뒤의 작업이 숨으면 안 된다.
        self.assertEqual([row["ID"] for row in rows_of("```\n" + SPLIT)], ["W01", "W02", "W03"])

    def test_ledger_check_is_skipped_when_one_table_lacks_the_columns(self):
        text = STANDARD + "\n## 2단계\n\n| ID | 작업 | 의존 | 작업 위치 | 상태 |\n|---|---|---|---|---|\n| W03 | 마감 | - | - | 대기 |\n"
        result = plan.analyze(rows_of(text), [])
        self.assertIn("건너뜀", result["ledger-check"])
        self.assertEqual(result["ready"], ["W03"])


class LayoutTests(unittest.TestCase):
    def test_a_plan_with_only_the_table_and_dependency_notes_has_no_warnings(self):
        text = STANDARD + "\n## 의존 근거\n- W02 → W01: 분류가 이력을 쓴다\n"
        self.assertEqual(plan.layout_warnings(text), [])

    def test_text_outside_the_table_is_reported(self):
        text = STANDARD + "\n## 9월 진행 메모\n\n이번 주에는 W01을 끝냈다.\n다음 주에는 W02를 한다.\n"
        warnings = plan.layout_warnings(text)
        self.assertEqual(len(warnings), 1)
        self.assertIn("표 밖", warnings[0])

    def test_a_long_cell_is_reported(self):
        long_task = "설명이 길어진 작업 " * 30
        warnings = plan.layout_warnings(STANDARD.replace("이력 조회", long_task))
        self.assertTrue(any("W01" in warning for warning in warnings))


@unittest.skipUnless(shutil.which("git"), "Git 필요")
class ProjectTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory(prefix="ttuk 계획표 ")
        self.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name).resolve()
        (self.root / "dev").mkdir()
        (self.root / "dev/README.md").write_text(MARK, encoding="utf-8")

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def cli(self):
        return subprocess.run([sys.executable, str(REPO / ".claude/skills/context/scripts/plan.py"),
                               "--project-root", str(self.root)], capture_output=True, encoding="utf-8")

    def test_cli_reads_the_plan_and_its_archive_in_the_new_folder(self):
        self.write("dev/plan.md", STANDARD.replace("| FR-1 | - |", "| FR-1 | W00 |"))
        self.write("dev/plan-archive.md", ArchiveTests.ARCHIVE)
        self.write("context/재고/status.md", "## 요구사항 원장\n\n| ID | 요구사항 | AC | 상태 | PR |\n|---|---|---|---|---|\n"
                   "| FR-0 | 기초 | - | ✅ | #1 |\n| FR-1 | 이력 | - | ⬜ | - |\n| FR-2 | 분류 | - | ⬜ | - |\n| FR-9 | 없앤 요구 | - | 🚫 | - |\n")
        proc = self.cli()
        result = json.loads(proc.stdout)
        self.assertEqual((proc.returncode, result["errors"]), (0, []), proc.stdout + proc.stderr)
        self.assertEqual(result["plan"], "dev/plan.md")
        self.assertEqual(result["archive"], "dev/plan-archive.md")
        self.assertEqual(result["blocked"], [{"id": "W02", "dependencies": ["W01"]}])
        # 새 작업의 번호는 보관 파일의 끝난 작업까지 세어 정한다.
        self.assertEqual(result["next-id"], "W06")

    def test_cli_reads_a_team_plan_without_ledger_columns(self):
        self.write("dev/plan.md", TEAM)
        proc = self.cli()
        result = json.loads(proc.stdout)
        self.assertEqual((proc.returncode, result["errors"]), (0, []), proc.stdout + proc.stderr)
        self.assertEqual(result["blocked"], [{"id": "W11", "dependencies": ["W10"]}])
        self.assertIsNone(result["archive"])


team = load("ttuk_team_work_plan", "scripts/team-work.py")


class TeamWorkPlanTests(unittest.TestCase):
    ARCHIVE = "| ID | 작업 | 의존 | 작업 위치 | 상태 |\n|---|---|---|---|---|\n| W09 | 기초 화면 | - | feat/base | 완료 |\n"

    def test_team_plan_with_extra_columns_is_readable_for_claims(self):
        row, incomplete = team.plan_rows(TEAM, "W11")
        self.assertEqual((row["작업"], row["담당"], incomplete), ("건물 상세", "-", ["W10"]))

    def test_archived_predecessor_counts_as_finished(self):
        text = TEAM.replace("| - | W10 | - | 대기 |", "| - | W09 | - | 대기 |")
        self.assertEqual(team.plan_rows(text, "W11", self.ARCHIVE)[1], [])
        with self.assertRaises(ValueError):
            team.plan_rows(text, "W11")

    def test_a_claim_may_set_owner_location_and_state_of_one_row_only(self):
        claimed = TEAM.replace("| W11 | 건물 상세 | 13 | - | W10 | - | 대기 | |",
                               "| W11 | 건물 상세 | 13 | 김철수 | W10 | feat/bld-detail | 진행 | |")
        self.assertTrue(team.selected_row_only(TEAM, claimed, "W11"))
        renamed = claimed.replace("건물 상세", "건물 상세와 수정")
        self.assertFalse(team.selected_row_only(TEAM, renamed, "W11"))
        other = claimed.replace("| W10 | 건물 목록 | 12 | 홍길동 |", "| W10 | 건물 목록 | 12 | 다른 사람 |")
        self.assertFalse(team.selected_row_only(TEAM, other, "W11"))


@unittest.skipUnless(shutil.which("git"), "Git 필요")
class TeamWorkInspectTests(ProjectTests):
    def setUp(self):
        super().setUp()
        self.git = lambda *args: subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=self.root,
                                                check=True, capture_output=True, encoding="utf-8")
        self.git("init", "-q", "-b", "feat/bld-detail")
        self.git("config", "user.name", "Ttuk Ttak fixture")
        self.git("config", "user.email", "ttuk@example.invalid")

    def save(self):
        self.git("add", "-A")
        self.git(*("com" + "mit -qm 계획").split())

    def test_inspect_reads_plan_and_archive_from_the_new_folder(self):
        self.write("dev/plan.md", TEAM.replace("| - | W10 | - | 대기 |", "| - | W09 | - | 대기 |"))
        self.write("dev/plan-archive.md", TeamWorkPlanTests.ARCHIVE)
        self.save()
        result = team.inspect(self.root, "W11")
        self.assertEqual((result["action"], result["incomplete-predecessors"]), ("start-local", []))
        self.assertEqual(result["row"]["작업"], "건물 상세")

    def test_inspect_blocks_while_the_predecessor_is_in_progress(self):
        self.write("dev/plan.md", TEAM)
        self.save()
        result = team.inspect(self.root, "W11")
        self.assertEqual((result["action"], result["incomplete-predecessors"]), ("blocked", ["W10"]))


if __name__ == "__main__":
    unittest.main()
