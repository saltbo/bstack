"""Each engine module has KIND, which says how a diff narrows its findings, and run(rule, ctx).

line: kept only on lines the change added or modified. file: kept only on files the change touched.
repo: always kept, because the property belongs to the repository as a whole.
ratchet: a property of the whole repository that older code may already break, such as the API contract or the
schema. With a base, only findings the base did not already have are kept.
"""

from importlib import import_module

NAMES = ["exists", "grep", "astgrep", "comments", "trace", "feature", "adr", "diffguard", "judge", "command", "openapi", "schema", "wrangler", "pyramid", "playwright", "mutation"]
ALIASES = {"ast-grep": "astgrep", "diff-guard": "diffguard"}


def engine(name: str):
    module = ALIASES.get(name, name)
    if module not in NAMES:
        raise KeyError(name)
    return import_module(f"{__name__}.{module}")
