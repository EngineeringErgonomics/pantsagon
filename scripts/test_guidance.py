import unittest

from check_guidance import guidance, patch_checks, regressions


class Guidance(unittest.TestCase):
    def test_diff_only_credits_added_test_lines(self) -> None:
        patch = (
            "diff --git a/app.py b/app.py\n+++ b/app.py\n+assert x\n"
            "diff --git a/tests/foo.py b/tests/foo.py\n+++ b/tests/foo.py\n"
            "-assert removed\n+assert added\n"
        )
        paths, changes = patch_checks(patch)
        self.assertEqual(paths, ["app.py", "tests/foo.py"])
        self.assertEqual(changes, ["+assert added"])

    def test_reserved_paths(self):
        for path in (
            "AGENTS.md",
            "x/Agents.override.md",
            ".cursorrules",
            ".cursor/rules/x.mdc",
            "packages/web/.agents/skills/one/SKILL.md",
            ".claude/commands/task.txt",
            ".github/instructions/css.instructions.md",
            ".codex/skills/a/reference.txt",
            "docs/plans/change.md",
            "docs/architecture/rationale.md",
            "docs/specs/new.rst",
        ):
            self.assertTrue(guidance(path), path)

    def test_public_and_executable_files(self):
        for path in (
            "README.md",
            "src/content/blog/agents-guide.md",
            "specs/events.json",
            "docs/architecture/diagram.mmd",
            "tests/v1.json",
            "scripts/my_agent.py",
        ):
            self.assertFalse(guidance(path), path)

    def test_fix_requires_a_regression(self):
        self.assertFalse(regressions("fix(ui): repair panel", ["panel.ts"], "-expect(v)"))
        self.assertTrue(regressions("fix: panel", ["panel.ts"], "+  expect(text).toBe('OK')"))
        self.assertTrue(
            regressions("fix: display", ["file.go"], "+func TestCorrect(t *testing.T) {")
        )
        self.assertTrue(regressions("fix: typo", ["README.md"], ""))


if __name__ == "__main__":
    unittest.main()
