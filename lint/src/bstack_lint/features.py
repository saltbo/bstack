import re
from dataclasses import dataclass, field

from gherkin.errors import CompositeParserException
from gherkin.parser import Parser

ID_TAG = re.compile(r"^@((?:[a-z0-9][a-z0-9-]*/)+[a-z0-9][a-z0-9-]*)$")


@dataclass
class Scenario:
    path: str
    line: int
    name: str
    tags: list
    steps: list = field(default_factory=list)
    tables: list = field(default_factory=list)

    @property
    def ids(self) -> list[str]:
        return [m.group(1) for t in self.tags if (m := ID_TAG.match(t))]


@dataclass
class FeatureFile:
    path: str
    scenarios: list
    error: str = ""
    error_line: int | None = None


def _walk(path, children, inherited, out):
    for child in children:
        if "rule" in child:
            rule = child["rule"]
            _walk(path, rule.get("children", []), inherited + [t["name"] for t in rule.get("tags", [])], out)
        elif "scenario" in child:
            s = child["scenario"]
            scenario = Scenario(path, s["location"]["line"], s["name"], inherited + [t["name"] for t in s.get("tags", [])])
            for step in s.get("steps", []):
                scenario.steps.append((step["location"]["line"], step["keyword"].strip(), step["text"]))
                if "dataTable" in step or "docString" in step:
                    scenario.tables.append(step["location"]["line"])
            if s.get("examples"):
                scenario.tables.append(s["location"]["line"])
            out.append(scenario)


def parse_feature(path: str, text: str) -> FeatureFile:
    try:
        document = Parser().parse(text)
    except CompositeParserException as error:
        first = error.errors[0] if getattr(error, "errors", None) else error
        line = getattr(getattr(first, "location", None), "get", lambda *_: None)("line")
        return FeatureFile(path, [], str(first).splitlines()[0], line)
    feature = document.get("feature")
    if not feature:
        return FeatureFile(path, [])
    scenarios = []
    _walk(path, feature.get("children", []), [t["name"] for t in feature.get("tags", [])], scenarios)
    return FeatureFile(path, scenarios)
