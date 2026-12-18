import QtQuick
import QtQuick.Controls
import "../theme" as Tokens

ListView {
    id: strip
    property var items: []
    // Same reasoning as MediaGrid: a count keeps cards (and the scroll
    // position) when only a poster inside the array changed.
    readonly property string contentKey: {
        var keys = []
        for (var i = 0; i < items.length; ++i) {
            var item = items[i]
            keys.push(item ? (item.mediaType || "") + ":" + item.id : "")
        }
        return keys.join(",")
    }
    signal mediaActivated(var media)
    orientation: ListView.Horizontal
    model: items.length
    onContentKeyChanged: positionViewAtBeginning()
    spacing: Tokens.Theme.gridGap
    implicitHeight: Tokens.Theme.cardHeight
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    keyNavigationEnabled: true

    delegate: MediaCardDelegate {
        required property int index
        media: strip.items[index] || ({})
        width: Tokens.Theme.cardWidth
        height: Tokens.Theme.cardHeight
        onActivated: strip.mediaActivated(media)
    }

    ScrollBar.horizontal: ScrollBar {
        policy: strip.contentWidth > strip.width ? ScrollBar.AsNeeded
                                                 : ScrollBar.AlwaysOff
        contentItem: Rectangle {
            implicitHeight: 5
            radius: 2
            color: Tokens.Theme.border
        }
    }
}
