"""A rule only a reader can judge. It becomes a review item naming the files in scope that the change touched."""

KIND = "file"


def run(rule, ctx):
    files = ctx.scoped(rule)
    if ctx.changes is not None:
        files = [f for f in files if f in ctx.changes]
    if not files:
        return
    shown = ", ".join(files[:8]) + (f" and {len(files) - 8} more" if len(files) > 8 else "")
    finding = ctx.finding(rule, f"{rule.message} Judge it in: {shown}")
    finding.status = "review"
    finding.files = files
    yield finding
