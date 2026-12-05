"""The committed pre-push hook runs the one gate, and only when a push has something to verify."""

import os
import stat
import subprocess
from pathlib import Path

import pytest

HOOK = Path(".githooks/pre-push")
ZERO = "0" * 40
SHA = "a" * 40


def _run(tmp_path: Path, stdin: str, make_exit: int = 0) -> tuple[int, list[str]]:
    fake = tmp_path / "bin"
    fake.mkdir()
    log = tmp_path / "calls"
    script = fake / "make"
    script.write_text(f'#!/bin/sh\necho "$@" >> "{log}"\nexit {make_exit}\n')
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    env = {**os.environ, "PATH": f"{fake}{os.pathsep}{os.environ['PATH']}"}
    done = subprocess.run(
        ["sh", str(HOOK.resolve())],
        input=stdin,
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )
    return done.returncode, log.read_text().splitlines() if log.exists() else []


def test_the_hook_is_committed_and_executable() -> None:
    assert HOOK.is_file()
    assert HOOK.stat().st_mode & stat.S_IXUSR


def test_a_push_runs_make_verify(tmp_path: Path) -> None:
    code, calls = _run(tmp_path, f"refs/heads/x {SHA} refs/heads/x {ZERO}\n")
    assert (code, calls) == (0, ["verify"])


def test_a_failing_gate_blocks_the_push(tmp_path: Path) -> None:
    code, calls = _run(tmp_path, f"refs/heads/x {SHA} refs/heads/x {ZERO}\n", make_exit=2)
    assert code == 2 and calls == ["verify"]


def test_deleting_a_branch_has_nothing_to_verify(tmp_path: Path) -> None:
    code, calls = _run(tmp_path, f"(delete) {ZERO} refs/heads/x {SHA}\n")
    assert (code, calls) == (0, [])


@pytest.mark.parametrize("local_sha", [SHA, ZERO])
def test_a_push_to_main_is_refused_without_running_the_gate(tmp_path: Path, local_sha: str) -> None:
    code, calls = _run(tmp_path, f"refs/heads/x {local_sha} refs/heads/main {SHA}\n")
    assert (code, calls) == (1, [])


def test_setup_enables_the_hook() -> None:
    makefile = Path("Makefile").read_text()
    assert "setup: sync hooks " in makefile
    assert "sh scripts/install_hooks.sh" in makefile


INSTALL = Path("scripts/install_hooks.sh")


def _git_env() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return {**env, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=cwd, env=_git_env(), text=True, capture_output=True, check=False
    )
    return done.stdout.strip()


def _install(cwd: Path) -> tuple[int, str]:
    done = subprocess.run(
        ["sh", str(INSTALL.resolve())],
        cwd=cwd,
        env=_git_env(),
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
