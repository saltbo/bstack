from pathlib import Path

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


def _waive(finding: Finding, waivers) -> None:
    for w in waivers:
        if w.rule == finding.rule and (not w.paths or (finding.path and match(finding.path, w.paths))):
            finding.status, finding.reason = "waived", w.reason
            return


def lint(root: Path, base: str | None = None, everything: bool = False, only: list | None = None,
         config_path: Path | None = None) -> dict:
    root = root.resolve()
    config = load_config(root, config_path)
    repo = Repo(root, config.ignore)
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
        for finding in module.run(rule, ctx):
            if changes is None or _kept(kind, finding, changes):
                _waive(finding, config.waivers)
                findings.append(finding)
    findings.sort(key=lambda f: (ORDER[f.level], f.status != "open", f.path or "", f.line or 0, f.rule))
    return {
        "mode": "all" if changes is None else "changed",
        "base": base if changes is not None else None,
        "rules": len(rules),
        "findings": findings,
    }
