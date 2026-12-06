"""The rule packs of bstack-lint and the handbook name each other, so neither changes without the other."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HANDBOOK = ROOT / "skills/bstack-handbook"
PACKS = ROOT / "lint/src/bstack_lint/packs"
CITED = re.compile(r"\[rule: ([a-z0-9-]+/[a-z0-9-]+)\]")


def pack_rules():
    rules = {}
    for path in sorted(PACKS.glob("*.yaml")):
        for block in re.split(r"(?m)^- ", path.read_text())[1:]:
            rule = re.search(r"^id: (\S+)", block).group(1)
            source = re.search(r"(?m)^\s*source: (\S+)", block).group(1)
            rules[rule] = (path.stem, source)
    return rules


def handbook_versions():
    out = {}
    for path in HANDBOOK.glob("*/*.md"):
        meta = re.match(r"---\n(.*?)\n---\n", path.read_text(), re.S)
        if meta:
            fields = dict(l.split(": ", 1) for l in meta.group(1).splitlines())
            out[fields["id"]] = (int(fields["version"]), path)
    return out


class LintRuleTests(unittest.TestCase):
    def test_every_pack_rule_comes_from_the_current_version_of_its_handbook(self):
        versions = handbook_versions()
        for rule, (pack, source) in pack_rules().items():
            with self.subTest(rule=rule):
                self.assertTrue(rule.startswith(pack + "/"), "a rule's id starts with its pack")
                handbook, version = source.split("@")
                self.assertEqual(pack, handbook)
                self.assertEqual(versions[handbook][0], int(version), "bump the rule's source with its handbook")
                self.assertIn(f"[rule: {rule}]", versions[handbook][1].read_text(), "the handbook cites it")

    def test_every_rule_the_handbook_cites_exists(self):
        known = set(pack_rules())
        for path in HANDBOOK.glob("*/*.md"):
            for rule in CITED.findall(path.read_text()):
                with self.subTest(handbook=path.name, rule=rule):
                    self.assertIn(rule, known)


if __name__ == "__main__":
    unittest.main()
