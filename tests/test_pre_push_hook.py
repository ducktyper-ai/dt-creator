"""The committed pre-push hook runs the one gate, and only when a push has something to verify."""

import os
import stat
import subprocess
from pathlib import Path

import pytest

HOOK = Path(".githooks/pre-push")
ZERO = "0" * 40
OTHER = "a" * 40


INSTALL = Path("scripts/install_hooks.sh")


def _git_env() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return {**env, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=cwd, env=_git_env(), text=True, capture_output=True, check=False
    )
    return done.stdout.strip()


def _checkout(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "file").write_text("one\n")
    _git(repo, "add", "file")
    return repo, _commit(repo, "one")


def _commit(repo: Path, message: str) -> str:
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    _git(repo, *who, "commit", "-q", "--allow-empty", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _run(
    tmp_path: Path, repo: Path, *refs: tuple[str, str], make_exit: int = 0
) -> tuple[int, list[str]]:
    """Run the hook for (local sha, remote ref) pairs with a stand-in make."""
    fake = tmp_path / "bin"
    fake.mkdir(exist_ok=True)
    log = tmp_path / "calls"
    script = fake / "make"
    script.write_text(f'#!/bin/sh\necho "$@" >> "{log}"\nexit {make_exit}\n')
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    env = _git_env()
    env["PATH"] = f"{fake}{os.pathsep}{env['PATH']}"
    done = subprocess.run(
        ["sh", str(HOOK.resolve())],
        cwd=repo,
        input="".join(f"refs/heads/x {sha} {remote} {ZERO}\n" for sha, remote in refs),
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )
    return done.returncode, log.read_text().splitlines() if log.exists() else []


def test_the_hook_is_committed_and_executable() -> None:
    assert HOOK.is_file()
    assert HOOK.stat().st_mode & stat.S_IXUSR


def test_a_push_of_the_checked_out_commit_runs_make_verify(tmp_path: Path) -> None:
    repo, head = _checkout(tmp_path)
    assert _run(tmp_path, repo, (head, "refs/heads/x")) == (0, ["verify"])


def test_a_failing_gate_blocks_the_push(tmp_path: Path) -> None:
    repo, head = _checkout(tmp_path)
    assert _run(tmp_path, repo, (head, "refs/heads/x"), make_exit=2) == (2, ["verify"])


def test_deleting_a_branch_has_nothing_to_verify(tmp_path: Path) -> None:
    repo, _head = _checkout(tmp_path)
    assert _run(tmp_path, repo, (ZERO, "refs/heads/x")) == (0, [])


def test_several_refs_run_the_gate_once(tmp_path: Path) -> None:
    repo, head = _checkout(tmp_path)
    refs = [(ZERO, "refs/heads/old"), (head, "refs/heads/x"), (head, "refs/heads/y")]
    assert _run(tmp_path, repo, *refs) == (0, ["verify"])


@pytest.mark.parametrize("annotated", [False, True])
def test_a_tag_on_the_checked_out_commit_runs_the_gate(tmp_path: Path, annotated: bool) -> None:
    repo, _head = _checkout(tmp_path)
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "tag.gpgsign=false"]
    _git(repo, *who, "tag", *(["-a", "-m", "v"] if annotated else []), "v")
    sha = _git(repo, "rev-parse", "refs/tags/v")
    assert _run(tmp_path, repo, (sha, "refs/tags/v")) == (0, ["verify"])


@pytest.mark.parametrize("kind", ["older commit", "unknown object"])
def test_a_ref_that_is_not_checked_out_is_refused(tmp_path: Path, kind: str) -> None:
    repo, older = _checkout(tmp_path)
    head = _commit(repo, "two")
    other = older if kind == "older commit" else OTHER
    refs = [(head, "refs/heads/x"), (other, "refs/heads/y")]
    assert _run(tmp_path, repo, *refs) == (1, [])


@pytest.mark.parametrize("name", ["file", "untracked"])
def test_a_dirty_tree_is_refused(tmp_path: Path, name: str) -> None:
    repo, head = _checkout(tmp_path)
    _git(repo, "config", "status.showUntrackedFiles", "no")
    (repo / name).write_text("changed\n")
    assert _run(tmp_path, repo, (head, "refs/heads/x")) == (1, [])


@pytest.mark.parametrize("deletes", [False, True])
def test_a_push_to_main_is_refused_without_running_the_gate(tmp_path: Path, deletes: bool) -> None:
    repo, head = _checkout(tmp_path)
    refs = [(head, "refs/heads/x"), (ZERO if deletes else head, "refs/heads/main")]
    assert _run(tmp_path, repo, *refs) == (1, [])


def test_setup_enables_the_hook() -> None:
    makefile = Path("Makefile").read_text()
    assert "setup: sync hooks " in makefile
    assert "sh scripts/install_hooks.sh" in makefile


def _install(cwd: Path, **env: str) -> tuple[int, str]:
    done = subprocess.run(
        ["sh", str(INSTALL.resolve())],
        cwd=cwd,
        env={**_git_env(), **env},
        text=True,
        capture_output=True,
        check=False,
    )
    return done.returncode, done.stdout + done.stderr


def _hooks_path(repo: Path) -> str:
    return _git(repo, "config", "--get", "core.hooksPath")


def test_install_enables_the_hook_in_a_fresh_checkout_and_repeats(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    for _ in range(2):
        code, _output = _install(tmp_path)
        assert (code, _hooks_path(tmp_path)) == (0, ".githooks")


def test_install_keeps_an_existing_hooks_path(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "core.hooksPath", "policy-hooks")
    code, output = _install(tmp_path)
    assert (code, _hooks_path(tmp_path)) == (0, "policy-hooks")
    assert "refused" in output


def test_install_keeps_hooks_in_the_default_directory(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    hooks = tmp_path / ".git" / "hooks"
    hooks.mkdir(exist_ok=True)
    (hooks / "pre-commit").write_text("#!/bin/sh\n")
    code, output = _install(tmp_path)
    assert (code, _hooks_path(tmp_path)) == (0, "")
    assert "refused" in output


def test_install_never_configures_an_enclosing_repository(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    unpacked = tmp_path / "unpacked"
    unpacked.mkdir()
    code, output = _install(unpacked)
    assert (code, _hooks_path(tmp_path)) == (0, "")
    assert "nothing installed" in output


def test_install_outside_git_does_nothing(tmp_path: Path) -> None:
    code, output = _install(tmp_path)
    assert code == 0 and "nothing installed" in output


def test_install_keeps_a_hooks_path_set_for_the_user(tmp_path: Path) -> None:
    repo, _head = _checkout(tmp_path)
    config = tmp_path / "userconfig"
    config.write_text("[core]\n\thooksPath = user-hooks\n")
    code, output = _install(repo, GIT_CONFIG_GLOBAL=str(config))
    assert (code, _hooks_path(repo)) == (0, "")
    assert "refused" in output


def test_install_from_a_linked_worktree(tmp_path: Path) -> None:
    repo, _head = _checkout(tmp_path)
    linked = tmp_path / "linked"
    _git(repo, "worktree", "add", "-q", "--detach", str(linked))
    code, _output = _install(linked)
    assert (code, _hooks_path(linked), _hooks_path(repo)) == (0, ".githooks", ".githooks")


def test_install_from_a_linked_worktree_keeps_shared_hooks(tmp_path: Path) -> None:
    repo, _head = _checkout(tmp_path)
    linked = tmp_path / "linked"
    _git(repo, "worktree", "add", "-q", "--detach", str(linked))
    hooks = repo / ".git" / "hooks"
    hooks.mkdir(exist_ok=True)
    (hooks / "pre-commit").write_text("#!/bin/sh\n")
    code, output = _install(linked)
    assert (code, _hooks_path(repo)) == (0, "")
    assert "refused" in output


def test_install_in_a_submodule_configures_only_the_submodule(tmp_path: Path) -> None:
    source, _head = _checkout(tmp_path)
    parent = tmp_path / "parent"
    parent.mkdir()
    _git(parent, "init", "-q")
    _git(parent, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(source), "sub")
    code, _output = _install(parent / "sub")
    assert (code, _hooks_path(parent / "sub"), _hooks_path(parent)) == (0, ".githooks", "")
