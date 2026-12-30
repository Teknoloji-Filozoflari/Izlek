import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Tokens

// Drawn here for the same reason as EpisodeCheck: a native style would show
// its own switch on Windows. `on` belongs to the owner; `switched` asks for it.
AbstractButton {
    id: row
    property bool on: false
    property url iconSource
    signal switched(bool value)

    implicitHeight: Tokens.Theme.controlHeight + 4
    leftPadding: Tokens.Theme.spaceMd
    rightPadding: Tokens.Theme.spaceMd
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.role: Accessible.CheckBox
    Accessible.name: text
    Accessible.checkable: true
    Accessible.checked: on
    onClicked: switched(!on)
    Keys.onReturnPressed: switched(!on)
    Keys.onEnterPressed: switched(!on)

    background: Rectangle {
        radius: Tokens.Theme.radiusSm
        color: row.hovered ? Tokens.Theme.hoverSurface : Tokens.Theme.surfaceElevated
        border.width: row.visualFocus ? Tokens.Theme.focusWidth : Tokens.Theme.lineWidth
        border.color: row.visualFocus ? Tokens.Theme.accent : Tokens.Theme.border
    }
    contentItem: RowLayout {
        spacing: Tokens.Theme.spaceSm
        Image {
            visible: row.iconSource.toString() !== ""
            source: visible ? Tokens.Theme.icon(row.iconSource) : ""
            sourceSize.width: 20
            sourceSize.height: 20
            opacity: row.on ? 1 : 0.5
        }
        Label {
            Layout.fillWidth: true
            text: row.text
            color: row.on ? Tokens.Theme.textPrimary : Tokens.Theme.textMuted
            font.pixelSize: Tokens.Theme.textBody
            elide: Text.ElideRight
        }
        Rectangle {
            implicitWidth: 38
            implicitHeight: 22
            radius: 11
            color: row.on ? Tokens.Theme.accent : Tokens.Theme.panel
            border.width: row.on ? 0 : 1
            border.color: Tokens.Theme.textMuted
            Behavior on color { ColorAnimation { duration: Tokens.Theme.animationFast } }
            Rectangle {
                x: row.on ? parent.width - width - 3 : 3
                anchors.verticalCenter: parent.verticalCenter
                width: 16
                height: 16
                radius: 8
                color: row.on ? Tokens.Theme.accentText : Tokens.Theme.textMuted
                Behavior on x { NumberAnimation { duration: Tokens.Theme.animationFast; easing.type: Easing.OutCubic } }
            }
        }
    }
}
