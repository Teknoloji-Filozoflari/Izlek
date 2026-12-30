import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Tokens

// Ratings and notes changed on two devices; the user picks one of each.
Dialog {
    id: dialog
    objectName: "serverConflictsDialog"
    property var controller
    readonly property var rows: controller ? controller.conflicts : []
    title: tr("server.conflicts_title")
    modal: true
    focus: true
    width: Math.min(640, parent ? parent.width - 2 * Tokens.Theme.spaceLg : 640)
    height: Math.min(implicitHeight, parent ? parent.height - 2 * Tokens.Theme.spaceLg : 560)
    x: parent ? (parent.width - width) / 2 : 0
    y: parent ? (parent.height - height) / 2 : 0
    padding: Tokens.Theme.spaceLg
    closePolicy: Popup.CloseOnEscape
    onOpened: closeButton.forceActiveFocus()
    Overlay.modal: Rectangle { color: Tokens.Theme.scrim }

    function tr(key) { return i18n.revision, i18n.t(key) }

    header: DialogTitle { text: dialog.title }
    background: Rectangle {
        color: Tokens.Theme.surfaceElevated
        radius: Tokens.Theme.radiusMd
        border.width: Tokens.Theme.lineWidth
        border.color: Tokens.Theme.border
    }

    component Choice: Rectangle {
        id: choice
        property string heading
        property string value
        property string action
        signal picked()
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.preferredWidth: 1
        implicitHeight: choiceColumn.implicitHeight + 2 * Tokens.Theme.spaceSm
        color: Tokens.Theme.surface
        radius: Tokens.Theme.radiusSm
        border.width: Tokens.Theme.lineWidth
        border.color: Tokens.Theme.border
        ColumnLayout {
            id: choiceColumn
            anchors.fill: parent
            anchors.margins: Tokens.Theme.spaceSm
            Label { text: choice.heading; color: Tokens.Theme.textMuted }
            Label {
                Layout.fillWidth: true
                Layout.fillHeight: true
                text: choice.value
                textFormat: Text.PlainText
                color: Tokens.Theme.textPrimary
                wrapMode: Text.Wrap
                maximumLineCount: 8
                elide: Text.ElideRight
            }
            IzlekButton {
                objectName: choice.objectName + "Button"
                Layout.fillWidth: true
                text: choice.action
                variant: "secondary"
                enabled: !!dialog.controller && !dialog.controller.busy
                onClicked: choice.picked()
            }
        }
    }

    contentItem: ColumnLayout {
        spacing: Tokens.Theme.spaceMd
        Label {
            Layout.fillWidth: true
            text: dialog.tr(dialog.rows.length > 0 ? "server.conflicts_help" : "server.conflicts_done")
            color: Tokens.Theme.textSecondary
            wrapMode: Text.WordWrap
        }
        ListView {
            objectName: "serverConflictList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: Math.min(contentHeight, 420)
            clip: true
            spacing: Tokens.Theme.spaceLg
            model: dialog.rows
            ScrollBar.vertical: AppScrollBar {}
            delegate: ColumnLayout {
                id: row
                required property var modelData
                width: ListView.view.width - Tokens.Theme.spaceMd
                spacing: Tokens.Theme.spaceSm
                Label {
                    Layout.fillWidth: true
                    text: row.modelData.title + " · " + dialog.tr("server.field_" + row.modelData.field)
                    textFormat: Text.PlainText
                    color: Tokens.Theme.textPrimary
                    font.weight: Tokens.Theme.weightDemiBold
                    elide: Text.ElideRight
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Tokens.Theme.spaceSm
                    Choice {
                        objectName: "keepLocal"
                        heading: dialog.tr("server.on_this_device")
                        value: row.modelData.local
                        action: dialog.tr("server.keep_local")
                        onPicked: dialog.controller.resolve(row.modelData.key, row.modelData.field, "local")
                    }
                    Choice {
                        objectName: "keepServer"
                        heading: dialog.tr("server.on_server")
                        value: row.modelData.server
                        action: dialog.tr("server.keep_server")
                        onPicked: dialog.controller.resolve(row.modelData.key, row.modelData.field, "server")
                    }
                }
            }
        }
    }
    footer: RowLayout {
        Item { Layout.fillWidth: true }
        IzlekButton {
            id: closeButton
            objectName: "serverConflictsClose"
            Layout.margins: Tokens.Theme.spaceMd
            text: dialog.tr("common.close")
            variant: "secondary"
            onClicked: dialog.close()
        }
    }
}
