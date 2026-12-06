"""The tests a change can affect: changed tests, tests that import a changed file directly or through other
files, and tests that prove a scenario the change touched. A change to something every test depends on, such
as a lockfile, a dependency in a manifest or a test configuration, affects them all. Type declarations and
manifest scripts do not change what a test does at run time."""

import json
import posixpath
import re
from collections import defaultdict

from .context import references
from .globs import match
from .engines.wrangler import strip_jsonc

EVERYTHING = [
    "pnpm-lock.yaml", "package-lock.json", "yarn.lock", "bun.lockb", "go.mod", "go.sum", "**/go.mod",
    "tsconfig*.json", "**/tsconfig*.json", "**/{vite,vitest,playwright,jest}.config.*", "**/vitest.workspace.*",
    "wrangler.*", "spec/lint.yaml", "**/test-setup.*", "**/setup-tests.*",
]
INERT_MANIFEST_KEYS = {"scripts", "version", "description", "keywords", "author", "contributors", "license",
                       "repository", "homepage", "bugs", "private", "files", "publishConfig", "funding"}
SCRIPT = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")
SPECIFIER = re.compile(
    r"""(?:import|export)\s[^'";]*?from\s*['"]([^'"]+)['"]|import\s*['"]([^'"]+)['"]"""
    r"""|import\(\s*['"]([^'"]+)['"]\s*\)|require\(\s*['"]([^'"]+)['"]\s*\)|vi\.mock\(\s*['"]([^'"]+)['"]""")
GO_IMPORT = re.compile(r'"([^"\s]+)"')


def aliases(repo):
    text = repo.read("tsconfig.json")
    if not text:
        return []
    try:
        options = json.loads(strip_jsonc(text)).get("compilerOptions") or {}
    except ValueError:
        return []
    base = options.get("baseUrl", ".")
    out = []
    for pattern, targets in (options.get("paths") or {}).items():
        for target in targets:
            out.append((pattern.rstrip("*"), posixpath.normpath(posixpath.join(base, target.rstrip("*"))) + "/"
                        if target.endswith("*") else posixpath.normpath(posixpath.join(base, target))))
    return out


def resolve(spec, source, files, alias):
    if spec.startswith("."):
        stem = posixpath.normpath(posixpath.join(posixpath.dirname(source), spec))
    else:
        stem = None
        for prefix, target in alias:
            if spec.startswith(prefix):
                stem = posixpath.normpath(target + spec[len(prefix):]) if target.endswith("/") else target
                break
        if stem is None:
            return None
    stem = stem.removeprefix("./")
    bare = re.sub(r"\.(js|jsx|mjs|cjs)$", "", stem)
    for candidate in [stem, *(bare + e for e in SCRIPT), *(stem + "/index" + e for e in SCRIPT)]:
        if candidate in files:
            return candidate
    return None


def go_graph(repo, files):
    module = re.search(r"(?m)^module\s+(\S+)", repo.read("go.mod") or "")
    edges = defaultdict(set)
    if not module:
        return edges
    module = module.group(1)
    for path in files:
        if path.endswith(".go"):
            text = repo.read(path)
            block = re.findall(r"import\s*\(([^)]*)\)|import\s+\w*\s*(\"[^\"]+\")", text)
            for group in block:
                for spec in GO_IMPORT.findall(" ".join(group)):
                    if spec.startswith(module + "/"):
                        edges[path].add(spec[len(module) + 1:] + "/")
    return edges


def manifest_matters(ctx, path) -> bool:
    try:
        now = json.loads(ctx.repo.read(path) or "{}")
        then = json.loads(ctx.at_base().repo.read(path) or "{}") if ctx.base else {}
    except ValueError:
        return True
    keys = (set(now) | set(then)) - INERT_MANIFEST_KEYS
    return any(now.get(k) != then.get(k) for k in keys)


def affected(ctx) -> dict:
    files = set(ctx.repo.files)
    changes = ctx.changes or {}
    tests = [f for f in ctx.repo.files if match(f, ctx.config.tests)]
    always = EVERYTHING + list((ctx.config.affected or {}).get("everything") or [])
    trigger = next((p for p in sorted(changes) if match(p, always)
                    or (posixpath.basename(p) == "package.json" and manifest_matters(ctx, p))), None)
    if trigger:
        return {"all": True, "reason": f"{trigger} can affect every test", "tests": tests}

    alias = aliases(ctx.repo)
    importers = defaultdict(set)
    for path in ctx.repo.files:
        if path.endswith(SCRIPT):
            for m in SPECIFIER.finditer(ctx.repo.read(path)):
                target = resolve(next(g for g in m.groups() if g), path, files, alias)
                if target:
                    importers[target].add(path)
    for path, dirs in go_graph(ctx.repo, ctx.repo.files).items():
        for directory in dirs:
            for other in files:
                if other.endswith(".go") and posixpath.dirname(other) + "/" == directory:
                    importers[other].add(path)
    for path in files:
        if path.endswith(".go"):
            for sibling in files:
                if sibling.endswith("_test.go") and posixpath.dirname(sibling) == posixpath.dirname(path):
                    importers[path].add(sibling)

    reached, queue = set(changes), list(changes)
    while queue:
        for importer in importers.get(queue.pop(), ()):
            if importer not in reached:
                reached.add(importer)
                queue.append(importer)

    touched = set()
    for scenario in ctx.scenarios:
        lines = changes.get(scenario.path, set())
        end = max([scenario.line] + [line for line, _, _ in scenario.steps])
        if any(scenario.line - 1 <= n <= end for n in lines):
            touched.update(scenario.ids)
    proving = {path for path in tests if any(k == "spec" and v in touched for k, v, _ in references(ctx.repo.read(path)))}
    return {"all": False, "reason": "", "tests": sorted((reached & set(tests)) | proving)}
