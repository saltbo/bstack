"""The shape of spec/features. assert: parses | one-id | unique-id | product-language | no-tables | file-name | area-is-file | size"""

import re
from collections import defaultdict

KIND = "file"
SEGMENT = re.compile(r"^[a-z0-9][a-z0-9-]*$")
SURFACE = re.compile(r"-(ui|api|admin|e2e|web|page|pages)$")
SIZE = 30
TECHNICAL = re.compile(
    r"\b(GET|POST|PUT|PATCH|DELETE)\s+/|(^|\s)/(api|v\d)/|\bdata-testid\b|\bquerySelector\b|\bselectors?\b"
    r"|\bmock(s|ed)?\b|\bstatus code\b|\bHTTP \d{3}\b|`"
)


def run(rule, ctx):
    what = rule.check["assert"]
    if what == "parses":
        for f in ctx.features:
            if f.error:
                yield ctx.finding(rule, f"{rule.message} {f.error}", f.path, f.error_line)
        return
    if what in ("file-name", "size"):
        for f in ctx.features:
            area = area_of(f.path, ctx)
            if what == "file-name":
                bad = [p for p in area.split("/") if not SEGMENT.match(p) or SURFACE.search(p)]
                if bad:
                    yield ctx.finding(rule, f"{rule.message} `{bad[0]}`", f.path, 1)
            elif len(f.scenarios) > rule.check.get("max", SIZE):
                yield ctx.finding(rule, f"{rule.message} It has {len(f.scenarios)}.", f.path, 1)
        return
    if what == "unique-id":
        seen = defaultdict(list)
        for s in ctx.scenarios:
            for i in s.ids:
                seen[i].append(s)
        for i, scenarios in seen.items():
            for s in scenarios[1:]:
                yield ctx.finding(rule, f"{rule.message} `{i}`", s.path, s.line)
        return
    for s in ctx.scenarios:
        if what == "one-id" and len(s.ids) != 1:
            yield ctx.finding(rule, rule.message, s.path, s.line)
        elif what == "area-is-file":
            area = area_of(s.path, ctx)
            for i in s.ids:
                if i.rsplit("/", 1)[0] != area:
                    yield ctx.finding(rule, f"{rule.message} `{i}` sits in {s.path}, so its area is `{area}`.", s.path, s.line)
        elif what == "product-language":
            for line, _, text in s.steps:
                if TECHNICAL.search(text):
                    yield ctx.finding(rule, rule.message, s.path, line)
        elif what == "no-tables":
            for line in s.tables:
                yield ctx.finding(rule, rule.message, s.path, line)


def area_of(path, ctx):
    """The file's path under the features folder, without the extension: `downloads` or `music/requests`."""
    root = ctx.config.features.rstrip("/") + "/"
    rest = path[len(root):] if path.startswith(root) else path.rsplit("/", 1)[-1]
    return rest[: -len(".feature")] if rest.endswith(".feature") else rest
