"""A project's own command, such as dependency-cruiser or spectral. A non-zero exit is a finding."""

import subprocess

KIND = "repo"


def run(rule, ctx):
    if rule.include and ctx.changes is not None and not any(f in ctx.changes for f in ctx.scoped(rule)):
        return
    result = subprocess.run(rule.check["run"], shell=True, cwd=ctx.repo.root, capture_output=True, text=True)
    if result.returncode != 0:
        output = (result.stdout + result.stderr).strip().splitlines()[-20:]
        yield ctx.finding(rule, rule.message + "\n" + "\n".join(output))
