import re
from functools import cached_property

from .config import Config
from .features import parse_feature
from .globs import match
from .model import Finding, Rule
from .repo import BaseRepo, Repo

REFERENCE = re.compile(r"\[(spec|rule):\s*([^\]]+)\]")


def references(text: str):
    """Yield (kind, id, line) for every `[spec: a, b]` and `[rule: c]` in text."""
    for m in REFERENCE.finditer(text):
        line = text.count("\n", 0, m.start()) + 1
        for value in m.group(2).split(","):
            if value.strip():
                yield m.group(1), value.strip(), line


class Context:
    def __init__(self, repo: Repo, config: Config, rules: list[Rule], changes: dict | None, base: str | None):
        self.repo = repo
        self.config = config
        self.rules = {r.id: r for r in rules}
        self.changes = changes
        self.base = base

    def at_base(self) -> "Context":
        return Context(BaseRepo(self.repo.root, self.repo.ignore, self.base), self.config,
                       list(self.rules.values()), None, None)

    def expand(self, patterns) -> list[str]:
        out = []
        for p in patterns:
            if p == "$tests":
                out += self.config.tests
            elif p == "$features":
                out.append(f"{self.config.features}/**/*.feature")
            elif p == "$adr":
                out.append(f"{self.config.adr}/*.md")
            elif p == "$public":
                out += self.config.public
            else:
                out.append(p)
        return out

    def scoped(self, rule: Rule, default=("**",)) -> list[str]:
        include = self.expand(rule.include or list(default))
        exclude = self.expand(rule.exclude)
        return [f for f in self.repo.files if match(f, include) and not match(f, exclude)]

    def finding(self, rule: Rule, message: str, path=None, line=None, end_line=None) -> Finding:
        return Finding(rule=rule.id, level=rule.level, message=message, source=rule.source, path=path,
                       line=line, end_line=end_line, fix=rule.fix)

    @cached_property
    def features(self):
        pattern = self.expand(["$features"])
        return [parse_feature(f, self.repo.read(f)) for f in self.repo.files if match(f, pattern)]

    @cached_property
    def scenarios(self):
        return [s for f in self.features for s in f.scenarios]

    @cached_property
    def spec_ids(self) -> set[str]:
        return {i for s in self.scenarios for i in s.ids}
