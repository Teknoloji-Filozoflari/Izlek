"""Install or update İzlek for the current user in an isolated virtual environment.

Layout under ``$XDG_DATA_HOME/izlek-app`` (``~/.local/share/izlek-app``)::

    envs/<timestamp>/   one self-contained virtual environment per install
    .venv -> envs/...   stable path used by the desktop entry

Every run builds a fresh environment that does not see system Python
packages, installs İzlek into it, checks dependency consistency and starts the
app headless once. Only then is ``.venv`` switched to it, so a failed update
leaves the working install untouched. The previous environment is kept for a
manual rollback (``ln -sfn envs/<old> .venv``). User data lives in
``~/.local/share/izlek`` and is never touched here.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import venv
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
LINK_NAME = ".venv"
ENVS_DIR = "envs"
SMOKE_TIMEOUT_SECONDS = 180


def default_prefix() -> Path:
    data_home = os.environ.get("XDG_DATA_HOME", "")
    base = Path(data_home) if data_home and Path(data_home).is_absolute() else (
        Path.home() / ".local/share"
    )
    return base / "izlek-app"


def environment_python(environment: Path) -> Path:
    return environment / "bin/python"


def run(command: list[str], **kwargs) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, check=True, **kwargs)


def create_environment(environment: Path) -> None:
    """Create a virtual environment that ignores system site-packages."""
    venv.EnvBuilder(
        system_site_packages=False, with_pip=True, symlinks=True, clear=True
    ).create(environment)


def install_package(environment: Path, source: str) -> None:
    python = str(environment_python(environment))
    run([python, "-m", "pip", "install", "--disable-pip-version-check", source])
    # Fails on any pydantic/pydantic-core style version mismatch.
    run([python, "-m", "pip", "check", "--disable-pip-version-check"])


def smoke_test(environment: Path) -> None:
    """Import every module and start the QML shell once, offscreen."""
    with tempfile.TemporaryDirectory(prefix="izlek-install-") as temporary:
        root = Path(temporary)
        smoke_env = dict(os.environ)
        smoke_env.update(
            QT_QPA_PLATFORM="offscreen",
            QT_QUICK_BACKEND="software",
            PYTHON_KEYRING_BACKEND="keyring.backends.null.Keyring",
            IZLEK_NO_ERROR_DIALOG="1",
            XDG_CONFIG_HOME=str(root / "config"),
            XDG_DATA_HOME=str(root / "data"),
            XDG_CACHE_HOME=str(root / "cache"),
            XDG_STATE_HOME=str(root / "state"),
        )
        run(
            [str(environment / "bin/izlek"), "--package-smoke-test"],
            env=smoke_env,
            timeout=SMOKE_TIMEOUT_SECONDS,
        )


def activate_environment(prefix: Path, environment: Path) -> Path | None:
    """Point ``prefix/.venv`` at ``environment``; return a retired legacy dir."""
    link = prefix / LINK_NAME
    retired = None
    if link.exists() and not link.is_symlink():
        # Installs made before this script used a plain directory. Its scripts
        # stop working once it moves, so it is retired rather than kept.
        retired = prefix / ENVS_DIR / f"legacy-{environment.name}"
        link.rename(retired)
    temporary = prefix / f"{LINK_NAME}.tmp"
    if temporary.is_symlink() or temporary.exists():
        temporary.unlink()
    temporary.symlink_to(environment.relative_to(prefix), target_is_directory=True)
    os.replace(temporary, link)
    return retired


def prune_environments(prefix: Path, active: Path, keep_previous: Path | None):
    """Delete environments other than the active and the previous one."""
    keep = {active.resolve()}
    if keep_previous is not None:
        keep.add(keep_previous.resolve())
    for candidate in (prefix / ENVS_DIR).iterdir():
        if candidate.is_dir() and candidate.resolve() not in keep:
            shutil.rmtree(candidate, ignore_errors=True)


def new_environment_path(prefix: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    candidate = prefix / ENVS_DIR / stamp
    counter = 1
    while candidate.exists() or candidate.is_symlink():
        counter += 1
        candidate = prefix / ENVS_DIR / f"{stamp}-{counter}"
    return candidate


def current_environment(prefix: Path) -> Path | None:
    link = prefix / LINK_NAME
    if link.is_symlink() and link.resolve().is_dir():
        return link.resolve()
    return None


def install_desktop_entry(prefix: Path) -> None:
    script = PROJECT_ROOT / "scripts/install_desktop_entry.py"
    if not script.is_file():
        return
    result = subprocess.run(
        [str(prefix / LINK_NAME / "bin/python"), str(script)], check=False
    )
    if result.returncode != 0:
        print("Uyarı: masaüstü kaydı güncellenmedi.", file=sys.stderr)


def parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--prefix", type=Path, default=default_prefix(),
        help="Kurulum klasörü (varsayılan: ~/.local/share/izlek-app)",
    )
    parser.add_argument(
        "--source", default=str(PROJECT_ROOT),
        help="Kurulacak kaynak klasörü veya wheel dosyası",
    )
    parser.add_argument(
        "--skip-smoke-test", action="store_true",
        help="Geçici klasörlerle yapılan ekransız açılış denemesini atla",
    )
    parser.add_argument(
        "--no-desktop-entry", action="store_true",
        help="Masaüstü kaydını kurma veya güncelleme",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    arguments = parse_arguments(argv)
    prefix = arguments.prefix.expanduser().absolute()
    (prefix / ENVS_DIR).mkdir(parents=True, exist_ok=True)
    environment = new_environment_path(prefix)
    previous = current_environment(prefix)

    try:
        create_environment(environment)
        install_package(environment, arguments.source)
        if not arguments.skip_smoke_test:
            smoke_test(environment)
    except (OSError, subprocess.SubprocessError) as error:
        shutil.rmtree(environment, ignore_errors=True)
        print(
            f"Kurulum başarısız oldu: {error}\n"
            "Mevcut kurulum değiştirilmedi.",
            file=sys.stderr,
        )
        return 1

    activate_environment(prefix, environment)
    prune_environments(prefix, environment, previous)
    if not arguments.no_desktop_entry:
        install_desktop_entry(prefix)
    print(f"İzlek kuruldu: {prefix / LINK_NAME / 'bin/izlek'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
