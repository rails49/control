#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# ///
"""Fail where a branch changed more than comments and docstrings.

Usage, from anywhere in the checkout, with paths from its root:
    uv run scripts/comments_only.py <path>...

It compares each changed Python file under the paths, as it is in the work
tree, with its version at the merge base with origin/main. It prints each file
whose code differs, each that was added or deleted, and each path that is not
there. A string that is a statement of its own counts as a docstring, wherever
it stands.
"""

import ast
import subprocess
import sys
from pathlib import Path

from checkout import ROOT


class _Undocumented(ast.NodeTransformer):
    def visit_Expr(self, node: ast.Expr) -> ast.Expr | None:
        value = node.value
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            return None
        return node


def code(source: bytes) -> str:
    """The syntax tree without docstrings, as text to compare."""
    return ast.dump(_Undocumented().visit(ast.parse(source)))


def git(root: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(root), "-c", "core.quotePath=false", *args],
        check=True,
        stdout=subprocess.PIPE,
    ).stdout


def check(root: Path, paths: list[str]) -> list[str]:
    """Each changed file that fails, as '<file>: <why>', sorted."""
    base = git(root, "merge-base", "origin/main", "HEAD").decode().strip()
    diff = git(root, "diff", "--name-status", "--no-renames", base, "--", *paths)
    changed = [line.split("\t") for line in diff.decode().splitlines()]
    untracked = git(root, "ls-files", "-o", "--exclude-standard", "--", *paths)
    changed += [["A", path] for path in untracked.decode().splitlines()]
    known = {path for _, path in changed}
    offences = [
        f"{path}: no such path"
        for path in paths
        if path not in known and not (root / path).exists()
    ]
    for status, path in changed:
        if not path.endswith(".py"):
            continue
        if status == "A":
            offences.append(f"{path}: added")
        elif status == "D":
            offences.append(f"{path}: deleted")
        elif code(git(root, "show", f"{base}:{path}")) != code((root / path).read_bytes()):
            offences.append(f"{path}: the code differs")
    return sorted(offences)


def main() -> int:
    paths = sys.argv[1:]
    if not paths:
        print("usage: uv run scripts/comments_only.py <path>...", file=sys.stderr)
        return 2
    offences = check(ROOT, paths)
    for offence in offences:
        print(offence)
    return 1 if offences else 0


if __name__ == "__main__":
    sys.exit(main())
