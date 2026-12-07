"""Architecture decision records hold decisions and their reasons, and nothing else.

assert: numbering | sections | cites-rule | only-decisions
"""

import re
from collections import defaultdict

from ..context import references
from ..globs import match

KIND = "file"
NAME = re.compile(r"^(\d{4})-[a-z0-9][a-z0-9-]*\.md$")
STATUS = re.compile(r"^[-*]?\s*\**Status\**:?\**\s*:?\s*(\w+(?:\s+\w+)?)", re.I | re.M)
STATUSES = {"proposed", "accepted", "superseded", "deprecated", "rejected"}
SECTIONS = ["Context", "Decision", "Consequences"]
POINT = re.compile(r"^(\d+\.|[-*])\s+")
FOREIGN = [
    (re.compile(r"\b(GET|POST|PUT|PATCH|DELETE)\s+/\S+"), "an HTTP operation, which belongs in the API contract"),
    (re.compile(r"\b(CREATE|ALTER|DROP)\s+(TABLE|INDEX)\b", re.I), "DDL, which belongs in the schema"),
    (re.compile(r"^\s*[-*]\s+\[[ xX]\]", re.M), "a checklist, which belongs in an issue or a PR"),
]
LONG_BLOCK = 10
STEP = re.compile(r"^\s*[-*]?\s*(Given|When|Then)\s")


def records(ctx):
    for path in ctx.repo.files:
        if match(path, ctx.expand(["$adr"])):
            name = path.rsplit("/", 1)[-1]
            if name.lower() not in ("readme.md", "template.md", "0000-template.md"):
                yield path, name


def sections(text):
    out, current = {}, None
    for number, line in enumerate(text.splitlines(), 1):
        if m := re.match(r"^##\s+(.+?)\s*$", line):
            current = m.group(1).strip()
            out[current] = []
        elif current:
            out[current].append((number, line))
    return out


def status(text):
    """The record's status word. "partly superseded" counts as accepted, since some of it still holds."""
    m = STATUS.search(text)
    if not m:
        return None
    words = m.group(1).lower().split()
    if words[0] == "partly" and len(words) > 1 and words[1] in STATUSES:
        return "accepted"
    return words[0]


def run(rule, ctx):
    what = rule.check["assert"]
    if what == "numbering":
        numbers = defaultdict(list)
        for path, name in records(ctx):
            m = NAME.match(name)
            if not m:
                yield ctx.finding(rule, f"{rule.message} `{name}` is not NNNN-kebab-title.md.", path)
            else:
                numbers[m.group(1)].append(path)
        for number, paths in numbers.items():
            for path in paths[1:]:
                yield ctx.finding(rule, f"{rule.message} {number} is also {paths[0]}.", path)
        return
    for path, _ in records(ctx):
        text = ctx.repo.read(path)
        if what == "sections":
            found = sections(text)
            missing = [s for s in SECTIONS if not any(k.startswith(s) for k in found)]
            if missing:
                yield ctx.finding(rule, f"{rule.message} Missing: {', '.join(missing)}.", path)
            if status(text) not in STATUSES:
                yield ctx.finding(rule, f"{rule.message} Status is one of {', '.join(sorted(STATUSES))}.", path)
        elif what == "cites-rule" and status(text) not in ("superseded", "deprecated", "rejected"):
            decision = next((v for k, v in sections(text).items() if k.startswith("Decision")), [])
            points, current = [], None
            for number, line in decision:
                if POINT.match(line):
                    current = [number, line]
                    points.append(current)
                elif current and line.startswith((" ", "\t")):
                    current[1] += " " + line
                elif not line.strip():
                    current = None
            for number, line in points:
                cited = [v for k, v, _ in references(line) if k == "rule"]
                if not cited:
                    yield ctx.finding(rule, rule.message, path, number)
                for value in cited:
                    if value not in ctx.rules:
                        yield ctx.finding(rule, f"Decision cites unknown rule `{value}`.", path, number)
                if cited and all(v in ctx.rules and ctx.rules[v].engine == "judge" for v in cited):
                    yield ctx.finding(rule, f"{rule.message} A judgment rule alone does not hold it.", path, number)
        elif what == "only-decisions":
            stripped, fence, block = [], False, 0
            for number, line in enumerate(text.splitlines(), 1):
                if line.lstrip().startswith("```"):
                    if fence and block > LONG_BLOCK:
                        yield ctx.finding(rule, f"{rule.message} A {block}-line code block is implementation.",
                                          path, number - block)
                    fence, block = not fence, 0
                    continue
                if fence:
                    block += 1
                    continue
                stripped.append((number, line))
            for index, (number, line) in enumerate(stripped):
                if line.lstrip("-* ").startswith("Given ") and any(
                        STEP.match(l) and not l.lstrip("-* ").startswith("Given") for _, l in stripped[index + 1:index + 4]):
                    yield ctx.finding(rule, f"{rule.message} This is a scenario, which belongs in spec/features.",
                                      path, number)
                    continue
                for pattern, kind in FOREIGN:
                    if pattern.search(line):
                        yield ctx.finding(rule, f"{rule.message} This is {kind}.", path, number)
                        break
