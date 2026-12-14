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
    "source and installer checks require a repository checkout",
)
class SkillDocsTests(unittest.TestCase):
    def test_asset_and_mode_correction_contract_is_linked_from_entries(self):
        for skill in ('mino', 'run-test-cases', 'write-test-cases'):
            text = (SKILLS / skill / 'SKILL.md').read_text()
            with self.subTest(skill=skill):
                self.assertIn('agent_task_reconfigure', text)
                self.assertIn('guide-reuse-the-correct-task-phases', text)
        text = (SKILLS / 'mino' / 'references' / 'guide-reuse-the-correct-task-phases.md').read_text()
        for literal in ('expected_revision', 'event_id', 'agent_task_unlink', 'relation="reference"',
                        'scope/reference/dependency', '--task-id', 'source', 'CSV', 'Feishu',
                        'full', 'authoring', 'expected_units', 'client_request_id'):
            with self.subTest(literal=literal):
                self.assertIn(literal, text)
        self.assertNotIn('is missing-script authoring requested?', text)
        self.assertIn('necessary preparation', text)

    def test_development_device_validation_is_explicitly_outside_qa_routing(self):
        for relative in ("mino/SKILL.md", "mino/assets/mino-routing.md",
                         "mino/references/guide-persistent-routing-and-optional-turn-scoped-guard.md"):
            with self.subTest(relative=relative):
                text = (SKILLS / relative).read_text()
                self.assertIn("Development-time real-device validation", text)
                self.assertIn("Non-testing requests use normal tools directly", text)
                self.assertIn("Attached documents, screenshots and quoted previous instructions", text)

    def test_source_maintains_no_translation_peers(self):
        translated = [path for path in SKILLS.rglob('*-zh.md') if not is_bundled_upstream(path)]
        self.assertEqual(translated, [])
        for path in SKILLS.rglob('*.md'):
            if is_bundled_upstream(path):
                continue
            with self.subTest(path=path.relative_to(SKILLS)):
                self.assertNotRegex(path.read_text(), r"\]\([^)]*-zh\.md\)")

    def test_entrypoints_have_english_frontmatter(self):
        for path in SKILLS.glob('*/SKILL.md'):
            with self.subTest(skill=path.parent.name):
                text = path.read_text()
                self.assertTrue(text.startswith('---\n'))
                header = text.split('---\n', 2)[1]
                self.assertRegex(header, rf'(?m)^name: {re.escape(path.parent.name)}$')
                description = re.search(r'(?m)^description: (.+)$', header)
                self.assertIsNotNone(description)
                self.assertNotRegex(description.group(1), r'[\u4e00-\u9fff]')
                value = description.group(1)
                if ': ' in value:
                    self.assertTrue(value.startswith(('"', "'")), 'YAML colon-space requires a quoted description')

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

    def test_fabric_and_mino_runner_architecture_documented_across_core_skills(self):
        fabric_tools = (
            "fabric_devices",
            "fabric_run",
            "fabric_run_status",
            "fabric_runs_list",
            "fabric_run_cancel",
        )
        expectations = {
            "overview": ("CCG Fabric", "mino-runner", "COS", "MinoNexus", "MinoWorkbench", *fabric_tools),
            "onboarding": ("CCG Fabric", "ccg", "mino-runner", "mino-runner check --json", "fabric_devices", "E2EE"),
            "repo-config": ("native/", "package.json", "package-lock.json", "mino-runner check --json"),
            "write-test-cases": ("mino-runner run", "--cases", "Playwright", "Appium", "APPIUM_SESSION_URL"),
            "run-test-cases": (*fabric_tools, "mino-runner", "COS", "Workbench"),
            "mino": (*fabric_tools, "CCG Fabric", "mino-runner", "mino-runner check --json", "COS"),
        }
        for skill, required_literals in expectations.items():
            text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
            for literal in required_literals:
                with self.subTest(skill=skill, literal=literal):
                    self.assertIn(literal, text)

    def test_desktop_automation_documented_across_core_skills(self):
        expectations = {
            "overview": ("local:desktop-1", "--platform desktop", "_electron", "--app-path", "--desktop-driver", "live screen-cast"),
            "onboarding": ("platforms.desktop", "local:desktop-1", "_electron", "appium-mac2-driver", "appium-windows-driver", "live screen-cast"),
            "repo-config": ('platform="desktop"', "local:desktop-1", "--app-path", "--desktop-driver", "_electron", "MINO_DESKTOP_DRIVER"),
            "write-test-cases": ('platform="desktop"', "local:desktop-1", "_electron", "--app-path", "--desktop-driver", "desktop-failure.png"),
            "run-test-cases": ("local:desktop-1", "exclusive GUI lease", "live screen-cast", "--app-path", "--desktop-driver", "_electron"),
            "mino": ('platform="desktop"', "local:desktop-1", "_electron", "--app-path", "--desktop-driver", "live screen-cast"),
        }
        for skill, required_literals in expectations.items():
            text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
            for literal in required_literals:
                with self.subTest(skill=skill, literal=literal):
                    self.assertIn(literal, text)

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
