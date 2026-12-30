import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Tokens

// Film series from the library's TMDb collections, and watch-order universes.
Rectangle {
    id: page
    objectName: "seriesPage"
    property string pageTitle: (i18n.revision, i18n.t("nav.series"))
    property var controller
    property int tab: 0
    readonly property bool hasDetail: controller.detailKey.length > 0
    readonly property var detail: controller.detail
    readonly property var filterKeys: ["active", "new", "done", "all"]
    readonly property bool filterPopupOpen: universeDialog.visible
    signal mediaSelected(string kind, int tmdbId)
    color: Tokens.Theme.page

    Component.onCompleted: controller.refresh()
    onVisibleChanged: if (visible) controller.reload()

    // Cards share each row evenly so the grid reaches the right edge: as many
    // 300 px columns as fit, then every card widened to fill what is left.
    readonly property int cardMinWidth: 300
    function cardWidth(rowWidth) {
        var gap = Tokens.Theme.gridGap
        var columns = Math.max(1, Math.floor((rowWidth + gap) / (cardMinWidth + gap)))
        return Math.max(1, Math.floor((rowWidth - (columns - 1) * gap) / columns))
    }

    function openDetail(key) {
        controller.openDetail(key)
        detailView.contentY = 0
    }

    component Panel: Rectangle {
        color: Tokens.Theme.panelElevated
        radius: Tokens.Theme.radiusMd
        border.width: Tokens.Theme.lineWidth
        border.color: Tokens.Theme.border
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

    component FranchiseCard: Button {
        id: card
        property var item: ({})
        implicitWidth: page.cardMinWidth
        implicitHeight: cardColumn.implicitHeight + 2 * Tokens.Theme.spaceMd
        padding: Tokens.Theme.spaceMd
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: item.name + ", " + item.progressText + ", " + item.nextLine
        onClicked: page.openDetail(item.key)
        background: Rectangle {
            radius: Tokens.Theme.radiusMd
            color: card.hovered ? Tokens.Theme.hoverSurface : Tokens.Theme.panelElevated
            border.width: card.activeFocus ? Tokens.Theme.focusWidth : Tokens.Theme.lineWidth
            border.color: card.activeFocus ? Tokens.Theme.accent : Tokens.Theme.border
        }
        contentItem: ColumnLayout {
            id: cardColumn
            spacing: Tokens.Theme.spaceSm
            Row {
                spacing: 4
                Repeater {
                    model: card.item.posters || []
                    delegate: PosterThumb {
                        required property var modelData
                        source: modelData
                    }
                }
            }
            Label {
                Layout.fillWidth: true
                text: card.item.name || ""
                color: Tokens.Theme.textPrimary
                font.weight: Tokens.Theme.weightDemiBold
                elide: Text.ElideRight
            }
            ProgressLine {
                Layout.fillWidth: true
                value: card.item.progress || 0
            }
            RowLayout {
                Layout.fillWidth: true
                Label {
                    text: card.item.progressText || ""
                    color: Tokens.Theme.textSecondary
                    font.pixelSize: Tokens.Theme.textSmall
                }
                Item { Layout.fillWidth: true }
                Label {
                    text: card.item.countText || ""
                    color: Tokens.Theme.textMuted
                    font.pixelSize: Tokens.Theme.textSmall
                }
            }
            Label {
                Layout.fillWidth: true
                text: card.item.nextLine || ""
                color: card.item.upcomingCount > 0 && card.item.state === "done"
                       ? Tokens.Theme.accent : Tokens.Theme.textSecondary
                font.pixelSize: Tokens.Theme.textSmall
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }
        }
    }

    // Overview ---------------------------------------------------------------

    AppScrollView {
        id: overviewView
        objectName: "seriesOverview"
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
                        text: (i18n.revision, i18n.t("franchises.title"))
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
                        objectName: "seriesRefresh"
                        text: (i18n.revision, i18n.t("franchises.refresh"))
                        variant: "secondary"
                        enabled: !page.controller.busy
                        onClicked: page.controller.refreshRemote()
                    }
                }
                Label {
                    Layout.fillWidth: true
                    text: (i18n.revision, i18n.t("franchises.subtitle"))
                    color: Tokens.Theme.textSecondary
                    wrapMode: Text.WordWrap
                }
                Label {
                    objectName: "seriesStatus"
                    Layout.fillWidth: true
                    visible: text.length > 0
                    text: page.controller.error.length > 0 ? page.controller.error
                          : page.controller.refreshing
                            ? (i18n.revision, i18n.t("franchises.refreshing"))
                            : page.controller.pendingText
                    color: page.controller.error.length > 0
                           ? Tokens.Theme.danger : Tokens.Theme.textMuted
                    font.pixelSize: Tokens.Theme.textSmall
                    wrapMode: Text.WordWrap
                }
            }

            SegmentedControl {
                objectName: "seriesTabs"
                Layout.leftMargin: Tokens.Theme.spaceXl
                options: [(i18n.revision, i18n.t("franchises.tab.series")),
                          (i18n.revision, i18n.t("franchises.tab.universes"))]
                currentIndex: page.tab
                onSelected: function(index) { page.tab = index }
            }

            SegmentedControl {
                objectName: "seriesFilters"
                visible: page.tab === 0
                Layout.leftMargin: Tokens.Theme.spaceXl
                options: page.filterKeys.map(function(key) {
                    return (i18n.revision, i18n.t("franchises.filter." + key))
                        + " · " + (page.controller.filterCounts[key] || 0)
                })
                currentIndex: page.filterKeys.indexOf(page.controller.seriesFilter)
                onSelected: function(index) {
                    page.controller.setSeriesFilter(page.filterKeys[index])
                }
            }

            EmptyState {
                objectName: "seriesEmpty"
                visible: page.tab === 0 && page.controller.series.length === 0
                         && !page.controller.busy
                Layout.fillWidth: true
                title: page.controller.filterCounts.all > 0
                       ? (i18n.revision, i18n.t("franchises.empty_filter"))
                       : (i18n.revision, i18n.t("franchises.empty_title"))
                description: page.controller.filterCounts.all > 0
                             ? "" : (i18n.revision, i18n.t("franchises.empty_body"))
            }

            Flow {
                id: seriesGrid
                objectName: "seriesGrid"
                visible: page.tab === 0
                Layout.fillWidth: true
                Layout.leftMargin: Tokens.Theme.spaceXl
                Layout.rightMargin: Tokens.Theme.spaceXl
                Layout.bottomMargin: Tokens.Theme.spaceXl
                spacing: Tokens.Theme.gridGap
                Repeater {
                    model: page.controller.series
                    delegate: FranchiseCard {
                        required property var modelData
                        width: page.cardWidth(seriesGrid.width)
                        item: modelData
                    }
                }
            }

            Flow {
                id: universeGrid
                objectName: "universeGrid"
                visible: page.tab === 1
                Layout.fillWidth: true
                Layout.leftMargin: Tokens.Theme.spaceXl
                Layout.rightMargin: Tokens.Theme.spaceXl
                Layout.bottomMargin: Tokens.Theme.spaceXl
                spacing: Tokens.Theme.gridGap
                Repeater {
                    model: page.controller.universes
                    delegate: FranchiseCard {
                        required property var modelData
                        width: page.cardWidth(universeGrid.width)
                        item: modelData
                    }
                }
                Button {
                    id: buildCard
                    objectName: "buildUniverse"
                    width: page.cardWidth(universeGrid.width)
                    implicitHeight: 180
                    hoverEnabled: true
                    focusPolicy: Qt.StrongFocus
                    Accessible.name: (i18n.revision, i18n.t("franchises.build"))
                    onClicked: universeDialog.open()
                    background: Rectangle {
                        radius: Tokens.Theme.radiusMd
                        color: buildCard.hovered ? Tokens.Theme.hoverSurface : "transparent"
                        border.width: buildCard.activeFocus ? Tokens.Theme.focusWidth : Tokens.Theme.lineWidth
                        border.color: buildCard.activeFocus ? Tokens.Theme.accent : Tokens.Theme.border
                    }
                    contentItem: ColumnLayout {
                        spacing: Tokens.Theme.spaceXs
                        Item { Layout.fillHeight: true }
                        Label {
                            Layout.fillWidth: true
                            text: (i18n.revision, i18n.t("franchises.build"))
                            color: Tokens.Theme.accent
                            font.weight: Tokens.Theme.weightDemiBold
                            horizontalAlignment: Text.AlignHCenter
                        }
                        Label {
                            Layout.fillWidth: true
                            text: (i18n.revision, i18n.t("franchises.build_body"))
                            color: Tokens.Theme.textSecondary
                            font.pixelSize: Tokens.Theme.textSmall
                            horizontalAlignment: Text.AlignHCenter
                            wrapMode: Text.WordWrap
                        }
                        Item { Layout.fillHeight: true }
                    }
                }
            }
        }
    }

    // Detail -----------------------------------------------------------------

    ListView {
        id: detailView
        objectName: "seriesDetail"
        anchors.fill: parent
        visible: page.hasDetail
        clip: true
        model: page.hasDetail ? (page.detail.rows || []) : []
        spacing: Tokens.Theme.spaceXs
        bottomMargin: Tokens.Theme.spaceXl
        ScrollBar.vertical: AppScrollBar {}

        header: ColumnLayout {
            width: detailView.width
            spacing: Tokens.Theme.spaceSm
            IzlekButton {
                objectName: "seriesBack"
                Layout.leftMargin: Tokens.Theme.spaceXl
                Layout.topMargin: Tokens.Theme.spaceLg
                text: (i18n.revision, i18n.t("franchises.back"))
                variant: "secondary"
                onClicked: page.controller.closeDetail()
            }
            Label {
                objectName: "seriesDetailTitle"
                Layout.fillWidth: true
                Layout.leftMargin: Tokens.Theme.spaceXl
                Layout.rightMargin: Tokens.Theme.spaceXl
                text: page.detail.name || ""
                color: Tokens.Theme.textPrimary
                font.pixelSize: Tokens.Theme.textHeading
                font.weight: Tokens.Theme.weightDemiBold
                wrapMode: Text.WordWrap
            }
            ProgressLine {
                Layout.fillWidth: true
                Layout.leftMargin: Tokens.Theme.spaceXl
                Layout.rightMargin: Tokens.Theme.spaceXl
                value: page.detail.progress || 0
            }
            Label {
                Layout.leftMargin: Tokens.Theme.spaceXl
                text: (page.detail.progressText || "") + " · " + (page.detail.nextLine || "")
                color: Tokens.Theme.textSecondary
            }
            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: Tokens.Theme.spaceXl
                Layout.rightMargin: Tokens.Theme.spaceXl
                spacing: Tokens.Theme.spaceMd
                SegmentedControl {
                    objectName: "seriesOrder"
                    visible: (page.detail.orders || []).length > 0
                    options: (page.detail.orders || []).map(function(option) { return option.label })
                    currentIndex: (page.detail.orders || []).findIndex(function(option) {
                        return option.value === page.detail.order
                    })
                    onSelected: function(index) {
                        page.controller.setOrder(page.detail.orders[index].value)
                    }
                }
                CheckBox {
                    id: hideWatchedBox
                    objectName: "seriesHideWatched"
                    text: (i18n.revision, i18n.t("franchises.hide_watched"))
                    checked: !!page.detail.hideWatched
                    onToggled: page.controller.setHideWatched(checked)
                    contentItem: Label {
                        leftPadding: hideWatchedBox.indicator.width + hideWatchedBox.spacing
                        text: hideWatchedBox.text
                        color: Tokens.Theme.textPrimary
                        verticalAlignment: Text.AlignVCenter
                    }
                }
                Item { Layout.fillWidth: true }
            }
            Label {
                objectName: "seriesNote"
                visible: text.length > 0
                Layout.fillWidth: true
                Layout.leftMargin: Tokens.Theme.spaceXl
                Layout.rightMargin: Tokens.Theme.spaceXl
                text: page.detail.note || ""
                color: Tokens.Theme.textMuted
                font.pixelSize: Tokens.Theme.textSmall
                wrapMode: Text.WordWrap
            }
            Label {
                visible: page.controller.error.length > 0
                Layout.leftMargin: Tokens.Theme.spaceXl
                text: page.controller.error
                color: Tokens.Theme.danger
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
                objectName: "seriesRow"
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.leftMargin: Tokens.Theme.spaceXl
                anchors.rightMargin: Tokens.Theme.spaceXl
                height: implicitHeight
                implicitHeight: rowLayout.implicitHeight + 2 * Tokens.Theme.spaceSm
                radius: Tokens.Theme.radiusMd
                color: modelData.isNext ? Tokens.Theme.accentSurface : Tokens.Theme.panelElevated
                border.width: modelData.isNext ? Math.max(1, Tokens.Theme.lineWidth) : Tokens.Theme.lineWidth
                border.color: modelData.isNext ? Tokens.Theme.accent : Tokens.Theme.border
                opacity: modelData.upcoming ? 0.75 : 1

                RowLayout {
                    id: rowLayout
                    anchors.fill: parent
                    anchors.margins: Tokens.Theme.spaceSm
                    spacing: Tokens.Theme.spaceMd
                    Label {
                        Layout.preferredWidth: 28
                        text: row.modelData.index
                        color: Tokens.Theme.textMuted
                        horizontalAlignment: Text.AlignRight
                    }
                    PosterThumb { source: row.modelData.poster }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        TapHandler {
                            enabled: row.modelData.resolved && row.modelData.kind === "movie"
                            cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                            onTapped: page.mediaSelected("movie", row.modelData.tmdbId)
                        }
                        Label {
                            Layout.fillWidth: true
                            text: row.modelData.title
                            color: Tokens.Theme.textPrimary
                            font.weight: row.modelData.isNext ? Tokens.Theme.weightDemiBold
                                                              : Tokens.Theme.weightMedium
                            elide: Text.ElideRight
                        }
                        Label {
                            Layout.fillWidth: true
                            text: row.modelData.kindLabel + " · " + row.modelData.meta
                                  + (row.modelData.resolved ? ""
                                     : " · " + (i18n.revision, i18n.t("franchises.unresolved")))
                            color: Tokens.Theme.textSecondary
                            font.pixelSize: Tokens.Theme.textSmall
                            elide: Text.ElideRight
                        }
                    }
                    IzlekButton {
                        objectName: "seriesRowOpen"
                        visible: row.modelData.resolved && row.modelData.kind === "tv"
                        text: (i18n.revision, i18n.t("franchises.open_show"))
                        variant: "ghost"
                        onClicked: page.mediaSelected("tv", row.modelData.tmdbId)
                    }
                    IzlekButton {
                        objectName: "seriesRowWatched"
                        visible: row.modelData.canCheck
                        enabled: !page.controller.busy
                        text: row.modelData.watched
                              ? "✓ " + (i18n.revision, i18n.t("franchises.marked"))
                              : (i18n.revision, i18n.t("franchises.mark"))
                        variant: row.modelData.watched ? "primary" : "secondary"
                        Accessible.name: row.modelData.watched
                                         ? i18n.tf("franchises.unmark_a11y", row.modelData.title)
                                         : i18n.tf("franchises.mark_a11y", row.modelData.title)
                        onClicked: page.controller.setWatched(
                            row.modelData.kind, row.modelData.tmdbId, !row.modelData.watched)
                    }
                }
            }
        }
    }

    // Build your own universe -------------------------------------------------

    Popup {
        id: universeDialog
        objectName: "universeDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(460, page.width - 2 * Tokens.Theme.spaceLg)
        modal: true
        focus: true
        padding: Tokens.Theme.spaceLg
        onOpened: universeName.text = ""
        background: Rectangle {
            color: Tokens.Theme.surfaceElevated
            radius: Tokens.Theme.radiusLg
            border.width: Tokens.Theme.lineWidth
            border.color: Tokens.Theme.border
        }
        contentItem: ColumnLayout {
            spacing: Tokens.Theme.spaceSm
            Label {
                text: (i18n.revision, i18n.t("franchises.dialog.title"))
                color: Tokens.Theme.textPrimary
                font.pixelSize: Tokens.Theme.textEmpty
                font.weight: Tokens.Theme.weightDemiBold
            }
            Label {
                text: (i18n.revision, i18n.t("franchises.dialog.new"))
                color: Tokens.Theme.textSecondary
            }
            RowLayout {
                Layout.fillWidth: true
                FilterTextField {
                    id: universeName
                    objectName: "universeName"
                    Layout.fillWidth: true
                    placeholderText: (i18n.revision, i18n.t("franchises.dialog.name"))
                    maximumLength: 200
                    onAccepted: createButton.clicked()
                }
                IzlekButton {
                    id: createButton
                    objectName: "universeCreate"
                    text: (i18n.revision, i18n.t("franchises.dialog.create"))
                    enabled: universeName.text.trim().length > 0 && !page.controller.busy
                    onClicked: {
                        page.controller.createUniverse(universeName.text.trim())
                        universeDialog.close()
                    }
                }
            }
            Label {
                Layout.topMargin: Tokens.Theme.spaceSm
                text: (i18n.revision, i18n.t("franchises.dialog.existing"))
                color: Tokens.Theme.textSecondary
            }
            Label {
                Layout.fillWidth: true
                text: (page.controller.customLists.length > 0)
                      ? (i18n.revision, i18n.t("franchises.dialog.existing_hint"))
                      : (i18n.revision, i18n.t("franchises.dialog.none"))
                color: Tokens.Theme.textMuted
                font.pixelSize: Tokens.Theme.textSmall
                wrapMode: Text.WordWrap
            }
            ListView {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(contentHeight, 240)
                clip: true
                model: page.controller.customLists
                spacing: Tokens.Theme.spaceXs
                delegate: RowLayout {
                    required property var modelData
                    width: ListView.view.width
                    Label {
                        Layout.fillWidth: true
                        text: modelData.name
                        color: Tokens.Theme.textPrimary
                        elide: Text.ElideRight
                    }
                    IzlekButton {
                        objectName: "universeToggle"
                        text: modelData.isUniverse
                              ? (i18n.revision, i18n.t("franchises.dialog.unmake"))
                              : (i18n.revision, i18n.t("franchises.dialog.make"))
                        variant: modelData.isUniverse ? "ghost" : "secondary"
                        enabled: !page.controller.busy
                        onClicked: page.controller.setListUniverse(modelData.id, !modelData.isUniverse)
                    }
                }
            }
            IzlekButton {
                Layout.alignment: Qt.AlignRight
                text: (i18n.revision, i18n.t("common.close"))
                variant: "secondary"
                onClicked: universeDialog.close()
            }
        }
    }
}
