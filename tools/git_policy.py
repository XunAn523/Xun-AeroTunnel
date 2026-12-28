"""Local Git checks and a read-only CI check. Uses only the standard library."""
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

TOPIC = r"(?:feat|fix|perf|refactor|docs|test|build|ci|chore|hotfix)/[a-z0-9]+(?:-[a-z0-9]+)*"
RELEASE = r"release/\d+\.\d+\.\d+"
TITLE = re.compile(
    r"(?:feat|fix|perf|refactor|docs|test|build|ci|chore|revert)"
    r"\([a-z0-9][a-z0-9-]*\)!?: \S.*"
)
SKIP = {"local-data", "results", "work", "model", "stock-geometry", "node_modules",
        ".venv", ".venv-v2", ".venv-aero", "secrets", "__pycache__"}
LIMIT = 10 * 1024 * 1024


def git(*args):
    return subprocess.check_output(["git", *args])


def check_topic(name):
    if not re.fullmatch(f"{TOPIC}|{RELEASE}", name):
        raise SystemExit(f"Use a topic branch such as feat/wing-editor or release/0.2.0 (got {name!r}).")


def check_title(title):
    if not TITLE.fullmatch(title) or len(title) > 72:
        raise SystemExit("Expected type(scope): summary, at most 72 characters.")


def check_files(staged):
    if staged:
        paths = git("diff", "--cached", "--name-only", "--diff-filter=ACMRT", "-z", "--")
    else:
        paths = git("ls-tree", "-r", "-z", "--name-only", "HEAD")
    names = [name for name in paths.split(b"\0") if name]
    prefix = b":" if staged else b"HEAD:"
    objects = b"".join(prefix + name + b"\0" for name in names)
    sizes = subprocess.check_output(
        ["git", "cat-file", "-z", "--batch-check=%(objectsize)"], input=objects
    ).splitlines()
    if len(sizes) != len(names):
        raise SystemExit("Could not verify each object size.")
    for raw, size in zip(names, sizes):
        path = raw.decode("utf-8")
        if not path:
            continue
        p = PurePosixPath(path.lower())
        if (SKIP.intersection(p.parts[:-1]) or p.parts[:2] in (("viewer", "build"), ("viewer", "test-output"))
                or p.name in {"id_rsa", "id_ed25519", ".env", ".npmrc", ".pypirc"}
                or (p.name.startswith(".env.") and p.name != ".env.example")
                or p.suffix in {".key", ".pem", ".pfx", ".p12", ".sqlite", ".sqlite3", ".stl", ".onnx", ".gguf"}):
            raise SystemExit(f"Keep local data or credentials outside Git: {path}")
        if not size.isdigit() or int(size) > LIMIT:
            raise SystemExit(f"Store artifacts over 10 MiB outside Git: {path}")


def main(args):
    if args == ["staged"]:
        branch = git("branch", "--show-current").decode().strip()
        if branch == "main":
            raise SystemExit("Create a topic from dev. Use a pull request to update main.")
        if branch and branch != "dev":
            check_topic(branch)
        check_files(True)
    elif len(args) == 2 and args[0] == "message":
        lines = Path(args[1]).read_text(encoding="utf-8-sig").splitlines()
        title = lines[0] if lines else ""
        if not title.startswith(("Merge ", "Revert ")):
            check_title(title)
    elif args == ["tree"]:
        check_files(False)
    elif len(args) == 4 and args[0] == "pr":
        _, base, head, title = args
        if base == "main":
            if head != "dev" and not re.fullmatch(f"{RELEASE}|hotfix/[a-z0-9]+(?:-[a-z0-9]+)*", head):
                raise SystemExit("Merge to main only from dev, release/* or hotfix/*.")
        elif base == "dev" and head != "main":
            check_topic(head)
        check_title(title)
    else:
        raise SystemExit("Use staged, message <file>, tree or pr <base> <head> <title>.")


if __name__ == "__main__":
    main(sys.argv[1:])
