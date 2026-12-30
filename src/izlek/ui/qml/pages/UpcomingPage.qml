import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Tokens

// Dated episodes still to come for the shows the user follows, by day.
Rectangle {
    id: page
    property string pageTitle: (i18n.revision, i18n.t("page.upcoming"))
    property var controller
    readonly property bool filterPopupOpen: false
    readonly property var summary: controller.summary
    signal tvSelected(int tmdbId)
    color: Tokens.Theme.page

    Component.onCompleted: controller.refresh()
    onVisibleChanged: if (visible) controller.refresh()

    function badgeTone(kind) {
        if (kind === "premiere")
            return "accent"
        if (kind === "finale")
            return "warning"
        if (kind === "behind")
            return "danger"
        return "neutral"
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Tokens.Theme.spaceLg
        spacing: Tokens.Theme.spaceMd

        RowLayout {
            Layout.fillWidth: true
            spacing: Tokens.Theme.spaceSm
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Label {
                    text: (i18n.revision, i18n.t("page.upcoming"))
                    color: Tokens.Theme.textPrimary
                    font.pixelSize: Tokens.Theme.textHeading
                    font.weight: Tokens.Theme.weightDemiBold
                }
                Label {
                    Layout.fillWidth: true
                    text: (i18n.revision, i18n.t("upcoming.subtitle"))
                    color: Tokens.Theme.textSecondary
                    wrapMode: Text.WordWrap
                }
            }
            Label {
                objectName: "upcomingChecked"
                text: page.controller.refreshing
                      ? (i18n.revision, i18n.t("upcoming.refreshing"))
                      : page.controller.checkedText
                color: Tokens.Theme.textMuted
                font.pixelSize: Tokens.Theme.textSmall
            }
            IzlekButton {
                objectName: "upcomingRefresh"
                text: (i18n.revision, i18n.t("upcoming.refresh"))
                variant: "secondary"
                enabled: !page.controller.busy
                onClicked: page.controller.refreshRemote()
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Tokens.Theme.spaceMd
            SegmentedControl {
                objectName: "upcomingRange"
                options: page.controller.rangeChoices.map(function(days) {
                    return (i18n.revision, i18n.t("upcoming.range")).replace("{days}", days)
                })
                currentIndex: page.controller.rangeChoices.indexOf(page.controller.rangeDays)
                onSelected: function(index) {
                    page.controller.setRangeDays(page.controller.rangeChoices[index])
                }
            }
            CheckBox {
                id: plannedBox
                objectName: "upcomingIncludePlanned"
                text: (i18n.revision, i18n.t("upcoming.include_planned"))
                checked: page.controller.includePlanned
                onToggled: page.controller.setIncludePlanned(checked)
                contentItem: Label {
                    leftPadding: plannedBox.indicator.width + plannedBox.spacing
                    text: plannedBox.text
                    color: Tokens.Theme.textPrimary
                    verticalAlignment: Text.AlignVCenter
                }
            }
            Item { Layout.fillWidth: true }
        }

        Label {
            objectName: "upcomingError"
            Layout.fillWidth: true
            visible: text !== ""
            text: page.controller.error
            color: Tokens.Theme.danger
            wrapMode: Text.WordWrap
        }

        GridLayout {
            Layout.fillWidth: true
            visible: page.summary.episodes > 0
            columns: width >= 640 ? 3 : 1
            columnSpacing: Tokens.Theme.spaceMd
            rowSpacing: Tokens.Theme.spaceSm
            StatCard {
                objectName: "upcomingEpisodeCount"
                Layout.fillWidth: true
                implicitHeight: 96
                label: (i18n.revision, i18n.t("upcoming.summary_episodes"))
                value: String(page.summary.episodes)
                accented: true
            }
            StatCard {
                Layout.fillWidth: true
                implicitHeight: 96
                label: (i18n.revision, i18n.t("upcoming.summary_shows"))
                value: String(page.summary.shows)
            }
            StatCard {
                Layout.fillWidth: true
                implicitHeight: 96
                label: (i18n.revision, i18n.t("upcoming.summary_next"))
                value: page.summary.nextTitle || "—"
                detail: page.summary.nextWhen || ""
            }
        }

        Flickable {
            id: scroller
            objectName: "upcomingList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: width
            contentHeight: column.implicitHeight
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: AppScrollBar {}

            ColumnLayout {
                id: column
                width: scroller.width - Tokens.Theme.scrollGutter
                spacing: Tokens.Theme.spaceLg

                EmptyState {
                    objectName: "upcomingEmpty"
                    Layout.fillWidth: true
                    visible: !page.controller.busy && page.controller.days.length === 0
                    title: (i18n.revision, i18n.t("upcoming.empty_title"))
                    description: (i18n.revision, i18n.t("upcoming.empty_detail"))
                }

                Repeater {
                    objectName: "upcomingDays"
                    model: page.controller.days
                    delegate: ColumnLayout {
                        id: dayGroup
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: Tokens.Theme.spaceSm

                        RowLayout {
                            spacing: Tokens.Theme.spaceSm
                            Label {
                                text: dayGroup.modelData.label
                                color: dayGroup.modelData.isToday
                                       ? Tokens.Theme.accent : Tokens.Theme.textPrimary
                                font.pixelSize: Tokens.Theme.textEmpty
                                font.weight: Tokens.Theme.weightDemiBold
                            }
                            Label {
                                text: dayGroup.modelData.dateText
                                color: Tokens.Theme.textMuted
                            }
                        }

                        Repeater {
                            model: dayGroup.modelData.episodes
                            delegate: Rectangle {
                                id: card
                                required property var modelData
                                objectName: "upcomingEpisode"
                                Layout.fillWidth: true
                                implicitHeight: 104
                                radius: Tokens.Theme.radiusMd
                                color: Tokens.Theme.panel
                                border.width: Tokens.Theme.lineWidth
                                border.color: Tokens.Theme.border
                                Accessible.name: modelData.title + ", " + modelData.episodeLine

                                RowLayout {
                                    anchors.fill: parent
                                    anchors.margins: Tokens.Theme.spaceSm
                                    spacing: Tokens.Theme.spaceMd

                                    Rectangle {
                                        Layout.preferredWidth: 56
                                        Layout.preferredHeight: 84
                                        radius: Tokens.Theme.radiusSm
                                        color: Tokens.Theme.surfaceElevated
                                        clip: true
                                        Image {
                                            anchors.fill: parent
                                            source: card.modelData.poster
                                            visible: source != ""
                                            fillMode: Image.PreserveAspectCrop
                                            asynchronous: true
                                        }
                                    }

                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 4
                                        Label {
                                            Layout.fillWidth: true
                                            text: card.modelData.title
                                            color: Tokens.Theme.textPrimary
                                            font.weight: Tokens.Theme.weightDemiBold
                                            elide: Text.ElideRight
                                        }
                                        Label {
                                            Layout.fillWidth: true
                                            text: card.modelData.episodeLine
                                            color: Tokens.Theme.textSecondary
                                            elide: Text.ElideRight
                                        }
                                        Flow {
                                            Layout.fillWidth: true
                                            spacing: Tokens.Theme.spaceXs
                                            Repeater {
                                                model: card.modelData.badges
                                                delegate: Badge {
                                                    required property var modelData
                                                    text: modelData.text
                                                    tone: page.badgeTone(modelData.kind)
                                                }
                                            }
                                            Label {
                                                visible: card.modelData.provider !== ""
                                                height: 25
                                                verticalAlignment: Text.AlignVCenter
                                                text: card.modelData.provider
                                                color: Tokens.Theme.textMuted
                                                font.pixelSize: Tokens.Theme.textSmall
                                            }
                                        }
                                    }

                                    IzlekButton {
                                        objectName: "upcomingOpenShow"
                                        text: (i18n.revision, i18n.t("upcoming.open_show"))
                                        variant: "ghost"
                                        onClicked: page.tvSelected(card.modelData.tmdbId)
                                    }
                                }
                            }
                        }
                    }
                }

                ColumnLayout {
                    objectName: "upcomingAnnounced"
                    Layout.fillWidth: true
                    visible: page.controller.announced.length > 0
                    spacing: Tokens.Theme.spaceSm
                    Label {
                        text: (i18n.revision, i18n.t("upcoming.announced_title"))
                        color: Tokens.Theme.textPrimary
                        font.pixelSize: Tokens.Theme.textEmpty
                        font.weight: Tokens.Theme.weightDemiBold
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: Tokens.Theme.spaceSm
                        Repeater {
                            model: page.controller.announced
                            delegate: IzlekButton {
                                required property var modelData
                                variant: "secondary"
                                text: modelData.title + " · " + modelData.detail
                                onClicked: page.tvSelected(modelData.tmdbId)
                            }
                        }
                    }
                }

                Label {
                    Layout.fillWidth: true
                    text: (i18n.revision, i18n.t("upcoming.note"))
                    color: Tokens.Theme.textMuted
                    font.pixelSize: Tokens.Theme.textSmall
                    wrapMode: Text.WordWrap
                }
            }
        }
    }
}
