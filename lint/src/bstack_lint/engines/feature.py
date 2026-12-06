"""The shape of spec/features. assert: parses | one-id | unique-id | product-language | no-tables"""

import re
from collections import defaultdict

KIND = "file"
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
        elif what == "product-language":
            for line, _, text in s.steps:
                if TECHNICAL.search(text):
                    yield ctx.finding(rule, rule.message, s.path, line)
        elif what == "no-tables":
            for line in s.tables:
                yield ctx.finding(rule, rule.message, s.path, line)
