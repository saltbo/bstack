"""Scenarios in spec/features and the tests that prove them, linked by `@area/name` tags and `[spec: id]`.

assert: proved | known | one-layer | at-layer | budget
"""

from collections import defaultdict

from ..context import references
from ..globs import match

KIND = "file"


def kind(rule):
    """A missing proof or a budget belongs to the repository, since deleting a test breaks it from afar."""
    return "repo" if rule.check["assert"] in ("proved", "budget") else "file"


def _proofs(ctx):
    proofs = defaultdict(list)
    for path in ctx.repo.files:
        if match(path, ctx.config.tests):
            for kind, value, line in references(ctx.repo.read(path)):
                if kind == "spec":
                    proofs[value].append((path, line))
    return proofs


def _layers(scenario, ctx):
    return [t[1:] for t in scenario.tags if t[1:] in ctx.config.layers]


def run(rule, ctx):
    what = rule.check["assert"]
    if what == "proved":
        proofs = _proofs(ctx)
        for s in ctx.scenarios:
            for i in s.ids:
                if i not in proofs:
                    yield ctx.finding(rule, f"{rule.message} `{i}`", s.path, s.line)
    elif what == "known":
        for i, places in _proofs(ctx).items():
            if i not in ctx.spec_ids:
                for path, line in places:
                    yield ctx.finding(rule, f"{rule.message} `{i}`", path, line)
    elif what == "one-layer" and ctx.config.layers:
        for s in ctx.scenarios:
            if len(_layers(s, ctx)) != 1:
                yield ctx.finding(rule, f"{rule.message} Layers: {', '.join(ctx.config.layers)}.", s.path, s.line)
    elif what == "at-layer" and ctx.config.layers:
        proofs = _proofs(ctx)
        for s in ctx.scenarios:
            layers = _layers(s, ctx)
            if len(layers) != 1:
                continue
            allowed = ctx.config.layers[layers[0]]
            for i in s.ids:
                for path, line in proofs.get(i, []):
                    if not match(path, allowed):
                        yield ctx.finding(rule, f"{rule.message} `{i}` is @{layers[0]}", path, line)
    elif what == "budget":
        for layer, limit in ctx.config.budget.items():
            count = sum(1 for s in ctx.scenarios if f"@{layer}" in s.tags)
            if count > int(limit):
                yield ctx.finding(rule, f"{rule.message} @{layer} has {count} scenarios, budget {limit}.")
