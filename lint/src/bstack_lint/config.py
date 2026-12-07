from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

import yaml

from .model import LEVELS, ConfigError, Rule

CONFIG = "spec/lint.yaml"
DEFAULT_PACKS = ["project", "testing", "build", "verification"]
DEFAULT_TESTS = [
    "**/*.test.{ts,tsx,js,mjs}",
    "**/*.spec.{ts,tsx,js,mjs}",
    "**/*_test.go",
    "**/test_*.py",
]
JUDGE_MAX = "warning"


@dataclass
class Waiver:
    rule: str
    reason: str
    paths: list = field(default_factory=list)


@dataclass
class Config:
    packs: list = field(default_factory=lambda: list(DEFAULT_PACKS))
    features: str = "spec/features"
    rules: str = "spec/rules"
    adr: str = "docs/adr"
    tests: list = field(default_factory=lambda: list(DEFAULT_TESTS))
    layers: dict = field(default_factory=dict)
    budget: dict = field(default_factory=dict)
    public: list = field(default_factory=list)
    ignore: list = field(default_factory=lambda: ["**/node_modules/**", "**/dist/**", "**/vendor/**"])
    waivers: list = field(default_factory=list)
    openapi: object = None
    openapi_prefix: list = field(default_factory=list)
    schema: dict = field(default_factory=dict)
    wrangler: str | None = None
    affected: dict = field(default_factory=dict)
    pyramid: dict = field(default_factory=dict)
    e2e: dict = field(default_factory=dict)
    mutation: dict = field(default_factory=dict)


def load_config(root: Path, path: Path | None = None) -> Config:
    path = path or root / CONFIG
    data = yaml.safe_load(path.read_text()) if path.exists() else {}
    data = data or {}
    config = Config()
    for key in ("packs", "features", "rules", "adr", "tests", "layers", "budget", "public", "ignore", "openapi",
                "openapi_prefix", "schema", "wrangler", "affected", "pyramid", "e2e", "mutation"):
        if key in data:
            setattr(config, key, data[key])
    if config.openapi is not None and not isinstance(config.openapi, str):
        raise ConfigError(f"{CONFIG}: openapi names the committed OpenAPI document by its path")
    for item in data.get("waivers") or []:
        if not item.get("rule") or not str(item.get("reason", "")).strip():
            raise ConfigError(f"{CONFIG}: every waiver names a rule and gives a reason: {item}")
        config.waivers.append(Waiver(item["rule"], item["reason"].strip(), list(item.get("paths") or [])))
    return config


def parse_rules(text: str, origin: str) -> list[Rule]:
    rules = []
    for item in yaml.safe_load(text) or []:
        missing = [k for k in ("id", "level", "source", "message", "check") if k not in item]
        if missing:
            raise ConfigError(f"{origin}: rule {item.get('id', '?')} lacks {', '.join(missing)}")
        if item["level"] not in LEVELS:
            raise ConfigError(f"{origin}: rule {item['id']} has level {item['level']}, not one of {LEVELS}")
        level = item["level"]
        if item["check"].get("engine") == "judge" and level == "error":
            raise ConfigError(f"{origin}: rule {item['id']} is a judgment, so it reports at most a warning")
        scope = item.get("scope") or {}
        rules.append(Rule(
            id=item["id"], level=level, source=str(item["source"]), message=item["message"].strip(),
            check=item["check"], include=list(scope.get("include") or []), exclude=list(scope.get("exclude") or []),
            fix=str(item.get("fix", "")).strip(), origin=origin, always=bool(item.get("always")),
        ))
    return rules


def pack_names() -> list[str]:
    return sorted(p.name.removesuffix(".yaml") for p in resources.files("bstack_lint.packs").iterdir()
                  if p.name.endswith(".yaml"))


def load_pack(name: str) -> list[Rule]:
    file = resources.files("bstack_lint.packs") / f"{name}.yaml"
    if not file.is_file():
        raise ConfigError(f"unknown pack {name}; packs are {', '.join(pack_names())}")
    return parse_rules(file.read_text(), f"pack:{name}")


def load_rules(root: Path, config: Config) -> list[Rule]:
    rules = [r for name in config.packs for r in load_pack(name)]
    directory = root / config.rules
    if directory.is_dir():
        for path in sorted(directory.glob("*.y*ml")):
            rules += parse_rules(path.read_text(), path.relative_to(root).as_posix())
    seen = set()
    for rule in rules:
        if rule.id in seen:
            raise ConfigError(f"rule {rule.id} is defined twice")
        seen.add(rule.id)
    return rules
