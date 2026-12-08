"""Console entry point that reports startup failures instead of exiting silently.

Desktop launchers discard stderr, so an exception raised while importing the
application (for example a broken ``pydantic``/``pydantic-core`` pair) used to
look like "the app does not open". This module keeps its own imports to the
standard library so it can still run when third-party packages are broken.
"""

import importlib
import os
import shutil
import subprocess
import sys
import traceback
from datetime import datetime
from pathlib import Path

ERROR_LOG_NAME = "startup-error.log"
_NO_DIALOG_ENV = "IZLEK_NO_ERROR_DIALOG"


def _logs_dir() -> Path:
    # izlek.core.paths imports only the standard library.
    from izlek.core.paths import app_paths

    return app_paths().logs


def shares_system_site_packages(prefix: str | None = None) -> bool:
    """Return True when the running virtual environment sees system packages."""
    config = Path(sys.prefix if prefix is None else prefix) / "pyvenv.cfg"
    try:
        lines = config.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    for line in lines:
        key, separator, value = line.partition("=")
        if separator and key.strip().lower() == "include-system-site-packages":
            return value.strip().lower() == "true"
    return False


def describe_failure(error: BaseException) -> str:
    """Build the user-facing explanation for a startup failure."""
    lines = [
        "İzlek başlatılamadı.",
        f"{type(error).__name__}: {error}",
    ]
    if shares_system_site_packages():
        lines += [
            "",
            "Uygulamanın sanal ortamı sistem Python paketlerini de kullanıyor "
            "(include-system-site-packages = true). Sistem paketleri "
            "güncellendiğinde sürümler birbirini tutmayabilir.",
            "Ortamı yalıtılmış olarak yeniden kurmak için kaynak klasöründe "
            "çalıştırın: python3 scripts/install_user.py",
        ]
    return "\n".join(lines)


def write_error_log(error: BaseException, summary: str) -> Path | None:
    """Store the full traceback where users and bug reports can find it."""
    try:
        log_dir = _logs_dir()
        log_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        log_file = log_dir / ERROR_LOG_NAME
        details = "".join(
            traceback.format_exception(type(error), error, error.__traceback__)
        )
        log_file.write_text(
            f"{datetime.now().isoformat(timespec='seconds')}\n"
            f"Python {sys.version.split()[0]} ({sys.executable})\n\n"
            f"{summary}\n\n{details}",
            encoding="utf-8",
        )
        return log_file
    except Exception:
        return None


def _show_qt_dialog(message: str) -> bool:
    # Imported by name so frozen bundles do not grow by QtWidgets just for this
    # fallback; without it the notification path is used.
    try:
        qt_core = importlib.import_module("PySide6.QtCore")
        qt_widgets = importlib.import_module("PySide6.QtWidgets")
    except Exception:
        return False
    if qt_core.QCoreApplication.instance() is not None:
        return False
    try:
        application = qt_widgets.QApplication(sys.argv[:1])
        qt_widgets.QMessageBox.critical(None, "İzlek", message)
        del application
        return True
    except Exception:
        return False


def _show_notification(message: str) -> bool:
    notifier = shutil.which("notify-send")
    if notifier is None:
        return False
    try:
        subprocess.run(
            [notifier, "--urgency=critical", "--app-name=İzlek", "İzlek", message],
            check=False,
            timeout=5,
        )
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def show_error(message: str) -> None:
    """Show the error graphically when possible; stderr always gets a copy."""
    print(message, file=sys.stderr)
    if os.environ.get(_NO_DIALOG_ENV):
        return
    if not _show_qt_dialog(message):
        _show_notification(message)


def report_startup_failure(error: BaseException) -> int:
    summary = describe_failure(error)
    log_file = write_error_log(error, summary)
    message = summary
    if log_file is not None:
        message += f"\n\nAyrıntılar: {log_file}"
    traceback.print_exception(type(error), error, error.__traceback__)
    show_error(message)
    return 1


def main() -> int:
    """Import and run the application, surfacing any startup error."""
    try:
        from izlek.app import main as run_application
    except Exception as error:
        return report_startup_failure(error)
    try:
        return run_application()
    except Exception as error:
        return report_startup_failure(error)


if __name__ == "__main__":
    raise SystemExit(main())
