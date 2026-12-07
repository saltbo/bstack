"""What a change takes away from the bar. Needs a base. assert: scenarios | assertions | waivers"""

import re

import yaml

from ..config import CONFIG
from ..globs import match

KIND = "repo"
SCENARIO_LINE = re.compile(r"^\s*(@|Scenario|Rule|Feature|Given|When|Then|And|But|Example)")
ASSERTION = re.compile(r"\b(expect|assert\w*|require\.\w+|t\.(Error|Fatal)\w*)\s*\(")


def run(rule, ctx):
    if not ctx.base:
        return
    what = rule.check["assert"]
    changed = ctx.changes or {}
    if what == "scenarios":
        pattern = ctx.expand(["$features"])
        for path in sorted(set(changed) | _deleted(ctx)):
            if match(path, pattern):
                removed = [l for l in ctx.repo.removed_lines(ctx.base, path) if SCENARIO_LINE.match(l)]
                if removed:
                    yield ctx.finding(rule, f"{rule.message} Changed or removed: {removed[0].strip()}", path)
    elif what == "assertions":
        for path in sorted(set(changed) | _deleted(ctx)):
            if match(path, ctx.config.tests):
                lost = sum(1 for l in ctx.repo.removed_lines(ctx.base, path) if ASSERTION.search(l)) \
                    - sum(1 for l in ctx.repo.added_text(ctx.base, path) if ASSERTION.search(l))
                if lost > 0:
                    yield ctx.finding(rule, f"{rule.message} {lost} fewer assertions.", path)
    elif what == "waivers":
        before = yaml.safe_load(ctx.repo.show(ctx.base, CONFIG) or "") or {}
        old = {(w.get("rule"), tuple(w.get("paths") or [])) for w in before.get("waivers") or []}
        for w in ctx.config.waivers:
            if (w.rule, tuple(w.paths)) not in old:
                yield ctx.finding(rule, f"{rule.message} `{w.rule}`: {w.reason}", CONFIG)


def _deleted(ctx):
    out = ctx.repo.git("diff", "--name-only", "--diff-filter=D", ctx.base, "--")
    return {p for p in out.splitlines() if p}
