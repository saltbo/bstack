"""What mutation testing shows about the tests, read from a Stryker report (mutation-testing-elements schema) or
a gremlins report left on disk.

assert: survived | weak | redundant

survived: a mutant on a changed line that no test fails on, so a bug there would pass the suite.
weak: a test that runs mutated code and fails on none of its mutants, so its assertions check nothing that matters.
redundant: a test whose every killed mutant is killed by cheaper or stronger tests, so deleting it loses nothing
the report can see. Needs a Stryker report made with `disableBail: true` and `coverageAnalysis: perTest`.

`mutation` in spec/lint.yaml configures it:
  reports: report paths or globs without braces, relative to the repository root
  min_covered: how many mutants a test must run before failing on none of them counts, 5 by default

weak and redundant judge a test against the whole report, so they run only on a whole-repository check of a full
mutation run, such as the weekly one; a PR's report mutates a few lines and says little about any one test.
"""

import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .pyramid import layer_of, settings as pyramid_settings

KIND = "line"
SURVIVED = {"Survived", "NoCoverage", "LIVED", "NOT COVERED"}


@dataclass
class Mutant:
    path: str
    line: int
    name: str
    status: str
    replacement: str
    killed_by: list
    covered_by: list


@dataclass
class Test:
    id: str
    path: str
    line: int | None
    name: str


def kind(rule):
    """A surviving mutant belongs to its line; a test's worth is a property of the whole report."""
    return "line" if rule.check["assert"] == "survived" else "repo"


def relative(path, ctx):
    files = set(ctx.repo.files)
    root = Path(ctx.repo.root).resolve()
    candidate = Path(path)
    if candidate.is_absolute():
        try:
            path = str(candidate.resolve().relative_to(root))
        except ValueError:
            pass
    path = str(PurePosixPath(path))
    if path in files:
        return path
    return next((f for f in files if f.endswith("/" + path)), path)


def reports(ctx):
    root = Path(ctx.repo.root)
    seen = set()
    for pattern in (ctx.config.mutation or {}).get("reports") or []:
        for found in sorted(root.glob(pattern)):
            if found.is_file() and found not in seen:
                seen.add(found)
                try:
                    yield json.loads(found.read_text())
                except ValueError:
                    continue


def parse(ctx):
    mutants, tests = [], {}
    for report in reports(ctx):
        if isinstance(report.get("files"), dict):
            for path, data in report["files"].items():
                where = relative(path, ctx)
                for m in data.get("mutants") or []:
                    mutants.append(Mutant(where, m["location"]["start"]["line"], m.get("mutatorName", ""),
                                          m.get("status", ""), str(m.get("replacement", "")),
                                          list(m.get("killedBy") or []), list(m.get("coveredBy") or [])))
            for path, data in (report.get("testFiles") or {}).items():
                where = relative(path, ctx) if path else None
                for t in data.get("tests") or []:
                    line = ((t.get("location") or {}).get("start") or {}).get("line")
                    tests[t["id"]] = Test(t["id"], where, line, t.get("name", ""))
        elif isinstance(report.get("files"), list):
            for data in report["files"]:
                where = relative(data.get("file_name", ""), ctx)
                for m in data.get("mutations") or []:
                    mutants.append(Mutant(where, m.get("line", 0), m.get("type", ""), m.get("status", ""), "", [], []))
    return mutants, tests


def run(rule, ctx):
    what = rule.check["assert"]
    mutants, tests = parse(ctx)
    if what == "survived":
        for m in mutants:
            if m.status in SURVIVED:
                change = f" to `{m.replacement}`" if m.replacement else ""
                yield ctx.finding(rule, f"{rule.message} {m.name}{change} ({m.status}).", m.path, m.line)
        return
    if ctx.changes is not None:
        return
    kills, covers = defaultdict(set), defaultdict(set)
    for i, m in enumerate(mutants):
        for t in m.killed_by:
            kills[t].add(i)
        for t in m.covered_by:
            covers[t].add(i)
    if what == "weak":
        for t, covered in covers.items():
            least = int((ctx.config.mutation or {}).get("min_covered", 5))
            if not kills.get(t) and t in tests and len(covered) >= least:
                test = tests[t]
                yield ctx.finding(rule, f"{rule.message} `{test.name}` runs {len(covered)} mutants and fails on none.",
                                  test.path, test.line)
    elif what == "redundant":
        order = [layer for chain in pyramid_settings(ctx)["order"] for layer in chain]
        rank = lambda t: order.index(layer_of(tests[t].path or "", ctx)) if layer_of(tests[t].path or "", ctx) in order else len(order)
        candidates = [t for t in kills if t in tests]
        kept, covered = set(), set()
        for level in sorted({rank(t) for t in candidates}):
            pool = [t for t in candidates if rank(t) == level]
            while pool:
                best = max(pool, key=lambda t: (len(kills[t] - covered), t))
                if not kills[best] - covered:
                    break
                kept.add(best)
                covered |= kills[best]
                pool.remove(best)
        for t in candidates:
            if t not in kept:
                test = tests[t]
                yield ctx.finding(rule, f"{rule.message} `{test.name}` kills {len(kills[t])} mutants, all killed by other tests.",
                                  test.path, test.line)
