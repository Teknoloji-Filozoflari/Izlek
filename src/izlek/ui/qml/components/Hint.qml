import QtQuick
import QtQuick.Templates as T
import "../theme" as Tokens

// The words shown while the pointer rests on `parent`. Long lists have many
// of these, so the popup itself exists only while it is asked for.
Loader {
    id: hint
    property bool shown: false
    property string text: ""
    property int delay: 500
    active: shown && text !== ""

    sourceComponent: T.ToolTip {
        id: tip
        objectName: "hintPopup"
        parent: hint.parent
        visible: true
        delay: hint.delay
        text: hint.text
        x: parent ? (parent.width - width) / 2 : 0
        y: -height - 4
        margins: 6
        implicitWidth: Math.min(340, implicitContentWidth + leftPadding + rightPadding)
        implicitHeight: implicitContentHeight + topPadding + bottomPadding
        leftPadding: Tokens.Theme.spaceSm
        rightPadding: Tokens.Theme.spaceSm
        topPadding: Tokens.Theme.spaceXs
        bottomPadding: Tokens.Theme.spaceXs
        closePolicy: T.Popup.CloseOnEscape | T.Popup.CloseOnPressOutsideParent
                     | T.Popup.CloseOnReleaseOutsideParent

        contentItem: Text {
            text: tip.text
            color: Tokens.Theme.background
            font.pixelSize: Tokens.Theme.textSmall
            wrapMode: Text.WordWrap
        }
        background: Rectangle {
            // Turned around so it stands out from the card it covers.
            color: Tokens.Theme.textSecondary
            radius: Math.min(8, Tokens.Theme.radiusSm)
        }
    }
}
