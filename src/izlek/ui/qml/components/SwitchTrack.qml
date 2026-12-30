import QtQuick
import "../theme" as Tokens

// The picture of a switch, shared by AppSwitch and ToggleRow.
Rectangle {
    id: track
    property bool on: false
    implicitWidth: 38
    implicitHeight: 22
    radius: height / 2
    color: on ? Tokens.Theme.accent : Tokens.Theme.panel
    border.width: on ? 0 : 1
    border.color: Tokens.Theme.textMuted
    Behavior on color { ColorAnimation { duration: Tokens.Theme.animationFast } }
    Rectangle {
        x: track.on ? parent.width - width - 3 : 3
        anchors.verticalCenter: parent.verticalCenter
        width: 16
        height: 16
        radius: 8
        color: track.on ? Tokens.Theme.accentText : Tokens.Theme.textMuted
        Behavior on x { NumberAnimation { duration: Tokens.Theme.animationFast; easing.type: Easing.OutCubic } }
    }
}
