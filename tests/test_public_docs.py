import json
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLAUDE_MANIFEST = ROOT / ".claude-plugin" / "plugin.json"
CODEX_MANIFEST = ROOT / ".codex-plugin" / "plugin.json"
MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"
CODEX_MARKETPLACE = ROOT / ".agents" / "plugins" / "marketplace.json"
README = ROOT / "README.md"
INDEX = ROOT / "index.html"
SKILLS = ROOT / ".claude" / "skills"
SKILL_COUNT = 11


class BalancedHtmlParser(HTMLParser):
    VOID_ELEMENTS = {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }

    def __init__(self):
        super().__init__()
        self.stack = []
        self.errors = []
        self.image_labels = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if attributes.get("role") == "img":
            self.image_labels.append(attributes.get("aria-label", ""))
        if tag not in self.VOID_ELEMENTS:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack:
            self.errors.append(f"unexpected closing tag: {tag}")
            return
        expected = self.stack.pop()
        if expected != tag:
            self.errors.append(f"expected closing tag {expected}, got {tag}")


class PublicDocsTests(unittest.TestCase):
    def read(self, path: Path) -> str:
        self.assertTrue(path.is_file(), f"required public file is missing: {path}")
        return path.read_text(encoding="utf-8")

    def load_json(self, path: Path) -> dict:
        return json.loads(self.read(path))

    def test_public_manifests_publish_matching_release_versions(self):
        version = self.load_json(CLAUDE_MANIFEST)["version"]
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        self.assertEqual(self.load_json(CODEX_MANIFEST)["version"], version)

        marketplace = self.load_json(MARKETPLACE)
        plugin = next(
            item for item in marketplace["plugins"] if item["name"] == "ttuk-ttak"
        )
        self.assertEqual(plugin["version"], version)

    def test_every_manifest_publishes_the_same_name(self):
        for path in (CLAUDE_MANIFEST, CODEX_MANIFEST, MARKETPLACE, CODEX_MARKETPLACE):
            manifest = self.load_json(path)
            names = {manifest["name"], *(item["name"] for item in manifest.get("plugins", []))}
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                self.assertEqual(names, {"ttuk-ttak"})

    def test_readme_publishes_the_current_skills(self):
        readme = self.read(README)
        names = sorted(path.parent.name for path in SKILLS.glob("*/SKILL.md") if path.parent.name != "skill-creator")
        self.assertEqual(len(names), SKILL_COUNT)
        for name in names:
            with self.subTest(skill=name):
                # 구성도의 줄이나 표의 첫 칸에 있어야 한다. 본문에 나오는 `context/` 같은 말은 스킬 소개가 아니다.
                self.assertRegex(readme, rf"(?m)^(?:[│├└─ ]*{re.escape(name)} {{2,}}\S|\| *`{re.escape(name)}` *\|)")
        # 5.0.0에서 뺀 스킬과 그 안내서를 가리키지 않는다.
        for name in ("visualize", "setup"):
            with self.subTest(removed=name):
                self.assertNotRegex(readme, rf"(?<![\w-]){name}(?![\w-])")
        self.assertFalse((ROOT / "docs/visualize-guide.md").exists())

    def test_install_commands_point_to_the_manifest_repository(self):
        repository = self.load_json(CLAUDE_MANIFEST)["repository"].removeprefix("https://github.com/")
        for name in ("README.md", "index.html", "docs/codex-guide.md", "tests/codex-smoke.md", ".claude/rules/harness-codex.md"):
            commands = re.findall(r"plugin marketplace add ([\w.-]+/[\w.-]+)", self.read(ROOT / name))
            with self.subTest(path=name):
                self.assertTrue(commands, "marketplace install command is missing")
                self.assertEqual(set(commands), {repository})

    def test_readme_links_and_images_exist(self):
        targets = re.findall(r'\]\(([^)#\s]+)[^)]*\)|src="([^"]+)"', self.read(README))
        for target in filter(None, (markdown or html for markdown, html in targets)):
            if "://" not in target:
                with self.subTest(target=target):
                    self.assertTrue((ROOT / target).exists())

    def test_github_pages_lists_the_current_skills_with_accessible_examples(self):
        page = self.read(INDEX)
        self.assertIn('id="skills"', page)
        # 전체에서 총괄 진입점(work) 하나를 뺀 수가 전문 스킬이다.
        self.assertIn(f"총괄 진입점 1개 + 전문 스킬 {SKILL_COUNT - 1}개", page)
        self.assertIn(f"{SKILL_COUNT - 1}개 전문 스킬", page)
        self.assertNotIn("visualize", page)

        parser = BalancedHtmlParser()
        parser.feed(page)
        self.assertTrue(parser.image_labels, "terminal examples are expected on the page")
        self.assertTrue(all(parser.image_labels), "terminal examples need accessible labels")

    def test_github_pages_html_is_balanced_without_script_runtime(self):
        page = self.read(INDEX)
        parser = BalancedHtmlParser()
        parser.feed(page)
        parser.close()

        self.assertEqual(parser.errors, [])
        self.assertEqual(parser.stack, [])
        self.assertNotRegex(page, r"(?i)<script\b")
        self.assertNotRegex(page, r"(?i)(?:cdn\.jsdelivr\.net|unpkg\.com)/.*mermaid")


if __name__ == "__main__":
    unittest.main()
