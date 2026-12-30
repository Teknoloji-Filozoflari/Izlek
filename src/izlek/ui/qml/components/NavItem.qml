import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Tokens

Button {
    id: control
    property string label: ""
    property url iconSource
    property bool selected: false
    property bool compact: false
    readonly property bool iconReady: navIcon.status === Image.Ready
    signal activated()

    text: label
    implicitHeight: Tokens.Theme.navItemSize
    // The button places its content by these alone; anchors would compete with
    // them and could leave the icon off centre.
    topPadding: 0
    bottomPadding: 0
    leftPadding: compact ? 0 : Tokens.Theme.spaceMd
    rightPadding: compact ? 0 : Tokens.Theme.spaceSm
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.name: label
    Hint {
        shown: control.compact && control.hovered
        delay: 500
        text: control.label
    }
    onClicked: activated()

    contentItem: RowLayout {
        spacing: Tokens.Theme.spaceMd

        Image {
            id: navIcon
            objectName: "navIcon"
            source: Tokens.Theme.icon(control.iconSource)
            sourceSize.width: 22
            sourceSize.height: 22
            Layout.preferredWidth: 22
            Layout.preferredHeight: 22
            Layout.alignment: control.compact ? Qt.AlignCenter : Qt.AlignVCenter
            opacity: control.selected ? 1 : control.hovered ? 0.9 : 0.62
            fillMode: Image.PreserveAspectFit
        }

        Label {
            visible: !control.compact
            text: control.label
            color: control.selected ? Tokens.Theme.textPrimary : Tokens.Theme.textSecondary
            font.pixelSize: Tokens.Theme.textBody
            font.weight: control.selected ? Tokens.Theme.weightDemiBold
                                          : Tokens.Theme.weightMedium
            Layout.fillWidth: true
            elide: Text.ElideRight
        }
    }

    background: Rectangle {
        radius: Tokens.Theme.radiusMd
        color: control.selected ? Tokens.Theme.accentSurface
              : control.hovered ? Tokens.Theme.hoverSurface : "transparent"
        border.width: control.activeFocus ? Tokens.Theme.focusWidth : 0
        border.color: Tokens.Theme.accent
        Behavior on color {
            ColorAnimation { duration: Tokens.Theme.animationFast }
        }
    }
}
