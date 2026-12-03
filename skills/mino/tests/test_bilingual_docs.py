from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

REPO = Path(__file__).resolve().parents[3]
SKILLS = REPO / "skills"
SOURCE_CHECKOUT = (REPO / "VERSION").is_file() and (SKILLS / "mino" / "SKILL.md").is_file()
sys.path.insert(0, str(SKILLS / "mino" / "scripts"))
import install_skills


def prose(text: str) -> str:
    """Exclude code examples from Markdown link checks."""
    text = re.sub(r"^```[^\n]*\n.*?^```[^\n]*$", "", text, flags=re.M | re.S)
    return re.sub(r"`[^`\n]+`", "", text)


def is_bundled_upstream(path: Path) -> bool:
    """Vendored source references stay byte-identical to their pinned upstream."""
    return "upstream" in path.relative_to(SKILLS).parts


@unittest.skipUnless(
    SOURCE_CHECKOUT,
    "bilingual source and installer checks require a repository checkout",
)
class BilingualDocsTests(unittest.TestCase):
    def test_asset_and_mode_correction_contract_is_linked_from_entries(self):
        for skill in ('mino', 'run-test-cases', 'write-test-cases'):
            for suffix in ('', '-zh'):
                text = (SKILLS / skill / f'SKILL{suffix}.md').read_text()
                with self.subTest(skill=skill, suffix=suffix):
                    self.assertIn('agent_task_reconfigure', text)
                    self.assertIn('guide-reuse-the-correct-task-phases', text)
        for suffix in ('', '-zh'):
            text = (SKILLS / 'mino' / 'references' / f'guide-reuse-the-correct-task-phases{suffix}.md').read_text()
            for literal in ('expected_revision', 'event_id', 'agent_task_unlink', 'relation="reference"',
                            'scope/reference/dependency', '--task-id', 'source', 'CSV', 'Feishu',
                            'full', 'authoring', 'expected_units', 'client_request_id'):
                with self.subTest(suffix=suffix, literal=literal):
                    self.assertIn(literal, text)
        english = (SKILLS / 'mino' / 'references' / 'guide-reuse-the-correct-task-phases.md').read_text()
        chinese = (SKILLS / 'mino' / 'references' / 'guide-reuse-the-correct-task-phases-zh.md').read_text()
        self.assertNotIn('is missing-script authoring requested?', english)
        self.assertNotIn('是否要求补写缺失脚本？', chinese)
        self.assertIn('necessary preparation', english)
        self.assertIn('不再要求用户说', chinese)

    def test_every_document_has_a_language_peer(self):
        for path in SKILLS.rglob("*.md"):
            with self.subTest(path=path.relative_to(SKILLS)):
                if is_bundled_upstream(path):
                    continue
                if path.stem.endswith("-zh"):
                    peer = path.with_name(path.stem[:-3] + ".md")
                else:
                    peer = path.with_name(path.stem + "-zh.md")
                self.assertTrue(peer.is_file(), f"Missing language peer: {peer}")
                self.assertNotEqual(path.read_text(), peer.read_text())

    def test_entrypoints_have_english_frontmatter_and_reference_translation(self):
        for path in SKILLS.glob("*/SKILL.md"):
            with self.subTest(skill=path.parent.name):
                text = path.read_text()
                self.assertTrue(text.startswith("---\n"))
                header = text.split("---\n", 2)[1]
                self.assertRegex(header, rf"(?m)^name: {re.escape(path.parent.name)}$")
                description = re.search(r"(?m)^description: (.+)$", header)
                self.assertIsNotNone(description)
                self.assertNotRegex(description.group(1), r"[\u4e00-\u9fff]")
                value = description.group(1)
                if ": " in value:
                    self.assertTrue(value.startswith(('"', "'")), "YAML colon-space requires a quoted description")
                self.assertIn("SKILL-zh.md", text)

    def test_local_document_links_and_code_fences_are_valid(self):
        for path in SKILLS.rglob("*.md"):
            with self.subTest(path=path.relative_to(SKILLS)):
                if is_bundled_upstream(path):
                    continue
                text = path.read_text()
                self.assertEqual(len(re.findall(r"^```", text, flags=re.M)) % 2, 0)
                for target in re.findall(r"\[[^\]]*\]\(([^\s)]+)\)", prose(text)):
                    url = urlsplit(target)
                    if url.scheme or not url.path or "<" in target:
                        continue
                    self.assertTrue((path.parent / unquote(url.path)).exists(), target)

    def test_real_package_installs_english_only_without_duplicate_skills(self):
        expected = sorted(path.parent.name for path in SKILLS.glob("*/SKILL.md"))
        self.assertEqual(install_skills._skill_names(REPO), expected)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "skills"
            result = install_skills.install_from_source(REPO, target)
            self.assertTrue(result["ok"])
            self.assertEqual(sorted(path.parent.name for path in target.glob("*/SKILL.md")), expected)
            for original in SKILLS.rglob("*.md"):
                if original.stem.endswith("-zh"):
                    self.assertFalse((target / original.relative_to(SKILLS)).exists())
                    continue
                installed = target / original.relative_to(SKILLS)
                self.assertTrue(installed.is_file(), installed)
                expected_text = install_skills._strip_localized_references(original.read_text())
                self.assertEqual(installed.read_text(), expected_text)
            self.assertFalse(any(target.rglob("*-zh.md")))
            for installed_doc in target.rglob("*.md"):
                if installed_doc.parent == target:
                    continue
                self.assertNotRegex(installed_doc.read_text(), r"\]\([^)]*-zh\.md\)")


if __name__ == "__main__":
    unittest.main()
