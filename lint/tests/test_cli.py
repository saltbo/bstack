"""The runner narrows findings to a change, applies waivers, and exits by what is left."""

import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from bstack_lint.cli import main
from bstack_lint.config import parse_rules
from bstack_lint.model import ConfigError

CONFIG = "packs: [build]\n"


def git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


class Repository:
    def __enter__(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "config", "user.email", "t@example.com")
        git(self.root, "config", "user.name", "t")
        return self

    def __exit__(self, *_):
        self.directory.cleanup()

    def write(self, files):
        for path, text in files.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text)

    def commit(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "c")

    def lint(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main([str(self.root), "--format", "json", *args])
        return code, (json.loads(out.getvalue()) if out.getvalue() else None), err.getvalue()


class RunnerTests(unittest.TestCase):
    def test_duplicate_adr_is_reported_on_the_new_file_in_either_order(self):
        for name in ("accounts", "tokens"):
            with self.subTest(name=name), Repository() as repo:
                repo.write({"spec/lint.yaml": "packs: [project]\n", "docs/adr/0031-secret.md": "x"})
                repo.commit()
                path = f"docs/adr/0031-{name}.md"
                repo.write({path: "y"})
                git(repo.root, "add", "-A")
                code, report, _ = repo.lint("--base", "HEAD", "--rule", "project/adr-numbering")
                self.assertEqual(1, code)
                self.assertEqual([path], [f["path"] for f in report["findings"]])

    def test_a_change_is_judged_by_its_own_lines_only(self):
        with Repository() as repo:
            repo.write({"spec/lint.yaml": CONFIG, "src/a.ts": "// an old note\nexport const a = 1\n"})
            repo.commit()
            repo.write({"src/a.ts": "// an old note\nexport const a = 1\n// a new note\nexport const b = 2\n"})
            code, report, _ = repo.lint("--base", "HEAD", "--rule", "build/no-prose-comments")
            self.assertEqual(1, code)
            self.assertEqual([3], [f["line"] for f in report["findings"]])
            code, report, _ = repo.lint("--all", "--rule", "build/no-prose-comments")
            self.assertEqual([1, 3], [f["line"] for f in report["findings"]])

    def test_a_whole_repository_check_reads_only_committed_files(self):
        with Repository() as repo:
            repo.write({"spec/lint.yaml": CONFIG, "src/a.ts": "export const a = 1\n"})
            repo.commit()
            repo.write({".agent/scratch.ts": "// a note an agent left\n"})
            _, report, _ = repo.lint("--all", "--rule", "build/no-prose-comments")
            self.assertEqual([], report["findings"])

    def test_untracked_files_count_as_changed(self):
        with Repository() as repo:
            repo.write({"spec/lint.yaml": CONFIG, "README.md": "x"})
            repo.commit()
            repo.write({"src/new.ts": "// hello\n"})
            code, report, _ = repo.lint("--base", "HEAD", "--rule", "build/no-prose-comments")
            self.assertEqual(("src/new.ts", 1), (report["findings"][0]["path"], code))

    def test_a_waiver_needs_a_reason_and_silences_only_its_paths(self):
        with Repository() as repo:
            repo.write({"spec/lint.yaml": CONFIG + "waivers:\n  - {rule: build/no-prose-comments, paths: [legacy/**], reason: being moved to spec}\n",
                        "legacy/a.ts": "// old\n", "src/a.ts": "// new\n"})
            repo.commit()
            code, report, _ = repo.lint("--all", "--rule", "build/no-prose-comments")
            statuses = {f["path"]: f["status"] for f in report["findings"]}
            self.assertEqual({"legacy/a.ts": "waived", "src/a.ts": "open"}, statuses)
            self.assertEqual(1, code)
            repo.write({"spec/lint.yaml": CONFIG + "waivers:\n  - {rule: build/no-prose-comments}\n"})
            code, _, err = repo.lint("--all")
            self.assertEqual(2, code)
            self.assertIn("gives a reason", err)

    def test_warnings_and_review_items_do_not_fail_the_run(self):
        with Repository() as repo:
            repo.write({"spec/lint.yaml": CONFIG, "src/a.ts": "export const a = 1\n"})
            repo.commit()
            code, report, _ = repo.lint("--all", "--rule", "build/no-fallbacks")
            self.assertEqual(0, code)
            self.assertEqual("review", report["findings"][0]["status"])
            self.assertEqual(1, report["summary"]["review"])

    def test_project_rules_join_the_packs(self):
        with Repository() as repo:
            repo.write({"spec/lint.yaml": "packs: []\n",
                        "spec/rules/app.yaml": "- {id: app/no-auth-header, level: error, source: 'adr:0013', message: m, "
                                               "scope: {include: ['server/**']}, check: {engine: grep, pattern: Authorization}}\n",
                        "server/a.ts": "req.header('Authorization')\n", "src/a.ts": "Authorization\n"})
            repo.commit()
            code, report, _ = repo.lint("--all")
            self.assertEqual((1, ["server/a.ts"]), (code, [f["path"] for f in report["findings"]]))

    def test_a_judgment_cannot_block(self):
        with self.assertRaisesRegex(ConfigError, "at most a warning"):
            parse_rules("- {id: x, level: error, source: s, message: m, check: {engine: judge}}\n", "t")

    def test_the_text_report_names_rule_source_and_place(self):
        with Repository() as repo:
            repo.write({"spec/lint.yaml": CONFIG, "src/a.ts": "// note\n"})
            repo.commit()
            out = io.StringIO()
            with redirect_stdout(out):
                main([str(repo.root), "--all", "--rule", "build/no-prose-comments"])
            self.assertIn("✖ error  build/no-prose-comments  src/a.ts:1  ← build@7", out.getvalue())
            self.assertIn("1 errors", out.getvalue())


if __name__ == "__main__":
    unittest.main()
