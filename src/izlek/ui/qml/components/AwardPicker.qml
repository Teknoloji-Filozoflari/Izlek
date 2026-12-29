import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Templates as T
import "../theme" as Tokens

// A dropdown of every award, grouped by region, with a search box on top.
T.Button {
    id: control
    property var groups: []
    property string currentId: ""
    property string currentLabel: ""
    property string allLabel: ""
    property string searchPlaceholder: ""
    readonly property bool popupOpen: picker.visible
    signal picked(string awardId)

    implicitHeight: Tokens.Theme.controlHeight
    implicitWidth: 160
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    leftPadding: Tokens.Theme.spaceSm
    rightPadding: Tokens.Theme.controlHeight
    Accessible.name: currentLabel
    onClicked: picker.visible ? picker.close() : picker.open()

    function rows(needle) {
        const query = (needle || "").trim().toLocaleLowerCase()
        const out = []
        if (!query)
            out.push({ kind: "item", id: "", name: control.allLabel, country: "" })
        for (let g = 0; g < control.groups.length; ++g) {
            const group = control.groups[g]
            const items = []
            for (let i = 0; i < group.items.length; ++i) {
                const item = group.items[i]
                const text = (item.name + " " + item.country).toLocaleLowerCase()
                if (!query || text.indexOf(query) !== -1)
                    items.push({ kind: "item", id: item.id, name: item.name, country: item.country })
            }
            if (items.length > 0) {
                out.push({ kind: "header", id: "", name: group.label, country: "" })
                for (let j = 0; j < items.length; ++j)
                    out.push(items[j])
            }
        }
        return out
    }

    contentItem: Text {
        text: control.currentLabel
        color: Tokens.Theme.textPrimary
        font.pixelSize: Tokens.Theme.textBody
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    background: Rectangle {
        color: Tokens.Theme.surfaceElevated
        radius: Tokens.Theme.radiusSm
        border.color: control.activeFocus || picker.visible ? Tokens.Theme.accent : Tokens.Theme.border
        border.width: control.activeFocus || picker.visible ? Tokens.Theme.focusWidth : Tokens.Theme.lineWidth
        Text {
            x: parent.width - width - Tokens.Theme.spaceSm
            anchors.verticalCenter: parent.verticalCenter
            text: "▾"
            color: Tokens.Theme.textMuted
            font.pixelSize: Tokens.Theme.textBody
        }
    }

    T.Popup {
        id: picker
        objectName: control.objectName + "Popup"
        y: control.height + 2
        width: Math.max(control.width, 280)
        height: Math.min(440, Math.max(160, optionsView.contentHeight + filter.height + 3 * Tokens.Theme.spaceXs))
        padding: Tokens.Theme.spaceXs
        focus: true
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutsideParent
        onOpened: {
            filter.text = ""
            filter.forceActiveFocus()
            optionsView.positionViewAtBeginning()
        }
        background: Rectangle {
            color: Tokens.Theme.surfaceElevated
            border.width: Tokens.Theme.lineWidth
            border.color: Tokens.Theme.border
            radius: Tokens.Theme.radiusSm
        }
        contentItem: ColumnLayout {
            spacing: Tokens.Theme.spaceXs
            TextField {
                id: filter
                objectName: control.objectName + "Search"
                Layout.fillWidth: true
                placeholderText: control.searchPlaceholder
                color: Tokens.Theme.textPrimary
                placeholderTextColor: Tokens.Theme.textMuted
                verticalAlignment: TextInput.AlignVCenter
                font.pixelSize: Tokens.Theme.textBody
                background: Rectangle {
                    color: Tokens.Theme.surface
                    radius: Tokens.Theme.radiusSm
                    border.width: filter.activeFocus ? Math.max(1, Tokens.Theme.lineWidth) : Tokens.Theme.lineWidth
                    border.color: filter.activeFocus ? Tokens.Theme.accent : Tokens.Theme.border
                }
            }
            ListView {
                id: optionsView
                objectName: control.objectName + "List"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                model: control.rows(filter.text)
                ScrollIndicator.vertical: ScrollIndicator {}
                delegate: Rectangle {
                    id: row
                    required property var modelData
                    readonly property bool header: modelData.kind === "header"
                    readonly property bool current: !header && modelData.id === control.currentId
                    objectName: header ? "" : "awardOption_" + (modelData.id || "all")
                    width: optionsView.width
                    height: header ? 30 : 36
                    color: !header && (rowArea.containsMouse || current)
                           ? Tokens.Theme.hoverSurface : "transparent"
                    radius: Tokens.Theme.radiusSm
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Tokens.Theme.spaceSm
                        anchors.rightMargin: Tokens.Theme.spaceSm
                        Label {
                            Layout.fillWidth: true
                            text: row.modelData.name
                            elide: Text.ElideRight
                            color: row.header ? Tokens.Theme.textMuted
                                   : (row.current ? Tokens.Theme.accent : Tokens.Theme.textPrimary)
                            font.pixelSize: row.header ? Tokens.Theme.textSmall : Tokens.Theme.textBody
                            font.weight: row.header || row.current ? Tokens.Theme.weightDemiBold
                                                                   : Tokens.Theme.weightMedium
                        }
                        Label {
                            visible: !row.header && row.modelData.country !== ""
                            text: row.modelData.country
                            color: Tokens.Theme.textMuted
                            font.pixelSize: Tokens.Theme.textSmall
                        }
                    }
                    MouseArea {
                        id: rowArea
                        anchors.fill: parent
                        enabled: !row.header
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            picker.close()
                            control.picked(row.modelData.id)
                        }
                    }
                }
            }
        }
    }
}
