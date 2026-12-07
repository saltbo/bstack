"""Code carries no prose. A comment is a tool directive, a reference to the spec or a rule, a link to the
issue a workaround waits on, or a licence header. Anything else is reported with where it sits, which says
where its content belongs."""

import re

from ast_grep_py import SgRoot

from ..context import REFERENCE, references
from ..globs import match
from .astgrep import language_of

KIND = "line"
DIRECTIVE = re.compile(
    r"^(//|/\*|#)\s*(biome-ignore|eslint-(disable|enable)|@ts-expect-error|prettier-ignore|oxlint-|deno-lint-ignore"
    r"|c8 |v8 |istanbul |@vite-ignore|webpackChunkName|go:|nolint|noqa|type:|pyright:|mypy:|fmt:|#region|#endregion|!)"
    r"|^/// <reference|^//go:|^// \+build|^#!"
)
WORKAROUND = re.compile(r"^workaround:\s*https?://\S+$", re.I)
LICENCE = re.compile(r"SPDX-License-Identifier|Copyright", re.I)
TOP = {"program", "source_file", "module"}
DECLARATIONS = {
    "class_declaration", "abstract_class_declaration", "function_declaration", "generator_function_declaration",
    "method_definition", "export_statement", "lexical_declaration", "variable_declaration", "interface_declaration",
    "type_alias_declaration", "enum_declaration", "public_field_definition", "property_signature",
    "method_signature", "abstract_method_signature", "method_declaration", "type_declaration", "const_declaration",
    "var_declaration", "function_definition", "class_definition", "decorated_definition", "module",
}
WHERE = {"file": "file header", "declaration": "declaration doc", "inline": "inline"}


def body(text: str) -> str:
    text = text.strip()
    if text.startswith("/*"):
        text = text[2:-2] if text.endswith("*/") else text[2:]
        text = "\n".join(l.strip().lstrip("*").strip() for l in text.splitlines())
    elif text.startswith("//"):
        text = text[2:]
    elif text.startswith("#"):
        text = text[1:]
    return text.strip()


def position(node) -> str:
    sibling = node.next()
    while sibling is not None and sibling.kind() == "comment":
        sibling = sibling.next()
    if sibling is not None and sibling.kind() in DECLARATIONS \
            and sibling.range().start.line - node.range().end.line <= 1:
        return "declaration"
    parent = node.parent()
    return "file" if parent is None or parent.kind() in TOP else "inline"


def classify(node, first: bool) -> str | None:
    """None when the comment is allowed, otherwise its position."""
    raw = node.text().strip()
    if DIRECTIVE.match(raw):
        return None
    text = body(raw)
    if REFERENCE.search(text) and not re.sub(r"[\s,;.\-]", "", REFERENCE.sub("", text)):
        return None
    if WORKAROUND.match(text) or (first and LICENCE.search(text)):
        return None
    return position(node)


def run(rule, ctx):
    for path in ctx.scoped(rule):
        language = language_of(path)
        if not language:
            continue
        source = ctx.repo.read(path)
        nodes = SgRoot(source, language).root().find_all(kind="comment")
        public = match(path, ctx.config.public)
        group = None
        for index, node in enumerate(nodes):
            start, end = node.range().start.line + 1, node.range().end.line + 1
            for kind, value, offset in references(node.text()):
                known = ctx.spec_ids if kind == "spec" else ctx.rules
                if value not in known:
                    yield ctx.finding(rule, f"Comment refers to unknown {kind} id `{value}`.", path, start + offset - 1)
            where = classify(node, index == 0)
            if where == "declaration" and public:
                where = None
            if where and group and group[1] == start - 1 and group[2] == where:
                group[1] = end
                continue
            if group:
                yield _report(rule, ctx, path, group)
            group = [start, end, where] if where else None
        if group:
            yield _report(rule, ctx, path, group)


def _report(rule, ctx, path, group):
    start, end, where = group
    return ctx.finding(rule, f"{rule.message} ({WHERE[where]})", path, start, end)
