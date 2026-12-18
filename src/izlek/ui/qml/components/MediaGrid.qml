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
    // Bind the view to the item count, not to the array itself. Controllers
    // publish a fresh array whenever one poster finishes downloading; handing
    // that array to `model` would make the GridView throw away every card and
    // jump back to the top for each poster, which left rows half drawn while
    // the user scrolled. With a count the cards stay and only their data
    // bindings refresh.
    readonly property string contentKey: {
        var keys = []
        for (var i = 0; i < items.length; ++i) {
            var item = items[i]
            keys.push(item ? (item.mediaType || "") + ":" + item.id : "")
        }
        return keys.join(",")
    }
    signal mediaActivated(var media)
    model: items.length
    onContentKeyChanged: positionViewAtBeginning()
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
