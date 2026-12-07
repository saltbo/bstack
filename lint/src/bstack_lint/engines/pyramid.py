"""The shape of the test suite: test cases sorted into the layers of `spec/lint.yaml`, whether each costly case
proves a scenario, whether each layer holds fewer cases than the cheaper one below it, the same check repeated
across many files, and cases slower than their layer allows in JUnit reports.

assert: anchored | shape | repeated | slow

`pyramid` in spec/lint.yaml configures it:
  order: chains of layers, cheapest first, such as [[domain, usecase, api, e2e], [web, e2e]]
  anchored: layers whose every case carries [spec: id], [api, e2e] by default
  repeated: how many files may hold the same case title, 4 by default
  reports: JUnit XML paths or globs without braces, read from disk after a test run
  seconds: the slowest a case may be, per layer, with `default` for the rest
"""

import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from ..globs import match

KIND = "line"
TS_CASE = re.compile(r"""^[ \t]*(?:it|test)(?:\.(?:only|skip|concurrent|sequential|fails|fixme|slow|each\(.*?\)))*\(\s*(['"`])(.*?)(?<!\\)\1""", re.M)
GO_CASE = re.compile(r"""^func (Test\w+)\(\w+ \*testing\.T\)|^[ \t]*\w+\.Run\(\s*"([^"]+)\"""", re.M)
PY_CASE = re.compile(r"^[ \t]*(?:async )?def (test_\w+)\(", re.M)
COMMENT = re.compile(r"^\s*(//|#|/?\*)")
SPEC = re.compile(r"\[spec:")


@dataclass
class Case:
    path: str
    title: str
    line: int
    anchored: bool


def kind(rule):
    """A layer's share of the suite belongs to the repository, a slow case to its test file, a case to its lines."""
    return {"shape": "repo", "slow": "file"}.get(rule.check["assert"], "line")


def settings(ctx):
    pyramid = ctx.config.pyramid or {}
    return {
        "order": pyramid.get("order") or [],
        "anchored": pyramid.get("anchored", ["api", "e2e"]),
        "repeated": int(pyramid.get("repeated", 4)),
        "reports": pyramid.get("reports") or [],
        "seconds": pyramid.get("seconds") or {},
    }


def layer_of(path, ctx):
    return next((name for name, globs in ctx.config.layers.items() if match(path, globs)), None)


def cases(path, text):
    pattern = GO_CASE if path.endswith(".go") else PY_CASE if path.endswith(".py") else TS_CASE
    lines = text.split("\n")
    found = []
    for m in pattern.finditer(text):
        title = next(g for g in reversed(m.groups()) if g) if path.endswith(".go") else m.group(m.lastindex)
        found.append((title, text.count("\n", 0, m.start()) + 1))
    out = []
    for i, (title, line) in enumerate(found):
        start = line
        while start > 1 and COMMENT.match(lines[start - 2]):
            start -= 1
        end = found[i + 1][1] - 1 if i + 1 < len(found) else len(lines)
        body = "\n".join(lines[start - 1:end])
        out.append(Case(path, title, line, bool(SPEC.search(body))))
    return out


def suite(ctx):
    by_layer = defaultdict(list)
    for path in ctx.repo.files:
        if match(path, ctx.config.tests):
            by_layer[layer_of(path, ctx)].extend(cases(path, ctx.repo.read(path)))
    return by_layer


def normal(title):
    return " ".join(re.sub(r"\W+", " ", re.sub(r"\[spec:[^\]]*\]", " ", title.lower())).split())


def run(rule, ctx):
    what = rule.check["assert"]
    conf = settings(ctx)
    if what == "anchored":
        for layer in conf["anchored"]:
            for case in suite(ctx).get(layer, []):
                if not case.anchored:
                    yield ctx.finding(rule, f"{rule.message} @{layer}: `{case.title}`", case.path, case.line)
    elif what == "shape":
        counts = {layer: len(found) for layer, found in suite(ctx).items()}
        for chain in conf["order"]:
            for cheaper, costlier in zip(chain, chain[1:]):
                if counts.get(costlier, 0) > counts.get(cheaper, 0):
                    yield ctx.finding(rule, f"{rule.message} @{costlier} has {counts.get(costlier, 0)} cases, "
                                            f"@{cheaper} below it has {counts.get(cheaper, 0)}.")
    elif what == "repeated":
        titles = defaultdict(list)
        for found in suite(ctx).values():
            for case in found:
                key = normal(case.title)
                if len(key.split()) >= 3:
                    titles[key].append(case)
        for key, found in titles.items():
            files = {c.path for c in found}
            if len(files) > conf["repeated"]:
                for case in found:
                    yield ctx.finding(rule, f"{rule.message} `{key}` is in {len(files)} files.", case.path, case.line)
    elif what == "slow":
        limits = conf["seconds"]
        for path in sorted({f for pattern in conf["reports"] for f in Path(ctx.repo.root).glob(pattern) if f.is_file()}):
            try:
                tree = ET.parse(path)
            except ET.ParseError:
                continue
            for case in tree.iter("testcase"):
                source = case.get("file") or case.get("classname") or ""
                if source not in ctx.repo.files:
                    source = next((f for f in ctx.repo.files if f.endswith("/" + source)), source)
                layer = layer_of(source, ctx)
                limit = limits.get(layer, limits.get("default"))
                seconds = float(case.get("time") or 0)
                if limit is not None and seconds > float(limit):
                    located = source if source in ctx.repo.files else None
                    yield ctx.finding(rule, f"{rule.message} `{case.get('name')}` took {seconds:.1f}s, "
                                            f"@{layer or 'default'} allows {limit}s.", located)
