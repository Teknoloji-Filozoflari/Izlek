import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"
import "../theme" as Tokens

Rectangle {
    id: page
    objectName: "settingsPage"
    readonly property int _i18n: i18n.revision
    property string pageTitle: (i18n.revision, i18n.t("page.settings"))
    property var controller
    property var transferModelController
    property var metadataModelController
    property var awardsModelController
    property var backupModelController
    property var serverModelController
    property bool editingToken: false
    property int regionComboIndex: 0
    color: Tokens.Theme.page
    Component.onCompleted: {
        personalController.refreshHidden()
        syncRegionCombo()
    }

    function tr(key) { return i18n.revision, i18n.t(key) }

    function syncRegionCombo() {
        if (!page.metadataModelController)
            return
        const code = page.metadataModelController.watchProviderRegion
        const regions = page.metadataModelController.watchProviderRegions
        for (let i = 0; i < regions.length; i++) {
            if (regions[i].code === code) {
                page.regionComboIndex = i
                return
            }
        }
        page.regionComboIndex = 0
    }

    component Card: Rectangle {
        property string title
        default property alias content: body.data
        Layout.fillWidth: true
        color: Tokens.Theme.panel
        radius: Tokens.Theme.radiusLg
        border.width: Tokens.Theme.lineWidth
        border.color: Tokens.Theme.border
        implicitHeight: body.implicitHeight + 2 * Tokens.Theme.spaceLg
        ColumnLayout {
            id: body
            anchors.fill: parent
            anchors.margins: Tokens.Theme.spaceLg
            spacing: Tokens.Theme.spaceMd
            Label { text: parent.parent.title; color: Tokens.Theme.textPrimary; font.pixelSize: Tokens.Theme.textEmpty; font.weight: Tokens.Theme.weightDemiBold }
        }
    }

    Flickable {
        anchors.fill: parent
        anchors.margins: Tokens.Theme.spaceXl
        contentWidth: width
        contentHeight: column.implicitHeight
        clip: true
        ScrollBar.vertical: AppScrollBar {
            parent: page
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            anchors.right: parent.right
            anchors.margins: Tokens.Theme.spaceXs
        }
        ColumnLayout {
            id: column
            width: parent.width
            spacing: Tokens.Theme.spaceLg
            Label { text: page.pageTitle; color: Tokens.Theme.textPrimary; font.pixelSize: Tokens.Theme.textHeading; font.weight: Tokens.Theme.weightDemiBold }

            Card {
                objectName: "languageSettingsCard"
                title: page.tr("settings.language")
                Label {
                    Layout.fillWidth: true
                    text: page.tr("settings.language_help")
                    color: Tokens.Theme.textSecondary
                    wrapMode: Text.WordWrap
                }
                ComboBox {
                    id: languagePicker
                    objectName: "languagePicker"
                    Layout.fillWidth: true
                    Layout.preferredWidth: 280
                    model: i18n.availableLocales
                    textRole: "nativeName"
                    valueRole: "code"
                    currentIndex: {
                        const codes = i18n.availableLocales.map(item => item.code)
                        const index = codes.indexOf(i18n.locale)
                        return index >= 0 ? index : 0
                    }
                    onActivated: i18n.setLocale(currentValue)
                    Accessible.name: page.tr("settings.language")
                }
            }

            Card { objectName: "tmdbSettingsCard"; title: page.tr("settings.tmdb")
                Label {
                    text: page.controller.hasToken
                          ? (page.controller.storageKind === "keyring"
                             ? page.tr("token.connected_keyring")
                             : page.tr("token.connected_file"))
                          : page.tr("token.disconnected")
                    color: page.controller.hasToken ? Tokens.Theme.success : Tokens.Theme.warning
                }
                IzlekButton {
                    objectName: "changeTokenButton"
                    text: page.editingToken ? page.tr("common.cancel") : page.tr("token.change")
                    variant: "secondary"
                    onClicked: {
                        if (page.editingToken) tokenForm.clearInput()
                        page.editingToken = !page.editingToken
                    }
                }
                TokenForm {
                    id: tokenForm
                    visible: page.editingToken
                    controller: page.controller
                    heading: page.tr("token.new_heading")
                    description: page.tr("token.new_description")
                    Layout.fillWidth: true
                }
            }

            Card { objectName: "watchRegionSettingsCard"; title: "İzleme bölgesi"
                Label {
                    Layout.fillWidth: true
                    text: "Nerede İzlenir bölümü TMDb/JustWatch verisini seçilen ülke koduna göre gösterir. Varsayılan Türkiye (TR)."
                    color: Tokens.Theme.textSecondary
                    wrapMode: Text.WordWrap
                }
                FilterComboBox {
                    id: regionCombo
                    objectName: "watchProviderRegionCombo"
                    Layout.preferredWidth: 280
                    model: page.metadataModelController ? page.metadataModelController.watchProviderRegions : []
                    textRole: "label"
                    currentIndex: page.regionComboIndex
                    onActivated: (index) => {
                        page.regionComboIndex = index
                        const item = model[index]
                        if (item && page.metadataModelController)
                            page.metadataModelController.setWatchProviderRegion(item.code)
                    }
                }
                Connections {
                    target: page.metadataModelController
                    function onChanged() { page.syncRegionCombo() }
                }
            }

            Card { objectName: "metadataSourcesSettingsCard"; title: "Meta veri kaynakları"
                Label {
                    Layout.fillWidth: true
                    text: "TMDb varsayılan katalog kaynağıdır. Trakt, TVmaze ve OMDb isteğe bağlıdır; her kaynakta yalnızca uygulamanın ihtiyaç duyduğu yetenekler açılabilir. Kimlikler anahtarlıkta tutulur."
                    color: Tokens.Theme.textSecondary
                    wrapMode: Text.WordWrap
                }
                Label {
                    objectName: "metadataSourcesFeedback"
                    visible: page.metadataModelController && page.metadataModelController.feedback.length > 0
                    text: page.metadataModelController ? page.metadataModelController.feedback : ""
                    color: page.metadataModelController && page.metadataModelController.feedbackKind === "danger"
                           ? Tokens.Theme.danger
                           : (page.metadataModelController && page.metadataModelController.feedbackKind === "warning"
                              ? Tokens.Theme.warning : Tokens.Theme.success)
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }
                Repeater {
                    model: page.metadataModelController ? page.metadataModelController.sources : []
                    delegate: Rectangle {
                        id: sourceCard
                        required property var modelData
                        readonly property string sourceId: modelData.id
                        Layout.fillWidth: true
                        implicitHeight: sourceColumn.implicitHeight + 2 * Tokens.Theme.spaceMd
                        color: Tokens.Theme.surfaceElevated
                        radius: Tokens.Theme.radiusMd
                        border.width: Tokens.Theme.lineWidth
                        border.color: Tokens.Theme.border
                        ColumnLayout {
                            id: sourceColumn
                            anchors.fill: parent
                            anchors.margins: Tokens.Theme.spaceMd
                            spacing: Tokens.Theme.spaceSm
                            RowLayout {
                                Layout.fillWidth: true
                                Label {
                                    text: sourceCard.modelData.label + (sourceCard.modelData.isDefault ? " (varsayılan)" : "")
                                    color: Tokens.Theme.textPrimary
                                    font.weight: Tokens.Theme.weightDemiBold
                                    Layout.fillWidth: true
                                }
                                Switch {
                                    objectName: "metadataSourceEnabledSwitch"
                                    checked: sourceCard.modelData.enabled
                                    enabled: !sourceCard.modelData.isDefault
                                    onToggled: page.metadataModelController.setSourceEnabled(sourceCard.sourceId, checked)
                                }
                            }
                            Label {
                                Layout.fillWidth: true
                                text: sourceCard.modelData.summary
                                color: Tokens.Theme.textSecondary
                                wrapMode: Text.WordWrap
                            }
                            Label {
                                Layout.fillWidth: true
                                text: sourceCard.modelData.notes
                                color: Tokens.Theme.textMuted
                                wrapMode: Text.WordWrap
                                font.pixelSize: Tokens.Theme.textSmall
                            }
                            Flow {
                                Layout.fillWidth: true
                                spacing: Tokens.Theme.spaceSm
                                Repeater {
                                    model: sourceCard.modelData.capabilities
                                    delegate: CheckBox {
                                        required property var modelData
                                        objectName: "metadataCapabilityCheck"
                                        text: modelData.label
                                        checked: modelData.enabled
                                        ToolTip.visible: hovered
                                        ToolTip.text: modelData.description
                                        onToggled: page.metadataModelController.setSourceCapability(
                                                       sourceCard.sourceId, modelData.id, checked)
                                    }
                                }
                            }
                            RowLayout {
                                visible: sourceCard.modelData.requiresNonCommercialAck
                                Layout.fillWidth: true
                                CheckBox {
                                    objectName: "omdbNonCommercialCheck"
                                    text: "Kişisel / ticari olmayan kullanım — OMDb şartlarını kabul ediyorum"
                                    checked: sourceCard.modelData.omdbNonCommercialAcknowledged
                                    onToggled: page.metadataModelController.acknowledgeOmdbNonCommercial(checked)
                                }
                            }
                            RowLayout {
                                visible: sourceCard.modelData.credentialKind !== "none" && sourceCard.sourceId !== "tmdb"
                                Layout.fillWidth: true
                                TextField {
                                    id: credentialField
                                    objectName: "metadataCredentialInput"
                                    Layout.fillWidth: true
                                    echoMode: TextInput.Password
                                    placeholderText: sourceCard.modelData.credentialLabel || "API kimliği"
                                    color: Tokens.Theme.textPrimary
                                    placeholderTextColor: Tokens.Theme.textMuted
                                    verticalAlignment: TextInput.AlignVCenter
                                    background: Rectangle {
                                        color: Tokens.Theme.surface
                                        radius: Tokens.Theme.radiusSm
                                        border.color: credentialField.activeFocus ? Tokens.Theme.accent : Tokens.Theme.border
                                        border.width: credentialField.activeFocus ? Tokens.Theme.focusWidth : Tokens.Theme.lineWidth
                                    }
                                }
                                IzlekButton {
                                    objectName: "saveMetadataCredentialButton"
                                    text: sourceCard.modelData.hasCredential ? "Güncelle" : "Kaydet"
                                    variant: "secondary"
                                    onClicked: page.metadataModelController.saveSourceCredential(
                                                   sourceCard.sourceId, credentialField.text)
                                }
                                IzlekButton {
                                    objectName: "clearMetadataCredentialButton"
                                    text: "Sil"
                                    variant: "ghost"
                                    visible: sourceCard.modelData.hasCredential
                                    onClicked: page.metadataModelController.clearSourceCredential(sourceCard.sourceId)
                                }
                            }
                        }
                    }
                }
            }

            Card { objectName: "appearanceSettingsCard"; title: page.tr("appearance.title")
                AppearancePanel { Layout.fillWidth: true }
            }

            Card { objectName: "menuSettingsCard"; title: page.tr("settings.menu")
                Label {
                    Layout.fillWidth: true
                    text: page.tr("settings.menu_help")
                    color: Tokens.Theme.textSecondary
                    wrapMode: Text.WordWrap
                }
                GridLayout {
                    Layout.fillWidth: true
                    columns: width >= 900 ? 3 : width >= 560 ? 2 : 1
                    columnSpacing: Tokens.Theme.spaceSm
                    rowSpacing: Tokens.Theme.spaceSm
                    Repeater {
                        model: sidebarController.optionalPages
                        delegate: ToggleRow {
                            required property string modelData
                            readonly property var icons: ({
                                awards: "award", movies: "movie", shows: "tv", upcoming: "calendar",
                                series: "series", lists: "list", people: "people", statistics: "statistics"
                            })
                            objectName: "menuPage_" + modelData
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            text: page.tr("nav." + modelData)
                            iconSource: Qt.resolvedUrl("../../../resources/icons/" + icons[modelData] + ".svg")
                            on: sidebarController.hidden.indexOf(modelData) < 0
                            onSwitched: function(value) { sidebarController.setShown(modelData, value) }
                        }
                    }
                }
            }

            Card { objectName: "dataSettingsCard"; title: page.tr("settings.data")
                id: dataCard
                property bool helpOpen: false
                property bool unmatchedOpen: false
                readonly property var transfer: page.transferModelController
                readonly property var summary: transfer.preview
                readonly property bool hasPreview: Object.keys(summary).length > 0
                readonly property bool isImdb: summary.source === "imdb"
                readonly property bool matching: transfer.busy && transfer.progressTotal > 0
                function fill(key, values) {
                    let text = page.tr(key)
                    for (const name in values)
                        text = text.replace("{" + name + "}", values[name])
                    return text
                }
                function imdbTitle() {
                    const kind = summary.imdb_kind || "list"
                    return page.tr("transfer.imdb_kind_" + kind)
                }
                Label { Layout.fillWidth: true; text: page.tr("settings.data_help"); color: Tokens.Theme.textSecondary; wrapMode: Text.WordWrap }
                RowLayout {
                    IzlekButton { objectName: "exportDataButton"; text: page.tr("settings.export"); enabled: !dataCard.transfer.busy; onClicked: exportDialog.open() }
                    IzlekButton { objectName: "selectImportButton"; text: page.tr("settings.import"); variant: "secondary"; enabled: !dataCard.transfer.busy; onClicked: importDialog.open() }
                    IzlekButton {
                        objectName: "imdbHelpButton"
                        text: page.tr("transfer.imdb_help_title")
                        variant: "secondary"
                        onClicked: dataCard.helpOpen = !dataCard.helpOpen
                        Accessible.name: text
                    }
                }
                Label {
                    objectName: "imdbHelpText"
                    visible: dataCard.helpOpen
                    Layout.fillWidth: true
                    text: page.tr("transfer.imdb_help")
                    color: Tokens.Theme.textSecondary
                    wrapMode: Text.WordWrap
                }
                Label { visible: dataCard.transfer.busy && !dataCard.matching; text: page.tr("common.working"); color: Tokens.Theme.textMuted }
                Rectangle {
                    objectName: "imdbMatchingPanel"
                    visible: dataCard.matching
                    Layout.fillWidth: true
                    implicitHeight: matchingColumn.implicitHeight + 2 * Tokens.Theme.spaceMd
                    color: Tokens.Theme.surfaceElevated
                    radius: Tokens.Theme.radiusMd
                    border.width: Tokens.Theme.lineWidth
                    border.color: Tokens.Theme.border
                    ColumnLayout {
                        id: matchingColumn
                        anchors.fill: parent
                        anchors.margins: Tokens.Theme.spaceMd
                        RowLayout {
                            Layout.fillWidth: true
                            Label { Layout.fillWidth: true; text: page.tr("transfer.imdb_matching"); color: Tokens.Theme.textPrimary; wrapMode: Text.WordWrap }
                            Label {
                                objectName: "imdbMatchingCount"
                                text: dataCard.transfer.progressDone + " / " + dataCard.transfer.progressTotal
                                color: Tokens.Theme.textSecondary
                            }
                        }
                        ProgressBar {
                            objectName: "imdbMatchingProgress"
                            Layout.fillWidth: true
                            from: 0
                            to: Math.max(1, dataCard.transfer.progressTotal)
                            value: dataCard.transfer.progressDone
                            Accessible.name: page.tr("transfer.imdb_matching")
                        }
                        Label { Layout.fillWidth: true; text: page.tr("transfer.imdb_matching_help"); color: Tokens.Theme.textMuted; wrapMode: Text.WordWrap }
                        IzlekButton { objectName: "cancelImdbButton"; text: page.tr("common.cancel"); variant: "secondary"; onClicked: dataCard.transfer.cancel() }
                    }
                }
                Label { objectName: "transferFeedback"; visible: dataCard.transfer.feedback.length > 0; text: dataCard.transfer.feedback; color: dataCard.transfer.feedbackKind === "danger" ? Tokens.Theme.danger : dataCard.transfer.feedbackKind === "neutral" ? Tokens.Theme.textSecondary : Tokens.Theme.success; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                Rectangle { objectName: "importPreview"; visible: dataCard.hasPreview && !dataCard.transfer.busy; Layout.fillWidth: true; implicitHeight: preview.implicitHeight + 2 * Tokens.Theme.spaceMd; color: Tokens.Theme.surfaceElevated; radius: Tokens.Theme.radiusMd; border.color: Tokens.Theme.border
                    ColumnLayout {
                        id: preview
                        anchors.fill: parent
                        anchors.margins: Tokens.Theme.spaceMd
                        Label { objectName: "importSummaryTitle"; text: dataCard.isImdb ? dataCard.imdbTitle() : page.tr("settings.import_summary"); color: Tokens.Theme.textPrimary; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        Label {
                            objectName: "imdbRowsLabel"
                            visible: dataCard.isImdb
                            text: dataCard.fill("transfer.imdb_rows", { count: dataCard.summary.rows || 0 })
                            color: Tokens.Theme.textMuted
                        }
                        Label {
                            text: dataCard.fill("settings.import_counts", { movies: dataCard.summary.movies || 0, shows: dataCard.summary.shows || 0, episodes: dataCard.summary.episode_progress || 0 })
                            color: Tokens.Theme.textSecondary
                        }
                        Label {
                            objectName: "imdbSkippedLabel"
                            visible: dataCard.isImdb && (dataCard.summary.skipped || 0) > 0
                            text: dataCard.fill("transfer.imdb_skipped", { count: dataCard.summary.skipped || 0 })
                            color: Tokens.Theme.textMuted
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                        Label {
                            visible: (dataCard.summary.metadata_skipped || 0) > 0
                            text: dataCard.fill("settings.import_metadata_skipped", { count: dataCard.summary.metadata_skipped || 0 })
                            color: Tokens.Theme.textMuted
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                        ColumnLayout {
                            objectName: "imdbDestination"
                            visible: dataCard.isImdb && dataCard.summary.imdb_kind === "list"
                            Layout.fillWidth: true
                            Label { text: page.tr("transfer.imdb_destination"); color: Tokens.Theme.textPrimary }
                            SegmentedControl {
                                objectName: "imdbDestinationControl"
                                options: [page.tr("transfer.imdb_to_planned"), page.tr("transfer.imdb_to_list")]
                                currentIndex: dataCard.transfer.imdbDestination === "list" ? 1 : 0
                                onSelected: index => dataCard.transfer.setImdbDestination(index === 1 ? "list" : "planned")
                            }
                            TextField {
                                id: imdbListName
                                objectName: "imdbListNameInput"
                                visible: dataCard.transfer.imdbDestination === "list"
                                Layout.fillWidth: true
                                text: dataCard.transfer.imdbListName || dataCard.summary.suggested_list_name || ""
                                placeholderText: page.tr("transfer.imdb_list_name")
                                Accessible.name: page.tr("transfer.imdb_list_name")
                                color: Tokens.Theme.textPrimary
                                placeholderTextColor: Tokens.Theme.textMuted
                                verticalAlignment: TextInput.AlignVCenter
                                onTextEdited: dataCard.transfer.setImdbListName(text)
                                background: Rectangle {
                                    color: Tokens.Theme.surface
                                    radius: Tokens.Theme.radiusSm
                                    border.color: imdbListName.activeFocus ? Tokens.Theme.accent : Tokens.Theme.border
                                    border.width: imdbListName.activeFocus ? Tokens.Theme.focusWidth : Tokens.Theme.lineWidth
                                }
                            }
                        }
                        ColumnLayout {
                            objectName: "imdbUnmatched"
                            visible: dataCard.isImdb && (dataCard.summary.unmatched || 0) > 0
                            Layout.fillWidth: true
                            IzlekButton {
                                objectName: "toggleUnmatchedButton"
                                variant: "secondary"
                                text: dataCard.unmatchedOpen ? page.tr("transfer.imdb_unmatched_hide") : dataCard.fill("transfer.imdb_unmatched_show", { count: dataCard.summary.unmatched || 0 })
                                onClicked: dataCard.unmatchedOpen = !dataCard.unmatchedOpen
                            }
                            Repeater {
                                model: dataCard.unmatchedOpen ? (dataCard.summary.unmatched_titles || []) : []
                                delegate: Label {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    text: String(modelData)
                                    color: Tokens.Theme.textSecondary
                                    elide: Text.ElideRight
                                }
                            }
                            Label {
                                visible: dataCard.unmatchedOpen
                                Layout.fillWidth: true
                                text: page.tr("transfer.imdb_unmatched_help")
                                color: Tokens.Theme.textMuted
                                wrapMode: Text.WordWrap
                            }
                            IzlekButton {
                                objectName: "copyUnmatchedButton"
                                visible: dataCard.unmatchedOpen
                                variant: "secondary"
                                text: page.tr("transfer.imdb_copy")
                                onClicked: dataCard.transfer.copyUnmatched()
                            }
                        }
                        RowLayout {
                            IzlekButton { objectName: "confirmImportButton"; text: page.tr("settings.import"); onClicked: { dataCard.unmatchedOpen = false; dataCard.transfer.importSelected() } }
                            IzlekButton { objectName: "discardImportButton"; text: page.tr("common.cancel"); variant: "secondary"; onClicked: { dataCard.unmatchedOpen = false; dataCard.transfer.clearPreview() } }
                        }
                    }
                }
            }

            Card { objectName: "serverSettingsCard"; title: page.tr("server.title"); visible: !!page.serverModelController
                ServerPanel {
                    Layout.fillWidth: true
                    controller: page.serverModelController
                }
            }

            Card { objectName: "backupSettingsCard"; title: page.tr("backup.title"); visible: !!page.backupModelController
                id: backupCard
                readonly property var backup: page.backupModelController
                property string restoreUrl: ""
                property string restoreWhen: ""
                RowLayout {
                    Layout.fillWidth: true
                    Label { Layout.fillWidth: true; text: page.tr("backup.help"); color: Tokens.Theme.textSecondary; wrapMode: Text.WordWrap }
                    Switch {
                        objectName: "backupEnabledSwitch"
                        checked: !!backupCard.backup && backupCard.backup.enabled
                        onToggled: backupCard.backup.setEnabled(checked)
                        Accessible.name: page.tr("backup.title")
                    }
                }
                Label {
                    objectName: "backupStatus"
                    Layout.fillWidth: true
                    text: backupCard.backup ? backupCard.backup.statusText : ""
                    color: backupCard.backup && backupCard.backup.enabled ? Tokens.Theme.textPrimary : Tokens.Theme.textMuted
                    wrapMode: Text.WordWrap
                }
                ColumnLayout {
                    objectName: "backupOptions"
                    visible: !!backupCard.backup && backupCard.backup.enabled
                    Layout.fillWidth: true
                    spacing: Tokens.Theme.spaceSm
                    Label { text: page.tr("backup.how_often"); color: Tokens.Theme.textSecondary }
                    SegmentedControl {
                        objectName: "backupIntervalControl"
                        options: [page.tr("backup.daily"), page.tr("backup.weekly")]
                        currentIndex: backupCard.backup && backupCard.backup.interval === "weekly" ? 1 : 0
                        onSelected: index => backupCard.backup.setInterval(index === 1 ? "weekly" : "daily")
                    }
                    Label { text: page.tr("backup.how_many"); color: Tokens.Theme.textSecondary }
                    SegmentedControl {
                        objectName: "backupKeepControl"
                        readonly property var choices: backupCard.backup ? backupCard.backup.keepChoices : []
                        options: choices.map(count => page.tr("backup.keep_last").replace("{count}", count))
                        currentIndex: backupCard.backup ? choices.indexOf(backupCard.backup.keep) : -1
                        onSelected: index => backupCard.backup.setKeep(choices[index])
                    }
                    Label {
                        Layout.fillWidth: true
                        text: page.tr("backup.keep_hint").replace("{count}", backupCard.backup ? backupCard.backup.keep : 0)
                        color: Tokens.Theme.textMuted
                        wrapMode: Text.WordWrap
                    }
                    Label { text: page.tr("backup.folder"); color: Tokens.Theme.textSecondary }
                    Label {
                        objectName: "backupFolderLabel"
                        Layout.fillWidth: true
                        text: backupCard.backup ? backupCard.backup.folder : ""
                        color: Tokens.Theme.textPrimary
                        elide: Text.ElideMiddle
                    }
                    RowLayout {
                        IzlekButton { objectName: "changeBackupFolderButton"; text: page.tr("backup.change_folder"); variant: "secondary"; onClicked: backupFolderDialog.open() }
                        IzlekButton { objectName: "openBackupFolderButton"; text: page.tr("backup.open_folder"); variant: "secondary"; onClicked: backupCard.backup.openFolder() }
                        IzlekButton { objectName: "defaultBackupFolderButton"; visible: !!backupCard.backup && backupCard.backup.customFolder; text: page.tr("backup.default_folder"); variant: "secondary"; onClicked: backupCard.backup.useDefaultFolder() }
                    }
                    Label { Layout.fillWidth: true; text: page.tr("backup.cloud_hint"); color: Tokens.Theme.textMuted; wrapMode: Text.WordWrap }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Label { Layout.fillWidth: true; text: page.tr("backup.list_title"); color: Tokens.Theme.textPrimary }
                    IzlekButton {
                        objectName: "backupNowButton"
                        text: page.tr("backup.now")
                        enabled: !!backupCard.backup && !backupCard.backup.busy
                        onClicked: backupCard.backup.backupNow()
                    }
                }
                Label { visible: !!backupCard.backup && backupCard.backup.busy; text: page.tr("common.working"); color: Tokens.Theme.textMuted }
                Label {
                    objectName: "backupFeedback"
                    visible: !!backupCard.backup && backupCard.backup.feedback.length > 0
                    Layout.fillWidth: true
                    text: backupCard.backup ? backupCard.backup.feedback : ""
                    color: backupCard.backup && backupCard.backup.feedbackKind === "danger" ? Tokens.Theme.danger : Tokens.Theme.success
                    wrapMode: Text.WordWrap
                }
                Label {
                    objectName: "backupEmpty"
                    visible: !!backupCard.backup && backupCard.backup.backups.length === 0
                    Layout.fillWidth: true
                    text: page.tr("backup.empty")
                    color: Tokens.Theme.textMuted
                    wrapMode: Text.WordWrap
                }
                Repeater {
                    objectName: "backupList"
                    model: backupCard.backup ? backupCard.backup.backups : []
                    delegate: RowLayout {
                        required property var modelData
                        Layout.fillWidth: true
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            RowLayout {
                                Label { text: modelData.when; color: Tokens.Theme.textPrimary }
                                Label { visible: modelData.tag.length > 0; text: modelData.tag; color: Tokens.Theme.warning }
                            }
                            Label { Layout.fillWidth: true; text: modelData.detail; color: Tokens.Theme.textMuted; elide: Text.ElideRight }
                        }
                        IzlekButton {
                            text: page.tr("backup.restore")
                            variant: "secondary"
                            Accessible.name: text + " " + modelData.when
                            onClicked: {
                                backupCard.restoreUrl = modelData.url
                                backupCard.restoreWhen = modelData.when
                            }
                        }
                    }
                }
                Rectangle {
                    objectName: "backupRestoreConfirm"
                    visible: backupCard.restoreUrl.length > 0
                    Layout.fillWidth: true
                    implicitHeight: restoreColumn.implicitHeight + 2 * Tokens.Theme.spaceMd
                    color: Tokens.Theme.surfaceElevated
                    radius: Tokens.Theme.radiusMd
                    border.width: Tokens.Theme.lineWidth
                    border.color: Tokens.Theme.border
                    ColumnLayout {
                        id: restoreColumn
                        anchors.fill: parent
                        anchors.margins: Tokens.Theme.spaceMd
                        Label { Layout.fillWidth: true; text: page.tr("backup.restore_title").replace("{when}", backupCard.restoreWhen); color: Tokens.Theme.textPrimary; wrapMode: Text.WordWrap }
                        Label { Layout.fillWidth: true; text: page.tr("backup.restore_help"); color: Tokens.Theme.textSecondary; wrapMode: Text.WordWrap }
                        RowLayout {
                            IzlekButton {
                                objectName: "backupShowSummaryButton"
                                text: page.tr("backup.show_summary")
                                onClicked: {
                                    backupCard.backup.restore(backupCard.restoreUrl)
                                    backupCard.restoreUrl = ""
                                }
                            }
                            IzlekButton { text: page.tr("common.cancel"); variant: "secondary"; onClicked: backupCard.restoreUrl = "" }
                        }
                    }
                }
                Label {
                    objectName: "backupRules"
                    Layout.fillWidth: true
                    text: page.tr("backup.rules")
                    color: Tokens.Theme.textMuted
                    wrapMode: Text.WordWrap
                }
            }

            Card { objectName: "awardsSettingsCard"; title: page.tr("awards.update.title"); visible: !!page.awardsModelController
                Label { Layout.fillWidth: true; text: page.tr("awards.update.help"); color: Tokens.Theme.textSecondary; wrapMode: Text.WordWrap }
                Label {
                    objectName: "awardsDataLabel"
                    Layout.fillWidth: true
                    text: page.awardsModelController ? page.awardsModelController.dataLabel : ""
                    color: Tokens.Theme.textMuted
                    wrapMode: Text.WordWrap
                }
                RowLayout {
                    IzlekButton {
                        objectName: "updateAwardsButton"
                        text: page.tr("awards.update.button")
                        enabled: !!page.awardsModelController && !page.awardsModelController.updating
                        onClicked: page.awardsModelController.updateData()
                    }
                    IzlekButton {
                        objectName: "stopAwardsUpdateButton"
                        visible: !!page.awardsModelController && page.awardsModelController.updating
                        text: page.tr("awards.update.stop")
                        variant: "secondary"
                        onClicked: page.awardsModelController.cancelUpdate()
                    }
                    BusyIndicator {
                        visible: !!page.awardsModelController && page.awardsModelController.updating
                        running: visible
                        implicitWidth: 28
                        implicitHeight: 28
                    }
                }
                Label {
                    objectName: "awardsUpdateStatus"
                    Layout.fillWidth: true
                    visible: text.length > 0
                    text: page.awardsModelController ? page.awardsModelController.updateStatus : ""
                    color: page.awardsModelController && page.awardsModelController.updateFailed ? Tokens.Theme.danger : Tokens.Theme.textSecondary
                    wrapMode: Text.WordWrap
                }
            }

            Card { objectName: "cacheSettingsCard"; title: page.tr("settings.cache")
                Label { Layout.fillWidth: true; text: page.tr("settings.cache_help"); color: Tokens.Theme.textMuted; wrapMode: Text.WordWrap }
                Label {
                    objectName: "cacheSizeLabel"
                    text: i18n.tf("settings.cache_size", cacheController.sizeLabel)
                    color: Tokens.Theme.textSecondary
                }
                RowLayout {
                    IzlekButton { objectName: "refreshCacheButton"; text: page.tr("common.refresh"); variant: "secondary"; enabled: !cacheController.busy; onClicked: cacheController.refresh() }
                    IzlekButton { objectName: "clearCacheButton"; text: page.tr("settings.cache_clear"); enabled: !cacheController.busy; onClicked: cacheController.clear() }
                }
                Label { visible: cacheController.feedback.length > 0; text: cacheController.feedback; color: cacheController.feedbackKind === "danger" ? Tokens.Theme.danger : Tokens.Theme.success; wrapMode: Text.WordWrap }
            }

            Card { objectName: "hiddenMediaSettingsCard"; title: page.tr("settings.hidden")
                Label { Layout.fillWidth: true; text: page.tr("settings.hidden_help"); color: Tokens.Theme.textSecondary; wrapMode: Text.WordWrap }
                Label { visible: personalController.hiddenItems.length === 0; text: page.tr("settings.hidden_empty"); color: Tokens.Theme.textMuted }
                ListView {
                    objectName: "hiddenMediaList"
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(280, count * 56)
                    model: personalController.hiddenItems
                    clip: true
                    delegate: RowLayout {
                        required property var modelData
                        width: ListView.view.width - Tokens.Theme.scrollGutter
                        height: 56
                        Label {
                            Layout.fillWidth: true
                            text: modelData.mediaType === "movie"
                                  ? i18n.tf("settings.media_movie", modelData.title)
                                  : i18n.tf("settings.media_show", modelData.title)
                            elide: Text.ElideRight
                            color: Tokens.Theme.textPrimary
                        }
                        IzlekButton { objectName: "restoreHiddenMediaButton"; text: page.tr("settings.restore"); variant: "secondary"; enabled: !personalController.busy; onClicked: personalController.setDismissed(modelData, false) }
                    }
                    ScrollBar.vertical: AppScrollBar {}
                }
                Label { visible: !!personalController.feedback; text: personalController.feedback; color: Tokens.Theme.textSecondary; wrapMode: Text.WordWrap; Layout.fillWidth: true }
            }
            Card { objectName: "shortcutsSettingsCard"; title: page.tr("settings.shortcuts")
                Repeater {
                    model: [
                        page.tr("settings.shortcut_search"),
                        page.tr("settings.shortcut_home"),
                        page.tr("settings.shortcut_movies"),
                        page.tr("settings.shortcut_shows"),
                        page.tr("settings.shortcut_lists"),
                        page.tr("settings.shortcut_stats"),
                        page.tr("settings.shortcut_settings"),
                        page.tr("settings.shortcut_esc")
                    ]
                    delegate: Label { text: modelData; color: Tokens.Theme.textSecondary }
                }
            }
            Card { objectName: "aboutSettingsCard"; title: page.tr("settings.about")
                Image { objectName: "tmdbLogo"; source: "../../../resources/images/tmdb.svg"; Layout.preferredWidth: 116; Layout.preferredHeight: 16; fillMode: Image.PreserveAspectFit; Accessible.name: "The Movie Database (TMDB)" }
                Label { text: i18n.tf("settings.about_version", appVersion); color: Tokens.Theme.textSecondary }
                Label { text: "GPL-3.0-or-later"; color: Tokens.Theme.textSecondary }
                Label { objectName: "tmdbDataSourceLabel"; Layout.fillWidth: true; text: page.tr("settings.tmdb_data"); color: Tokens.Theme.textMuted; wrapMode: Text.WordWrap }
                Label { objectName: "tmdbAttributionNotice"; Layout.fillWidth: true; text: page.tr("settings.tmdb_notice"); color: Tokens.Theme.textSecondary; wrapMode: Text.WordWrap }
                Label { objectName: "justWatchAttributionLabel"; Layout.fillWidth: true; text: page.tr("settings.justwatch"); color: Tokens.Theme.textMuted; wrapMode: Text.WordWrap }
                IzlekButton { objectName: "tmdbWebsiteButton"; text: "TMDB"; variant: "secondary"; onClicked: Qt.openUrlExternally("https://www.themoviedb.org") }
                IzlekButton { objectName: "githubButton"; text: "GitHub"; variant: "secondary"; onClicked: Qt.openUrlExternally("https://github.com/Teknoloji-Filozoflari/Izlek") }
            }
            Item { Layout.preferredHeight: Tokens.Theme.spaceLg }
        }
    }
    FileDialog {
        id: exportDialog
        objectName: "exportFileDialog"
        title: page.tr("settings.export_title")
        fileMode: FileDialog.SaveFile
        nameFilters: [page.tr("settings.filter_izlek_json")]
        defaultSuffix: "json"
        onAccepted: page.transferModelController.exportTo(selectedFile.toString())
    }
    FolderDialog {
        id: backupFolderDialog
        objectName: "backupFolderDialog"
        title: page.tr("backup.change_folder")
        onAccepted: page.backupModelController.setFolder(selectedFolder.toString())
    }
    FileDialog {
        id: importDialog
        objectName: "importFileDialog"
        title: page.tr("settings.import_title")
        fileMode: FileDialog.OpenFile
        nameFilters: ["Desteklenen (*.json *.csv)", "İzlek / Trakt JSON (*.json)", "Letterboxd / IMDb CSV (*.csv)"]
        onAccepted: page.transferModelController.previewImport(selectedFile.toString())
    }
}
