import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Tokens

Rectangle {
    id: page
    property var controller
    readonly property var r: controller ? controller.review : ({})
    readonly property bool wide: width >= 900
    property string pageTitle: (i18n.revision, i18n.t("page.year_review"))
    signal backRequested()
    color: Tokens.Theme.page

    Component.onCompleted: if (controller) controller.refresh()

    component Section: Rectangle {
        default property alias content: body.data
        property string heading: ""
        Layout.fillWidth: true
        implicitHeight: body.implicitHeight + 2 * Tokens.Theme.spaceLg
        radius: Tokens.Theme.radiusLg
        color: Tokens.Theme.panel
        border.width: Tokens.Theme.lineWidth
        border.color: Tokens.Theme.border
        ColumnLayout {
            id: body
            anchors.fill: parent
            anchors.margins: Tokens.Theme.spaceLg
            spacing: Tokens.Theme.spaceSm
            Label {
                visible: parent.parent.heading.length > 0
                text: parent.parent.heading
                color: Tokens.Theme.textPrimary
                font.pixelSize: Tokens.Theme.textEmpty
                font.weight: Tokens.Theme.weightDemiBold
            }
        }
    }

    AppScrollView {
        id: scroller
        anchors.fill: parent
        anchors.margins: Tokens.Theme.spaceLg
        // The bar runs in the margin, beside the content.
        anchors.rightMargin: Tokens.Theme.spaceLg - Tokens.Theme.scrollGutter
        rightPadding: Tokens.Theme.scrollGutter
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            width: Math.min(scroller.availableWidth, 1100)
            spacing: Tokens.Theme.spaceMd

            RowLayout {
                Layout.fillWidth: true
                spacing: Tokens.Theme.spaceMd
                IzlekButton {
                    objectName: "yearReviewBack"
                    variant: "ghost"
                    text: "← " + (i18n.revision, i18n.t("year_review.back"))
                    onClicked: page.backRequested()
                }
                Label {
                    objectName: "yearReviewTitle"
                    Layout.fillWidth: true
                    text: page.r.title || ""
                    color: Tokens.Theme.textPrimary
                    font.pixelSize: Tokens.Theme.textHeading + 6
                    font.weight: Tokens.Theme.weightDemiBold
                    elide: Text.ElideRight
                }
                SegmentedControl {
                    objectName: "yearReviewYears"
                    visible: page.controller && page.controller.years.length > 1
                    Accessible.name: (i18n.revision, i18n.t("year_review.year_label"))
                    options: {
                        var list = page.controller ? page.controller.years : []
                        var out = []
                        for (var i = 0; i < list.length; i++) out.push(list[i].year)
                        return out
                    }
                    currentIndex: {
                        var list = page.controller ? page.controller.years : []
                        for (var i = 0; i < list.length; i++)
                            if (list[i].selected) return i
                        return -1
                    }
                    onSelected: function(index) {
                        page.controller.setYear(page.controller.years[index].year)
                    }
                }
                IzlekButton {
                    objectName: "yearReviewShare"
                    enabled: !!page.r.hasActivity
                    text: (i18n.revision, i18n.t("year_review.share"))
                    onClicked: shareDialog.open()
                }
            }

            AppBusyIndicator {
                visible: page.controller && page.controller.busy && !page.r.year
                running: visible
            }
            Label {
                visible: page.controller && page.controller.error.length > 0
                text: page.controller ? page.controller.error : ""
                color: Tokens.Theme.danger
            }

            EmptyState {
                objectName: "yearReviewEmpty"
                visible: page.r.year !== undefined && !page.r.hasActivity
                Layout.fillWidth: true
                title: page.r.emptyTitle || ""
                description: (i18n.revision, i18n.t("year_review.empty_detail"))
            }

            Rectangle {
                objectName: "yearReviewHero"
                visible: !!page.r.hasActivity
                Layout.fillWidth: true
                implicitHeight: hero.implicitHeight + 2 * Tokens.Theme.spaceXl
                radius: Tokens.Theme.radiusLg
                border.width: Tokens.Theme.lineWidth
                border.color: Tokens.Theme.border
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: Tokens.Theme.panel }
                    GradientStop { position: 1; color: Tokens.Theme.accentSurface }
                }
                ColumnLayout {
                    id: hero
                    anchors.fill: parent
                    anchors.margins: Tokens.Theme.spaceXl
                    spacing: Tokens.Theme.spaceSm
                    Label {
                        text: (i18n.revision, i18n.t("year_review.kicker"))
                        color: Tokens.Theme.accent
                        font.pixelSize: Tokens.Theme.textSmall
                        font.weight: Tokens.Theme.weightDemiBold
                        font.letterSpacing: 1
                    }
                    Label {
                        objectName: "yearReviewHours"
                        Layout.fillWidth: true
                        text: page.r.hoursText || ""
                        color: Tokens.Theme.textPrimary
                        font.pixelSize: 40
                        font.weight: Font.Bold
                        wrapMode: Text.WordWrap
                    }
                    Label {
                        Layout.fillWidth: true
                        text: page.r.daysText || ""
                        color: Tokens.Theme.textSecondary
                        font.pixelSize: Tokens.Theme.textBody + 2
                        wrapMode: Text.WordWrap
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        Layout.topMargin: Tokens.Theme.spaceSm
                        columns: page.wide ? 4 : 2
                        columnSpacing: Tokens.Theme.spaceSm
                        rowSpacing: Tokens.Theme.spaceSm
                        StatCard { Layout.fillWidth: true; label: (i18n.revision, i18n.t("year_review.tile_movies")); value: String(page.r.movies || 0) }
                        StatCard { Layout.fillWidth: true; label: (i18n.revision, i18n.t("year_review.tile_episodes")); value: String(page.r.episodes || 0) }
                        StatCard { Layout.fillWidth: true; label: (i18n.revision, i18n.t("year_review.tile_shows")); value: String(page.r.shows || 0) }
                        StatCard { Layout.fillWidth: true; label: (i18n.revision, i18n.t("year_review.tile_new_shows")); value: String(page.r.newShows || 0) }
                    }
                }
            }

            Section {
                objectName: "yearReviewMonths"
                visible: !!page.r.hasActivity
                heading: (i18n.revision, i18n.t("year_review.months_title"))
                Label {
                    text: page.r.peakText || ""
                    color: Tokens.Theme.textSecondary
                }
                RowLayout {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 170
                    spacing: Tokens.Theme.spaceSm
                    Repeater {
                        model: page.r.months || []
                        delegate: ColumnLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            spacing: 4
                            Item { Layout.fillHeight: true }
                            Label {
                                Layout.alignment: Qt.AlignHCenter
                                text: modelData.hours
                                color: Tokens.Theme.textMuted
                                font.pixelSize: 11
                            }
                            Rectangle {
                                Layout.alignment: Qt.AlignHCenter
                                Layout.preferredWidth: 38
                                Layout.preferredHeight: Math.max(3, 110 * modelData.share)
                                radius: 5
                                color: modelData.peak ? Tokens.Theme.accent : Tokens.Theme.accentSurface
                                border.color: modelData.peak ? "transparent" : Tokens.Theme.border
                                Accessible.role: Accessible.Graphic
                                Accessible.name: modelData.label + ": " + modelData.hours
                            }
                            Label {
                                Layout.alignment: Qt.AlignHCenter
                                text: modelData.label
                                color: Tokens.Theme.textSecondary
                                font.pixelSize: Tokens.Theme.textSmall
                            }
                        }
                    }
                }
            }

            GridLayout {
                visible: !!page.r.hasActivity
                Layout.fillWidth: true
                columns: page.wide ? 2 : 1
                columnSpacing: Tokens.Theme.spaceMd
                rowSpacing: Tokens.Theme.spaceMd

                Section {
                    objectName: "yearReviewShows"
                    Layout.alignment: Qt.AlignTop
                    heading: (i18n.revision, i18n.t("year_review.shows_title"))
                    Repeater {
                        model: page.r.topShows || []
                        delegate: RowLayout {
                            objectName: "yearReviewShow"
                            required property var modelData
                            required property int index
                            Layout.fillWidth: true
                            spacing: Tokens.Theme.spaceSm
                            Label {
                                text: index + 1
                                color: Tokens.Theme.textMuted
                                font.weight: Tokens.Theme.weightDemiBold
                                Layout.preferredWidth: 18
                            }
                            Rectangle {
                                Layout.preferredWidth: 34
                                Layout.preferredHeight: 50
                                radius: 6
                                color: Tokens.Theme.surfaceElevated
                                clip: true
                                Label {
                                    anchors.centerIn: parent
                                    visible: !modelData.poster
                                    text: modelData.initials
                                    color: Tokens.Theme.textSecondary
                                    font.pixelSize: 12
                                }
                                Image {
                                    anchors.fill: parent
                                    source: modelData.poster
                                    fillMode: Image.PreserveAspectCrop
                                    asynchronous: true
                                }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                Label { Layout.fillWidth: true; text: modelData.title; color: Tokens.Theme.textPrimary; font.weight: Tokens.Theme.weightDemiBold; elide: Text.ElideRight }
                                Label { Layout.fillWidth: true; text: modelData.line; color: Tokens.Theme.textSecondary; font.pixelSize: Tokens.Theme.textSmall }
                            }
                        }
                    }
                }

                Section {
                    objectName: "yearReviewFilms"
                    Layout.alignment: Qt.AlignTop
                    heading: (i18n.revision, i18n.t("year_review.films_title"))
                    Label {
                        text: (page.r.films || []).length
                              ? (i18n.revision, i18n.t("year_review.films_rated"))
                              : (i18n.revision, i18n.t("year_review.films_unrated"))
                        color: Tokens.Theme.textSecondary
                        font.pixelSize: Tokens.Theme.textSmall
                    }
                    Repeater {
                        model: page.r.films || []
                        delegate: RowLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            Label { Layout.fillWidth: true; text: modelData.title; color: Tokens.Theme.textPrimary; elide: Text.ElideRight }
                            Label { text: modelData.score; color: Tokens.Theme.warning; font.weight: Tokens.Theme.weightDemiBold }
                        }
                    }
                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Tokens.Theme.border; visible: !!page.r.firstFilm }
                    RowLayout {
                        visible: !!page.r.firstFilm
                        Layout.fillWidth: true
                        Label { text: (i18n.revision, i18n.t("year_review.first_film")); color: Tokens.Theme.textSecondary }
                        Label { Layout.fillWidth: true; horizontalAlignment: Text.AlignRight; text: page.r.firstFilm || ""; color: Tokens.Theme.textPrimary; elide: Text.ElideRight }
                    }
                    RowLayout {
                        visible: !!page.r.lastFilm
                        Layout.fillWidth: true
                        Label { text: (i18n.revision, i18n.t("year_review.last_film")); color: Tokens.Theme.textSecondary }
                        Label { Layout.fillWidth: true; horizontalAlignment: Text.AlignRight; text: page.r.lastFilm || ""; color: Tokens.Theme.textPrimary; elide: Text.ElideRight }
                    }
                }

                Section {
                    objectName: "yearReviewGenres"
                    Layout.alignment: Qt.AlignTop
                    visible: (page.r.genres || []).length > 0
                    heading: (i18n.revision, i18n.t("year_review.genres_title"))
                    Repeater {
                        model: page.r.genres || []
                        delegate: ColumnLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            spacing: 4
                            RowLayout {
                                Layout.fillWidth: true
                                Label { Layout.fillWidth: true; text: modelData.name; color: Tokens.Theme.textPrimary }
                                Label { text: "%" + modelData.percent; color: Tokens.Theme.textSecondary }
                            }
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 8
                                radius: 4
                                color: Tokens.Theme.surfaceElevated
                                Rectangle {
                                    width: parent.width * Math.min(1, modelData.percent / 40)
                                    height: parent.height
                                    radius: 4
                                    color: Tokens.Theme.chartBlue
                                }
                            }
                        }
                    }
                }

                Section {
                    objectName: "yearReviewPeople"
                    Layout.alignment: Qt.AlignTop
                    heading: (i18n.revision, i18n.t("year_review.people_title"))
                    Label { visible: !!page.r.actor; text: (i18n.revision, i18n.t("year_review.top_actor")); color: Tokens.Theme.textSecondary; font.pixelSize: Tokens.Theme.textSmall }
                    Label { objectName: "yearReviewActor"; visible: !!page.r.actor; text: page.r.actor || ""; color: Tokens.Theme.textPrimary; font.pixelSize: Tokens.Theme.textBody + 3; font.weight: Tokens.Theme.weightDemiBold }
                    Label { visible: !!page.r.director; text: (i18n.revision, i18n.t("year_review.top_director")); color: Tokens.Theme.textSecondary; font.pixelSize: Tokens.Theme.textSmall }
                    Label { visible: !!page.r.director; text: page.r.director || ""; color: Tokens.Theme.textPrimary; font.pixelSize: Tokens.Theme.textBody + 3; font.weight: Tokens.Theme.weightDemiBold }
                    Label { visible: !page.r.actor && !page.r.director; text: (i18n.revision, i18n.t("year_review.people_empty")); color: Tokens.Theme.textSecondary }
                    Label { Layout.fillWidth: true; text: (i18n.revision, i18n.t("year_review.people_note")); color: Tokens.Theme.textMuted; font.pixelSize: Tokens.Theme.textSmall; wrapMode: Text.WordWrap }
                }
            }

            Section {
                objectName: "yearReviewRecords"
                visible: !!page.r.hasActivity
                heading: (i18n.revision, i18n.t("year_review.records_title"))
                Label {
                    visible: (page.r.records || []).length === 0
                    text: (i18n.revision, i18n.t("year_review.records_empty"))
                    color: Tokens.Theme.textSecondary
                }
                GridLayout {
                    Layout.fillWidth: true
                    columns: page.wide ? 3 : 1
                    columnSpacing: Tokens.Theme.spaceSm
                    rowSpacing: Tokens.Theme.spaceSm
                    Repeater {
                        model: page.r.records || []
                        delegate: Rectangle {
                            objectName: "yearReviewRecord"
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: record.implicitHeight + 2 * Tokens.Theme.spaceMd
                            radius: Tokens.Theme.radiusMd
                            color: Tokens.Theme.surfaceElevated
                            ColumnLayout {
                                id: record
                                anchors.fill: parent
                                anchors.margins: Tokens.Theme.spaceMd
                                spacing: 2
                                Label { text: modelData.label; color: Tokens.Theme.textSecondary; font.pixelSize: Tokens.Theme.textSmall }
                                Label { text: modelData.value; color: Tokens.Theme.textPrimary; font.pixelSize: Tokens.Theme.textEmpty + 2; font.weight: Font.Bold }
                                Label { Layout.fillWidth: true; text: modelData.note; color: Tokens.Theme.textMuted; font.pixelSize: Tokens.Theme.textSmall; elide: Text.ElideRight }
                            }
                        }
                    }
                }
            }

            Repeater {
                model: page.r.notes || []
                delegate: Label {
                    objectName: "yearReviewNote"
                    required property var modelData
                    Layout.fillWidth: true
                    text: modelData
                    color: Tokens.Theme.textMuted
                    font.pixelSize: Tokens.Theme.textSmall
                    wrapMode: Text.WordWrap
                }
            }
            Item { Layout.preferredHeight: Tokens.Theme.spaceLg }
        }
    }

    Dialog {
        id: shareDialog
        objectName: "yearReviewShareDialog"
        property string format: "portrait"
        readonly property var target: page.controller ? page.controller.cardSize(format) : ({ width: 1080, height: 1350 })
        parent: Overlay.overlay
        modal: true
        focus: true
        padding: Tokens.Theme.spaceLg
        x: parent ? (parent.width - width) / 2 : 0
        y: parent ? Math.max(Tokens.Theme.spaceMd, (parent.height - height) / 2) : 0
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        Overlay.modal: Rectangle { color: Tokens.Theme.scrim }
        onOpened: if (page.controller) page.controller.clearMessage()
        background: Rectangle {
            radius: Tokens.Theme.radiusLg
            color: Tokens.Theme.surface
            border.width: Tokens.Theme.lineWidth
            border.color: Tokens.Theme.border
        }

        function writeCard(copy) {
            var path = copy ? page.controller.tempCardPath()
                            : page.controller.nextCardPath(shareDialog.format)
            card.grabToImage(function(result) {
                page.controller.cardWritten(path, copy, result.saveToFile(path))
            }, Qt.size(shareDialog.target.width, shareDialog.target.height))
        }

        contentItem: ColumnLayout {
            spacing: Tokens.Theme.spaceMd
            RowLayout {
                Layout.fillWidth: true
                SegmentedControl {
                    objectName: "yearReviewFormat"
                    options: [(i18n.revision, i18n.t("year_review.format_portrait")),
                              (i18n.revision, i18n.t("year_review.format_story"))]
                    currentIndex: shareDialog.format === "story" ? 1 : 0
                    onSelected: function(index) { shareDialog.format = index === 1 ? "story" : "portrait" }
                }
                Item { Layout.fillWidth: true }
                IzlekButton {
                    variant: "ghost"
                    text: (i18n.revision, i18n.t("year_review.close"))
                    onClicked: shareDialog.close()
                }
            }

            Rectangle {
                id: card
                objectName: "yearReviewCard"
                readonly property real scaleFactor: width / 360
                Layout.alignment: Qt.AlignHCenter
                Layout.preferredWidth: shareDialog.format === "story" ? 306 : 360
                Layout.preferredHeight: shareDialog.format === "story" ? 544 : 450
                radius: 18
                clip: true
                border.color: "#2E5450"
                gradient: Gradient {
                    GradientStop { position: 0; color: "#1F4A44" }
                    GradientStop { position: 0.45; color: "#151B28" }
                    GradientStop { position: 1; color: "#0C1018" }
                }
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 24
                    spacing: 14
                    RowLayout {
                        spacing: 8
                        Image {
                            Layout.preferredWidth: 26
                            Layout.preferredHeight: 26
                            source: Qt.resolvedUrl("../../../resources/icons/izlek.svg")
                            sourceSize.width: 78
                            sourceSize.height: 78
                        }
                        Label { text: page.r.title || ""; color: "#F0F3FA"; font.weight: Tokens.Theme.weightDemiBold }
                    }
                    ColumnLayout {
                        spacing: 0
                        Label { text: String(page.r.hours || 0); color: "#F0F3FA"; font.pixelSize: 46; font.weight: Font.Bold }
                        Label { text: (i18n.revision, i18n.t("year_review.card_hours")); color: "#A3B0C4" }
                    }
                    RowLayout {
                        spacing: 18
                        Repeater {
                            model: [
                                { value: page.r.movies || 0, key: "year_review.card_movies" },
                                { value: page.r.episodes || 0, key: "year_review.card_episodes" },
                                { value: page.r.shows || 0, key: "year_review.card_shows" }
                            ]
                            delegate: ColumnLayout {
                                required property var modelData
                                spacing: 0
                                Label { text: String(modelData.value); color: "#F0F3FA"; font.pixelSize: 22; font.weight: Font.Bold }
                                Label { text: (i18n.revision, i18n.t(modelData.key)); color: "#A3B0C4"; font.pixelSize: 12 }
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        Repeater {
                            model: page.r.topShows || []
                            delegate: Rectangle {
                                required property var modelData
                                Layout.fillWidth: true
                                Layout.preferredHeight: shareDialog.format === "story" ? 110 : 74
                                radius: 6
                                color: "#1C2435"
                                clip: true
                                Label { anchors.centerIn: parent; visible: !modelData.poster; text: modelData.initials; color: "#A3B0C4"; font.pixelSize: 11 }
                                Image { anchors.fill: parent; source: modelData.poster; fillMode: Image.PreserveAspectCrop }
                            }
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        Repeater {
                            model: [
                                { key: "year_review.card_top_show", value: page.r.topShow || "" },
                                { key: "year_review.card_top_film", value: page.r.topFilm || "" },
                                { key: "year_review.card_top_genre", value: page.r.topGenre || "" }
                            ]
                            delegate: Label {
                                required property var modelData
                                Layout.fillWidth: true
                                visible: modelData.value.length > 0
                                textFormat: Text.StyledText
                                text: "<font color='#A3B0C4'>" + (i18n.revision, i18n.t(modelData.key)) + "</font>  <b>"
                                      + String(modelData.value).replace(/&/g, "&amp;").replace(/</g, "&lt;") + "</b>"
                                color: "#F0F3FA"
                                font.pixelSize: 13
                                elide: Text.ElideRight
                            }
                        }
                    }
                    Item { Layout.fillHeight: true }
                    Label { text: (i18n.revision, i18n.t("year_review.card_footer")); color: "#7A879C"; font.pixelSize: 11 }
                }
            }

            RowLayout {
                Layout.alignment: Qt.AlignHCenter
                spacing: Tokens.Theme.spaceSm
                IzlekButton {
                    objectName: "yearReviewSave"
                    text: (i18n.revision, i18n.t("year_review.save"))
                    onClicked: shareDialog.writeCard(false)
                }
                IzlekButton {
                    objectName: "yearReviewCopy"
                    variant: "secondary"
                    text: (i18n.revision, i18n.t("year_review.copy"))
                    onClicked: shareDialog.writeCard(true)
                }
            }
            Label {
                objectName: "yearReviewMessage"
                Layout.alignment: Qt.AlignHCenter
                Layout.maximumWidth: 420
                text: page.controller ? page.controller.message : ""
                color: Tokens.Theme.textSecondary
                wrapMode: Text.WrapAnywhere
                horizontalAlignment: Text.AlignHCenter
            }
        }
    }
}
