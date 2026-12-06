import argparse
import sys
from pathlib import Path

from . import report
from .config import load_pack, pack_names
from .model import ConfigError
from .runner import lint


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="bstack-lint", description=(
        "Check a repository against its spec, its ADRs, and the bstack handbook. "
        "By default only what changed since the merge base with the default branch is checked."))
    parser.add_argument("root", nargs="?", default=".", help="repository root (default: .)")
    parser.add_argument("--base", help="git ref to compare with, such as origin/main or a commit")
    parser.add_argument("--all", action="store_true", help="check the whole repository, not only the change")
    parser.add_argument("--config", help="configuration file to use instead of spec/lint.yaml")
    parser.add_argument("--rule", action="append", help="run only this rule (repeatable)")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument("--output", help="also write the JSON report to this file")
    parser.add_argument("--list-rules", action="store_true", help="print the rules of every pack and exit")
    args = parser.parse_args(argv)
    try:
        if args.list_rules:
            for name in pack_names():
                for rule in load_pack(name):
                    print(f"{rule.id:45} {rule.level:8} {rule.engine:10} {rule.source}")
            return 0
        result = lint(Path(args.root), base=args.base, everything=args.all, only=args.rule,
                      config_path=Path(args.config) if args.config else None)
    except (ConfigError, RuntimeError) as error:
        print(f"bstack-lint: {error}", file=sys.stderr)
        return 2
    if args.output:
        Path(args.output).write_text(report.as_json(result) + "\n")
    print(report.as_json(result) if args.format == "json" else report.as_text(result))
    return 1 if report.failed(result) else 0


if __name__ == "__main__":
    sys.exit(main())
