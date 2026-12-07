import re
from pathlib import Path

from . import judging
from .affected import affected
from .config import load_config, load_rules
from .context import Context
from .engines import engine
from .globs import match
from .model import ConfigError, Finding
from .repo import Repo

ORDER = {"error": 0, "warning": 1, "info": 2}


def _kept(kind: str, finding: Finding, changes: dict) -> bool:
    if kind == "repo" or finding.path is None:
        return True
    if finding.path not in changes:
        return False
    if kind == "file" or finding.line is None:
        return True
    lines = changes[finding.path]
    return any(n in lines for n in range(finding.line, (finding.end_line or finding.line) + 1))


def _key(finding: Finding) -> tuple:
    """A finding the base already had is the same one with other counts in its message."""
    return finding.path, re.sub(r"\d+", "#", finding.message)


def _waive(finding: Finding, waivers) -> None:
    for w in waivers:
        if w.rule == finding.rule and (not w.paths or (finding.path and match(finding.path, w.paths))):
            finding.status, finding.reason = "waived", w.reason
            return


def lint(root: Path, base: str | None = None, everything: bool = False, only: list | None = None,
         config_path: Path | None = None, judge: bool = False) -> dict:
    root = root.resolve()
    config = load_config(root, config_path)
    repo = Repo(root, config.ignore, untracked=not everything)
    rules = load_rules(root, config)
    if not everything and base is None:
        base = repo.default_base()
    changes = None if everything or base is None else repo.changes(base)
    ctx = Context(repo, config, rules, changes, base)
    findings = []
    for rule in rules:
        if only and rule.id not in only:
            continue
        try:
            module = engine(rule.engine)
        except KeyError:
            raise ConfigError(f"{rule.origin}: rule {rule.id} uses unknown engine {rule.engine}")
        kind = module.kind(rule) if hasattr(module, "kind") else module.KIND
        found = list(module.run(rule, ctx))
        whole = kind in ("ratchet", "repo")
        pathless = [f for f in found if f.path is None and f.status != "review"]
        if changes is not None and not rule.always and (whole or pathless):
            before = {_key(f) for f in module.run(rule, ctx.at_base())}
            found = [f for f in found if f.status == "review" or (not whole and f.path is not None)
                     or _key(f) not in before]
        for finding in found:
            if changes is None or rule.always or kind in ("ratchet", "repo") or _kept(kind, finding, changes):
                _waive(finding, config.waivers)
                findings.append(finding)
    if judge:
        findings = judging.judge(findings, ctx)
        for finding in findings:
            if finding.status == "open":
                _waive(finding, config.waivers)
    findings.sort(key=lambda f: (ORDER[f.level], f.status != "open", f.path or "", f.line or 0, f.rule))
    return {
        "mode": "all" if changes is None else "changed",
        "base": base if changes is not None else None,
        "rules": len(rules),
        "findings": findings,
    }


def affected_tests(root: Path, base: str | None = None, config_path: Path | None = None) -> dict:
    root = root.resolve()
    config = load_config(root, config_path)
    repo = Repo(root, config.ignore)
    base = base or repo.default_base()
    if base is None:
        raise ConfigError("--affected needs a base: pass --base, or fetch the default branch")
    return affected(Context(repo, config, [], repo.changes(base), base))


MUTABLE = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")


def mutation_targets(root: Path, base: str | None = None, config_path: Path | None = None) -> list[str]:
    """The changed lines of source files as Stryker `--mutate` ranges, such as `src/a.ts:4-9`."""
    root = root.resolve()
    config = load_config(root, config_path)
    repo = Repo(root, config.ignore)
    base = base or repo.default_base()
    if base is None:
        raise ConfigError("--mutate needs a base: pass --base, or fetch the default branch")
    out = []
    for path, lines in sorted(repo.changes(base).items()):
        if not path.endswith(MUTABLE) or path.endswith(".d.ts") or match(path, config.tests) or not lines:
            continue
        ordered = sorted(lines)
        start = previous = ordered[0]
        for line in ordered[1:] + [None]:
            if line is not None and line == previous + 1:
                previous = line
                continue
            out.append(f"{path}:{start}-{previous}")
            if line is not None:
                start = previous = line
    return out
