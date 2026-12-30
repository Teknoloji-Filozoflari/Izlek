import QtQuick
import QtQuick.Controls
import "../theme" as Tokens

// A plain AbstractButton: CheckBox would let the Windows native style draw
// its own check box on top of this custom circle. Clicking does not flip
// `checked` by itself; the page binds it to the saved value and asks the
// controller to change it.
AbstractButton {
    id: control
    property string episodeName: ""
    property int size: 26
    implicitWidth: size + 8
    implicitHeight: size + 8
    text: ""
    checkable: false
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.role: Accessible.CheckBox
    Accessible.checkable: true
    Accessible.checked: checked
    Accessible.name: episodeName + " · " + (checked
                     ? (i18n.revision, i18n.t("episode.unmark"))
                     : (i18n.revision, i18n.t("episode.mark")))
    Hint {
        shown: control.hovered
        delay: 400
        text: control.checked ? (i18n.revision, i18n.t("episode.unmark"))
                              : (i18n.revision, i18n.t("episode.mark"))
    }

    background: Item {}
    contentItem: Item {
        Rectangle {
            anchors.centerIn: parent
            width: control.size
            height: control.size
            radius: width / 2
            color: control.checked ? Tokens.Theme.statsAccent
                 : control.hovered ? Tokens.Theme.hoverSurface : "transparent"
            border.width: control.activeFocus ? 2 : 1.5
            border.color: control.checked || control.activeFocus ? Tokens.Theme.statsAccent
                        : control.hovered ? Tokens.Theme.textSecondary : Tokens.Theme.border
            opacity: control.enabled ? 1 : 0.5
            Behavior on color { ColorAnimation { duration: Tokens.Theme.animationFast } }
            Text {
                anchors.centerIn: parent
                text: "✓"
                visible: control.checked || control.hovered
                color: control.checked ? Tokens.Theme.statsAccentText : Tokens.Theme.textMuted
                font.pixelSize: Math.round(control.size * 0.55)
                font.weight: Tokens.Theme.weightDemiBold
            }
        }
    }
}
