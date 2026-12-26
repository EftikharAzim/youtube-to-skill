"""Offline unit tests for scripts/validate_skill.py."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_parse import ROOT, load_script

vs = load_script("validate_skill")


def make_valid_kb(base: Path, name: str = "yt-demo-talk") -> Path:
    skill = base / name
    (skill / "chapters").mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        f"---\nname: {name}\n"
        "description: Demo knowledge base for unit testing.\n---\n\n"
        "# Demo Talk\n\n"
        "## Core Frameworks & Mental Models\n- Rule one (0:10)\n\n"
        "## Chapter Index\n- [ch01](chapters/ch01-intro.md)\n\n"
        "## Topic Index\n- **Rule** → ch01\n\n"
        "## Scope & Limits\nBuilt from manual captions.\n",
        encoding="utf-8",
    )
    (skill / "chapters" / "ch01-intro.md").write_text(
        "# Chapter 1: Intro\n\n**Watch**: https://example.test/watch?v=1&t=0s\n\nKey idea (1:05).\n",
        encoding="utf-8",
    )
    for supp in ("glossary.md", "patterns.md", "cheatsheet.md"):
        (skill / supp).write_text(f"# {supp}\n", encoding="utf-8")
    return skill


class TestValidateSkill(unittest.TestCase):
    def test_example_skill_passes_strict(self):
        example = ROOT / "examples" / "yt-shpilevoy-atomic-git"
        report = vs.validate_skill(example, entry_name="SKILL.example.md")
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["warnings"], [])
        self.assertTrue(report["ok"])

    def test_repo_root_passes_strict(self):
        report = vs.validate_skill(ROOT)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["warnings"], [])
        self.assertTrue(report["ok"])

    def test_bad_name_and_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            skill = Path(td) / "demo-skill"
            skill.mkdir()
            (skill / "SKILL.md").write_text(
                "---\nname: Bad_Name\ndescription: Valid description.\n---\n",
                encoding="utf-8",
            )
            report = vs.validate_skill(skill)
            self.assertFalse(report["ok"])
            self.assertTrue(any("invalid skill name" in e for e in report["errors"]))

            (skill / "SKILL.md").write_text(
                "---\nname: other-name\ndescription: Valid description.\n---\n",
                encoding="utf-8",
            )
            report2 = vs.validate_skill(skill)
            self.assertTrue(any("does not match directory" in e for e in report2["errors"]))

    def test_missing_and_oversized_description(self):
        with tempfile.TemporaryDirectory() as td:
            skill = Path(td) / "demo-skill"
            skill.mkdir()
            (skill / "SKILL.md").write_text("---\nname: demo-skill\n---\n", encoding="utf-8")
            report = vs.validate_skill(skill)
            self.assertTrue(any("missing required frontmatter key 'description'" in e for e in report["errors"]))

            long_desc = "a" * 1025
            (skill / "SKILL.md").write_text(
                f"---\nname: demo-skill\ndescription: {long_desc}\n---\n",
                encoding="utf-8",
            )
            report2 = vs.validate_skill(skill)
            self.assertTrue(any("exceeds 1024 chars" in e for e in report2["errors"]))

    def test_broken_link_orphan_chapter_and_missing_timestamp(self):
        with tempfile.TemporaryDirectory() as td:
            skill = make_valid_kb(Path(td))
            (skill / "SKILL.md").write_text(
                (skill / "SKILL.md").read_text(encoding="utf-8") + "\nSee [missing](nope.md).\n",
                encoding="utf-8",
            )
            (skill / "chapters" / "ch02-orphan.md").write_text(
                "# Chapter 2\n\nNo timestamps anywhere here.\n",
                encoding="utf-8",
            )
            report = vs.validate_skill(skill)
            self.assertFalse(report["ok"])
            self.assertTrue(any("broken relative link 'nope.md'" in e for e in report["errors"]))
            self.assertTrue(any("orphan chapter" in e and "ch02-orphan.md" in e for e in report["errors"]))
            self.assertTrue(any("missing timestamp citation" in e and "ch02-orphan.md" in e for e in report["errors"]))

    def test_over_budget_entry_warns_and_fails_strict(self):
        with tempfile.TemporaryDirectory() as td:
            skill = make_valid_kb(Path(td))
            filler = "word " * 3600
            (skill / "SKILL.md").write_text(
                (skill / "SKILL.md").read_text(encoding="utf-8") + "\n" + filler + "\n",
                encoding="utf-8",
            )
            report = vs.validate_skill(skill)
            self.assertTrue(report["ok"])
            self.assertTrue(any("exceeds 4500" in w for w in report["warnings"]))

            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "validate_skill.py"), str(skill), "--strict"],
                capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 1)

    def test_cli_json_output(self):
        example = ROOT / "examples" / "yt-shpilevoy-atomic-git"
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate_skill.py"),
             str(example), "--entry", "SKILL.example.md", "--strict", "--json"],
            capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["stats"]["chapters"], 4)

    def test_relative_link_escape_and_entry_escape_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            parent = Path(td)
            (parent / "outside.md").write_text("# Outside\n", encoding="utf-8")
            skill = make_valid_kb(parent)
            (skill / "SKILL.md").write_text(
                (skill / "SKILL.md").read_text(encoding="utf-8") + "\n[escape](../outside.md)\n",
                encoding="utf-8",
            )
            report = vs.validate_skill(skill)
            self.assertFalse(report["ok"])
            self.assertTrue(any("escapes skill directory" in e for e in report["errors"]))

            entry_escape = vs.validate_skill(skill, entry_name="../outside.md")
            self.assertFalse(entry_escape["ok"])
            self.assertTrue(any("entry path escapes skill directory" in e for e in entry_escape["errors"]))

    def test_orphan_chapter_mentioned_only_in_code_fence_still_flagged(self):
        with tempfile.TemporaryDirectory() as td:
            skill = make_valid_kb(Path(td))
            (skill / "chapters" / "ch02-orphan.md").write_text(
                "# Chapter 2\n\nKey note (2:00).\n",
                encoding="utf-8",
            )
            (skill / "SKILL.md").write_text(
                (skill / "SKILL.md").read_text(encoding="utf-8")
                + "\n```text\nchapters/ch02-orphan.md\n```\n",
                encoding="utf-8",
            )
            report = vs.validate_skill(skill)
            self.assertFalse(report["ok"])
            self.assertTrue(any("orphan chapter" in e and "ch02-orphan.md" in e for e in report["errors"]))

    def test_invalid_utf8_markdown_reports_error_cleanly(self):
        with tempfile.TemporaryDirectory() as td:
            skill = make_valid_kb(Path(td))
            (skill / "bad.md").write_bytes(b"\xff\xfe\x00")
            report = vs.validate_skill(skill)
            self.assertFalse(report["ok"])
            self.assertTrue(any("could not read as UTF-8" in e and "bad.md" in e for e in report["errors"]))

    def test_invalid_watch_url_fails(self):
        with tempfile.TemporaryDirectory() as td:
            skill = make_valid_kb(Path(td))
            ch = skill / "chapters" / "ch01-intro.md"
            ch.write_text("# Chapter 1\n\n**Watch**: not-a-url\n\nPoint (0:10).\n", encoding="utf-8")
            report = vs.validate_skill(skill)
            self.assertFalse(report["ok"])
            self.assertTrue(any("invalid '**Watch**:' URL" in e for e in report["errors"]))

    def test_unreferenced_asset_warns_and_referenced_asset_passes(self):
        with tempfile.TemporaryDirectory() as td:
            skill = make_valid_kb(Path(td))
            assets = skill / "assets"
            assets.mkdir()
            (assets / "diagram.png").write_bytes(b"png")
            report = vs.validate_skill(skill)
            self.assertTrue(report["ok"])
            self.assertTrue(any("unreferenced asset image: assets/diagram.png" in w for w in report["warnings"]))

            ch = skill / "chapters" / "ch01-intro.md"
            ch.write_text(
                ch.read_text(encoding="utf-8") + "\n![diagram](../assets/diagram.png)\n",
                encoding="utf-8",
            )
            report2 = vs.validate_skill(skill)
            self.assertEqual(report2["errors"], [])
            self.assertEqual(report2["warnings"], [])

    def test_inline_watch_mention_in_prose_does_not_false_positive(self):
        with tempfile.TemporaryDirectory() as td:
            skill = make_valid_kb(Path(td))
            ch = skill / "chapters" / "ch01-intro.md"
            ch.write_text(
                "# Chapter 1\n\n"
                "**Watch**: https://example.test/watch?v=1&t=0s\n\n"
                "Add a **Watch**: link at the top. Point (0:10).\n",
                encoding="utf-8",
            )
            report = vs.validate_skill(skill)
            self.assertEqual(report["errors"], [])
            self.assertEqual(report["warnings"], [])

            ch.write_text(
                "# Chapter 1\n\n"
                "Mention **Watch**: not-a-url inline. Point (0:10).\n",
                encoding="utf-8",
            )
            report2 = vs.validate_skill(skill)
            self.assertEqual(report2["errors"], [])
            self.assertTrue(any("missing '**Watch**:' source link" in w for w in report2["warnings"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
