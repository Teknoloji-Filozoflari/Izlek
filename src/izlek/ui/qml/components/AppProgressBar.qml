import QtQuick
import QtQuick.Templates as T
import "../theme" as Tokens

T.ProgressBar {
    id: control
    implicitWidth: 200
    implicitHeight: 8

    background: Rectangle {
        radius: height / 2
        color: Tokens.Theme.surfaceElevated
        border.width: 1
        border.color: Tokens.Theme.border
    }
    contentItem: Item {
        Rectangle {
            visible: control.visualPosition > 0
            width: Math.max(height, control.visualPosition * parent.width)
            height: parent.height
            radius: height / 2
            color: Tokens.Theme.accent
            Behavior on width { NumberAnimation { duration: Tokens.Theme.animationNormal } }
        }
    }
}
