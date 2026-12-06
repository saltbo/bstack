"""An ast-grep rule that no node in scope may match. The language comes from the file extension."""

from ast_grep_py import SgRoot

KIND = "line"
LANGUAGES = {
    ".ts": "typescript", ".mts": "typescript", ".cts": "typescript", ".tsx": "tsx",
    ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".jsx": "tsx",
    ".go": "go", ".py": "python",
}


def language_of(path: str) -> str | None:
    dot = path.rfind(".")
    return LANGUAGES.get(path[dot:]) if dot >= 0 else None


def run(rule, ctx):
    allowed = rule.check.get("languages")
    config = {k: rule.check[k] for k in ("rule", "constraints", "utils") if k in rule.check}
    for path in ctx.scoped(rule):
        language = language_of(path)
        if not language or (allowed and language not in allowed):
            continue
        root = SgRoot(ctx.repo.read(path), language).root()
        for node in root.find_all(config):
            r = node.range()
            yield ctx.finding(rule, rule.message, path=path, line=r.start.line + 1, end_line=r.end.line + 1)
