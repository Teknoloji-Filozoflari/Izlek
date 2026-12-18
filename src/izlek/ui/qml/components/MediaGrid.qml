import QtQuick
import QtQuick.Controls
import "../theme" as Tokens

GridView {
    id: grid
    property var items: []
    property var quickLibraryController: null
    property var dismissController: null
    property bool compact: false
    readonly property int targetCardWidth: compact ? Tokens.Theme.cardCompactWidth : Tokens.Theme.cardWidth
    readonly property real posterCardWidth: Math.min(targetCardWidth, cellWidth - Tokens.Theme.gridGap)
    readonly property real posterCardHeight: Math.round(posterCardWidth * 1.5) + Tokens.Theme.cardInfoHeight
        + (quickLibraryController ? Tokens.Theme.controlHeight + Tokens.Theme.spaceSm : 0)
    readonly property int columns: Math.max(1, Math.floor(width / (targetCardWidth
                                                          + Tokens.Theme.gridGap)))
    // The view's rows live in a ListModel of title keys, not in the items
    // array itself. Controllers publish a fresh array whenever one poster
    // finishes downloading; handing that array to `model` would make the
    // GridView throw away every card and jump back to the top for each
    // poster, which left rows half drawn while the user scrolled. Here a
    // poster only refreshes the card's data, a dismissed title removes just
    // its row, and only a different set of titles (a new page or search)
    // rebuilds the rows and starts again at the top.
    property var _keys: []
    signal mediaActivated(var media)
    model: ListModel { id: rows }
    function _keyOf(item) {
        return item ? (item.mediaType || "") + ":" + item.id : ""
    }
    function _syncRows() {
        var next = []
        for (var i = 0; i < items.length; ++i)
            next.push(_keyOf(items[i]))
        var previous = _keys
        if (next.join(",") === previous.join(","))
            return
        // Titles only removed, order kept: drop those rows in place.
        var removed = []
        var j = 0
        for (var k = 0; k < previous.length; ++k) {
            if (j < next.length && previous[k] === next[j])
                ++j
            else
                removed.push(k)
        }
        _keys = next
        if (j === next.length && next.length > 0 && removed.length > 0) {
            for (var r = removed.length - 1; r >= 0; --r)
                rows.remove(removed[r])
            return
        }
        rows.clear()
        for (var n = 0; n < next.length; ++n)
            rows.append({ "titleKey": next[n] })
        currentIndex = rows.count > 0 ? 0 : -1
        positionViewAtBeginning()
    }
    onItemsChanged: _syncRows()
    Component.onCompleted: _syncRows()
    cellWidth: width / columns
    cellHeight: posterCardHeight + Tokens.Theme.gridGap
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    // Stop scrolling on row boundaries so the top row always shows whole
    // cards (a half-scrolled row looked like cards without posters). The
    // bottom margin makes the last scroll position land on a row too.
    snapMode: GridView.SnapToRow
    bottomMargin: {
        var rows = columns > 0 ? Math.ceil(count / columns) : 0
        var overflow = rows * cellHeight - height
        if (overflow <= 0 || cellHeight <= 0) return 0
        var rest = overflow % cellHeight
        return rest > 0.5 ? cellHeight - rest : 0
    }
    keyNavigationEnabled: true

    delegate: MediaCardDelegate {
        required property int index
        media: grid.items[index] || ({})
        quickLibraryController: grid.quickLibraryController
        dismissController: grid.dismissController
        width: grid.posterCardWidth
        height: grid.posterCardHeight
        onActivated: grid.mediaActivated(media)
    }

    ScrollBar.vertical: ScrollBar {
        policy: grid.contentHeight > grid.height ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff
        contentItem: Rectangle {
            implicitWidth: 5
            radius: 2
            color: Tokens.Theme.border
        }
    }
}
