import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "pages"
import "theme" as Tokens

ApplicationWindow {
    id: window
    objectName: "mainWindow"
    title: "İzlek"
    width: 1280
    height: 800
    minimumWidth: 800
    minimumHeight: 600
    visible: false
    color: Tokens.Theme.background

    property int currentIndex: 0
    // The menu opens to show labels or folds into an icon rail with tooltips.
    // Folded is the default; sidebarController remembers the choice.
    readonly property bool compactSidebar: !sidebarController.expanded
    // New pages go at the end so existing indexes and shortcuts stay stable.
    readonly property var pageComponents: [
        discoverPage, moviesPage, showsPage, listsPage, homePage, settingsPage,
        awardsPage, upcomingPage, seriesPage, peoplePage
    ]

    function applyThemeMode() {
        Tokens.Theme.mode = themeController.mode
        Tokens.Theme.chosen = themeController.tokens
    }
    Component.onCompleted: window.applyThemeMode()
    Connections {
        target: themeController
        function onChanged() { window.applyThemeMode() }
    }

    Binding {
        target: syncController
        property: "held"
        value: !!contentStack.currentItem && contentStack.currentItem.reviewDraft === true
    }
    Connections {
        target: syncController
        // Show what another device changed, unless a note is being written.
        function onTitlesChanged(titles) {
            const item = contentStack.currentItem
            const kind = isMovieDetail(item) ? "movie" : isTvDetail(item) ? "tv" : ""
            if (!kind || item.reviewDraft || titles.indexOf(kind + ":" + item.mediaId) < 0)
                return
            if (kind === "movie")
                movieController.loadMovie(item.mediaId)
            else
                tvController.loadTv(item.mediaId)
            personalController.load(kind, item.mediaId)
            tagsController.loadForMedia(kind, item.mediaId)
        }
    }

    function cancelSectionTasks(index) {
        if (index === 0)
            discoverController.cancelPending()
        else if (index === 1)
            movieLibraryController.cancelPending()
        else if (index === 2) {
            tvLibraryController.cancelPending()
            continueController.cancelPending()
        } else if (index === 6)
            awardsController.cancelPending()
        else if (index === 7)
            upcomingController.cancelPending()
        else if (index === 8)
            franchisesController.cancelPending()
        else if (index === 9)
            peopleController.cancelPending()
    }

    function isMovieDetail(item) {
        return item && item.pageKind === "movie"
    }

    function isTvDetail(item) {
        return item && item.pageKind === "tv"
    }

    function navigate(index) {
        if (!tokenController.hasToken || index < 0
                || index >= pageComponents.length
                || (index === currentIndex && contentStack.depth === 1))
            return
        cancelSectionTasks(currentIndex)
        if (isMovieDetail(contentStack.currentItem))
            movieController.cancelPending()
        else if (isTvDetail(contentStack.currentItem))
            tvController.cancelPending()
        currentIndex = index
        contentStack.replace(null, pageComponents[index], StackView.Immediate)
    }

    function openMediaDetail(kind, itemId) {
        if (kind !== "movie" && kind !== "tv")
            return
        if (contentStack.currentItem.mediaId === itemId
                && ((kind === "movie" && isMovieDetail(contentStack.currentItem))
                    || (kind === "tv" && isTvDetail(contentStack.currentItem))))
            return
        globalSearch.close()
        if (isMovieDetail(contentStack.currentItem))
            movieController.cancelPending()
        else if (isTvDetail(contentStack.currentItem))
            tvController.cancelPending()
        if (!isMovieDetail(contentStack.currentItem) && !isTvDetail(contentStack.currentItem))
            cancelSectionTasks(currentIndex)
        if (kind === "movie") {
            contentStack.push(movieDetailPage, { mediaId: itemId }, StackView.Immediate)
            movieController.loadMovie(itemId)
        } else if (kind === "tv") {
            contentStack.push(tvDetailPage, { mediaId: itemId }, StackView.Immediate)
            tvController.loadTv(itemId)
        }
    }

    function openActor(personId, name, kind) {
        window.openPerson(personId, name, kind, "actor")
    }

    function openPerson(personId, name, kind, role) {
        window.navigate(0)
        contentStack.currentItem.showPerson(personId, name, kind, role)
    }

    function openYearReview() {
        if (contentStack.currentItem && contentStack.currentItem.objectName === "yearReviewPage")
            return
        contentStack.push(yearReviewPage, {}, StackView.Immediate)
    }

    function openSeries(key) {
        window.navigate(8)
        franchisesController.openDetail(key)
    }

    function goBack() {
        if (globalSearch.visible) {
            globalSearch.close()
        } else if (contentStack.depth > 1) {
            if (isMovieDetail(contentStack.currentItem))
                movieController.cancelPending()
            else if (isTvDetail(contentStack.currentItem))
                tvController.cancelPending()
            contentStack.pop(StackView.Immediate)
            if (isMovieDetail(contentStack.currentItem))
                movieController.loadMovie(contentStack.currentItem.mediaId)
            else if (isTvDetail(contentStack.currentItem))
                tvController.loadTv(contentStack.currentItem.mediaId)
        }
    }

    Shortcut {
        sequence: "Ctrl+K"
        context: Qt.ApplicationShortcut
        enabled: tokenController.hasToken
        onActivated: {
            if (currentIndex === 0 && contentStack.depth === 1)
                contentStack.currentItem.focusSearch()
            else globalSearch.open()
        }
    }

    Shortcut { sequence: "Ctrl+1"; context: Qt.ApplicationShortcut; enabled: tokenController.hasToken; onActivated: window.navigate(0) }
    Shortcut { sequence: "Ctrl+2"; context: Qt.ApplicationShortcut; enabled: tokenController.hasToken; onActivated: window.navigate(1) }
    Shortcut { sequence: "Ctrl+3"; context: Qt.ApplicationShortcut; enabled: tokenController.hasToken; onActivated: window.navigate(2) }
    Shortcut { sequence: "Ctrl+4"; context: Qt.ApplicationShortcut; enabled: tokenController.hasToken; onActivated: window.navigate(3) }
    Shortcut { sequence: "Ctrl+5"; context: Qt.ApplicationShortcut; enabled: tokenController.hasToken; onActivated: window.navigate(4) }
    Shortcut { sequence: "Ctrl+6"; context: Qt.ApplicationShortcut; enabled: tokenController.hasToken; onActivated: window.navigate(6) }
    Shortcut { sequence: "Ctrl+7"; context: Qt.ApplicationShortcut; enabled: tokenController.hasToken; onActivated: window.navigate(7) }
    Shortcut { sequence: "Ctrl+8"; context: Qt.ApplicationShortcut; enabled: tokenController.hasToken; onActivated: window.navigate(8) }
    Shortcut { sequence: "Ctrl+9"; context: Qt.ApplicationShortcut; enabled: tokenController.hasToken; onActivated: window.navigate(9) }
    Shortcut { sequence: "Ctrl+,"; context: Qt.ApplicationShortcut; enabled: tokenController.hasToken; onActivated: window.navigate(5) }
    Shortcut {
        sequence: "Escape"
        context: Qt.ApplicationShortcut
        enabled: tokenController.hasToken && (!contentStack.currentItem
                 || contentStack.currentItem.filterPopupOpen !== true)
        onActivated: window.goBack()
    }

    OnboardingPage {
        objectName: "onboardingPage"
        anchors.fill: parent
        visible: !tokenController.hasToken
        controller: tokenController
    }

    Image {
        objectName: "windowBackground"
        anchors.fill: parent
        visible: Tokens.Theme.backed
        source: themeController.backgroundSource
        fillMode: Image.PreserveAspectCrop
        // Never asynchronous: a Python image provider on another thread can
        // wait for the interpreter while the interface waits for it.
        cache: false
        Rectangle {
            anchors.fill: parent
            color: Tokens.Theme.background
            opacity: Tokens.Theme.veil
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        visible: tokenController.hasToken

        Rectangle {
            id: sidebar
            objectName: "sidebar"
            Layout.preferredWidth: window.compactSidebar
                                   ? Tokens.Theme.sidebarCompact
                                   : Tokens.Theme.sidebarExpanded
            Layout.fillHeight: true
            color: Tokens.Theme.panelSidebar
            clip: true

            Rectangle {
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.right: parent.right
                width: 1
                color: Tokens.Theme.hoverSurface
            }

            ColumnLayout {
                anchors.fill: parent
                anchors.leftMargin: Tokens.Theme.spaceSm
                anchors.rightMargin: Tokens.Theme.spaceSm
                anchors.topMargin: Tokens.Theme.spaceLg
                anchors.bottomMargin: Tokens.Theme.spaceLg
                spacing: Tokens.Theme.spaceXs

                RowLayout {
                    Layout.fillWidth: !window.compactSidebar
                    Layout.alignment: Qt.AlignHCenter
                    Layout.preferredHeight: 54
                    Layout.bottomMargin: Tokens.Theme.spaceLg
                    spacing: Tokens.Theme.spaceSm

                    Image {
                        objectName: "sidebarLogo"
                        source: "../../resources/icons/izlek.svg"
                        sourceSize.width: 38
                        sourceSize.height: 38
                        Layout.preferredWidth: 38
                        Layout.preferredHeight: 38
                        Layout.alignment: Qt.AlignHCenter
                    }
                    Label {
                        visible: !window.compactSidebar
                        text: (i18n.revision, i18n.t("app.name"))
                        color: Tokens.Theme.textPrimary
                        font.pixelSize: Tokens.Theme.textBrand
                        font.weight: Tokens.Theme.weightDemiBold
                        Layout.fillWidth: true
                    }
                }

                NavItem {
                    objectName: "navHome"
                    Layout.fillWidth: !window.compactSidebar
                    Layout.preferredWidth: window.compactSidebar ? Tokens.Theme.navItemSize : -1
                    Layout.alignment: Qt.AlignHCenter
                    label: (i18n.revision, i18n.t("nav.home"))
                    iconSource: Qt.resolvedUrl("../../resources/icons/home.svg")
                    selected: window.currentIndex === 0
                    compact: window.compactSidebar
                    onActivated: window.navigate(0)
                }
                NavItem {
                    objectName: "navAwards"
                    visible: sidebarController.hidden.indexOf("awards") < 0
                    Layout.fillWidth: !window.compactSidebar
                    Layout.preferredWidth: window.compactSidebar ? Tokens.Theme.navItemSize : -1
                    Layout.alignment: Qt.AlignHCenter
                    label: (i18n.revision, i18n.t("nav.awards"))
                    iconSource: Qt.resolvedUrl("../../resources/icons/award.svg")
                    selected: window.currentIndex === 6
                    compact: window.compactSidebar
                    onActivated: window.navigate(6)
                }
                NavItem {
                    objectName: "navMovies"
                    visible: sidebarController.hidden.indexOf("movies") < 0
                    Layout.fillWidth: !window.compactSidebar
                    Layout.preferredWidth: window.compactSidebar ? Tokens.Theme.navItemSize : -1
                    Layout.alignment: Qt.AlignHCenter
                    label: (i18n.revision, i18n.t("nav.movies"))
                    iconSource: Qt.resolvedUrl("../../resources/icons/movie.svg")
                    selected: window.currentIndex === 1
                    compact: window.compactSidebar
                    onActivated: window.navigate(1)
                }
                NavItem {
                    objectName: "navShows"
                    visible: sidebarController.hidden.indexOf("shows") < 0
                    Layout.fillWidth: !window.compactSidebar
                    Layout.preferredWidth: window.compactSidebar ? Tokens.Theme.navItemSize : -1
                    Layout.alignment: Qt.AlignHCenter
                    label: (i18n.revision, i18n.t("nav.shows"))
                    iconSource: Qt.resolvedUrl("../../resources/icons/tv.svg")
                    selected: window.currentIndex === 2
                    compact: window.compactSidebar
                    onActivated: window.navigate(2)
                }
                NavItem {
                    objectName: "navUpcoming"
                    visible: sidebarController.hidden.indexOf("upcoming") < 0
                    Layout.fillWidth: !window.compactSidebar
                    Layout.preferredWidth: window.compactSidebar ? Tokens.Theme.navItemSize : -1
                    Layout.alignment: Qt.AlignHCenter
                    label: (i18n.revision, i18n.t("nav.upcoming"))
                    iconSource: Qt.resolvedUrl("../../resources/icons/calendar.svg")
                    selected: window.currentIndex === 7
                    compact: window.compactSidebar
                    onActivated: window.navigate(7)
                }
                NavItem {
                    objectName: "navSeries"
                    visible: sidebarController.hidden.indexOf("series") < 0
                    Layout.fillWidth: !window.compactSidebar
                    Layout.preferredWidth: window.compactSidebar ? Tokens.Theme.navItemSize : -1
                    Layout.alignment: Qt.AlignHCenter
                    label: (i18n.revision, i18n.t("nav.series"))
                    iconSource: Qt.resolvedUrl("../../resources/icons/series.svg")
                    selected: window.currentIndex === 8
                    compact: window.compactSidebar
                    onActivated: window.navigate(8)
                }
                NavItem {
                    objectName: "navLists"
                    visible: sidebarController.hidden.indexOf("lists") < 0
                    Layout.fillWidth: !window.compactSidebar
                    Layout.preferredWidth: window.compactSidebar ? Tokens.Theme.navItemSize : -1
                    Layout.alignment: Qt.AlignHCenter
                    label: (i18n.revision, i18n.t("nav.lists"))
                    iconSource: Qt.resolvedUrl("../../resources/icons/list.svg")
                    selected: window.currentIndex === 3
                    compact: window.compactSidebar
                    onActivated: window.navigate(3)
                }
                NavItem {
                    objectName: "navPeople"
                    visible: sidebarController.hidden.indexOf("people") < 0
                    Layout.fillWidth: !window.compactSidebar
                    Layout.preferredWidth: window.compactSidebar ? Tokens.Theme.navItemSize : -1
                    Layout.alignment: Qt.AlignHCenter
                    label: (i18n.revision, i18n.t("nav.people"))
                    iconSource: Qt.resolvedUrl("../../resources/icons/people.svg")
                    selected: window.currentIndex === 9
                    compact: window.compactSidebar
                    onActivated: window.navigate(9)
                }
                NavItem {
                    objectName: "navStatistics"
                    visible: sidebarController.hidden.indexOf("statistics") < 0
                    Layout.fillWidth: !window.compactSidebar
                    Layout.preferredWidth: window.compactSidebar ? Tokens.Theme.navItemSize : -1
                    Layout.alignment: Qt.AlignHCenter
                    label: (i18n.revision, i18n.t("nav.statistics"))
                    iconSource: Qt.resolvedUrl("../../resources/icons/statistics.svg")
                    selected: window.currentIndex === 4
                    compact: window.compactSidebar
                    onActivated: window.navigate(4)
                }

                Item { Layout.fillHeight: true }

                NavItem {
                    objectName: "navSettings"
                    Layout.fillWidth: !window.compactSidebar
                    Layout.preferredWidth: window.compactSidebar ? Tokens.Theme.navItemSize : -1
                    Layout.alignment: Qt.AlignHCenter
                    label: (i18n.revision, i18n.t("nav.settings"))
                    iconSource: Qt.resolvedUrl("../../resources/icons/settings.svg")
                    selected: window.currentIndex === 5
                    compact: window.compactSidebar
                    onActivated: window.navigate(5)
                }
                NavItem {
                    objectName: "sidebarToggle"
                    Layout.fillWidth: !window.compactSidebar
                    Layout.preferredWidth: window.compactSidebar ? Tokens.Theme.navItemSize : -1
                    Layout.alignment: Qt.AlignHCenter
                    label: (i18n.revision, i18n.t(window.compactSidebar ? "nav.expand" : "nav.collapse"))
                    iconSource: Qt.resolvedUrl("../../resources/icons/menu.svg")
                    selected: false
                    compact: window.compactSidebar
                    onActivated: sidebarController.toggle()
                }
            }
        }

        StackView {
            id: contentStack
            objectName: "contentStack"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            initialItem: discoverPage
        }
    }

    Component {
        id: homePage
        HomePage {
            statisticsModelController: statisticsController
            yearModelController: yearReviewController
            onYearReviewRequested: window.openYearReview()
        }
    }
    Component {
        id: yearReviewPage
        YearReviewPage {
            objectName: "yearReviewPage"
            controller: yearReviewController
            onBackRequested: window.goBack()
        }
    }
    Component {
        id: moviesPage
        MoviesPage {
            controller: movieLibraryController
            onMovieSelected: function(itemId) {
                window.openMediaDetail("movie", itemId)
            }
        }
    }
    Component {
        id: showsPage
        ShowsPage {
            controller: tvLibraryController
            continueModelController: continueController
            onTvSelected: function(itemId) {
                window.openMediaDetail("tv", itemId)
            }
        }
    }
    Component {
        id: listsPage
        ListsPage {
            controller: customListsController
            onMediaSelected: function(kind, itemId) {
                window.openMediaDetail(kind, itemId)
            }
        }
    }
    Component {
        id: discoverPage
        DiscoverPage {
            controller: discoverController
            searchModelController: searchController
            onSearchRequested: globalSearch.open()
            onMediaSelected: function(kind, itemId) {
                window.openMediaDetail(kind, itemId)
            }
        }
    }
    Component {
        id: peoplePage
        PeoplePage {
            controller: peopleController
            onMediaSelected: function(kind, itemId) {
                window.openMediaDetail(kind, itemId)
            }
            onPersonSelected: function(personId, name, role) {
                window.openPerson(personId, name, "movie", role)
            }
        }
    }
    Component {
        id: awardsPage
        AwardsPage {
            controller: awardsController
            onMediaSelected: function(kind, itemId) {
                window.openMediaDetail(kind, itemId)
            }
            onSettingsRequested: window.navigate(5)
        }
    }
    Component {
        id: upcomingPage
        UpcomingPage {
            controller: upcomingController
            onTvSelected: function(itemId) {
                window.openMediaDetail("tv", itemId)
            }
        }
    }
    Component {
        id: seriesPage
        SeriesPage {
            controller: franchisesController
            onMediaSelected: function(kind, itemId) {
                window.openMediaDetail(kind, itemId)
            }
        }
    }
    Component {
        id: settingsPage
        SettingsPage {
            controller: tokenController
            transferModelController: transferController
            metadataModelController: metadataSettingsController
            awardsModelController: awardsController
            backupModelController: backupController
            serverModelController: syncController
        }
    }
    Component {
        id: detailPage
        MediaDetailPage {
            controller: searchController
            onBackRequested: window.goBack()
        }
    }
    Component {
        id: movieDetailPage
        MovieDetailPage {
            controller: movieController
            onActorSelected: function(personId, name) { window.openActor(personId, name, "movie") }
            onSeriesSelected: function(key) { window.openSeries(key) }
            onDirectorSelected: function(personId, name) { window.openPerson(personId, name, "movie", "director") }
            onBackRequested: window.goBack()
            onMovieSelected: function(itemId) {
                window.openMediaDetail("movie", itemId)
            }
        }
    }
    Component {
        id: tvDetailPage
        TvDetailPage {
            controller: tvController
            onActorSelected: function(personId, name) { window.openActor(personId, name, "tv") }
            onBackRequested: window.goBack()
            onTvSelected: function(itemId) { window.openMediaDetail("tv", itemId) }
        }
    }

    GlobalSearch {
        id: globalSearch
        objectName: "globalSearch"
        controller: searchController
        onResultActivated: function(kind, itemId) {
            window.openMediaDetail(kind, itemId)
        }
    }

    Toast {
        id: tokenToast
        parent: Overlay.overlay
    }
    Connections {
        target: tokenController
        function onTokenSaved() {
            Qt.callLater(function() {
                if (window.currentIndex === 0
                        && contentStack.currentItem.pageTitle === "Ana Sayfa")
                    contentStack.currentItem.applyFilters()
            })
        }
        function onHasTokenChanged() {
            if (tokenController.hasToken)
                tokenToast.show(tokenController.feedback, tokenController.feedbackKind)
        }
    }
}
