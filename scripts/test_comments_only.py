"""Tests of scripts/comments_only.py, in a scratch repository."""

import subprocess
from pathlib import Path

from comments_only import check

BEFORE = '''"""A module."""

LIMIT = 3
"""How many."""


class Queue:
    """A queue."""

    def size(self) -> int:
        """Its size."""
        # Counted here.
        return LIMIT  # for now
'''


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=A", "-c", "user.email=a@example.org", *args],
        check=True,
        capture_output=True,
    )


def branch(repo: Path) -> Path:
    """A checkout whose origin/main holds BEFORE as a/one.py and a/two.py."""
    (repo / "a").mkdir()
    (repo / "a/one.py").write_text(BEFORE)
    (repo / "a/two.py").write_text(BEFORE)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "before")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    return repo


def test_a_change_to_docstrings_and_comments_passes(tmp_path: Path) -> None:
    repo = branch(tmp_path)
    (repo / "a/one.py").write_text(
        "LIMIT = 3\n\n\nclass Queue:\n    def size(self) -> int:\n"
        '        """How many wait."""\n        return LIMIT\n'
    )
    assert check(repo, ["a/one.py"]) == []


def test_a_change_to_code_fails_and_names_the_file(tmp_path: Path) -> None:
    repo = branch(tmp_path)
    (repo / "a/one.py").write_text(BEFORE.replace("LIMIT = 3", "LIMIT = 4"))
    assert check(repo, ["a"]) == ["a/one.py: the code differs"]


def test_a_committed_change_is_compared_with_the_merge_base(tmp_path: Path) -> None:
    repo = branch(tmp_path)
    git(repo, "switch", "-q", "-c", "work")
    (repo / "a/one.py").write_text(BEFORE.replace("LIMIT = 3", "LIMIT = 4"))
    git(repo, "commit", "-q", "-a", "-m", "on the branch")
    git(repo, "switch", "-q", "main")
    (repo / "a/two.py").write_text(BEFORE.replace("LIMIT = 3", "LIMIT = 5"))
    git(repo, "commit", "-q", "-a", "-m", "on main since")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(repo, "switch", "-q", "work")
    assert check(repo, ["a"]) == ["a/one.py: the code differs"]


def test_an_added_and_a_deleted_file_fail(tmp_path: Path) -> None:
    repo = branch(tmp_path)
    (repo / "a/one.py").unlink()
    (repo / "a/three.py").write_text(BEFORE)
    (repo / "a/four.py").write_text(BEFORE)
    git(repo, "add", "a/four.py")
    assert check(repo, ["a"]) == ["a/four.py: added", "a/one.py: deleted", "a/three.py: added"]


def test_only_python_files_under_the_paths_are_compared(tmp_path: Path) -> None:
    repo = branch(tmp_path)
    (repo / "a/two.py").write_text("LIMIT = 4\n")
    (repo / "a/notes.md").write_text("Notes.\n")
    assert check(repo, ["a/one.py", "a/notes.md"]) == []


def test_a_path_that_is_not_there_fails(tmp_path: Path) -> None:
    assert check(branch(tmp_path), ["a/onne.py"]) == ["a/onne.py: no such path"]


def test_a_deleted_file_named_as_a_path_fails_once(tmp_path: Path) -> None:
    repo = branch(tmp_path)
    (repo / "a/one.py").unlink()
    assert check(repo, ["a/one.py"]) == ["a/one.py: deleted"]


def test_a_file_whose_name_is_not_ascii_is_compared(tmp_path: Path) -> None:
    repo = branch(tmp_path)
    (repo / "a/größe.py").write_text(BEFORE)
    git(repo, "add", "a/größe.py")
    assert check(repo, ["a"]) == ["a/größe.py: added"]
