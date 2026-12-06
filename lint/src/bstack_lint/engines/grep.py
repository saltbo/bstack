"""A regular expression. By default no line in scope may match it. With `require: true`, some line must."""

import re

KIND = "line"


def run(rule, ctx):
    flags = re.I if "i" in rule.check.get("flags", "") else 0
    pattern = re.compile(rule.check["pattern"], flags)
    if rule.check.get("require"):
        if not any(pattern.search(ctx.repo.read(p)) for p in ctx.scoped(rule)):
            yield ctx.finding(rule, rule.message)
        return
    for path in ctx.scoped(rule):
        for number, line in enumerate(ctx.repo.read(path).splitlines(), 1):
            if pattern.search(line):
                yield ctx.finding(rule, rule.message, path=path, line=number)
