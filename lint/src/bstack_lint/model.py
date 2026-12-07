from dataclasses import dataclass, field

LEVELS = ("error", "warning", "info")


class ConfigError(Exception):
    """A rule or the project configuration cannot be used as written."""


@dataclass
class Rule:
    id: str
    level: str
    source: str
    message: str
    check: dict
    include: list = field(default_factory=list)
    exclude: list = field(default_factory=list)
    fix: str = ""
    origin: str = ""
    always: bool = False

    @property
    def engine(self) -> str:
        return self.check["engine"]


@dataclass
class Finding:
    rule: str
    level: str
    message: str
    source: str = ""
    path: str | None = None
    line: int | None = None
    end_line: int | None = None
    fix: str = ""
    status: str = "open"
    reason: str = ""
    files: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v not in (None, "", [])}
