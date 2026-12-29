import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Tokens

// Side card next to the episode list: progress and figures for the open view.
Rectangle {
    id: panel
    property var summary: ({})
    property string title: ""
    property bool compact: false

    readonly property int total: summary.total || 0
    readonly property int watched: summary.watched || 0
    readonly property var topRated: summary.topRated || null

    function duration(minutes) {
        var value = Math.max(0, Math.round(minutes || 0))
        if (value < 60)
            return (i18n.revision, i18n.t("episode.minutes")).replace("{n}", value)
        return (i18n.revision, i18n.t("episode.duration_hm"))
            .replace("{h}", Math.floor(value / 60)).replace("{m}", value % 60)
    }

    implicitHeight: content.implicitHeight + 2 * Tokens.Theme.spaceMd
    radius: Tokens.Theme.radiusMd
    color: Tokens.Theme.panel
    border.width: Tokens.Theme.lineWidth
    border.color: Tokens.Theme.border
    Accessible.role: Accessible.Grouping
    Accessible.name: title

    ColumnLayout {
        id: content
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: Tokens.Theme.spaceMd
        spacing: Tokens.Theme.spaceSm

        Label {
            Layout.fillWidth: true
            text: panel.title
            color: Tokens.Theme.textPrimary
            font.pixelSize: Tokens.Theme.textBody + 1
            font.weight: Tokens.Theme.weightDemiBold
            elide: Text.ElideRight
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Tokens.Theme.spaceSm
            Label {
                objectName: "summaryWatched"
                text: panel.watched + " / " + panel.total
                color: Tokens.Theme.statsAccent
                font.pixelSize: Tokens.Theme.textHeading
                font.weight: Tokens.Theme.weightDemiBold
            }
            Label {
                Layout.fillWidth: true
                text: (i18n.revision, i18n.t("episode.watched_label"))
                color: Tokens.Theme.textSecondary
                font.pixelSize: Tokens.Theme.textSmall
                elide: Text.ElideRight
            }
            Label {
                text: panel.total > 0 ? Math.round(100 * panel.watched / panel.total) + "%" : ""
                color: Tokens.Theme.textSecondary
                font.pixelSize: Tokens.Theme.textSmall
            }
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 6
            radius: 3
            color: Tokens.Theme.surfaceElevated
            Rectangle {
                width: panel.total > 0 ? parent.width * Math.min(1, panel.watched / panel.total) : 0
                height: parent.height
                radius: 3
                color: Tokens.Theme.statsAccent
            }
        }
        GridLayout {
            Layout.fillWidth: true
            Layout.topMargin: Tokens.Theme.spaceXs
            columns: panel.compact ? 4 : 2
            columnSpacing: Tokens.Theme.spaceSm
            rowSpacing: Tokens.Theme.spaceSm
            Repeater {
                model: [
                    {label: "episode.remaining", value: panel.duration(panel.summary.remainingMinutes)},
                    {label: "episode.watched_time", value: panel.duration(panel.summary.watchedMinutes)},
                    {label: "episode.avg_rating",
                     value: panel.summary.averageRating > 0 ? "★ " + Number(panel.summary.averageRating).toFixed(1) : "—"},
                    {label: "episode.favorites", value: String(panel.summary.favorites || 0)}
                ]
                delegate: Rectangle {
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.preferredHeight: 58
                    radius: Tokens.Theme.radiusSm
                    color: Tokens.Theme.surfaceElevated
                    Accessible.name: figureLabel.text + ": " + figureValue.text
                    Column {
                        anchors.fill: parent
                        anchors.margins: Tokens.Theme.spaceSm
                        spacing: 2
                        Label {
                            id: figureLabel
                            width: parent.width
                            text: (i18n.revision, i18n.t(modelData.label))
                            color: Tokens.Theme.textMuted
                            font.pixelSize: Tokens.Theme.textSmall
                            elide: Text.ElideRight
                        }
                        Label {
                            id: figureValue
                            width: parent.width
                            text: modelData.value
                            color: Tokens.Theme.textPrimary
                            font.pixelSize: Tokens.Theme.textBody + 1
                            font.weight: Tokens.Theme.weightDemiBold
                            elide: Text.ElideRight
                        }
                    }
                }
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            visible: !!panel.topRated
            spacing: 2
            Label {
                Layout.fillWidth: true
                text: (i18n.revision, i18n.t("episode.top_rated"))
                color: Tokens.Theme.textMuted
                font.pixelSize: Tokens.Theme.textSmall
            }
            Label {
                objectName: "summaryTopRated"
                Layout.fillWidth: true
                text: panel.topRated
                      ? panel.topRated.code + "  " + panel.topRated.name + "  ★ "
                        + Number(panel.topRated.rating).toFixed(1)
                      : ""
                color: Tokens.Theme.textPrimary
                font.pixelSize: Tokens.Theme.textSmall + 1
                elide: Text.ElideRight
            }
        }
        Label {
            Layout.fillWidth: true
            text: (i18n.revision, i18n.t("episode.rating_source"))
            color: Tokens.Theme.textMuted
            font.pixelSize: Tokens.Theme.textSmall - 1
            wrapMode: Text.WordWrap
        }
    }
}
