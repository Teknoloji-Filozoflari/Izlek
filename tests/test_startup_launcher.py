"""Startup failures are reported, and user installs stay isolated."""

import builtins
import sys
from pathlib import Path

from scripts import install_user

from izlek import launcher


def _fail_app_import(monkeypatch, error):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "izlek.app":
            raise error
        return real_import(name, *args, **kwargs)

    monkeypatch.delitem(sys.modules, "izlek.app", raising=False)
    monkeypatch.setattr(builtins, "__import__", fake_import)


def test_import_failure_is_logged_and_reported(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("IZLEK_NO_ERROR_DIALOG", "1")
    _fail_app_import(
        monkeypatch, SystemError("pydantic-core 2.50.2 is incompatible")
    )

    assert launcher.main() == 1

    log_file = tmp_path / "state/izlek/logs" / launcher.ERROR_LOG_NAME
    log_text = log_file.read_text(encoding="utf-8")
    assert "SystemError: pydantic-core 2.50.2 is incompatible" in log_text
    assert "Traceback" in log_text
    stderr = capsys.readouterr().err
    assert "İzlek başlatılamadı." in stderr
    assert str(log_file) in stderr


def test_dialog_falls_back_to_notification(monkeypatch):
    shown = []
    monkeypatch.delenv("IZLEK_NO_ERROR_DIALOG", raising=False)
    monkeypatch.setattr(launcher, "_show_qt_dialog", lambda message: False)
    monkeypatch.setattr(
        launcher, "_show_notification", lambda message: shown.append(message)
    )
    launcher.show_error("bozuk")
    assert shown == ["bozuk"]


def test_shared_system_packages_add_reinstall_hint(monkeypatch, tmp_path):
    (tmp_path / "pyvenv.cfg").write_text(
        "home = /usr/bin\ninclude-system-site-packages = true\n", encoding="utf-8"
    )
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    assert launcher.shares_system_site_packages()
    assert "scripts/install_user.py" in launcher.describe_failure(ImportError("x"))

    (tmp_path / "pyvenv.cfg").write_text(
        "include-system-site-packages = false\n", encoding="utf-8"
    )
    assert not launcher.shares_system_site_packages()
    assert "install_user" not in launcher.describe_failure(ImportError("x"))


def test_entry_points_use_the_reporting_launcher():
    root = Path(__file__).resolve().parents[1]
    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    assert 'izlek = "izlek.launcher:main"' in pyproject
    main_module = (root / "src/izlek/__main__.py").read_text(encoding="utf-8")
    assert "from izlek.launcher import main" in main_module


def test_installer_creates_isolated_environment(monkeypatch, tmp_path):
    created = {}

    class Builder:
        def __init__(self, **options):
            created.update(options)

        def create(self, path):
            created["path"] = path

    monkeypatch.setattr(install_user.venv, "EnvBuilder", Builder)
    install_user.create_environment(tmp_path / "env")
    assert created["system_site_packages"] is False


def test_activation_replaces_legacy_directory(tmp_path):
    prefix = tmp_path / "izlek-app"
    legacy = prefix / ".venv"
    legacy.mkdir(parents=True)
    (legacy / "pyvenv.cfg").write_text(
        "include-system-site-packages = true\n", encoding="utf-8"
    )
    first = prefix / "envs/20261208-100000"
    first.mkdir(parents=True)

    retired = install_user.activate_environment(prefix, first)
    assert retired is not None and retired.is_dir()
    assert legacy.is_symlink() and legacy.resolve() == first.resolve()
    install_user.prune_environments(prefix, first, None)
    assert not retired.exists()

    second = install_user.new_environment_path(prefix)
    second.mkdir()
    assert install_user.activate_environment(prefix, second) is None
    assert legacy.resolve() == second.resolve()
    third = prefix / "envs/older"
    third.mkdir()
    install_user.prune_environments(prefix, second, first)
    assert first.is_dir() and second.is_dir() and not third.exists()


def test_failed_update_keeps_current_install(monkeypatch, tmp_path):
    prefix = tmp_path / "izlek-app"
    current = prefix / "envs/current"
    current.mkdir(parents=True)
    install_user.activate_environment(prefix, current)

    monkeypatch.setattr(install_user, "create_environment", lambda path: path.mkdir())

    def broken_install(environment, source):
        raise install_user.subprocess.CalledProcessError(1, ["pip", "check"])

    monkeypatch.setattr(install_user, "install_package", broken_install)
    result = install_user.main(["--prefix", str(prefix), "--no-desktop-entry"])

    assert result == 1
    assert (prefix / ".venv").resolve() == current.resolve()
    assert sorted(p.name for p in (prefix / "envs").iterdir()) == ["current"]
