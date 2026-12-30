import QtQuick
import QtQuick.Controls
import "../theme" as Tokens

TextField {
    id: field
    property color fill: Tokens.Theme.surfaceElevated
    implicitHeight: Tokens.Theme.controlHeight
    color: Tokens.Theme.textPrimary
    placeholderTextColor: Tokens.Theme.textMuted
    selectionColor: Tokens.Theme.accentSurface
    selectedTextColor: Tokens.Theme.textPrimary
    focusPolicy: Qt.StrongFocus
    leftPadding: Tokens.Theme.spaceSm
    rightPadding: Tokens.Theme.spaceSm
    topPadding: 0
    bottomPadding: 0
    // Native styles (Windows) align text to the top unless told otherwise.
    verticalAlignment: TextInput.AlignVCenter
    font.pixelSize: Tokens.Theme.textBody
    background: Rectangle {
        color: field.fill
        radius: Tokens.Theme.radiusSm
        border.color: field.activeFocus ? Tokens.Theme.accent : Tokens.Theme.border
        border.width: field.activeFocus ? Tokens.Theme.focusWidth : Tokens.Theme.lineWidth
    }
}
