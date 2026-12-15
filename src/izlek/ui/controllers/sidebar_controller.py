"""Remember whether the main menu is open (labels) or folded (icon rail)."""

from PySide6.QtCore import Property, QObject, QSettings, Signal, Slot

_KEY = "ui/sidebar_expanded"


def _as_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return False


class SidebarController(QObject):
    """Folded by default, as before; the choice survives restarts."""

    changed = Signal()

    def __init__(
        self, settings: QSettings | None = None, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        self._expanded = (
            _as_bool(settings.value(_KEY, False)) if settings is not None else False
        )

    @Property(bool, notify=changed)
    def expanded(self) -> bool:
        return self._expanded

    @Slot(bool)
    def setExpanded(self, expanded: bool) -> None:
        wanted = bool(expanded)
        if wanted == self._expanded:
            return
        self._expanded = wanted
        if self._settings is not None:
            self._settings.setValue(_KEY, wanted)
            self._settings.sync()
        self.changed.emit()

    @Slot()
    def toggle(self) -> None:
        self.setExpanded(not self._expanded)
