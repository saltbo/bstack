"""Every pack rule has a case that passes and at least one that tries to get around it and is caught."""

import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from bstack_lint.config import load_pack, pack_names
from bstack_lint.runner import lint

CASES = Path(__file__).parent / "cases"


def write(root: Path, files: dict):
    for path, content in (files or {}).items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if content is None:
            target.unlink(missing_ok=True)
        else:
            target.write_text(content)


def git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def run(rule_id, case, config):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        write(root, {"spec/lint.yaml": yaml.safe_dump({"packs": pack_names(), **(config or {})})})
        base = None
        if "base" in case:
            git(root, "init", "-q")
            git(root, "config", "user.email", "t@example.com")
            git(root, "config", "user.name", "t")
            write(root, case["base"])
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "base")
            base = "HEAD"
        write(root, case.get("files"))
        result = lint(root, base=base, everything=base is None, only=[rule_id])
        return [f for f in result["findings"] if f.rule == rule_id and f.status in ("open", "review")]


def cases():
    out = {}
    for path in sorted(CASES.glob("*.yaml")):
        out.update({k: v for k, v in yaml.safe_load(path.read_text()).items() if not k.startswith("x-")})
    return out


class PackRuleTests(unittest.TestCase):
    def test_every_rule_has_a_passing_case_and_a_caught_bypass(self):
        all_cases = cases()
        for pack in pack_names():
            for rule in load_pack(pack):
                with self.subTest(rule=rule.id):
                    self.assertIn(rule.id, all_cases, "no cases")
                    spec = all_cases[rule.id]
                    config = spec.get("config")
                    pass_case = spec["pass"] if "base" in spec["pass"] or "files" in spec["pass"] else {"files": spec["pass"]}
                    self.assertEqual([], run(rule.id, pass_case, config), "fires on the passing case")
                    self.assertTrue(spec["bypass"], "no bypass cases")
                    for number, bypass in enumerate(spec["bypass"]):
                        case = bypass if "base" in bypass or "files" in bypass else {"files": bypass}
                        self.assertTrue(run(rule.id, case, config), f"misses bypass {number}")

    def test_no_case_names_a_rule_that_does_not_exist(self):
        known = {r.id for p in pack_names() for r in load_pack(p)}
        self.assertFalse(set(cases()) - known)


if __name__ == "__main__":
    unittest.main()
