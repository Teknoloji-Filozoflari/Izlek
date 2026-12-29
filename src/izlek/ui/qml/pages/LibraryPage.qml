import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Tokens

Rectangle {
    id: page
    property string kind: "movie"
    property string pageTitle: kind === "movie" ? (i18n.revision, i18n.t("page.movies")) : (i18n.revision, i18n.t("page.shows"))
    property var controller
    property var continueModelController: null
    property bool pageReady: false
    property bool selecting: false
    property bool filtersExpanded: false
    property var selectedIds: []
    property string feedback: ""
    readonly property bool filterPopupOpen: bulkDialog.visible || filterPanel.filterPopupOpen || sortBox.popup.visible
    readonly property string emptyTitle:
        kind === "tv" ? (i18n.revision, i18n.t("library.empty_shows")) : (i18n.revision, i18n.t("library.empty_movies"))
    readonly property string mediaNoun: kind === "movie" ? "film" : "dizi"
    signal mediaSelected(int tmdbId)
    color: Tokens.Theme.page

    function toggleSelection(itemId) {
        var next = selectedIds.slice()
        var index = next.indexOf(itemId)
        if (index >= 0) next.splice(index, 1)
        else next.push(itemId)
        selectedIds = next
    }
    Connections {
        target: page.controller
        function onItemsChanged() {
            var visibleIds = page.controller.items.map(function(item) { return item.tmdb_id })
            page.selectedIds = page.selectedIds.filter(function(id) { return visibleIds.indexOf(id) >= 0 })
        }
        function onBulkCompleted(count) {
            page.selectedIds = []
            page.selecting = false
            page.feedback = count + " içerik güncellendi."
        }
    }

    function refreshLibrary() {
        controller.refresh()
        if (kind === "tv" && continueModelController) continueModelController.refresh()
    }
    Component.onCompleted: {
        pageReady = true
        if (visible) refreshLibrary()
    }
    onVisibleChanged: {
        if (visible && pageReady) refreshLibrary()
    }
    Connections {
        target: page.continueModelController
        function onProgressSaved() { page.controller.refresh() }
    }

    ScrollView {
        anchors.fill: parent
        anchors.margins: Tokens.Theme.spaceLg
        contentWidth: availableWidth
        clip: true
    Column {
        width: parent.width
        spacing: Tokens.Theme.spaceSm

        RowLayout {
            width: parent.width
            height: Tokens.Theme.controlHeight
            spacing: Tokens.Theme.spaceMd
            Label {
                text: page.pageTitle
                color: Tokens.Theme.textPrimary
                font.pixelSize: Tokens.Theme.textHeading
                font.weight: Tokens.Theme.weightDemiBold
                Layout.fillWidth: false
                elide: Text.ElideRight
            }
            Item { Layout.fillWidth: true }
            IzlekButton {
                objectName: "toggleLibraryFiltersButton"
                text: page.filtersExpanded ? "Filtreleri kapat" : "Filtreler"
                variant: "secondary"
                Layout.fillWidth: false
                onClicked: page.filtersExpanded = !page.filtersExpanded
            }
            IzlekButton {
                objectName: "toggleLibrarySelectionButton"
                text: page.selecting ? "Seçimi kapat" : "Seç"
                variant: "secondary"
                Layout.fillWidth: false
                enabled: !page.controller.batchBusy
                onClicked: { page.selecting = !page.selecting; page.selectedIds = [] }
            }
            Label {
                text: (controller.stats.total || 0) + " " + page.mediaNoun
                color: Tokens.Theme.textSecondary
                font.pixelSize: Tokens.Theme.textBody
                Layout.fillWidth: false
            }
            SegmentedControl {
                id: statusTabs
                visible: false
                objectName: page.kind === "movie" ? "movieStatusTabs" : "tvStatusTabs"
                options: ["İzlenecek", "İzleniyor", "İzlendi"]
                currentIndex: ["PLANNED", "WATCHING", "WATCHED"].indexOf(controller.status)
                onSelected: function(index) {
                    controller.setStatus(["PLANNED", "WATCHING", "WATCHED"][index])
                }
            }
            Label {
                text: (i18n.revision, i18n.t("library.sort"))
                color: Tokens.Theme.textSecondary
                Layout.fillWidth: false
            }
            FilterComboBox {
                id: sortBox
                objectName: page.kind === "movie" ? "movieSort" : "tvSort"
                Layout.preferredWidth: 168
                Layout.fillWidth: false
                Accessible.name: (i18n.revision, i18n.t("library.sort"))
                model: [
                    { text: (i18n.revision, i18n.t("library.sort_custom")), value: "custom" },
                    { text: (i18n.revision, i18n.t("library.sort_recent")), value: "recent" },
                    { text: (i18n.revision, i18n.t("library.sort_title")), value: "title" },
                    { text: (i18n.revision, i18n.t("library.sort_year")), value: "year" },
                    { text: (i18n.revision, i18n.t("library.sort_score")), value: "score" }
                ]
                textRole: "text"
                valueRole: "value"
                currentIndex: ["custom", "recent", "title", "year", "score"].indexOf(controller.sortBy)
                onActivated: controller.setSort(currentValue)
            }
        }

        LibraryFiltersPanel {
            id: filterPanel
            objectName: "libraryFiltersPanel"
            visible: page.filtersExpanded
            width: parent.width
            height: implicitHeight
            kind: page.kind
            controller: page.controller
            onApplied: page.selectedIds = []
        }
        Label {
            visible: page.controller.filtersActive
            width: parent.width
            text: controller.items.length + " eşleşme · Sürükleyerek sıralamak için filtreleri temizle."
            color: Tokens.Theme.textMuted
            wrapMode: Text.WordWrap
        }
        RowLayout {
            visible: page.selecting
            width: parent.width
            height: Tokens.Theme.controlHeight
            Label { text: page.selectedIds.length + " seçili"; color: Tokens.Theme.textPrimary }
            IzlekButton {
                objectName: "selectVisibleLibraryButton"
                text: (i18n.revision, i18n.t("library.select_visible"))
                variant: "secondary"
                enabled: !page.controller.batchBusy
                onClicked: page.selectedIds = page.controller.items.map(function(item) { return item.tmdb_id })
            }
            IzlekButton { text: (i18n.revision, i18n.t("common.clear")); variant: "ghost"; enabled: !page.controller.batchBusy; onClicked: page.selectedIds = [] }
            Item { Layout.fillWidth: true }
            IzlekButton {
                objectName: "openLibraryBatchButton"
                text: (i18n.revision, i18n.t("library.bulk"))
                enabled: page.selectedIds.length > 0 && !page.controller.busy && !page.controller.batchBusy
                onClicked: { bulkDialog.selectedIds = page.selectedIds.slice(); bulkDialog.open() }
            }
        }
        Label {
            visible: !!page.feedback || !!page.controller.error
            width: parent.width
            text: page.controller.error || page.feedback
            color: page.controller.error ? Tokens.Theme.danger : Tokens.Theme.success
            wrapMode: Text.WordWrap
        }

        SegmentedControl {
            id: statusFilter
            objectName: page.kind === "movie" ? "movieStatusFilter" : "tvStatusFilter"
            readonly property var values: ["", "PLANNED", "WATCHING", "WATCHED"]
            readonly property var counts: [
                page.controller.stats.total || 0,
                page.controller.stats.planned || 0,
                page.controller.stats.watching || 0,
                page.controller.stats.watched || 0
            ]
            options: [
                (i18n.revision, i18n.t("library.status_all")) + "  " + counts[0],
                (i18n.revision, i18n.t("status.planned")) + "  " + counts[1],
                (i18n.revision, i18n.t("status.watching")) + "  " + counts[2],
                (i18n.revision, i18n.t("status.watched")) + "  " + counts[3]
            ]
            currentIndex: values.indexOf(page.controller.filterValues.status || "")
            Accessible.name: (i18n.revision, i18n.t("library.filter_status"))
            onSelected: function(index) {
                var next = Object.assign({}, page.controller.filterValues)
                next.status = values[index]
                page.selectedIds = []
                page.controller.applyFilters(next)
            }
            Connections {
                target: page.controller
                function onChanged() {
                    statusFilter.currentIndex = statusFilter.values.indexOf(
                        page.controller.filterValues.status || "")
                }
            }
        }

        ColumnLayout {
            id: resumeSection
            objectName: "movieResumeSection"
            visible: page.kind === "movie" && !!page.controller.inProgress
                     && page.controller.inProgress.length > 0
            width: parent.width
            spacing: Tokens.Theme.spaceSm
            SectionHeader {
                Layout.fillWidth: true
                title: (i18n.revision, i18n.t("library.resume"))
                subtitle: (i18n.revision, i18n.t("library.resume_subtitle"))
            }
            ListView {
                id: resumeStrip
                objectName: "movieResumeStrip"
                Layout.fillWidth: true
                Layout.preferredHeight: 138
                orientation: ListView.Horizontal
                spacing: Tokens.Theme.spaceMd
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                model: resumeSection.visible ? page.controller.inProgress : []
                delegate: ItemDelegate {
                    id: resumeCard
                    objectName: "movieResumeCard"
                    required property var modelData
                    property string resolvedPoster: modelData.poster || ""
                    Connections {
                        target: page.controller
                        function onPosterAvailable(tmdbId, url) {
                            if (tmdbId === resumeCard.modelData.tmdb_id)
                                resumeCard.resolvedPoster = url
                        }
                    }
                    width: Math.min(340, resumeStrip.width)
                    height: resumeStrip.height
                    padding: Tokens.Theme.spaceSm
                    Accessible.name: (modelData.title || "") + ", "
                                     + (i18n.revision, i18n.t("status.watching"))
                    Component.onCompleted: Qt.callLater(function() {
                        page.controller.requestPoster(modelData.tmdb_id)
                    })
                    onClicked: page.mediaSelected(modelData.tmdb_id)
                    background: Rectangle {
                        color: resumeCard.hovered ? Tokens.Theme.hoverSurface
                                                  : Tokens.Theme.panel
                        radius: Tokens.Theme.radiusLg
                        border.color: resumeCard.activeFocus ? Tokens.Theme.accent
                                                             : Tokens.Theme.hoverSurface
                        border.width: resumeCard.activeFocus ? Tokens.Theme.focusWidth : Tokens.Theme.lineWidth
                    }
                    contentItem: RowLayout {
                        spacing: Tokens.Theme.spaceMd
                        Rectangle {
                            Layout.preferredWidth: 66
                            Layout.fillHeight: true
                            radius: Tokens.Theme.radiusSm
                            color: Tokens.Theme.surfaceElevated
                            clip: true
                            Image {
                                anchors.fill: parent
                                source: resumeCard.resolvedPoster
                                fillMode: Image.PreserveAspectCrop
                                asynchronous: true
                                sourceSize.width: Math.round(66 * Screen.devicePixelRatio)
                                sourceSize.height: Math.round(height * Screen.devicePixelRatio)
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: Tokens.Theme.spaceXs
                            Label {
                                text: (i18n.revision, i18n.t("status.watching")).toLocaleUpperCase()
                                color: Tokens.Theme.accent
                                font.pixelSize: Tokens.Theme.textSmall
                                font.weight: Tokens.Theme.weightDemiBold
                                font.letterSpacing: 0.6
                            }
                            Label {
                                Layout.fillWidth: true
                                text: resumeCard.modelData.title || ""
                                color: Tokens.Theme.textPrimary
                                font.pixelSize: Tokens.Theme.textBody
                                font.weight: Tokens.Theme.weightDemiBold
                                elide: Text.ElideRight
                            }
                            Label {
                                text: resumeCard.modelData.year || ""
                                color: Tokens.Theme.textMuted
                                font.pixelSize: Tokens.Theme.textSmall
                            }
                            IzlekButton {
                                objectName: "movieResumeWatchedButton"
                                text: (i18n.revision, i18n.t("status.make_watched"))
                                enabled: !page.controller.batchBusy && !page.controller.busy
                                Layout.fillWidth: false
                                onClicked: page.controller.batchApply(
                                    [resumeCard.modelData.tmdb_id], "WATCHED", 0)
                            }
                        }
                    }
                }
            }
        }

        ColumnLayout {
            id: continueSection
            objectName: "showsContinueSection"
            visible: page.kind === "tv" && !!page.continueModelController
                     && (page.continueModelController.busy
                         || page.continueModelController.items.length > 0
                         || !!page.continueModelController.error)
            width: parent.width
            spacing: Tokens.Theme.spaceSm
            SectionHeader {
                Layout.fillWidth: true
                title: (i18n.revision, i18n.t("library.continue"))
                subtitle: (i18n.revision, i18n.t("library.continue_subtitle"))
                actionText: page.continueModelController && page.continueModelController.error
                            ? (i18n.revision, i18n.t("library.continue_refresh"))
                            : ""
                onActionTriggered: page.continueModelController.refresh()
            }
            BusyIndicator {
                visible: !!page.continueModelController && page.continueModelController.busy
                         && page.continueModelController.items.length === 0
                running: visible
                Layout.alignment: Qt.AlignHCenter
            }
            ListView {
                id: continueStrip
                objectName: "showsContinueStrip"
                Layout.fillWidth: true
                Layout.preferredHeight: 158
                visible: !!page.continueModelController
                         && page.continueModelController.items.length > 0
                orientation: ListView.Horizontal
                spacing: Tokens.Theme.spaceMd
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                model: page.continueModelController ? page.continueModelController.items : []
                delegate: ContinueWatchingCard {
                    required property var modelData
                    width: Math.min(280, continueStrip.width)
                    height: continueStrip.height
                    itemData: modelData
                    controller: page.continueModelController
                    busy: page.continueModelController.busy
                    onOpened: function(tmdbId) { page.mediaSelected(tmdbId) }
                    onWatched: function(tmdbId, seasonNumber, episodeNumber) {
                        page.continueModelController.markWatched(
                            tmdbId, seasonNumber, episodeNumber)
                    }
                }
                ScrollBar.horizontal: ScrollBar {
                    policy: continueStrip.contentWidth > continueStrip.width
                            ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff
                    contentItem: Rectangle {
                        implicitHeight: 5
                        radius: 2
                        color: Tokens.Theme.border
                    }
                }
            }
            Label {
                Layout.fillWidth: true
                visible: !!page.continueModelController && !page.continueModelController.busy
                         && page.continueModelController.items.length === 0
                         && !!page.continueModelController.error
                text: page.continueModelController ? page.continueModelController.error : ""
                color: Tokens.Theme.textMuted
                wrapMode: Text.WordWrap
            }
        }

        Rectangle {
            objectName: "libraryGridFrame"
            width: parent.width
            clip: true
            readonly property int rowCount: Math.max(
                1, Math.ceil(controller.items.length / Math.max(1, movieGrid.columns)))
            height: Math.min(
                rowCount * movieGrid.cellHeight + 2 * Tokens.Theme.spaceSm,
                Math.max(160, page.height - 310))
            color: "transparent"

            LibraryPosterGrid {
                id: movieGrid
                objectName: page.kind === "movie" ? "movieLibraryGrid"
                                                 : "tvLibraryGrid"
                anchors.fill: parent
                anchors.margins: Tokens.Theme.spaceSm
                visible: controller.items.length > 0
                compact: false
                items: controller.items
                controller: page.controller
                selectionMode: page.selecting
                selectedIds: page.selectedIds
                onSelectionToggled: function(itemId) { page.toggleSelection(itemId) }
                onPosterRequested: function(tmdbId) { controller.requestPoster(tmdbId) }
                onMediaActivated: function(tmdbId) { page.mediaSelected(tmdbId) }
                onFavoriteToggled: function(tmdbId, favorite) {
                    controller.setFavorite(tmdbId, favorite)
                }
                onReorderRequested: function(sourceId, targetId) {
                    controller.reorderMedia(sourceId, targetId)
                }
            }
            LoadingState {
                objectName: "libraryLoadingState"
                anchors.centerIn: parent
                width: parent.width - 2 * Tokens.Theme.spaceMd
                visible: controller.busy && controller.items.length === 0
                count: Math.max(2, Math.floor(width / (Tokens.Theme.cardWidth
                                                       + Tokens.Theme.gridGap)))
                skeletonPosterHeight: 210
            }
            EmptyState {
                objectName: page.kind === "movie" ? "movieLibraryEmpty"
                                                 : "tvLibraryEmpty"
                anchors.centerIn: parent
                width: parent.width - 2 * Tokens.Theme.spaceMd
                height: Math.min(206, parent.height)
                visible: !controller.busy && controller.items.length === 0
                title: controller.error || (controller.filtersActive ? "Filtreyle eşleşen içerik yok" : page.emptyTitle)
                description: controller.error ? "Lütfen tekrar deneyin."
                    : controller.filtersActive ? "Filtreleri genişletip yeniden deneyebilirsin."
                    : (page.kind === "movie" ? "Film" : "Dizi")
                      + " arayıp kütüphanene eklediğinde burada görünecek."
            }
        }

        ColumnLayout {
            width: parent.width
            height: 142
            spacing: Tokens.Theme.spaceXs
            RowLayout {
                Layout.fillWidth: true
                Label {
                    text: page.kind === "movie" ? "Favori Filmler" : "Favori Diziler"
                    color: Tokens.Theme.textPrimary
                    font.pixelSize: Tokens.Theme.textEmpty
                    font.weight: Tokens.Theme.weightDemiBold
                }
                Item { Layout.fillWidth: true }
                Label {
                    text: controller.favorites.length + " " + page.mediaNoun
                    color: Tokens.Theme.textMuted
                }
            }
            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                color: Tokens.Theme.panel
                radius: Tokens.Theme.radiusMd
                border.width: Tokens.Theme.lineWidth
                border.color: Tokens.Theme.border
                Label {
                    anchors.centerIn: parent
                    visible: controller.favorites.length === 0
                    text: "Favori " + page.mediaNoun + " yok"
                    color: Tokens.Theme.textSecondary
                }
                ListView {
                    id: favoritesStrip
                    objectName: page.kind === "movie" ? "favoriteMoviesStrip"
                                                     : "favoriteShowsStrip"
                    anchors.fill: parent
                    anchors.margins: Tokens.Theme.spaceXs
                    orientation: ListView.Horizontal
                    spacing: Tokens.Theme.spaceSm
                    clip: true
                    model: controller.favorites
                    delegate: ItemDelegate {
                        id: favoriteCard
                        required property var modelData
                        property string resolvedPoster: modelData.poster || ""
                        Connections {
                            target: page.controller
                            function onPosterAvailable(tmdbId, url) {
                                if (tmdbId === favoriteCard.modelData.tmdb_id)
                                    favoriteCard.resolvedPoster = url
                            }
                        }
                        width: 198
                        height: favoritesStrip.height
                        Component.onCompleted: Qt.callLater(function() {
                            controller.requestPoster(modelData.tmdb_id)
                        })
                        onClicked: page.mediaSelected(modelData.tmdb_id)
                        background: Rectangle {
                            color: parent.hovered ? Tokens.Theme.hoverSurface
                                                  : Tokens.Theme.surfaceElevated
                            radius: Tokens.Theme.radiusSm
                        }
                        contentItem: RowLayout {
                            spacing: Tokens.Theme.spaceSm
                            Image {
                                Layout.preferredWidth: 57
                                Layout.fillHeight: true
                                source: favoriteCard.resolvedPoster
                                fillMode: Image.PreserveAspectCrop
                                sourceSize.width: Math.round(57 * Screen.devicePixelRatio)
                                sourceSize.height: Math.round(height * Screen.devicePixelRatio)
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                Label {
                                    Layout.fillWidth: true
                                    text: modelData.title || ""
                                    color: Tokens.Theme.textPrimary
                                    wrapMode: Text.WordWrap
                                    maximumLineCount: 2
                                    elide: Text.ElideRight
                                }
                                Label {
                                    text: modelData.year || ""
                                    color: Tokens.Theme.textMuted
                                    font.pixelSize: Tokens.Theme.textSmall
                                }
                            }
                            FavoriteButton {
                                Layout.preferredWidth: Tokens.Theme.controlHeight
                                checked: !!modelData.favorite
                                onToggledFavorite: function(value) {
                                    controller.setFavorite(modelData.tmdb_id, value)
                                }
                            }
                        }
                    }
                }
            }
        }

    }
    }
    LibraryBulkDialog {
        id: bulkDialog
        objectName: "libraryBulkDialog"
        controller: page.controller
    }
}
