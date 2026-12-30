import QtQuick
import QtQuick.Templates as T
import "../theme" as Tokens

T.CheckBox {
    id: control
    implicitWidth: implicitContentWidth + leftPadding + rightPadding
    implicitHeight: Math.max(implicitContentHeight, 20) + topPadding + bottomPadding
    padding: 6
    spacing: Tokens.Theme.spaceSm
    font.pixelSize: Tokens.Theme.textSmall
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    opacity: enabled ? 1 : 0.5
    Accessible.name: text

    indicator: Rectangle {
        x: control.leftPadding
        y: (control.height - height) / 2
        width: 20
        height: 20
        radius: Math.min(6, Tokens.Theme.radiusSm)
        color: control.checked ? Tokens.Theme.accent
             : control.hovered ? Tokens.Theme.hoverSurface : Tokens.Theme.surfaceElevated
        border.width: control.visualFocus ? 2 : control.checked ? 0 : 1
        border.color: control.visualFocus ? Tokens.Theme.textPrimary
                    : control.hovered ? Tokens.Theme.accent : Tokens.Theme.textMuted
        Behavior on color { ColorAnimation { duration: Tokens.Theme.animationFast } }
        Text {
            anchors.centerIn: parent
            visible: control.checked
            text: "✓"
            color: Tokens.Theme.accentText
            font.pixelSize: 13
            font.weight: Font.Bold
        }
    }
    contentItem: Text {
        leftPadding: 20 + control.spacing
        text: control.text
        color: Tokens.Theme.textPrimary
        font: control.font
        verticalAlignment: Text.AlignVCenter
        wrapMode: Text.WordWrap
    }
}
