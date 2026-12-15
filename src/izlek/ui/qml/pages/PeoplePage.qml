import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Tokens

// Actors and directors the user follows: what is new, what is still unwatched,
// and people who keep showing up in what the user has watched.
Rectangle {
    id: page
    objectName: "peoplePage"
    property string pageTitle: (i18n.revision, i18n.t("nav.people"))
    property var controller
    property int tab: 0
    readonly property bool hasDetail: controller.detailId > 0
    readonly property var detail: controller.detail
    readonly property var filterKeys: ["all", "unwatched", "upcoming"]
    signal mediaSelected(string kind, int tmdbId)
    signal personSelected(int personId, string name, string role)
    color: Tokens.Theme.background

    Component.onCompleted: controller.refresh()
    onVisibleChanged: if (visible) controller.reload()

    function openDetail(personId) {
        controller.openDetail(personId)
        detailView.contentY = 0
    }

    component ProgressLine: Rectangle {
        property real value: 0
        implicitHeight: 6
        radius: 3
        color: Tokens.Theme.border
        Rectangle {
            width: parent.width * Math.max(0, Math.min(1, parent.value))
            height: parent.height
            radius: parent.radius
            color: Tokens.Theme.accent
        }
    }

    component PosterThumb: Rectangle {
        property string source: ""
        implicitWidth: 44
        implicitHeight: 66
        radius: Tokens.Theme.radiusSm
        color: Tokens.Theme.skeleton
        clip: true
        Image {
            anchors.fill: parent
            source: parent.source
            visible: parent.source.length > 0
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
        }
    }

    component Avatar: Rectangle {
        property string source: ""
        property string name: ""
        property int size: 56
        implicitWidth: size
        implicitHeight: size
        radius: size / 2
        color: Tokens.Theme.accentSurface
        clip: true
        Label {
            anchors.centerIn: parent
            visible: photo.status !== Image.Ready
            text: parent.name.split(" ").filter(function(part) { return part.length > 0 })
                  .slice(0, 2).map(function(part) { return part[0] }).join("")
            color: Tokens.Theme.accent
            font.weight: Tokens.Theme.weightDemiBold
        }
        Image {
            id: photo
            anchors.fill: parent
            source: parent.source
            visible: status === Image.Ready
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
        }
    }

    component PersonCard: Button {
        id: card
        property var item: ({})
        implicitWidth: 300
        implicitHeight: cardColumn.implicitHeight + 2 * Tokens.Theme.spaceMd
        padding: Tokens.Theme.spaceMd
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: item.name + ", " + item.roleLabel + ", " + item.progressText + ", " + item.line
        onClicked: page.openDetail(item.id)
        background: Rectangle {
            radius: Tokens.Theme.radiusMd
            color: card.hovered ? Tokens.Theme.hoverSurface : Tokens.Theme.surfaceElevated
            border.width: card.activeFocus ? 2 : 1
            border.color: card.activeFocus ? Tokens.Theme.accent : Tokens.Theme.border
        }
        contentItem: ColumnLayout {
            id: cardColumn
            spacing: Tokens.Theme.spaceSm
            RowLayout {
                Layout.fillWidth: true
                spacing: Tokens.Theme.spaceMd
                Avatar {
                    source: card.item.profile || ""
                    name: card.item.name || ""
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Label {
                        Layout.fillWidth: true
                        text: card.item.name || ""
                        color: Tokens.Theme.textPrimary
                        font.weight: Tokens.Theme.weightDemiBold
                        elide: Text.ElideRight
                    }
                    Label {
                        text: card.item.roleLabel || ""
                        color: Tokens.Theme.textMuted
                        font.pixelSize: Tokens.Theme.textSmall
                    }
                }
            }
            ProgressLine {
                Layout.fillWidth: true
                value: card.item.progress || 0
            }
            Label {
                text: card.item.progressText || ""
                color: Tokens.Theme.textSecondary
                font.pixelSize: Tokens.Theme.textSmall
            }
            Label {
                objectName: "personLine"
                Layout.fillWidth: true
                text: card.item.line || ""
                color: card.item.lineKind === "new" ? Tokens.Theme.accent : Tokens.Theme.textSecondary
                font.pixelSize: Tokens.Theme.textSmall
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }
        }
    }

    component FollowButton: IzlekButton {
        property int personId: 0
        property string personName: ""
        property string role: "actor"
        property string profilePath: ""
        readonly property bool following: (page.controller.followedIds || []).indexOf(personId) >= 0
        text: following ? "✓ " + (i18n.revision, i18n.t("people.following"))
                        : (i18n.revision, i18n.t("people.follow"))
        variant: following ? "secondary" : "primary"
        enabled: !page.controller.busy
        Accessible.name: following ? i18n.tf("people.unfollow_a11y", personName)
                                   : i18n.tf("people.follow_a11y", personName)
        onClicked: following ? page.controller.unfollow(personId)
                             : page.controller.follow(personId, personName, role, profilePath)
    }

    // Overview ---------------------------------------------------------------

    ScrollView {
        id: overviewView
        objectName: "peopleOverview"
        anchors.fill: parent
        visible: !page.hasDetail
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            width: overviewView.availableWidth
            spacing: Tokens.Theme.spaceMd

            ColumnLayout {
                Layout.fillWidth: true
                Layout.margins: Tokens.Theme.spaceXl
                Layout.bottomMargin: 0
                spacing: Tokens.Theme.spaceXs
                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        Layout.fillWidth: true
                        text: (i18n.revision, i18n.t("people.title"))
                        color: Tokens.Theme.textPrimary
                        font.pixelSize: Tokens.Theme.textHeading
                        font.weight: Tokens.Theme.weightDemiBold
                    }
                    BusyIndicator {
                        visible: page.controller.refreshing || page.controller.busy
                        running: visible
                        implicitWidth: 28
                        implicitHeight: 28
                    }
                    IzlekButton {
                        objectName: "peopleRefresh"
                        text: (i18n.revision, i18n.t("common.refresh"))
                        variant: "secondary"
                        enabled: !page.controller.busy
                        onClicked: page.controller.refreshRemote()
                    }
                }
                Label {
                    Layout.fillWidth: true
                    text: (i18n.revision, i18n.t("people.subtitle"))
                    color: Tokens.Theme.textSecondary
                    wrapMode: Text.WordWrap
                }
                Label {
                    objectName: "peopleStatus"
                    Layout.fillWidth: true
                    visible: text.length > 0
                    text: page.controller.error.length > 0 ? page.controller.error
                          : page.controller.refreshing
                            ? (i18n.revision, i18n.t("people.refreshing")) : ""
                    color: page.controller.error.length > 0
                           ? Tokens.Theme.danger : Tokens.Theme.textMuted
                    font.pixelSize: Tokens.Theme.textSmall
                    wrapMode: Text.WordWrap
                }
            }

            SegmentedControl {
                objectName: "peopleTabs"
                Layout.leftMargin: Tokens.Theme.spaceXl
                options: [(i18n.revision, i18n.t("people.tab.following"))
                              + " · " + page.controller.followed.length,
                          (i18n.revision, i18n.t("people.tab.suggested"))
                              + " · " + page.controller.suggestions.length]
                currentIndex: page.tab
                onSelected: function(index) { page.tab = index }
            }

            // News from followed people -------------------------------------

            SectionHeader {
                objectName: "peopleNewsTitle"
                visible: page.tab === 0 && page.controller.news.length > 0
                Layout.fillWidth: true
                Layout.leftMargin: Tokens.Theme.spaceXl
                Layout.rightMargin: Tokens.Theme.spaceXl
                title: (i18n.revision, i18n.t("people.news_title"))
            }
            ListView {
                id: newsStrip
                objectName: "peopleNews"
                visible: page.tab === 0 && page.controller.news.length > 0
                Layout.fillWidth: true
                Layout.leftMargin: Tokens.Theme.spaceXl
                Layout.rightMargin: Tokens.Theme.spaceXl
                Layout.preferredHeight: 132
                orientation: ListView.Horizontal
                spacing: Tokens.Theme.spaceSm
                clip: true
                model: page.controller.news
                ScrollBar.horizontal: ScrollBar {}
                delegate: Rectangle {
                    id: newsCard
                    required property var modelData
                    objectName: "peopleNewsCard"
                    width: 320
                    height: newsStrip.height - 12
                    radius: Tokens.Theme.radiusMd
                    color: Tokens.Theme.surfaceElevated
                    border.color: Tokens.Theme.border
                    RowLayout {
                        anchors.fill: parent
                        anchors.margins: Tokens.Theme.spaceSm
                        spacing: Tokens.Theme.spaceSm
                        PosterThumb {
                            source: newsCard.modelData.poster
                            implicitWidth: 64
                            implicitHeight: 96
                            TapHandler {
                                cursorShape: Qt.PointingHandCursor
                                onTapped: page.mediaSelected(newsCard.modelData.kind,
                                                             newsCard.modelData.tmdbId)
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Label {
                                Layout.fillWidth: true
                                text: newsCard.modelData.title
                                color: Tokens.Theme.textPrimary
                                font.weight: Tokens.Theme.weightDemiBold
                                elide: Text.ElideRight
                            }
                            Label {
                                Layout.fillWidth: true
                                text: newsCard.modelData.kindLabel + " · " + newsCard.modelData.when
                                color: newsCard.modelData.upcoming ? Tokens.Theme.accent
                                                                   : Tokens.Theme.textSecondary
                                font.pixelSize: Tokens.Theme.textSmall
                                elide: Text.ElideRight
                            }
                            Label {
                                Layout.fillWidth: true
                                text: newsCard.modelData.people
                                color: Tokens.Theme.textMuted
                                font.pixelSize: Tokens.Theme.textSmall
                                elide: Text.ElideRight
                            }
                            Item { Layout.fillHeight: true }
                            IzlekButton {
                                objectName: "peopleNewsAdd"
                                text: (i18n.revision, i18n.t("people.add"))
                                variant: "secondary"
                                enabled: !page.controller.busy
                                onClicked: page.controller.addToWatchlist(
                                    newsCard.modelData.kind, newsCard.modelData.tmdbId)
                            }
                        }
                    }
                }
            }

            EmptyState {
                objectName: "peopleEmpty"
                visible: page.tab === 0 && page.controller.followed.length === 0
                         && !page.controller.busy
                Layout.fillWidth: true
                title: (i18n.revision, i18n.t("people.empty_title"))
                description: (i18n.revision, i18n.t("people.empty_body"))
            }

            Flow {
                objectName: "peopleGrid"
                visible: page.tab === 0
                Layout.fillWidth: true
                Layout.leftMargin: Tokens.Theme.spaceXl
                Layout.rightMargin: Tokens.Theme.spaceXl
                Layout.bottomMargin: Tokens.Theme.spaceXl
                spacing: Tokens.Theme.gridGap
                Repeater {
                    model: page.controller.followed
                    delegate: PersonCard {
                        required property var modelData
                        item: modelData
                    }
                }
            }

            // Suggestions ----------------------------------------------------

            Label {
                visible: page.tab === 1
                Layout.fillWidth: true
                Layout.leftMargin: Tokens.Theme.spaceXl
                Layout.rightMargin: Tokens.Theme.spaceXl
                text: page.controller.suggestions.length > 0
                      ? (i18n.revision, i18n.t("people.suggest_hint"))
                      : (i18n.revision, i18n.t("people.empty_suggested"))
                color: Tokens.Theme.textMuted
                font.pixelSize: Tokens.Theme.textSmall
                wrapMode: Text.WordWrap
            }

            Flow {
                objectName: "suggestionGrid"
                visible: page.tab === 1
                Layout.fillWidth: true
                Layout.leftMargin: Tokens.Theme.spaceXl
                Layout.rightMargin: Tokens.Theme.spaceXl
                Layout.bottomMargin: Tokens.Theme.spaceXl
                spacing: Tokens.Theme.gridGap
                Repeater {
                    model: page.controller.suggestions
                    delegate: Rectangle {
                        id: suggestion
                        required property var modelData
                        objectName: "suggestionCard"
                        width: 300
                        height: suggestionColumn.implicitHeight + 2 * Tokens.Theme.spaceMd
                        radius: Tokens.Theme.radiusMd
                        color: Tokens.Theme.surfaceElevated
                        border.color: Tokens.Theme.border
                        ColumnLayout {
                            id: suggestionColumn
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.margins: Tokens.Theme.spaceMd
                            spacing: Tokens.Theme.spaceSm
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: Tokens.Theme.spaceMd
                                Avatar {
                                    source: suggestion.modelData.profile
                                    name: suggestion.modelData.name
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Label {
                                        Layout.fillWidth: true
                                        text: suggestion.modelData.name
                                        color: Tokens.Theme.textPrimary
                                        font.weight: Tokens.Theme.weightDemiBold
                                        elide: Text.ElideRight
                                        TapHandler {
                                            cursorShape: Qt.PointingHandCursor
                                            onTapped: page.personSelected(
                                                suggestion.modelData.id, suggestion.modelData.name,
                                                suggestion.modelData.role)
                                        }
                                    }
                                    Label {
                                        text: suggestion.modelData.roleLabel
                                        color: Tokens.Theme.textMuted
                                        font.pixelSize: Tokens.Theme.textSmall
                                    }
                                }
                            }
                            Label {
                                Layout.fillWidth: true
                                text: suggestion.modelData.reason
                                color: Tokens.Theme.textSecondary
                                font.pixelSize: Tokens.Theme.textSmall
                                wrapMode: Text.WordWrap
                                maximumLineCount: 3
                                elide: Text.ElideRight
                            }
                            FollowButton {
                                objectName: "suggestionFollow"
                                personId: suggestion.modelData.id
                                personName: suggestion.modelData.name
                                role: suggestion.modelData.role
                                profilePath: suggestion.modelData.profilePath
                            }
                        }
                    }
                }
            }
        }
    }

    // Person detail ----------------------------------------------------------

    ListView {
        id: detailView
        objectName: "peopleDetail"
        anchors.fill: parent
        visible: page.hasDetail
        clip: true
        model: page.hasDetail ? (page.detail.rows || []) : []
        spacing: Tokens.Theme.spaceXs
        bottomMargin: Tokens.Theme.spaceXl
        ScrollBar.vertical: ScrollBar {}

        header: ColumnLayout {
            width: detailView.width
            spacing: Tokens.Theme.spaceSm
            IzlekButton {
                objectName: "peopleBack"
                Layout.leftMargin: Tokens.Theme.spaceXl
                Layout.topMargin: Tokens.Theme.spaceLg
                text: (i18n.revision, i18n.t("common.back"))
                variant: "secondary"
                onClicked: page.controller.closeDetail()
            }
            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: Tokens.Theme.spaceXl
                Layout.rightMargin: Tokens.Theme.spaceXl
                spacing: Tokens.Theme.spaceMd
                Avatar {
                    size: 84
                    source: page.detail.profile || ""
                    name: page.detail.name || ""
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Label {
                        objectName: "peopleDetailName"
                        Layout.fillWidth: true
                        text: page.detail.name || ""
                        color: Tokens.Theme.textPrimary
                        font.pixelSize: Tokens.Theme.textHeading
                        font.weight: Tokens.Theme.weightDemiBold
                        wrapMode: Text.WordWrap
                    }
                    Label {
                        text: (page.detail.roleLabel || "") + " · " + (page.detail.progressText || "")
                        color: Tokens.Theme.textSecondary
                    }
                }
                FollowButton {
                    objectName: "peopleDetailFollow"
                    personId: page.detail.id || 0
                    personName: page.detail.name || ""
                    role: page.detail.role || "actor"
                    profilePath: page.detail.profilePath || ""
                }
            }
            ProgressLine {
                Layout.fillWidth: true
                Layout.leftMargin: Tokens.Theme.spaceXl
                Layout.rightMargin: Tokens.Theme.spaceXl
                value: page.detail.progress || 0
            }
            SegmentedControl {
                objectName: "peopleFilters"
                Layout.leftMargin: Tokens.Theme.spaceXl
                options: page.filterKeys.map(function(key) {
                    return (i18n.revision, i18n.t("people.filter." + key))
                        + " · " + ((page.detail.counts || {})[key] || 0)
                })
                currentIndex: page.filterKeys.indexOf(page.controller.detailFilter)
                onSelected: function(index) {
                    page.controller.setDetailFilter(page.filterKeys[index])
                }
            }
            Label {
                visible: page.controller.error.length > 0
                Layout.leftMargin: Tokens.Theme.spaceXl
                text: page.controller.error
                color: Tokens.Theme.danger
            }
            Label {
                objectName: "peopleDetailEmpty"
                visible: (page.detail.rows || []).length === 0
                Layout.leftMargin: Tokens.Theme.spaceXl
                text: page.detail.synced === false ? (i18n.revision, i18n.t("people.line.loading"))
                                                   : (i18n.revision, i18n.t("people.empty_filter"))
                color: Tokens.Theme.textMuted
            }
            Item { implicitHeight: Tokens.Theme.spaceXs }
        }

        delegate: Item {
            id: rowItem
            required property var modelData
            width: detailView.width
            implicitHeight: row.implicitHeight

            Rectangle {
                id: row
                readonly property var modelData: rowItem.modelData
                objectName: "peopleRow"
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.leftMargin: Tokens.Theme.spaceXl
                anchors.rightMargin: Tokens.Theme.spaceXl
                height: implicitHeight
                implicitHeight: rowLayout.implicitHeight + 2 * Tokens.Theme.spaceSm
                radius: Tokens.Theme.radiusMd
                color: Tokens.Theme.surfaceElevated
                border.color: Tokens.Theme.border
                opacity: modelData.upcoming ? 0.8 : 1

                RowLayout {
                    id: rowLayout
                    anchors.fill: parent
                    anchors.margins: Tokens.Theme.spaceSm
                    spacing: Tokens.Theme.spaceMd
                    PosterThumb { source: row.modelData.poster }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        TapHandler {
                            cursorShape: Qt.PointingHandCursor
                            onTapped: page.mediaSelected(row.modelData.kind, row.modelData.tmdbId)
                        }
                        Label {
                            Layout.fillWidth: true
                            text: row.modelData.title
                            color: Tokens.Theme.textPrimary
                            font.weight: Tokens.Theme.weightMedium
                            elide: Text.ElideRight
                        }
                        Label {
                            Layout.fillWidth: true
                            text: row.modelData.kindLabel + (row.modelData.meta ? " · " + row.modelData.meta : "")
                            color: row.modelData.upcoming ? Tokens.Theme.accent : Tokens.Theme.textSecondary
                            font.pixelSize: Tokens.Theme.textSmall
                            elide: Text.ElideRight
                        }
                    }
                    Label {
                        visible: row.modelData.saved && !row.modelData.watched
                        text: (i18n.revision, i18n.t("people.added"))
                        color: Tokens.Theme.textMuted
                        font.pixelSize: Tokens.Theme.textSmall
                    }
                    IzlekButton {
                        objectName: "peopleRowAdd"
                        visible: row.modelData.canAdd
                        enabled: !page.controller.busy
                        text: (i18n.revision, i18n.t("people.add"))
                        variant: "ghost"
                        onClicked: page.controller.addToWatchlist(row.modelData.kind, row.modelData.tmdbId)
                    }
                    IzlekButton {
                        objectName: "peopleRowWatched"
                        visible: row.modelData.canCheck
                        enabled: !page.controller.busy
                        text: row.modelData.watched
                              ? "✓ " + (i18n.revision, i18n.t("people.marked"))
                              : (i18n.revision, i18n.t("people.mark"))
                        variant: row.modelData.watched ? "primary" : "secondary"
                        Accessible.name: row.modelData.watched
                                         ? i18n.tf("people.unmark_a11y", row.modelData.title)
                                         : i18n.tf("people.mark_a11y", row.modelData.title)
                        onClicked: page.controller.setWatched(
                            row.modelData.kind, row.modelData.tmdbId, !row.modelData.watched)
                    }
                }
            }
        }
    }
}
