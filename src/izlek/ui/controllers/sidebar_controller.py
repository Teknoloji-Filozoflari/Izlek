"""Remember how the main menu looks: open or folded, and which pages it lists."""

from PySide6.QtCore import Property, QObject, QSettings, Signal, Slot

_KEY = "ui/sidebar_expanded"
_HIDDEN_KEY = "ui/sidebar_hidden"
# Home and Settings always stay: the way back in is through them.
OPTIONAL_PAGES = (
    "awards",
    "movies",
    "shows",
    "upcoming",
    "series",
    "lists",
    "people",
    "statistics",
)


def _as_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return False


class SidebarController(QObject):
    """Folded with every page by default; the choices survive restarts."""

    changed = Signal()
    hiddenChanged = Signal()

    def __init__(
        self, settings: QSettings | None = None, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        self._expanded = (
            _as_bool(settings.value(_KEY, False)) if settings is not None else False
        )
        saved = settings.value(_HIDDEN_KEY, "") if settings is not None else ""
        names = saved.split(" ") if isinstance(saved, str) else []
        self._hidden = [name for name in OPTIONAL_PAGES if name in names]

    @Property(bool, notify=changed)
    def expanded(self) -> bool:
        return self._expanded

    @Slot(bool)
    def setExpanded(self, expanded: bool) -> None:
        wanted = bool(expanded)
        if wanted == self._expanded:
            return
        self._expanded = wanted
        self._save(_KEY, wanted)
        self.changed.emit()

    @Slot()
    def toggle(self) -> None:
        self.setExpanded(not self._expanded)

    @Property("QStringList", constant=True)
    def optionalPages(self) -> list[str]:
        return list(OPTIONAL_PAGES)

    @Property("QStringList", notify=hiddenChanged)
    def hidden(self) -> list[str]:
        return list(self._hidden)

    @Slot(str, bool)
    def setShown(self, page: str, shown: bool) -> None:
        hidden = [
            name
            for name in OPTIONAL_PAGES
            if (not shown if name == page else name in self._hidden)
        ]
        if hidden == self._hidden:
            return
        self._hidden = hidden
        self._save(_HIDDEN_KEY, " ".join(hidden))
        self.hiddenChanged.emit()

    def _save(self, key: str, value: object) -> None:
        if self._settings is not None:
            self._settings.setValue(key, value)
            self._settings.sync()
