import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components" as Components
import "../theme" as Tokens

// Award-winning films and series, to help pick something to watch.
Rectangle {
    id: page
    property string pageTitle: (i18n.revision, i18n.t("page.awards"))
    property var controller
    property string notice: ""
    readonly property bool filterPopupOpen: awardPicker.popupOpen
        || categorySelector.popup.visible || kindSelector.popup.visible
        || resultSelector.popup.visible
    readonly property var detail: controller.detail
    readonly property bool hasDetail: !!detail.id
    signal mediaSelected(string kind, int tmdbId)
    signal settingsRequested()
    color: Tokens.Theme.page

    Component.onCompleted: controller.refresh()
    onVisibleChanged: if (visible) controller.refresh()

    Connections {
        target: page.controller
        function onMediaRequested(kind, tmdbId) { page.mediaSelected(kind, tmdbId) }
        function onAddRequested(summary) {
            quickLibraryController.add(summary)
            page.notice = (i18n.revision, i18n.t("awards.added"))
            noticeTimer.restart()
        }
        function onDetailChanged() {
            if (page.hasDetail)
                Qt.callLater(function() { results.contentY = Math.max(0, detailPanel.y - Tokens.Theme.spaceSm) })
        }
    }
    Timer {
        id: noticeTimer
        interval: 3000
        onTriggered: page.notice = ""
    }

    component SectionLabel: Label {
        color: Tokens.Theme.textSecondary
    }

    component Panel: Rectangle {
        color: Tokens.Theme.panelElevated
        radius: Tokens.Theme.radiusMd
        border.width: Tokens.Theme.lineWidth
        border.color: Tokens.Theme.border
    }

    component Fact: ColumnLayout {
        property string key: ""
        property string value: ""
        spacing: 2
        Label {
            text: parent.key
            color: Tokens.Theme.textMuted
            font.pixelSize: Tokens.Theme.textSmall
        }
        Label {
            Layout.fillWidth: true
            text: parent.value
            color: Tokens.Theme.textPrimary
            wrapMode: Text.WordWrap
        }
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: Tokens.Theme.spaceLg
        spacing: Tokens.Theme.spaceLg

        Rectangle {
            objectName: "awardsFilters"
            Layout.preferredWidth: page.width >= 1060 ? 250 : 218
            Layout.fillHeight: true
            color: Tokens.Theme.panel
            radius: Tokens.Theme.radiusLg
            border.width: Tokens.Theme.lineWidth
            border.color: Tokens.Theme.border
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: Tokens.Theme.spaceMd
                spacing: Tokens.Theme.spaceSm
                Label {
                    text: (i18n.revision, i18n.t("discover.filters"))
                    color: Tokens.Theme.textPrimary
                    font.pixelSize: Tokens.Theme.textEmpty
                    font.weight: Tokens.Theme.weightDemiBold
                }
                SectionLabel { text: (i18n.revision, i18n.t("awards.award")) }
                Components.AwardPicker {
                    id: awardPicker
                    objectName: "awardPicker"
                    Layout.fillWidth: true
                    groups: page.controller.awardGroups
                    currentId: page.controller.awardId
                    currentLabel: page.controller.awardLabel
                    allLabel: (i18n.revision, i18n.t("awards.all_awards"))
                    searchPlaceholder: (i18n.revision, i18n.t("awards.search_award"))
                    onPicked: function(awardId) { page.controller.setAward(awardId) }
                }
                SectionLabel { text: (i18n.revision, i18n.t("awards.category")) }
                FilterComboBox {
                    id: categorySelector
                    objectName: "awardsCategory"
                    Layout.fillWidth: true
                    model: page.controller.categories
                    textRole: "label"
                    valueRole: "value"
                    currentIndex: page.controller.categoryIndex
                    onActivated: function(index) { page.controller.setCategoryIndex(index) }
                }
                Label {
                    Layout.fillWidth: true
                    text: page.controller.categoryNote
                    color: Tokens.Theme.textMuted
                    font.pixelSize: Tokens.Theme.textSmall
                    wrapMode: Text.WordWrap
                }
                SectionLabel { text: (i18n.revision, i18n.t("awards.kind_label")) }
                FilterComboBox {
                    id: kindSelector
                    objectName: "awardsKind"
                    Layout.fillWidth: true
                    model: page.controller.kindOptions
                    textRole: "label"
                    valueRole: "value"
                    currentIndex: page.controller.kindIndex
                    onActivated: function(index) { page.controller.setKindIndex(index) }
                }
                SectionLabel { text: (i18n.revision, i18n.t("awards.result_label")) }
                FilterComboBox {
                    id: resultSelector
                    objectName: "awardsResult"
                    Layout.fillWidth: true
                    model: [
                        { label: (i18n.revision, i18n.t("awards.results_winners")) },
                        { label: (i18n.revision, i18n.t("awards.results_all")) }
                    ]
                    textRole: "label"
                    currentIndex: page.controller.resultIndex
                    onActivated: function(index) { page.controller.setResultIndex(index) }
                }
                CheckBox {
                    id: hideWatched
                    objectName: "awardsHideWatched"
                    Layout.fillWidth: true
                    text: (i18n.revision, i18n.t("awards.hide_watched"))
                    checked: page.controller.hideWatched
                    onToggled: page.controller.setHideWatched(checked)
                    contentItem: Label {
                        leftPadding: hideWatched.indicator.width + hideWatched.spacing
                        text: hideWatched.text
                        color: Tokens.Theme.textPrimary
                        verticalAlignment: Text.AlignVCenter
                        wrapMode: Text.WordWrap
                    }
                }
                Item { Layout.fillHeight: true }
                Label {
                    objectName: "awardsSampleNote"
                    Layout.fillWidth: true
                    visible: page.controller.sample || !page.controller.hasRecords
                    text: (i18n.revision, i18n.t("awards.sample_note"))
                    color: Tokens.Theme.textMuted
                    font.pixelSize: Tokens.Theme.textSmall
                    wrapMode: Text.WordWrap
                }
                IzlekButton {
                    objectName: "awardsGoSettings"
                    Layout.fillWidth: true
                    visible: page.controller.sample || !page.controller.hasRecords
                    text: (i18n.revision, i18n.t("awards.go_settings"))
                    variant: "secondary"
                    onClicked: page.settingsRequested()
                }
                Label {
                    Layout.fillWidth: true
                    text: (i18n.revision, i18n.t("awards.source"))
                    color: Tokens.Theme.textMuted
                    font.pixelSize: Tokens.Theme.textSmall
                }
                IzlekButton {
                    objectName: "clearAwardsFilters"
                    Layout.fillWidth: true
                    text: (i18n.revision, i18n.t("common.clear"))
                    variant: "secondary"
                    onClicked: {
                        searchInput.text = ""
                        page.controller.clear()
                    }
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: Tokens.Theme.panel
            radius: Tokens.Theme.radiusLg
            border.width: Tokens.Theme.lineWidth
            border.color: Tokens.Theme.border

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: Tokens.Theme.spaceMd
                spacing: Tokens.Theme.spaceMd

                RowLayout {
                    Layout.fillWidth: true
                    spacing: Tokens.Theme.spaceSm
                    Label {
                        Layout.fillWidth: true
                        text: (i18n.revision, i18n.t("page.awards"))
                        color: Tokens.Theme.textPrimary
                        font.pixelSize: Tokens.Theme.textHeading
                        font.weight: Tokens.Theme.weightDemiBold
                        elide: Text.ElideRight
                    }
                    Label {
                        objectName: "awardsCount"
                        text: (i18n.revision, i18n.t("awards.count")).replace("{count}", page.controller.totalCount)
                        color: Tokens.Theme.textMuted
                    }
                    IzlekButton {
                        objectName: "awardsSuggest"
                        text: (i18n.revision, i18n.t(page.controller.picks.length > 0
                                                       ? "awards.suggest_again" : "awards.suggest"))
                        variant: "secondary"
                        enabled: page.controller.totalCount > 0
                        onClicked: page.controller.suggest()
                    }
                }

                GridLayout {
                    Layout.fillWidth: true
                    columns: width >= 650 ? 2 : 1
                    SegmentedControl {
                        objectName: "awardsMediaTabs"
                        options: [(i18n.revision, i18n.t("nav.movies")), (i18n.revision, i18n.t("nav.shows"))]
                        currentIndex: page.controller.mediaKind === "tv" ? 1 : 0
                        onSelected: function(index) { page.controller.setMediaKind(index === 1 ? "tv" : "movie") }
                    }
                    Components.SearchField {
                        id: searchInput
                        objectName: "awardsSearch"
                        Layout.fillWidth: true
                        placeholderText: (i18n.revision, i18n.t("awards.search"))
                        onTextChanged: searchDebounce.restart()
                    }
                }
                Timer {
                    id: searchDebounce
                    interval: 200
                    onTriggered: page.controller.setSearchText(searchInput.text)
                }

                Label {
                    Layout.fillWidth: true
                    visible: text !== ""
                    text: page.controller.error || page.notice
                          || (page.controller.resolving ? (i18n.revision, i18n.t("awards.resolving")) : "")
                    color: page.controller.error ? Tokens.Theme.danger : Tokens.Theme.textSecondary
                    wrapMode: Text.WordWrap
                }

                Flickable {
                    id: results
                    objectName: "awardsResults"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    contentWidth: width
                    contentHeight: column.implicitHeight
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: AppScrollBar {}

                    ColumnLayout {
                        id: column
                        width: results.width - Tokens.Theme.scrollGutter
                        spacing: Tokens.Theme.spaceMd

                        // "Can't decide": up to three unwatched winners.
                        Panel {
                            objectName: "awardsPicks"
                            visible: page.controller.picks.length > 0
                            Layout.fillWidth: true
                            implicitHeight: picksColumn.implicitHeight + 2 * Tokens.Theme.spaceMd
                            ColumnLayout {
                                id: picksColumn
                                anchors.fill: parent
                                anchors.margins: Tokens.Theme.spaceMd
                                spacing: Tokens.Theme.spaceSm
                                Label {
                                    text: (i18n.revision, i18n.t("awards.picks_title"))
                                    color: Tokens.Theme.textPrimary
                                    font.weight: Tokens.Theme.weightDemiBold
                                }
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: Tokens.Theme.spaceSm
                                    Repeater {
                                        model: page.controller.picks
                                        delegate: IzlekButton {
                                            required property var modelData
                                            variant: "ghost"
                                            text: modelData.title + " · " + modelData.award + " " + modelData.year
                                            onClicked: page.controller.openDetail(modelData.id)
                                        }
                                    }
                                }
                            }
                        }

                        // About the chosen award.
                        Panel {
                            objectName: "awardsInfo"
                            visible: !!page.controller.info.title
                            Layout.fillWidth: true
                            implicitHeight: infoColumn.implicitHeight + 2 * Tokens.Theme.spaceMd
                            ColumnLayout {
                                id: infoColumn
                                anchors.fill: parent
                                anchors.margins: Tokens.Theme.spaceMd
                                spacing: Tokens.Theme.spaceSm
                                Label {
                                    text: page.controller.info.title || ""
                                    color: Tokens.Theme.textPrimary
                                    font.pixelSize: Tokens.Theme.textEmpty
                                    font.weight: Tokens.Theme.weightDemiBold
                                }
                                GridLayout {
                                    Layout.fillWidth: true
                                    columns: width >= 560 ? 4 : 2
                                    columnSpacing: Tokens.Theme.spaceMd
                                    Repeater {
                                        model: page.controller.info.facts || []
                                        delegate: Fact {
                                            required property var modelData
                                            Layout.fillWidth: true
                                            key: modelData.key
                                            value: modelData.value
                                        }
                                    }
                                }
                                Label {
                                    Layout.fillWidth: true
                                    visible: text !== ""
                                    text: page.controller.info.note || ""
                                    color: Tokens.Theme.textSecondary
                                    wrapMode: Text.WordWrap
                                }
                            }
                        }

                        // The chosen win or nomination.
                        Panel {
                            id: detailPanel
                            objectName: "awardsDetail"
                            visible: page.hasDetail
                            Layout.fillWidth: true
                            implicitHeight: detailColumn.implicitHeight + 2 * Tokens.Theme.spaceMd
                            border.color: Tokens.Theme.accent
                            ColumnLayout {
                                id: detailColumn
                                anchors.fill: parent
                                anchors.margins: Tokens.Theme.spaceMd
                                spacing: Tokens.Theme.spaceSm
                                RowLayout {
                                    Layout.fillWidth: true
                                    Badge { text: page.detail.badge || ""; tone: "accent" }
                                    Item { Layout.fillWidth: true }
                                    IzlekButton {
                                        objectName: "awardsDetailClose"
                                        text: (i18n.revision, i18n.t("awards.close"))
                                        variant: "ghost"
                                        onClicked: page.controller.closeDetail()
                                    }
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: page.detail.title || ""
                                    color: Tokens.Theme.textPrimary
                                    font.pixelSize: Tokens.Theme.textHeading
                                    font.weight: Tokens.Theme.weightDemiBold
                                    wrapMode: Text.WordWrap
                                }
                                Label {
                                    Layout.fillWidth: true
                                    visible: text !== ""
                                    text: page.detail.sub || ""
                                    color: Tokens.Theme.textSecondary
                                    wrapMode: Text.WordWrap
                                }
                                GridLayout {
                                    Layout.fillWidth: true
                                    columns: width >= 560 ? 4 : 2
                                    columnSpacing: Tokens.Theme.spaceMd
                                    Repeater {
                                        model: page.detail.facts || []
                                        delegate: Fact {
                                            required property var modelData
                                            Layout.fillWidth: true
                                            key: modelData.key
                                            value: modelData.value
                                        }
                                    }
                                }
                                Label {
                                    visible: (page.detail.list || []).length > 0
                                    text: page.detail.listHeading || ""
                                    color: Tokens.Theme.textPrimary
                                    font.weight: Tokens.Theme.weightDemiBold
                                }
                                Repeater {
                                    model: page.detail.list || []
                                    delegate: RowLayout {
                                        required property var modelData
                                        Layout.fillWidth: true
                                        spacing: Tokens.Theme.spaceSm
                                        Label {
                                            visible: modelData.label !== ""
                                            text: modelData.label + ":"
                                            color: Tokens.Theme.textMuted
                                        }
                                        Label {
                                            Layout.fillWidth: true
                                            text: modelData.text
                                            color: Tokens.Theme.textPrimary
                                            elide: Text.ElideRight
                                        }
                                        Badge {
                                            text: (i18n.revision, i18n.t(modelData.winner
                                                                         ? "awards.result_winner" : "awards.result_nominee"))
                                            tone: modelData.winner ? "success" : "neutral"
                                        }
                                    }
                                }
                                Label {
                                    visible: (page.detail.others || []).length > 0
                                    text: page.detail.othersHeading || ""
                                    color: Tokens.Theme.textPrimary
                                    font.weight: Tokens.Theme.weightDemiBold
                                }
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: Tokens.Theme.spaceXs
                                    Repeater {
                                        model: page.detail.others || []
                                        delegate: IzlekButton {
                                            required property var modelData
                                            variant: "ghost"
                                            text: modelData.text
                                            onClicked: page.controller.openDetail(modelData.id)
                                        }
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: Tokens.Theme.spaceSm
                                    IzlekButton {
                                        objectName: "awardsOpenMedia"
                                        text: page.detail.openLabel || ""
                                        enabled: !page.controller.resolving
                                        onClicked: page.controller.openMedia(page.detail.id)
                                    }
                                    IzlekButton {
                                        objectName: "awardsAddToList"
                                        text: (i18n.revision, i18n.t("awards.add"))
                                        variant: "secondary"
                                        enabled: !page.controller.resolving
                                        onClicked: page.controller.addToLibrary(page.detail.id)
                                    }
                                }
                            }
                        }

                        Label {
                            text: (i18n.revision, i18n.t(page.controller.mediaKind === "tv"
                                                           ? "awards.heading_tv" : "awards.heading_movie"))
                            visible: page.controller.items.length > 0
                            color: Tokens.Theme.textPrimary
                            font.weight: Tokens.Theme.weightDemiBold
                        }

                        Flow {
                            id: cards
                            objectName: "awardsCards"
                            Layout.fillWidth: true
                            spacing: Tokens.Theme.gridGap
                            readonly property int cardWidth: Math.max(
                                190, Math.floor((width - 3 * spacing) / 4))
                            Repeater {
                                model: page.controller.items
                                delegate: Rectangle {
                                    id: card
                                    required property var modelData
                                    objectName: "awardCard"
                                    width: Math.min(cards.width, cards.cardWidth)
                                    height: 104
                                    radius: Tokens.Theme.radiusMd
                                    color: cardArea.containsMouse ? Tokens.Theme.hoverSurface
                                                                  : Tokens.Theme.panelElevated
                                    border.color: page.detail.id === modelData.id ? Tokens.Theme.accent
                                                                                 : Tokens.Theme.border
                                    RowLayout {
                                        anchors.fill: parent
                                        anchors.margins: Tokens.Theme.spaceSm
                                        spacing: Tokens.Theme.spaceSm
                                        Rectangle {
                                            Layout.preferredWidth: 44
                                            Layout.preferredHeight: 44
                                            Layout.alignment: Qt.AlignTop
                                            radius: card.modelData.person ? 22 : Tokens.Theme.radiusSm
                                            color: Tokens.Theme.accentSurface
                                            Label {
                                                anchors.centerIn: parent
                                                text: card.modelData.initials
                                                color: Tokens.Theme.accent
                                                font.weight: Tokens.Theme.weightDemiBold
                                            }
                                        }
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            Layout.fillHeight: true
                                            spacing: 2
                                            Label {
                                                Layout.fillWidth: true
                                                text: card.modelData.title
                                                color: Tokens.Theme.textPrimary
                                                font.weight: Tokens.Theme.weightDemiBold
                                                elide: Text.ElideRight
                                            }
                                            Label {
                                                Layout.fillWidth: true
                                                visible: text !== ""
                                                text: card.modelData.work
                                                color: Tokens.Theme.textSecondary
                                                elide: Text.ElideRight
                                            }
                                            Label {
                                                Layout.fillWidth: true
                                                text: card.modelData.award + " · " + card.modelData.category
                                                      + " · " + card.modelData.year
                                                color: Tokens.Theme.textMuted
                                                font.pixelSize: Tokens.Theme.textSmall
                                                elide: Text.ElideRight
                                            }
                                            Item { Layout.fillHeight: true }
                                            RowLayout {
                                                spacing: Tokens.Theme.spaceXs
                                                Badge {
                                                    text: (i18n.revision, i18n.t(card.modelData.winner
                                                                                 ? "awards.result_winner" : "awards.result_nominee"))
                                                    tone: card.modelData.winner ? "success" : "neutral"
                                                }
                                                Badge {
                                                    visible: card.modelData.watched
                                                    text: (i18n.revision, i18n.t("awards.watched_tag"))
                                                    tone: "accent"
                                                }
                                            }
                                        }
                                    }
                                    MouseArea {
                                        id: cardArea
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: page.controller.openDetail(card.modelData.id)
                                    }
                                    Accessible.role: Accessible.Button
                                    Accessible.name: modelData.title + ", " + modelData.award + " " + modelData.year
                                }
                            }
                        }

                        EmptyState {
                            objectName: "awardsEmpty"
                            visible: page.controller.items.length === 0
                            Layout.fillWidth: true
                            Layout.preferredHeight: 260
                            title: page.controller.emptyText
                            description: (i18n.revision, i18n.t("awards.empty_hint"))
                            actionText: page.controller.hasRecords ? "" : (i18n.revision, i18n.t("awards.go_settings"))
                            onActionRequested: page.settingsRequested()
                        }
                    }
                }
            }
        }
    }
}
