"""work 전수조사(2026-11-09)의 tdd 쪽 계약 회귀 검사 중 슬림화 뒤에도 유효한 것만 남긴다.

각 검사 이름에 결함 ID(fNN)를 붙였다. 실제 모델 세션의 행동(질문 UI·도구 호출)은 이 검사가 증명하지 않는다.
"""

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TDD = ROOT / ".claude/skills/tdd"
GOLDEN = ROOT / "tests/golden-scenarios.md"


def line_with(text: str, *needles: str) -> str:
    return next(line for line in text.splitlines() if all(needle in line for needle in needles))


def description() -> str:
    meta = (TDD / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[1]
    return line_with(meta, "description:")


class EntryDescriptionTests(unittest.TestCase):
    def test_f02_description_targets_explicit_tdd_handoff_and_resume(self):
        text = description()
        for needle in ("TDD", "work", "재개"):
            self.assertIn(needle, text)
        self.assertNotIn("기능 개발·버그 수정의 TDD 실행", text)
        self.assertRegex(text, r"일반[^.]*work", "일반 개발 요청은 work가 먼저 받는다")


class LegacyAndReferenceTests(unittest.TestCase):
    def test_f32_removed_dev_skill_is_never_called(self):
        # 작업 기록 폴더도 dev다. `dev/plan.md`처럼 경로로 쓴 것은 맞고, 없앤 스킬을 부르는 것만 막는다.
        call = r"(?<![\w./-])/dev(?![\w:/.-])|ttuk-ttak:dev(?![\w-])"
        for path in (*sorted(TDD.rglob("*.md")), GOLDEN):
            for line in path.read_text(encoding="utf-8").splitlines():
                with self.subTest(path=path.name, line=line[:50]):
                    self.assertNotRegex(line, call)


if __name__ == "__main__":
    unittest.main()
