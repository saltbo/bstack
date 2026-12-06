"""The Workers configuration, wrangler.toml, wrangler.json, or wrangler.jsonc at the root, or the file named by
`wrangler` in spec/lint.yaml.

assert: no-staging | d1-name | preview-database | assets-first | observability
"""

import json
import re
import tomllib

KIND = "ratchet"
CANDIDATES = ["wrangler.toml", "wrangler.jsonc", "wrangler.json"]


def strip_jsonc(text):
    out, i, quote = [], 0, None
    while i < len(text):
        c = text[i]
        if quote:
            out.append(c)
            if c == "\\":
                out.append(text[i + 1])
                i += 1
            elif c == quote:
                quote = None
        elif c == '"':
            quote = c
            out.append(c)
        elif text.startswith("//", i):
            i = text.find("\n", i)
            i = len(text) if i < 0 else i
            continue
        elif text.startswith("/*", i):
            i = text.find("*/", i) + 2
            continue
        else:
            out.append(c)
        i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def load(ctx):
    names = [ctx.config.wrangler] if ctx.config.wrangler else CANDIDATES
    for name in names:
        text = ctx.repo.read(name)
        if text:
            config = tomllib.loads(text) if name.endswith(".toml") else json.loads(strip_jsonc(text))
            return config, name
    return None, None


def run(rule, ctx):
    config, path = load(ctx)
    if config is None:
        return
    what = rule.check["assert"]
    worker = config.get("name", "")

    def found(message=""):
        return ctx.finding(rule, f"{rule.message} {message}".strip(), path=path)

    if what == "no-staging":
        for env in (config.get("env") or {}):
            yield found(f"[env.{env}]")
    elif what == "d1-name":
        for db in config.get("d1_databases") or []:
            if db.get("database_name") and db["database_name"] != worker:
                yield found(f"`{db['database_name']}` beside Worker `{worker}`.")
    elif what == "preview-database":
        for db in config.get("d1_databases") or []:
            if not db.get("preview_database_id") or db.get("preview_database_id") == db.get("database_id"):
                yield found(f"`{db.get('binding')}`")
    elif what == "assets-first":
        assets = config.get("assets")
        if assets and assets.get("run_worker_first") is True:
            yield found()
    elif what == "observability":
        if not (config.get("observability") or {}).get("enabled"):
            yield found()
