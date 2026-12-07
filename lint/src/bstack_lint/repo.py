import re
import subprocess
from functools import cached_property
from pathlib import Path

from .globs import match

HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


class Repo:
    def __init__(self, root: Path, ignore: list, untracked: bool = True):
        self.root = root
        self.ignore = ignore
        self.untracked = untracked

    def git(self, *args, check=True) -> str:
        result = subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True)
        if check and result.returncode != 0:
            raise RuntimeError(f"git {' '.join(args)}: {result.stderr.strip()}")
        return result.stdout

    @cached_property
    def is_git(self) -> bool:
        result = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=self.root,
                                capture_output=True, text=True)
        return result.returncode == 0 and result.stdout.strip() == "true"

    @cached_property
    def files(self) -> list[str]:
        if self.is_git:
            out = self.git("ls-files", "--cached", *(["--others", "--exclude-standard"] if self.untracked else []), "-z")
            paths = [p for p in out.split("\0") if p and (self.root / p).is_file()]
        else:
            paths = [p.relative_to(self.root).as_posix() for p in self.root.rglob("*")
                     if p.is_file() and ".git" not in p.parts]
        return sorted(p for p in paths if not match(p, self.ignore))

    def read(self, path: str) -> str:
        try:
            return (self.root / path).read_text()
        except (UnicodeDecodeError, FileNotFoundError):
            return ""

    def show(self, ref: str, path: str) -> str | None:
        result = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=self.root, capture_output=True, text=True)
        return result.stdout if result.returncode == 0 else None

    def default_base(self) -> str | None:
        if not self.is_git or not self.git("rev-parse", "--verify", "-q", "HEAD", check=False).strip():
            return None
        head = self.git("symbolic-ref", "-q", "refs/remotes/origin/HEAD", check=False).strip()
        for ref in [head, "refs/remotes/origin/main", "refs/remotes/origin/master"]:
            if ref and self.git("rev-parse", "--verify", "-q", ref, check=False).strip():
                return self.git("merge-base", "HEAD", ref).strip()
        return None

    def changes(self, base: str) -> dict[str, set[int]]:
        """Each changed file with the lines added or modified since base, working tree included."""
        changed: dict[str, set[int]] = {}
        current = None
        for line in self.git("diff", "--unified=0", "--no-renames", "--no-color", base, "--").splitlines():
            if line.startswith("+++ "):
                current = None if line == "+++ /dev/null" else line[6:]
                if current:
                    changed.setdefault(current, set())
            elif current and (m := HUNK.match(line)):
                start, count = int(m.group(1)), int(m.group(2) or 1)
                changed[current].update(range(start, start + count))
        for path in self.git("ls-files", "--others", "--exclude-standard", "-z").split("\0"):
            if path:
                changed[path] = set(range(1, self.read(path).count("\n") + 2))
        return {p: lines for p, lines in changed.items() if not match(p, self.ignore)}

    def removed_lines(self, base: str, path: str) -> list[str]:
        out = self.git("diff", "--unified=0", "--no-renames", "--no-color", base, "--", path)
        return [l[1:] for l in out.splitlines() if l.startswith("-") and not l.startswith("---")]

    def added_text(self, base: str, path: str) -> list[str]:
        out = self.git("diff", "--unified=0", "--no-renames", "--no-color", base, "--", path)
        return [l[1:] for l in out.splitlines() if l.startswith("+") and not l.startswith("+++")]


class BaseRepo(Repo):
    """The repository as it was at a ref, read through git, for engines that compare before and after."""

    def __init__(self, root: Path, ignore: list, ref: str):
        super().__init__(root, ignore)
        self.ref = ref

    @cached_property
    def files(self) -> list[str]:
        out = self.git("ls-tree", "-r", "--name-only", "-z", self.ref)
        return sorted(p for p in out.split("\0") if p and not match(p, self.ignore))

    def read(self, path: str) -> str:
        return self.show(self.ref, path) or ""
