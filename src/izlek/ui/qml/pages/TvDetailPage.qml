import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Tokens

Rectangle {
    id: page
    property var controller
    readonly property string pageKind: "tv"
    property string pageTitle: (i18n.revision, i18n.t("page.tv_detail"))
    property int mediaId: 0
    readonly property bool filterPopupOpen: personalReview.filterPopupOpen
    readonly property bool reviewDraft: personalReview.dirty
    readonly property var userState: controller.userState
    // Regular seasons first, specials after them, then every season at once.
    readonly property var seasonTabs: {
        var seasons = (userState.seasons || []).slice()
        seasons.sort(function(a, b) {
            if ((a.number <= 0) !== (b.number <= 0))
                return a.number <= 0 ? 1 : -1
            return a.number - b.number
        })
        if (seasons.length > 1) {
            var watched = 0, total = 0
            for (var i = 0; i < seasons.length; i++) {
                watched += seasons[i].watchedCount
                total += seasons[i].episodeCount
            }
            seasons.push({number: -2, name: (i18n.revision, i18n.t("episode.all_seasons")),
                          watchedCount: watched, episodeCount: total})
        }
        return seasons
    }

    readonly property bool bulkEnabled: !controller.saving && !controller.seasonBusy

    // Small pill button for the season and show actions above the episode list.
    component BulkChip: Button {
        id: chip
        property bool watched: true
        property string labelKey: ""
        property string a11yKey: ""
        text: (watched ? "✓  " : "↺  ") + (i18n.revision, i18n.t(labelKey))
        Accessible.name: (i18n.revision, i18n.t(a11yKey))
        implicitHeight: 34
        implicitWidth: chipLabel.implicitWidth + 2 * Tokens.Theme.spaceMd
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        contentItem: Label {
            id: chipLabel
            text: chip.text
            color: chip.enabled ? Tokens.Theme.textPrimary : Tokens.Theme.textMuted
            font.pixelSize: Tokens.Theme.textSmall + 1
            font.weight: Tokens.Theme.weightMedium
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            radius: height / 2
            color: chip.down || chip.hovered ? Tokens.Theme.hoverSurface : Tokens.Theme.surfaceElevated
            border.width: chip.activeFocus ? Tokens.Theme.focusWidth : Tokens.Theme.lineWidth
            border.color: chip.activeFocus ? Tokens.Theme.accent : Tokens.Theme.border
        }
    }

    function seasonName(number) {
        var seasons = userState.seasons || []
        for (var i = 0; i < seasons.length; i++)
            if (seasons[i].number === number)
                return seasons[i].name
        return ""
    }
    property string bulkScope: ""
    property bool bulkWatched: false
    readonly property var providerGroups: controller.detail.providers || ({})
    signal backRequested()
    signal tvSelected(int itemId)
    signal actorSelected(int personId, string name)
    color: Tokens.Theme.page

    function confirmBulk(scope, watched) {
        bulkScope = scope
        bulkWatched = watched
        bulkDialog.title = scope === "season" ? "Sezonu güncelle" : "Diziyi güncelle"
        bulkDialog.message = (scope === "season" ? "Sezonun" : "Dizinin")
                + " bütün bölümleri " + (watched ? "izlendi" : "izlenmedi")
                + " olarak işaretlensin mi?"
        bulkDialog.open()
    }

    ScrollView {
        objectName: "tvDetailScroll"
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true
        ColumnLayout {
            width: parent.width
            spacing: Tokens.Theme.spaceLg
            IzlekButton {
                Layout.leftMargin: Tokens.Theme.spaceXl
                Layout.topMargin: Tokens.Theme.spaceLg
                text: (i18n.revision, i18n.t("common.back"))
                variant: "secondary"
                onClicked: page.backRequested()
            }
            BusyIndicator {
                visible: page.controller.busy
                running: visible
                Layout.alignment: Qt.AlignHCenter
            }
            EmptyState {
                visible: !!page.controller.error
                Layout.fillWidth: true
                title: (i18n.revision, i18n.t("detail.tv_load_failed"))
                description: page.controller.error
            }
            ColumnLayout {
                visible: !!page.controller.detail.title
                Layout.fillWidth: true
                spacing: Tokens.Theme.spaceLg
                Item {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 300
                    clip: true
                    Image {
                        anchors.fill: parent
                        source: page.controller.detail.backdrop || ""
                        asynchronous: true
                        fillMode: Image.PreserveAspectCrop
                        sourceSize.width: Math.round(width * Screen.devicePixelRatio)
                        sourceSize.height: Math.round(height * Screen.devicePixelRatio)
                    }
                    Rectangle { anchors.fill: parent; color: Tokens.Theme.scrim }
                    RowLayout {
                        anchors.fill: parent
                        anchors.margins: Tokens.Theme.spaceXl
                        spacing: Tokens.Theme.spaceXl
                        Image {
                            Layout.preferredWidth: 160
                            Layout.preferredHeight: 240
                            source: page.controller.detail.poster || ""
                            asynchronous: true
                            fillMode: Image.PreserveAspectFit
                            sourceSize.width: Math.round(160 * Screen.devicePixelRatio)
                            sourceSize.height: Math.round(240 * Screen.devicePixelRatio)
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: Tokens.Theme.spaceSm
                            Label {
                                Layout.fillWidth: true
                                text: page.controller.detail.title || ""
                                color: Tokens.Theme.textPrimary
                                font.pixelSize: Tokens.Theme.textHeading
                                font.weight: Tokens.Theme.weightDemiBold
                                wrapMode: Text.WordWrap
                            }
                            Label {
                                text: (page.controller.detail.firstAirDate || "Tarih bilinmiyor")
                                      + (page.controller.detail.lastAirDate
                                         ? " – " + page.controller.detail.lastAirDate : "")
                                color: Tokens.Theme.textPrimary
                            }
                            Label {
                                text: page.controller.detail.seriesStatus || ""
                                color: Tokens.Theme.textSecondary
                            }
                            Label {
                                Layout.fillWidth: true
                                text: (page.controller.detail.genres || []).join(" · ")
                                color: Tokens.Theme.textSecondary
                                wrapMode: Text.WordWrap
                            }
                            Label {
                                text: "TMDb: " + (page.controller.detail.score || 0).toFixed(1) + " / 10"
                                color: Tokens.Theme.accent
                            }
                            Label {
                                objectName: "tvImdbRating"
                                visible: !!(page.controller.detail.imdbRating)
                                text: "IMDb: " + (page.controller.detail.imdbRating || "")
                                      + (page.controller.detail.imdbVotes
                                         ? " (" + page.controller.detail.imdbVotes + ")" : "")
                                color: Tokens.Theme.textSecondary
                            }
                            Label {
                                objectName: "tvTraktRating"
                                visible: page.controller.detail.traktRating !== undefined
                                         && page.controller.detail.traktRating !== null
                                         && page.controller.detail.traktRating !== ""
                                text: "Trakt: " + (page.controller.detail.traktRating || 0)
                                      + (page.controller.detail.traktVotes
                                         ? " (" + page.controller.detail.traktVotes + ")" : "")
                                color: Tokens.Theme.textSecondary
                            }
                            Label {
                                objectName: "tvTmdbSourceLabel"
                                text: (i18n.revision, i18n.t("detail.tv_attribution"))
                                color: Tokens.Theme.textSecondary
                                font.pixelSize: Tokens.Theme.textSmall
                            }
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: Tokens.Theme.spaceXl
                    Layout.rightMargin: Tokens.Theme.spaceXl
                    spacing: Tokens.Theme.spaceMd
                    IzlekButton {
                        objectName: "addTvToLibrary"
                        visible: !page.userState.status
                        enabled: !page.controller.saving
                        text: (i18n.revision, i18n.t("detail.add_library"))
                        onClicked: page.controller.setStatus("WATCHING")
                    }
                    FavoriteButton {
                        objectName: "tvFavorite"
                        checked: !!page.userState.favorite
                        enabled: !page.controller.saving
                        onToggledFavorite: function(favorite) {
                            page.controller.setFavorite(favorite)
                        }
                    }
                    IzlekButton {
                        objectName: "tvListOpen"
                        text: (i18n.revision, i18n.t("detail.add_list"))
                        variant: "secondary"
                        enabled: !page.controller.saving
                        onClicked: listDialog.open()
                    }
                    IzlekButton {
                        objectName: "togglePersonalReviewButton"
                        text: personalReview.expanded ? "Puan ve notu kapat" : "Puan ve not"
                        variant: "secondary"
                        enabled: page.mediaId > 0 && !!page.controller.detail.title
                        onClicked: personalReview.expanded = !personalReview.expanded
                    }
                    Item { Layout.fillWidth: true }
                    IzlekButton {
                        objectName: "removeTvFromLibrary"
                        visible: !!page.userState.status
                        enabled: !page.controller.saving && !page.controller.seasonBusy
                        text: (i18n.revision, i18n.t("detail.remove_library"))
                        variant: "danger"
                        onClicked: page.controller.removeFromLibrary()
                    }
                }
                Label {
                    visible: page.controller.feedback.length > 0
                    Layout.leftMargin: Tokens.Theme.spaceXl
                    text: page.controller.feedback
                    color: Tokens.Theme.accent
                }
                PersonalReview {
                    id: personalReview
                    objectName: "tvPersonalReview"
                    Layout.fillWidth: true
                    Layout.leftMargin: Tokens.Theme.spaceXl
                    Layout.rightMargin: Tokens.Theme.spaceXl
                    kind: "tv"
                    mediaId: page.mediaId
                    mediaTitle: page.controller.detail.title || ""
                }
                EpisodeProgressBar {
                    objectName: "tvEpisodeProgress"
                    Layout.fillWidth: true
                    Layout.leftMargin: Tokens.Theme.spaceXl
                    Layout.rightMargin: Tokens.Theme.spaceXl
                    watched: page.userState.watchedRegularEpisodeCount || 0
                    total: page.userState.totalEpisodeCount || 0
                }
                Label {
                    objectName: "newEpisodesNotice"
                    visible: !!page.userState.newUnwatchedEpisodes
                    Layout.leftMargin: Tokens.Theme.spaceXl
                    Layout.rightMargin: Tokens.Theme.spaceXl
                    Layout.fillWidth: true
                    text: page.userState.unwatchedAiredCount
                          + " yayınlanmış izlenmemiş bölüm var. Takip durumun korunuyor."
                    color: Tokens.Theme.accent
                    wrapMode: Text.WordWrap
                }
                Label {
                    visible: page.userState.status === "WATCHED"
                             && page.userState.missingEpisodeMetadataCount > 0
                    Layout.leftMargin: Tokens.Theme.spaceXl
                    Layout.rightMargin: Tokens.Theme.spaceXl
                    Layout.fillWidth: true
                    text: (i18n.revision, i18n.t("detail.new_episodes"))
                    color: Tokens.Theme.textSecondary
                    wrapMode: Text.WordWrap
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: Tokens.Theme.spaceXl
                    Layout.rightMargin: Tokens.Theme.spaceXl
                    spacing: Tokens.Theme.spaceLg
                    SectionHeader { title: (i18n.revision, i18n.t("detail.overview")); Layout.fillWidth: true }
                    Label {
                        Layout.fillWidth: true
                        text: page.controller.detail.overview || "Açıklama bulunmuyor."
                        color: Tokens.Theme.textSecondary
                        wrapMode: Text.WordWrap
                    }
                    SectionHeader { title: (i18n.revision, i18n.t("detail.seasons")); Layout.fillWidth: true }
                    ListView {
                        id: seasonTabs
                        objectName: "tvSeasonTabs"
                        Layout.fillWidth: true
                        Layout.preferredHeight: 54
                        orientation: ListView.Horizontal
                        spacing: Tokens.Theme.spaceXs
                        clip: true
                        boundsBehavior: Flickable.StopAtBounds
                        model: page.seasonTabs
                        delegate: AbstractButton {
                            id: tab
                            required property var modelData
                            required property int index
                            readonly property bool isAll: modelData.number === -2
                            readonly property bool current: isAll
                                ? page.controller.showingAllSeasons
                                : !page.controller.showingAllSeasons
                                  && page.controller.selectedSeason === modelData.number
                            objectName: isAll ? "tvAllSeasonsTab" : "tvSeasonTab"
                            height: seasonTabs.height
                            width: Math.max(96, tabColumn.implicitWidth + 2 * Tokens.Theme.spaceMd)
                            hoverEnabled: true
                            focusPolicy: Qt.StrongFocus
                            Accessible.role: Accessible.PageTab
                            Accessible.name: tabTitle.text + ", " + tabSub.text
                            onClicked: isAll ? page.controller.selectAllSeasons()
                                             : page.controller.selectSeason(modelData.number)
                            background: Rectangle {
                                radius: Tokens.Theme.radiusSm
                                color: tab.current ? Tokens.Theme.surfaceElevated
                                     : tab.hovered ? Tokens.Theme.hoverSurface : "transparent"
                                border.width: tab.activeFocus ? Tokens.Theme.focusWidth : 0
                                border.color: Tokens.Theme.accent
                                Rectangle {
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    anchors.bottom: parent.bottom
                                    anchors.leftMargin: Tokens.Theme.spaceSm
                                    anchors.rightMargin: Tokens.Theme.spaceSm
                                    height: 3
                                    radius: 2
                                    visible: tab.current
                                    color: Tokens.Theme.accent
                                }
                            }
                            contentItem: Column {
                                id: tabColumn
                                spacing: 1
                                topPadding: 8
                                Label {
                                    id: tabTitle
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    text: tab.modelData.name
                                    color: tab.current ? Tokens.Theme.accent : Tokens.Theme.textPrimary
                                    font.pixelSize: Tokens.Theme.textBody
                                    font.weight: Tokens.Theme.weightDemiBold
                                }
                                Label {
                                    id: tabSub
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    text: tab.modelData.watchedCount + " / " + tab.modelData.episodeCount
                                    color: tab.modelData.episodeCount > 0
                                           && tab.modelData.watchedCount >= tab.modelData.episodeCount
                                           ? Tokens.Theme.statsAccent : Tokens.Theme.textMuted
                                    font.pixelSize: Tokens.Theme.textSmall
                                }
                            }
                        }
                        ScrollBar.horizontal: ScrollBar {
                            policy: seasonTabs.contentWidth > seasonTabs.width
                                    ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff
                        }
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: Tokens.Theme.spaceSm
                        SegmentedControl {
                            id: episodeFilter
                            objectName: "episodeFilter"
                            width: 330
                            options: [(i18n.revision, i18n.t("episode.filter_all")),
                                      (i18n.revision, i18n.t("episode.filter_watched")),
                                      (i18n.revision, i18n.t("episode.filter_unwatched"))]
                            currentIndex: page.controller.episodeModel.mode
                            onSelected: function(index) { page.controller.episodeModel.setMode(index) }
                        }
                        FilterTextField {
                            id: episodeSearch
                            objectName: "episodeSearch"
                            width: 220
                            placeholderText: (i18n.revision, i18n.t("episode.search_ph"))
                            onTextChanged: page.controller.episodeModel.setSearch(text)
                            Connections {
                                target: page.controller
                                function onDetailChanged() {
                                    if (!page.controller.detail.id && episodeSearch.text.length > 0)
                                        episodeSearch.text = ""
                                }
                            }
                        }
                        // Bulk actions share the filter line when there is room.
                        RowLayout {
                        objectName: "tvBulkActions"
                        height: episodeFilter.height
                        spacing: Tokens.Theme.spaceSm
                        BulkChip {
                            objectName: "seasonWatched"
                            watched: true
                            labelKey: "episode.season_watched"
                            a11yKey: "detail.season_watched_a11y"
                            enabled: page.bulkEnabled && !page.controller.showingAllSeasons
                            onClicked: page.controller.setSeasonWatched(true)
                        }
                        BulkChip {
                            objectName: "seasonUnwatched"
                            watched: false
                            labelKey: "episode.season_unwatched"
                            a11yKey: "detail.season_unwatched_a11y"
                            enabled: page.bulkEnabled && !page.controller.showingAllSeasons
                            onClicked: page.controller.setSeasonWatched(false)
                        }
                        BulkChip {
                            objectName: "seriesWatched"
                            watched: true
                            labelKey: "episode.show_watched"
                            a11yKey: "detail.show_watched_a11y"
                            enabled: page.bulkEnabled
                            onClicked: page.confirmBulk("series", true)
                        }
                        BulkChip {
                            objectName: "seriesUnwatched"
                            watched: false
                            labelKey: "episode.show_unwatched"
                            a11yKey: "detail.show_unwatched_a11y"
                            enabled: page.bulkEnabled
                            onClicked: page.confirmBulk("series", false)
                        }
                        BusyIndicator {
                            visible: page.controller.seasonBusy || page.controller.saving
                            running: visible
                            Layout.preferredWidth: 28
                            Layout.preferredHeight: 28
                        }
                        }
                    }
                    Label {
                        visible: !!page.controller.seasonError
                        text: page.controller.seasonError
                        color: Tokens.Theme.textSecondary
                    }
                    GridLayout {
                        id: episodesArea
                        Layout.fillWidth: true
                        readonly property bool wide: width >= 1050
                        columns: wide ? 2 : 1
                        columnSpacing: Tokens.Theme.spaceLg
                        rowSpacing: Tokens.Theme.spaceMd
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.alignment: Qt.AlignTop
                            Layout.row: episodesArea.wide ? 0 : 1
                            Layout.column: 0
                            spacing: Tokens.Theme.spaceXs
                            ListView {
                                id: episodesList
                                objectName: "episodesList"
                                Layout.fillWidth: true
                                Layout.preferredHeight: Math.min(contentHeight, 600)
                                model: page.controller.episodeModel
                                spacing: 4
                                clip: true
                                reuseItems: true
                                boundsBehavior: Flickable.StopAtBounds
                                section.property: page.controller.showingAllSeasons ? "season" : ""
                                section.criteria: ViewSection.FullString
                                section.delegate: Label {
                                    required property string section
                                    width: episodesList.width
                                    topPadding: Tokens.Theme.spaceSm
                                    bottomPadding: 4
                                    text: page.seasonName(Number(section))
                                    color: Tokens.Theme.textSecondary
                                    font.pixelSize: Tokens.Theme.textSmall
                                    font.weight: Tokens.Theme.weightDemiBold
                                    font.capitalization: Font.AllUppercase
                                }
                                delegate: EpisodeRow {
                                    // Bind the roles to EpisodeRow's own properties;
                                    // redeclaring them here would shadow the ones the
                                    // row's check, heart and labels read.
                                    required property var model
                                    season: model.season
                                    number: model.number
                                    code: model.code
                                    name: model.name
                                    date: model.date
                                    aired: model.aired
                                    overview: model.overview
                                    runtime: model.runtime
                                    rating: model.rating
                                    votes: model.votes
                                    watched: model.watched
                                    favorite: model.favorite
                                    width: episodesList.width - (episodesScroll.visible ? 10 : 0)
                                    actionsEnabled: !page.controller.saving
                                    ListView.onReused: expanded = false
                                    onWatchedToggled: function(value) {
                                        page.controller.markEpisode(season, number, value)
                                    }
                                    onFavoriteToggled: function(value) {
                                        page.controller.setEpisodeFavorite(season, number, value)
                                    }
                                }
                                ScrollBar.vertical: ScrollBar {
                                    id: episodesScroll
                                    visible: episodesList.contentHeight > episodesList.height
                                    policy: visible ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff
                                }
                            }
                            Label {
                                objectName: "episodesEmpty"
                                visible: !page.controller.seasonBusy
                                         && page.controller.episodeModel.count === 0
                                         && !page.controller.seasonError
                                text: page.controller.episodes.length === 0
                                      ? (i18n.revision, i18n.t("detail.no_episodes"))
                                      : (i18n.revision, i18n.t("episode.no_match"))
                                color: Tokens.Theme.textMuted
                            }
                        }
                        EpisodeSummaryPanel {
                            objectName: "episodeSummary"
                            Layout.fillWidth: !episodesArea.wide
                            Layout.preferredWidth: episodesArea.wide ? 290 : -1
                            Layout.alignment: Qt.AlignTop
                            Layout.row: 0
                            Layout.column: episodesArea.wide ? 1 : 0
                            compact: !episodesArea.wide
                            summary: page.controller.episodeSummary
                            title: page.controller.showingAllSeasons
                                   ? (i18n.revision, i18n.t("episode.summary_all"))
                                   : page.seasonName(page.controller.selectedSeason)
                        }
                    }
                    SectionHeader { title: (i18n.revision, i18n.t("detail.cast")); Layout.fillWidth: true }
                    CastGrid {
                        objectName: "tvCastGrid"
                        Layout.fillWidth: true
                        cast: page.controller.detail.cast || []
                        photoObjectName: "tvActorPhoto"
                        onActorActivated: function(personId, name) { page.actorSelected(personId, name) }
                    }
                    Label {
                        visible: (page.controller.detail.cast || []).length === 0
                        text: (i18n.revision, i18n.t("detail.cast_empty"))
                        color: Tokens.Theme.textMuted
                    }
                    GridLayout {
                        objectName: "tvProductionInfo"
                        Layout.fillWidth: true
                        columns: width >= 850 ? 3 : 1
                        columnSpacing: Tokens.Theme.spaceLg
                        rowSpacing: Tokens.Theme.spaceMd
                        Repeater {
                            model: [
                                {title: (i18n.revision, i18n.t("detail.creators")), values: page.controller.detail.creators || []},
                                {title: (i18n.revision, i18n.t("detail.companies")), values: page.controller.detail.companies || []},
                                {title: (i18n.revision, i18n.t("detail.countries")), values: page.controller.detail.countries || []}
                            ]
                            ColumnLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1
                                Layout.minimumWidth: 0
                                Layout.alignment: Qt.AlignTop
                                SectionHeader { title: modelData.title; Layout.fillWidth: true }
                                Label {
                                    Layout.fillWidth: true
                                    text: modelData.values.join(", ") || "Bilgi bulunmuyor."
                                    color: Tokens.Theme.textSecondary
                                    wrapMode: Text.WordWrap
                                }
                            }
                        }
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: width >= 850 ? 2 : 1
                        columnSpacing: Tokens.Theme.spaceLg
                        rowSpacing: Tokens.Theme.spaceMd
                        ProviderSection {
                            objectName: "tvProviders"
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            Layout.minimumWidth: 0
                            Layout.alignment: Qt.AlignTop
                            groups: page.providerGroups
                            providerLink: page.controller.detail.providerLink || ""
                            onProviderLinkRequested: page.controller.openProviderLink()
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            Layout.minimumWidth: 0
                            Layout.alignment: Qt.AlignTop
                            SectionHeader { title: (i18n.revision, i18n.t("detail.trailer")); Layout.fillWidth: true }
                            IzlekButton {
                                text: (i18n.revision, i18n.t("detail.watch_trailer"))
                                enabled: !!page.controller.detail.trailerUrl
                                onClicked: page.controller.openTrailer()
                            }
                        }
                    }
                    ColumnLayout {
                        objectName: "tvRelatedGrid"
                        Layout.fillWidth: true
                        SectionHeader { title: (i18n.revision, i18n.t("detail.similar_shows")); Layout.fillWidth: true }
                        HorizontalMediaStrip {
                            objectName: "tvRelatedStrip"
                            Layout.fillWidth: true
                            visible: items.length > 0
                            items: page.controller.detail.recommendations || []
                            onMediaActivated: function(media) { page.tvSelected(media.id) }
                        }
                        Label {
                            visible: (page.controller.detail.recommendations || []).length === 0
                            text: (i18n.revision, i18n.t("detail.similar_shows_empty"))
                            color: Tokens.Theme.textMuted
                        }
                    }
                }
            }
            Item { Layout.preferredHeight: Tokens.Theme.spaceXl }
        }
    }

    IzlekDialog {
        id: bulkDialog
        objectName: "tvBulkDialog"
        parent: Overlay.overlay
        confirmText: "Uygula"
        onConfirmed: {
            if (page.bulkScope === "season")
                page.controller.setSeasonWatched(page.bulkWatched)
            else
                page.controller.setSeriesWatched(page.bulkWatched)
        }
    }
    Dialog {
        id: listDialog
        objectName: "tvListDialog"
        modal: true
        focus: true
        title: (i18n.revision, i18n.t("lists.add_to_list"))
        width: Math.min(420, page.width - 2 * Tokens.Theme.spaceLg)
        x: (page.width - width) / 2
        y: (page.height - height) / 2
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        padding: Tokens.Theme.spaceLg
        onAboutToShow: listName.text = ""
        onOpened: listName.forceActiveFocus()
        header: DialogTitle { text: listDialog.title }
        contentItem: ColumnLayout {
            spacing: Tokens.Theme.spaceMd
            Label {
                Layout.fillWidth: true
                text: (i18n.revision, i18n.t("lists.add_hint"))
                color: Tokens.Theme.textSecondary
                wrapMode: Text.WordWrap
            }
            FilterTextField {
                id: listName
                objectName: "tvListName"
                Layout.fillWidth: true
                placeholderText: (i18n.revision, i18n.t("lists.name_ph"))
                maximumLength: 200
                onAccepted: {
                    if (text.trim().length > 0) {
                        page.controller.addToList(text)
                        listDialog.close()
                    }
                }
            }
            Label {
                visible: (page.userState.availableLists || []).length > 0
                Layout.fillWidth: true
                text: "Listeler: "
                      + (page.userState.availableLists || []).join(", ")
                color: Tokens.Theme.textMuted
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: Tokens.Theme.spaceSm
                Item { Layout.fillWidth: true }
                IzlekButton {
                    objectName: "tvListCancel"
                    text: (i18n.revision, i18n.t("common.cancel"))
                    variant: "secondary"
                    onClicked: listDialog.close()
                }
                IzlekButton {
                    objectName: "tvListAdd"
                    text: (i18n.revision, i18n.t("common.add"))
                    enabled: listName.text.trim().length > 0
                    onClicked: {
                        page.controller.addToList(listName.text)
                        listDialog.close()
                    }
                }
            }
        }
        background: Rectangle {
            color: Tokens.Theme.surfaceElevated
            radius: Tokens.Theme.radiusMd
            border.width: Tokens.Theme.lineWidth
            border.color: Tokens.Theme.border
        }
    }
}
