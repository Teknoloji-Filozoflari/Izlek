import QtQuick
import QtQuick.Templates as T
import "../theme" as Tokens

T.Switch {
    id: control
    implicitWidth: track.implicitWidth + 8
    implicitHeight: track.implicitHeight + 8
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    opacity: enabled ? 1 : 0.5
    Accessible.name: text

    background: Rectangle {
        radius: height / 2
        color: "transparent"
        border.width: control.visualFocus ? Tokens.Theme.focusWidth : 0
        border.color: Tokens.Theme.accent
    }
    indicator: SwitchTrack {
        id: track
        x: (control.width - width) / 2
        y: (control.height - height) / 2
        on: control.checked
    }
}
