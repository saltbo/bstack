"""Paths that must, or must not, exist. `when` makes the check conditional on other paths existing,
and `allow` lists the paths a `forbid` pattern does not cover."""

from ..globs import match

KIND = "repo"


def _present(ctx, pattern):
    return (ctx.repo.root / pattern).exists() or any(match(f, [pattern]) for f in ctx.repo.files)


def run(rule, ctx):
    check = rule.check
    when = check.get("when") or []
    if when and not any(_present(ctx, p) for p in when):
        return
    for pattern in check.get("require") or []:
        options = pattern if isinstance(pattern, list) else [pattern]
        if not any(_present(ctx, p) for p in options):
            yield ctx.finding(rule, f"{rule.message} Missing: {' or '.join(options)}")
    allow = ctx.expand(check.get("allow") or [])
    for path in ctx.repo.files:
        if match(path, check.get("forbid") or []) and not match(path, allow):
            yield ctx.finding(rule, f"{rule.message} Found {path}.", path=path)
