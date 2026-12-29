import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Tokens

// Settings → Sunucu: the form before linking, the state afterwards.
ColumnLayout {
    id: panel
    property var controller
    property bool devicesOpen: false
    property bool confirmingDisconnect: false
    readonly property bool linked: !!controller && controller.linked
    readonly property bool busy: !!controller && controller.busy
    readonly property bool signedOut: linked && controller.needsPassword
    spacing: Tokens.Theme.spaceMd

    function tr(key) { return i18n.revision, i18n.t(key) }
    function submit() {
        if (addressField.text.trim().length > 0 && passwordField.text.length > 0 && !busy)
            controller.connectTo(addressField.text, passwordField.text)
    }

    Connections {
        target: panel.controller
        function onLinkedChanged() {
            passwordField.clear()
            panel.devicesOpen = false
            panel.confirmingDisconnect = false
            if (!panel.controller.linked) conflictsDialog.close()
        }
    }

    // Not linked ------------------------------------------------------------
    Label {
        visible: !panel.linked
        Layout.fillWidth: true
        text: panel.tr("server.help")
        color: Tokens.Theme.textSecondary
        wrapMode: Text.WordWrap
    }

    // Linked ----------------------------------------------------------------
    RowLayout {
        visible: panel.linked
        Layout.fillWidth: true
        spacing: Tokens.Theme.spaceSm
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Label {
                objectName: "serverAddressLabel"
                Layout.fillWidth: true
                text: panel.controller ? panel.controller.address : ""
                color: Tokens.Theme.textPrimary
                elide: Text.ElideMiddle
            }
            Label {
                objectName: "serverLastSync"
                Layout.fillWidth: true
                text: panel.controller ? panel.controller.lastSync : ""
                color: Tokens.Theme.textMuted
                wrapMode: Text.WordWrap
            }
        }
        Rectangle {
            id: dot
            readonly property string kind: panel.controller ? panel.controller.statusKind : "ok"
            implicitWidth: 10
            implicitHeight: 10
            radius: 5
            color: kind === "attention" ? Tokens.Theme.danger
                 : kind === "offline" ? Tokens.Theme.warning
                 : kind === "busy" ? Tokens.Theme.accent : Tokens.Theme.success
        }
        Label {
            objectName: "serverStatus"
            text: panel.controller ? panel.controller.statusText : ""
            color: Tokens.Theme.textPrimary
        }
    }
    Label {
        objectName: "serverFillText"
        visible: panel.linked && text.length > 0
        Layout.fillWidth: true
        text: panel.controller ? panel.controller.fillText : ""
        color: Tokens.Theme.textMuted
        wrapMode: Text.WordWrap
    }
    Label {
        objectName: "serverError"
        visible: text.length > 0
        Layout.fillWidth: true
        text: panel.controller ? panel.controller.errorText : ""
        color: panel.controller && panel.controller.statusKind === "offline" ? Tokens.Theme.warning : Tokens.Theme.danger
        wrapMode: Text.WordWrap
        Accessible.name: text
    }

    // Form ------------------------------------------------------------------
    ColumnLayout {
        objectName: "serverForm"
        visible: !panel.linked || panel.signedOut
        Layout.fillWidth: true
        spacing: Tokens.Theme.spaceSm
        Label { text: panel.tr("server.address"); color: Tokens.Theme.textPrimary }
        FilterTextField {
            id: addressField
            objectName: "serverAddressInput"
            Layout.fillWidth: true
            placeholderText: panel.tr("server.address_ph")
            inputMethodHints: Qt.ImhUrlCharactersOnly | Qt.ImhNoPredictiveText
            text: panel.signedOut ? panel.controller.address : ""
            enabled: !panel.busy
            Accessible.name: panel.tr("server.address")
            onAccepted: passwordField.forceActiveFocus()
        }
        Label { text: panel.tr("server.password"); color: Tokens.Theme.textPrimary }
        FilterTextField {
            id: passwordField
            objectName: "serverPasswordInput"
            Layout.fillWidth: true
            echoMode: TextInput.Password
            inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
            enabled: !panel.busy
            Accessible.name: panel.tr("server.password")
            onAccepted: panel.submit()
        }
        Label {
            visible: !panel.linked
            Layout.fillWidth: true
            text: panel.tr("server.first_hint")
            color: Tokens.Theme.textMuted
            wrapMode: Text.WordWrap
        }
        RowLayout {
            spacing: Tokens.Theme.spaceSm
            IzlekButton {
                objectName: "serverConnectButton"
                text: panel.tr(panel.controller && panel.controller.connecting ? "server.connecting" : "server.connect")
                enabled: !panel.busy && addressField.text.trim().length > 0 && passwordField.text.length > 0
                onClicked: panel.submit()
            }
            IzlekButton {
                visible: !panel.linked
                text: panel.tr("server.setup_guide")
                variant: "secondary"
                onClicked: Qt.openUrlExternally("https://github.com/Teknoloji-Filozoflari/Izlek/blob/main/docs/server.md")
            }
        }
    }

    // Decisions -------------------------------------------------------------
    Rectangle {
        objectName: "serverDeletion"
        visible: panel.linked && !!panel.controller && panel.controller.deletionText.length > 0
        Layout.fillWidth: true
        implicitHeight: deletionColumn.implicitHeight + 2 * Tokens.Theme.spaceMd
        color: Tokens.Theme.dangerSurface
        radius: Tokens.Theme.radiusMd
        ColumnLayout {
            id: deletionColumn
            anchors.fill: parent
            anchors.margins: Tokens.Theme.spaceMd
            Label {
                Layout.fillWidth: true
                text: panel.controller ? panel.controller.deletionText : ""
                color: Tokens.Theme.textPrimary
                wrapMode: Text.WordWrap
            }
            Label {
                Layout.fillWidth: true
                text: panel.tr("server.delete_help")
                color: Tokens.Theme.textSecondary
                wrapMode: Text.WordWrap
            }
            IzlekButton {
                objectName: "serverApproveDeletion"
                text: panel.tr("server.delete_confirm")
                variant: "danger"
                enabled: !panel.busy
                onClicked: panel.controller.approveDeletion()
            }
        }
    }
    RowLayout {
        objectName: "serverConflicts"
        visible: panel.linked && !!panel.controller && panel.controller.conflictCount > 0
        Layout.fillWidth: true
        Label {
            Layout.fillWidth: true
            text: panel.controller ? panel.controller.conflictText : ""
            color: Tokens.Theme.warning
            wrapMode: Text.WordWrap
        }
        IzlekButton {
            objectName: "serverReviewButton"
            text: panel.tr("server.review")
            enabled: !panel.busy
            onClicked: { panel.controller.loadConflicts(); conflictsDialog.open() }
        }
    }

    // Actions ---------------------------------------------------------------
    Flow {
        visible: panel.linked
        Layout.fillWidth: true
        spacing: Tokens.Theme.spaceSm
        IzlekButton {
            objectName: "serverSyncButton"
            visible: !panel.signedOut
            text: panel.tr("server.sync_now")
            enabled: !panel.busy
            onClicked: panel.controller.syncNow()
        }
        IzlekButton {
            objectName: "serverDevicesButton"
            visible: !panel.signedOut
            text: panel.tr("server.devices")
            variant: "secondary"
            enabled: !panel.busy
            onClicked: {
                panel.devicesOpen = !panel.devicesOpen
                if (panel.devicesOpen) panel.controller.loadDevices()
            }
        }
        IzlekButton {
            objectName: "serverDisconnectButton"
            text: panel.tr("server.disconnect")
            variant: "secondary"
            enabled: !panel.busy
            onClicked: panel.confirmingDisconnect = true
        }
    }
    Rectangle {
        objectName: "serverDisconnectConfirm"
        visible: panel.linked && panel.confirmingDisconnect
        Layout.fillWidth: true
        implicitHeight: disconnectColumn.implicitHeight + 2 * Tokens.Theme.spaceMd
        color: Tokens.Theme.surfaceElevated
        radius: Tokens.Theme.radiusMd
        border.width: Tokens.Theme.lineWidth
        border.color: Tokens.Theme.border
        ColumnLayout {
            id: disconnectColumn
            anchors.fill: parent
            anchors.margins: Tokens.Theme.spaceMd
            Label {
                Layout.fillWidth: true
                text: panel.tr("server.disconnect_help")
                color: Tokens.Theme.textPrimary
                wrapMode: Text.WordWrap
            }
            RowLayout {
                IzlekButton {
                    objectName: "serverDisconnectConfirmButton"
                    text: panel.tr("server.disconnect")
                    variant: "danger"
                    enabled: !panel.busy
                    onClicked: panel.controller.disconnectServer()
                }
                IzlekButton {
                    text: panel.tr("common.cancel")
                    variant: "secondary"
                    onClicked: panel.confirmingDisconnect = false
                }
            }
        }
    }
    Repeater {
        objectName: "serverDeviceList"
        model: panel.linked && panel.devicesOpen && !panel.signedOut ? panel.controller.devices : []
        delegate: RowLayout {
            required property var modelData
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Label {
                    Layout.fillWidth: true
                    text: modelData.name
                    textFormat: Text.PlainText
                    color: Tokens.Theme.textPrimary
                    elide: Text.ElideRight
                }
                Label {
                    Layout.fillWidth: true
                    text: modelData.current ? panel.tr("server.this_device") : modelData.seen
                    color: Tokens.Theme.textMuted
                    elide: Text.ElideRight
                }
            }
            IzlekButton {
                objectName: "serverRemoveDevice"
                visible: !modelData.current
                text: panel.tr("server.remove")
                variant: "secondary"
                enabled: !panel.busy
                Accessible.name: text + " " + modelData.name
                onClicked: panel.controller.removeDevice(modelData.id)
            }
        }
    }

    ServerConflictsDialog {
        id: conflictsDialog
        parent: Overlay.overlay
        controller: panel.controller
    }
}
