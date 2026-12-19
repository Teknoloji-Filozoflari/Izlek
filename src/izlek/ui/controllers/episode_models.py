"""List models for the series episode list.

A plain ``QVariantList`` makes QML rebuild every row when one episode
changes. These models update a single row in place, so marking an episode or
reading a refreshed season keeps the list, its scroll position and its focus.
"""

from typing import Any

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QSortFilterProxyModel,
    Qt,
    Signal,
    Slot,
)

_ROLE_NAMES = (
    "season",
    "number",
    "code",
    "name",
    "date",
    "aired",
    "overview",
    "runtime",
    "rating",
    "votes",
    "watched",
    "favorite",
)
_ROLES = {Qt.ItemDataRole.UserRole + 1 + index: name for index, name in
          enumerate(_ROLE_NAMES)}
_ROLE_BY_NAME = {name: role for role, name in _ROLES.items()}

FILTER_ALL = 0
FILTER_WATCHED = 1
FILTER_UNWATCHED = 2

_Index = QModelIndex | QPersistentModelIndex


def episode_code(season: int, number: int) -> str:
    """Short code such as ``S01E05``; specials stay ``S00E01``."""
    return f"S{max(season, 0):02d}E{max(number, 0):02d}"


def _row(item: dict[str, Any]) -> dict[str, Any]:
    season = int(item.get("season", 0) or 0)
    number = int(item.get("number", 0) or 0)
    return {
        "season": season,
        "number": number,
        "code": episode_code(season, number),
        "name": item.get("name") or "",
        "date": item.get("date") or "",
        "aired": bool(item.get("aired", True)),
        "overview": item.get("overview") or "",
        "runtime": int(item.get("runtime") or 0),
        "rating": float(item.get("rating") or 0),
        "votes": int(item.get("votes") or 0),
        "watched": bool(item.get("watched")),
        "favorite": bool(item.get("favorite")),
    }


class EpisodeListModel(QAbstractListModel):
    """Episodes of the season (or every season) shown on the detail page."""

    countChanged = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._rows: list[dict[str, Any]] = []
        self._positions: dict[tuple[int, int], int] = {}

    def rowCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index: _Index, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        name = _ROLES.get(role)
        if name is None:
            return None
        return self._rows[index.row()][name]

    def roleNames(self) -> dict[int, QByteArray]:
        return {role: QByteArray(name.encode()) for role, name in _ROLES.items()}

    @Property(int, notify=countChanged)
    def count(self) -> int:
        return len(self._rows)

    def items(self) -> list[dict[str, Any]]:
        return [dict(row) for row in self._rows]

    def set_items(self, items: list[dict[str, Any]]) -> None:
        """Show a new list; rows that only changed values update in place."""
        rows = [_row(item) for item in items]
        keys = [(row["season"], row["number"]) for row in rows]
        current = [(row["season"], row["number"]) for row in self._rows]
        if keys == current:
            for position, row in enumerate(rows):
                if row != self._rows[position]:
                    self._rows[position] = row
                    index = self.index(position)
                    self.dataChanged.emit(index, index)
            return
        self.beginResetModel()
        self._rows = rows
        self._positions = {key: position for position, key in enumerate(keys)}
        self.endResetModel()
        self.countChanged.emit()

    def update_item(self, season: int, number: int, **changes: Any) -> bool:
        """Change one episode's fields; returns whether the row is shown."""
        position = self._positions.get((season, number))
        if position is None:
            return False
        row = self._rows[position]
        roles = [
            _ROLE_BY_NAME[name]
            for name, value in changes.items()
            if name in _ROLE_BY_NAME and row.get(name) != value
        ]
        if not roles:
            return True
        row.update({name: value for name, value in changes.items()
                    if name in _ROLE_BY_NAME})
        index = self.index(position)
        self.dataChanged.emit(index, index, roles)
        return True

    def find(self, season: int, number: int) -> dict[str, Any] | None:
        position = self._positions.get((season, number))
        return None if position is None else dict(self._rows[position])


class EpisodeFilterModel(QSortFilterProxyModel):
    """Watched filter and free-text search over :class:`EpisodeListModel`."""

    filterChanged = Signal()
    countChanged = Signal()

    def __init__(self, source: EpisodeListModel, parent: QObject | None = None):
        super().__init__(parent)
        self._mode = FILTER_ALL
        self._search = ""
        self.setSourceModel(source)
        self.setDynamicSortFilter(True)
        for signal in (
            self.rowsInserted, self.rowsRemoved, self.modelReset, self.layoutChanged,
        ):
            signal.connect(self.countChanged)

    @Property(int, notify=filterChanged)
    def mode(self) -> int:
        return self._mode

    @Property(str, notify=filterChanged)
    def search(self) -> str:
        return self._search

    @Property(int, notify=countChanged)
    def count(self) -> int:
        return self.rowCount()

    @Slot(int)
    def setMode(self, mode: int) -> None:
        if mode not in (FILTER_ALL, FILTER_WATCHED, FILTER_UNWATCHED):
            return
        if mode != self._mode:
            self._mode = mode
            self._refilter()

    @Slot(str)
    def setSearch(self, text: str) -> None:
        text = (text or "").strip().casefold()
        if text != self._search:
            self._search = text
            self._refilter()

    def _refilter(self) -> None:
        self.invalidateFilter()
        self.filterChanged.emit()
        self.countChanged.emit()

    def filterAcceptsRow(self, source_row: int, source_parent: _Index) -> bool:
        source = self.sourceModel()
        index = source.index(source_row, 0, source_parent)
        watched = bool(source.data(index, _ROLE_BY_NAME["watched"]))
        if self._mode == FILTER_WATCHED and not watched:
            return False
        if self._mode == FILTER_UNWATCHED and watched:
            return False
        if not self._search:
            return True
        code = str(source.data(index, _ROLE_BY_NAME["code"]) or "")
        name = str(source.data(index, _ROLE_BY_NAME["name"]) or "")
        number = str(source.data(index, _ROLE_BY_NAME["number"]) or "")
        return (
            self._search in name.casefold()
            or self._search in code.casefold()
            or self._search == number
        )


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Watch numbers for the episodes on screen, from real saved data only."""
    total = len(rows)
    watched = sum(1 for row in rows if row["watched"])
    rated = [row for row in rows if row["votes"] > 0 and row["rating"] > 0]
    remaining = sum(
        row["runtime"] for row in rows if not row["watched"] and row["aired"]
    )
    top = max(rated, key=lambda row: (row["rating"], row["votes"]), default=None)
    return {
        "total": total,
        "watched": watched,
        "unwatched": total - watched,
        "aired": sum(1 for row in rows if row["aired"]),
        "favorites": sum(1 for row in rows if row["favorite"]),
        "remainingMinutes": remaining,
        "watchedMinutes": sum(row["runtime"] for row in rows if row["watched"]),
        "averageRating": round(sum(row["rating"] for row in rated) / len(rated), 1)
        if rated
        else 0,
        "topRated": (
            {"code": top["code"], "name": top["name"], "rating": top["rating"]}
            if top
            else None
        ),
    }
