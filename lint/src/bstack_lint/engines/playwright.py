"""What makes an end-to-end suite slow, read from its Playwright config, its workflows, and its specs.

assert: parallel | login-once | case-size | built-server | timing-report

`e2e` in spec/lint.yaml configures it:
  login_files: how many spec files may sign in through the UI, 1 by default
  max_lines: the longest a case may be, 80 lines by default
  max_pages: how many pages a case may open with goto, 3 by default
"""

import json
import re

from ..globs import match
from .pyramid import cases

CONFIGS = ["**/playwright*.config.{ts,js,mjs,cjs,mts}"]
WORKFLOWS = [".github/workflows/*.{yml,yaml}"]
SERIAL = re.compile(r"\bworkers\s*:\s*(?:[^,\n]*\?\s*)?1\b(?!\.)|\bfullyParallel\s*:\s*false\b")
PASSWORD = re.compile(r"[Pp]assword[^\n]*\.fill\(|\.fill\([^\n]*[Pp]assword|type=\\?[\"']password")
DEFINITION = re.compile(r"^(?:export\s+)?(?:async\s+)?function\s+(\w+)|^(?:export\s+)?const\s+(\w+)\s*=\s*(?:async\s*)?\(", re.M)
COMMAND = re.compile(r"""\bcommand\s*:\s*(['"`])(.*?)\1""", re.S)
SCRIPT = re.compile(r"\b(?:pnpm|yarn|bun)\s+(?:run\s+)?([\w:.-]+)|\bnpm\s+run\s+([\w:.-]+)")
DEV_SERVER = re.compile(r"\b(?:next|nuxt|astro|remix|react-router)\s+dev\b|\bwebpack\s+serve\b"
                        r"|\bvite(?:\.js)?\b(?![^\n;&|]*\b(?:build|preview)\b)")
REPORTER = re.compile(r"""['"](?:junit|json)['"]""")
KIND = "ratchet"


def kind(rule):
    """A case belongs to its spec file and a sign-in to its line; configuration is compared with the base."""
    return {"case-size": "file", "login-once": "line"}.get(rule.check["assert"], "ratchet")


def settings(ctx):
    e2e = ctx.config.e2e or {}
    return {"login_files": int(e2e.get("login_files", 1)), "max_lines": int(e2e.get("max_lines", 80)),
            "max_pages": int(e2e.get("max_pages", 3))}


def e2e_files(ctx):
    globs = ctx.config.layers.get("e2e") or ["e2e/**"]
    return [f for f in ctx.repo.files if match(f, globs)]


def specs(ctx):
    return [f for f in e2e_files(ctx) if match(f, ctx.config.tests)]


def line_of(text, index):
    return text.count("\n", 0, index) + 1


def configs(ctx):
    return [(f, ctx.repo.read(f)) for f in ctx.repo.files if match(f, CONFIGS)]


def login_helpers(ctx):
    names = set()
    for path in e2e_files(ctx):
        if path in specs(ctx) or not path.endswith((".ts", ".js", ".mjs")):
            continue
        text = ctx.repo.read(path)
        found = list(DEFINITION.finditer(text))
        for i, m in enumerate(found):
            body = text[m.start(): found[i + 1].start() if i + 1 < len(found) else len(text)]
            if PASSWORD.search(body):
                names.add(m.group(1) or m.group(2))
    return names


def scripts(ctx):
    try:
        return json.loads(ctx.repo.read("package.json") or "{}").get("scripts") or {}
    except ValueError:
        return {}


def expand(command, known, depth=0):
    out = [command]
    if depth < 3:
        for m in SCRIPT.finditer(command):
            name = m.group(1) or m.group(2)
            if name in known:
                out += expand(known[name], known, depth + 1)
    return out


def run(rule, ctx):
    what = rule.check["assert"]
    conf = settings(ctx)
    if what == "parallel":
        sharded = any("--shard" in ctx.repo.read(f) for f in ctx.repo.files if match(f, WORKFLOWS))
        note = " CI shards it across machines, each paying for install and startup again." if sharded else ""
        for path, text in configs(ctx):
            for m in SERIAL.finditer(text):
                yield ctx.finding(rule, f"{rule.message}{note} `{m.group(0)}`", path, line_of(text, m.start()))
    elif what == "login-once":
        if any("storageState" in text for _, text in configs(ctx)) or any(
                "storageState" in ctx.repo.read(f) for f in e2e_files(ctx)):
            return
        helpers = login_helpers(ctx)
        call = re.compile(r"\b(?:%s)\s*\(" % "|".join(map(re.escape, sorted(helpers)))) if helpers else None
        places = {}
        for path in specs(ctx):
            text = ctx.repo.read(path)
            hits = [m.start() for m in PASSWORD.finditer(text)] + ([m.start() for m in call.finditer(text)] if call else [])
            if hits:
                places[path] = [line_of(text, i) for i in sorted(hits)]
        if len(places) > conf["login_files"]:
            for path, lines in places.items():
                for line in lines:
                    yield ctx.finding(rule, f"{rule.message} {len(places)} spec files sign in through the UI.", path, line)
    elif what == "case-size":
        for path in specs(ctx):
            source = ctx.repo.read(path)
            text = source.split("\n")
            found = cases(path, source)
            for i, case in enumerate(found):
                end = found[i + 1].line if i + 1 < len(found) else len(text) + 1
                body = "\n".join(text[case.line - 1:end - 1])
                size, pages = body.count("\n") + 1, len(re.findall(r"\.goto\(", body))
                if size > conf["max_lines"] or pages > conf["max_pages"]:
                    yield ctx.finding(rule, f"{rule.message} `{case.title}` has {size} lines and opens {pages} pages.",
                                      path, case.line)
    elif what == "built-server":
        known = scripts(ctx)
        for path, text in configs(ctx):
            for m in COMMAND.finditer(text):
                for command in expand(m.group(2), known):
                    dev = DEV_SERVER.search(command)
                    if dev:
                        yield ctx.finding(rule, f"{rule.message} `{command.strip()[:120]}`", path, line_of(text, m.start()))
                        break
    elif what == "timing-report":
        for path, text in configs(ctx):
            if not REPORTER.search(text):
                yield ctx.finding(rule, rule.message, path)
