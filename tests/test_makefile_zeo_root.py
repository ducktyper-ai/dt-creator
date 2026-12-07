"""With ZEO_ROOT set, the Makefile keeps builds, temp files and caches under it."""

import os
import re
import subprocess
from pathlib import Path


def _variables(env: dict[str, str], *args: str) -> dict[str, str]:
    names = ("DIST_DIR", "SITE_DIR", "TMPDIR", "UV_CACHE_DIR", "npm_config_cache")
    inherited = {"ZEO_ROOT", "MAKEFLAGS", "MFLAGS", "MAKELEVEL", "MAKEOVERRIDES", *names}
    base = {k: v for k, v in os.environ.items() if k not in inherited}
    done = subprocess.run(
        ["make", "-pn", "--no-print-directory", *args, "help"],
        env={**base, **env},
        text=True,
        capture_output=True,
        check=False,
    )
    pattern = "^(" + "|".join(names) + ") [:?]?= (.*)$"
    return dict(re.findall(pattern, done.stdout, re.M))


def test_zeo_root_sets_the_layout(tmp_path: Path) -> None:
    got = _variables({"ZEO_ROOT": str(tmp_path)})
    assert got["DIST_DIR"] == f"{tmp_path}/work/dt-creator/dist"
    assert got["SITE_DIR"] == f"{tmp_path}/work/dt-creator/site"
    assert got["TMPDIR"] == f"{tmp_path}/tmp"
    assert got["UV_CACHE_DIR"] == f"{tmp_path}/cache/uv"
    assert got["npm_config_cache"] == f"{tmp_path}/cache/npm"
    assert (tmp_path / "tmp").is_dir() and (tmp_path / "cache" / "uv").is_dir()


def test_explicit_settings_win(tmp_path: Path) -> None:
    got = _variables({"ZEO_ROOT": str(tmp_path), "TMPDIR": "/elsewhere"}, "DIST_DIR=out")
    assert got["DIST_DIR"] == "out" and got["TMPDIR"] == "/elsewhere"
    assert got["SITE_DIR"] == f"{tmp_path}/work/dt-creator/site"


def test_without_zeo_root_nothing_changes() -> None:
    got = _variables({})
    assert got["DIST_DIR"] == "dist" and got["SITE_DIR"] == "site"
    assert "TMPDIR" not in got and "UV_CACHE_DIR" not in got
