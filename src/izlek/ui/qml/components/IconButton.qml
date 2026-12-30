import QtQuick
import QtQuick.Controls
import "../theme" as Tokens

Button {
    id: control
    property url iconSource
    property string toolTipText: ""
    implicitWidth: Tokens.Theme.controlHeight
    implicitHeight: Tokens.Theme.controlHeight
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.name: toolTipText
    Hint {
        shown: hovered && toolTipText.length > 0
        delay: 500
        text: toolTipText
    }

    contentItem: Image {
        source: Tokens.Theme.icon(control.iconSource)
        sourceSize.width: 20
        sourceSize.height: 20
        fillMode: Image.PreserveAspectFit
        opacity: control.enabled ? 1 : 0.45
    }
    background: Rectangle {
        radius: Tokens.Theme.radiusSm
        color: control.down ? Tokens.Theme.hoverSurface
             : control.hovered ? Tokens.Theme.surfaceElevated : "transparent"
        border.width: control.activeFocus ? Tokens.Theme.focusWidth : 0
        border.color: Tokens.Theme.accent
    }
}
