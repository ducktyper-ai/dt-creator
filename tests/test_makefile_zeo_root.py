"""With ZEO_ROOT set, the Makefile keeps builds, temp files and caches under it."""

import os
import subprocess
from pathlib import Path


def _variables(tmp_path: Path, env: dict[str, str], *args: str) -> dict[str, str]:
    """Expanded values the Makefile settles on, read through a helper target."""
    names = ("DIST_DIR", "SITE_DIR", "TMPDIR", "UV_CACHE_DIR", "npm_config_cache")
    helper = tmp_path / "show.mk"
    helper.write_text("show:\n" + "".join(f"\t@echo {n}=$({n})\n" for n in names))
    inherited = {"ZEO_ROOT", "MAKEFLAGS", "MFLAGS", "MAKELEVEL", "MAKEOVERRIDES", *names}
    base = {k: v for k, v in os.environ.items() if k not in inherited}
    done = subprocess.run(
        ["make", "--no-print-directory", "-f", "Makefile", "-f", str(helper), *args, "show"],
        env={**base, **env},
        text=True,
        capture_output=True,
        check=False,
    )
    return dict(line.split("=", 1) for line in done.stdout.splitlines() if "=" in line)


def test_zeo_root_sets_the_layout(tmp_path: Path) -> None:
    got = _variables(tmp_path, {"ZEO_ROOT": str(tmp_path)})
    assert got["DIST_DIR"] == f"{tmp_path}/work/dt-creator/dist"
    assert got["SITE_DIR"] == f"{tmp_path}/work/dt-creator/site"
    assert got["TMPDIR"] == f"{tmp_path}/tmp"
    assert got["UV_CACHE_DIR"] == f"{tmp_path}/cache/uv"
    assert got["npm_config_cache"] == f"{tmp_path}/cache/npm"
    assert (tmp_path / "tmp").is_dir() and (tmp_path / "cache" / "uv").is_dir()


def test_explicit_settings_win(tmp_path: Path) -> None:
    got = _variables(tmp_path, {"ZEO_ROOT": str(tmp_path), "TMPDIR": "/elsewhere"}, "DIST_DIR=out")
    assert got["DIST_DIR"] == "out" and got["TMPDIR"] == "/elsewhere"
    assert got["SITE_DIR"] == f"{tmp_path}/work/dt-creator/site"


def test_without_zeo_root_nothing_changes(tmp_path: Path) -> None:
    got = _variables(tmp_path, {})
    assert got["DIST_DIR"] == "dist" and got["SITE_DIR"] == "site"
    assert got["TMPDIR"] == "" and got["UV_CACHE_DIR"] == ""
