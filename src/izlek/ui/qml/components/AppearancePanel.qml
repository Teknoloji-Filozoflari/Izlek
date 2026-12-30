import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../theme" as Tokens

// Every choice takes effect at once and stays on this computer.
ColumnLayout {
    id: panel
    objectName: "appearancePanel"
    readonly property var look: themeController.look
    property bool photoFailed: false
    spacing: Tokens.Theme.spaceLg

    function tr(key) { return i18n.revision, i18n.t("appearance." + key) }

    Connections {
        target: themeController
        function onPhotoFailed() { panel.photoFailed = true }
        function onChanged() { panel.photoFailed = false }
    }

    component Section: ColumnLayout {
        property string title
        Layout.fillWidth: true
        spacing: Tokens.Theme.spaceSm
        Label {
            text: parent.title
            color: Tokens.Theme.textSecondary
            font.pixelSize: Tokens.Theme.textBody
            font.weight: Tokens.Theme.weightDemiBold
        }
    }

    component Note: Label {
        Layout.fillWidth: true
        color: Tokens.Theme.textMuted
        font.pixelSize: Tokens.Theme.textSmall
        wrapMode: Text.WordWrap
    }

    // A picture or a colour, with its name below it.
    component Tile: Button {
        id: tile
        property bool chosen: false
        property color paper: Tokens.Theme.background
        property url picture
        default property alias extra: sample.data
        width: 122
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        padding: 0
        Accessible.name: text
        Accessible.checkable: true
        Accessible.checked: chosen
        background: null
        contentItem: ColumnLayout {
            spacing: Tokens.Theme.spaceXs
            Rectangle {
                id: frame
                Layout.fillWidth: true
                implicitHeight: 76
                // The picture inside has square corners.
                radius: Math.min(8, Tokens.Theme.radiusSm)
                color: tile.paper
                border.width: tile.chosen ? 3 : tile.activeFocus ? 2 : 1
                border.color: tile.chosen || tile.activeFocus ? Tokens.Theme.accent
                            : tile.hovered ? Tokens.Theme.textMuted : Tokens.Theme.border
                Item {
                    id: sample
                    anchors.fill: parent
                    anchors.margins: 4
                    clip: true
                    Image {
                        anchors.fill: parent
                        source: tile.picture
                        sourceSize.width: 228
                        sourceSize.height: 136
                        fillMode: Image.PreserveAspectCrop
                    }
                }
            }
            Label {
                Layout.fillWidth: true
                text: tile.text
                color: tile.chosen ? Tokens.Theme.accent : Tokens.Theme.textSecondary
                font.pixelSize: Tokens.Theme.textSmall
                font.weight: tile.chosen ? Tokens.Theme.weightDemiBold : Tokens.Theme.weightMedium
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
            }
        }
    }

    component Swatch: Button {
        id: swatch
        property bool chosen: false
        property color paper
        property color second: paper
        implicitWidth: 38
        implicitHeight: 38
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: text
        Accessible.checkable: true
        Accessible.checked: chosen
        Hint {
            shown: swatch.hovered || swatch.activeFocus
            delay: 400
            text: swatch.text
        }
        contentItem: null
        background: Rectangle {
            radius: width / 2
            color: "transparent"
            border.width: swatch.chosen ? 3 : swatch.activeFocus ? 2 : 0
            border.color: swatch.chosen ? Tokens.Theme.textPrimary : Tokens.Theme.accent
            Rectangle {
                anchors.fill: parent
                anchors.margins: 5
                radius: width / 2
                color: swatch.paper
                border.width: 1
                border.color: Tokens.Theme.border
                Rectangle {
                    anchors.centerIn: parent
                    width: parent.width / 2
                    height: width
                    radius: width / 2
                    color: swatch.second
                }
            }
        }
    }

    component Level: RowLayout {
        id: level
        property string key
        property string label
        property string unit: "%"
        property int limit: 100
        readonly property int stored: panel.look[key]
        Layout.fillWidth: true
        spacing: Tokens.Theme.spaceMd
        onStoredChanged: slider.value = stored
        Label {
            Layout.preferredWidth: 150
            text: level.label
            color: Tokens.Theme.textPrimary
            wrapMode: Text.WordWrap
        }
        Slider {
            id: slider
            objectName: "appearance_" + level.key
            Layout.fillWidth: true
            Layout.maximumWidth: 420
            from: 0
            to: level.limit
            stepSize: 1
            Accessible.name: level.label
            Component.onCompleted: value = level.stored
            onMoved: themeController.choose(level.key, Math.round(value))
            background: Rectangle {
                x: slider.leftPadding
                y: slider.topPadding + (slider.availableHeight - height) / 2
                width: slider.availableWidth
                height: 4
                radius: 2
                color: Tokens.Theme.border
                Rectangle {
                    width: slider.visualPosition * parent.width
                    height: parent.height
                    radius: 2
                    color: Tokens.Theme.accent
                }
            }
            handle: Rectangle {
                x: slider.leftPadding + slider.visualPosition * (slider.availableWidth - width)
                y: slider.topPadding + (slider.availableHeight - height) / 2
                width: 20
                height: 20
                radius: 10
                color: Tokens.Theme.accent
                border.width: slider.activeFocus ? 3 : 0
                border.color: Tokens.Theme.textPrimary
            }
        }
        Label {
            Layout.preferredWidth: 48
            text: level.unit !== "%" ? level.stored + " " + level.unit
                : i18n.locale === "tr" ? "%" + level.stored : level.stored + "%"
            color: Tokens.Theme.textSecondary
        }
    }

    // SegmentedControl drops its binding on a click, so it is set from here.
    component Choice: SegmentedControl {
        id: choice
        property string key
        property var ids: []
        readonly property int stored: ids.indexOf(panel.look[key])
        Layout.fillWidth: true
        Layout.maximumWidth: 640
        options: ids.map(id => panel.tr(key + "_" + id))
        onStoredChanged: currentIndex = stored
        Component.onCompleted: currentIndex = stored
        onSelected: function(index) { themeController.choose(key, ids[index]) }
    }

    Note { text: panel.tr("help") }

    SegmentedControl {
        id: modeControl
        objectName: "themeModeControl"
        readonly property int stored: themeController.isLight ? 1 : 0
        Layout.fillWidth: true
        Layout.maximumWidth: 640
        options: [(i18n.revision, i18n.t("phone.theme_dark")), (i18n.revision, i18n.t("phone.theme_light"))]
        onStoredChanged: currentIndex = stored
        Component.onCompleted: currentIndex = stored
        onSelected: function(index) { themeController.setModeIndex(index) }
    }

    Section {
        title: panel.tr("presets")
        Flow {
            Layout.fillWidth: true
            spacing: Tokens.Theme.spaceSm
            Repeater {
                model: themeController.presets
                delegate: Tile {
                    id: preset
                    required property var modelData
                    objectName: "preset_" + modelData.id
                    text: panel.tr("preset_" + modelData.id)
                    chosen: themeController.preset === modelData.id
                    paper: modelData.colors.background
                    picture: modelData.source
                    onClicked: themeController.choosePreset(modelData.id)
                    Rectangle {
                        x: 10
                        y: 18
                        width: parent.width - 20
                        height: 34
                        radius: 4
                        color: preset.modelData.colors.surface
                        border.width: 1
                        border.color: preset.modelData.colors.border
                        Rectangle { x: 7; y: 8; width: 44; height: 5; radius: 2; color: preset.modelData.colors.text }
                        Rectangle { x: 7; y: 20; width: 30; height: 6; radius: 3; color: preset.modelData.colors.accent }
                    }
                }
            }
        }
    }

    Section {
        title: panel.tr("accent")
        Flow {
            Layout.fillWidth: true
            spacing: Tokens.Theme.spaceXs
            Repeater {
                model: themeController.accents.length
                delegate: Swatch {
                    required property int index
                    readonly property var item: themeController.accents[index]
                    objectName: "accent_" + item.id
                    text: panel.tr("accent_" + item.id)
                    paper: item.color
                    chosen: panel.look.accent === item.id
                    onClicked: themeController.choose("accent", item.id)
                }
            }
            IzlekButton {
                objectName: "ownAccentButton"
                text: panel.tr("own_color")
                variant: themeController.ownAccent ? "primary" : "secondary"
                onClicked: {
                    colorDialog.selectedColor = Tokens.Theme.accent
                    colorDialog.open()
                }
            }
        }
        Note { text: panel.tr("accent_help") }
    }

    Section {
        title: panel.tr("tone")
        Flow {
            Layout.fillWidth: true
            spacing: Tokens.Theme.spaceSm
            Repeater {
                model: themeController.tones.length
                delegate: Tile {
                    id: tone
                    required property int index
                    readonly property var item: themeController.tones[index]
                    objectName: "tone_" + item.id
                    text: panel.tr("tone_" + item.id)
                    paper: item.color
                    chosen: panel.look.tone === item.id
                    onClicked: themeController.choose("tone", item.id)
                    Rectangle {
                        x: 10
                        y: 18
                        width: parent.width - 20
                        height: 34
                        radius: 4
                        color: tone.item.panel
                    }
                }
            }
        }
    }

    Section {
        title: panel.tr("background")
        Flow {
            Layout.fillWidth: true
            spacing: Tokens.Theme.spaceSm
            Tile {
                objectName: "background_none"
                text: panel.tr("background_none")
                chosen: panel.look.background === "none"
                onClicked: themeController.choose("background", "none")
            }
            Repeater {
                model: themeController.backgrounds.length
                delegate: Tile {
                    required property int index
                    readonly property var item: themeController.backgrounds[index]
                    objectName: "background_" + item.id
                    text: panel.tr("background_" + item.id)
                    picture: item.source
                    chosen: panel.look.background === item.id
                    onClicked: themeController.choose("background", item.id)
                }
            }
            Tile {
                objectName: "background_photo"
                visible: themeController.photoSource !== ""
                text: panel.tr("background_photo")
                picture: themeController.photoSource
                chosen: panel.look.background === "photo"
                onClicked: themeController.choose("background", "photo")
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Tokens.Theme.spaceSm
            IzlekButton {
                objectName: "pickPhotoButton"
                text: panel.tr("pick_photo")
                variant: "secondary"
                onClicked: photoDialog.open()
            }
            IzlekButton {
                objectName: "removePhotoButton"
                visible: themeController.photoSource !== ""
                text: panel.tr("remove_photo")
                variant: "danger"
                onClicked: themeController.removePhoto()
            }
        }
        Label {
            objectName: "photoFailedLabel"
            Layout.fillWidth: true
            visible: panel.photoFailed
            text: panel.tr("photo_failed")
            color: Tokens.Theme.danger
            wrapMode: Text.WordWrap
        }
        Note { text: panel.tr("photo_help") }
        Level { visible: Tokens.Theme.backed; key: "dim"; label: panel.tr("dim"); limit: 90 }
        Level { visible: panel.look.background === "photo"; key: "blur"; label: panel.tr("blur"); unit: "px"; limit: 30 }
        Level { visible: Tokens.Theme.backed; key: "clear"; label: panel.tr("clear"); limit: 50 }
    }

    Section {
        title: panel.tr("corners")
        Choice { objectName: "cornersControl"; key: "corners"; ids: themeController.cornerChoices }
    }

    Section {
        title: panel.tr("line")
        Choice { objectName: "lineControl"; key: "line"; ids: themeController.lineChoices }
    }

    IzlekButton {
        objectName: "resetAppearanceButton"
        text: panel.tr("reset")
        variant: "secondary"
        onClicked: themeController.reset()
    }

    ColorDialog {
        id: colorDialog
        title: panel.tr("own_color")
        onAccepted: themeController.chooseColor(selectedColor)
    }

    FileDialog {
        id: photoDialog
        title: panel.tr("pick_photo")
        nameFilters: [panel.tr("photo_filter") + " (*.jpg *.jpeg *.png *.webp *.bmp)"]
        onAccepted: themeController.setPhoto(selectedFile)
    }
}
