import QtQuick
import QtQuick.Templates as T
import "../theme" as Tokens

// One slim bar for the whole application instead of the one each system draws.
T.ScrollBar {
    id: bar
    readonly property bool lively: hovered || pressed
    readonly property real track: orientation === Qt.Horizontal ? width : height

    implicitWidth: orientation === Qt.Horizontal ? 60 : 12
    implicitHeight: orientation === Qt.Horizontal ? 12 : 60
    padding: lively ? 2 : 3
    hoverEnabled: true
    // Long pages would shrink the handle until it is hard to catch.
    minimumSize: track > 0 ? Math.min(1, 44 / track) : 0
    visible: policy === T.ScrollBar.AlwaysOn
             || (policy === T.ScrollBar.AsNeeded && size > 0 && size < 1)

    Behavior on padding { NumberAnimation { duration: Tokens.Theme.animationFast } }

    background: Rectangle {
        radius: Math.min(width, height) / 2
        color: Tokens.Theme.textMuted
        opacity: bar.lively ? 0.14 : 0
        Behavior on opacity { NumberAnimation { duration: Tokens.Theme.animationFast } }
    }
    contentItem: Rectangle {
        objectName: "scrollHandle"
        radius: Math.min(width, height) / 2
        color: bar.lively ? Tokens.Theme.accent : Tokens.Theme.textMuted
        opacity: bar.pressed ? 1 : bar.hovered ? 0.85 : bar.active ? 0.7 : 0.45
        Behavior on opacity { NumberAnimation { duration: Tokens.Theme.animationFast } }
        Behavior on color { ColorAnimation { duration: Tokens.Theme.animationFast } }
    }
}
