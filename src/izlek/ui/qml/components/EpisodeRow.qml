import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Tokens

// One compact episode row: code, title and date, TMDb rating, runtime,
// favourite and watched mark. Clicking the row shows the episode summary.
Rectangle {
    id: row
    property int season: 0
    property int number: 0
    property string code: ""
    property string name: ""
    property string date: ""
    property bool aired: true
    property string overview: ""
    property int runtime: 0
    property real rating: 0
    property int votes: 0
    property bool watched: false
    property bool favorite: false
    property bool expanded: false
    property bool actionsEnabled: true
    signal watchedToggled(bool watched)
    signal favoriteToggled(bool favorite)

    readonly property int baseHeight: 56
    implicitHeight: baseHeight + (expanded ? overviewLabel.implicitHeight + Tokens.Theme.spaceSm : 0)
    radius: Tokens.Theme.radiusSm
    color: hover.hovered ? Tokens.Theme.hoverSurface
         : watched ? Qt.rgba(Tokens.Theme.statsAccent.r, Tokens.Theme.statsAccent.g,
                             Tokens.Theme.statsAccent.b, Tokens.Theme.isLight ? 0.08 : 0.05)
         : Tokens.Theme.panel
    border.color: Tokens.Theme.border
    border.width: Tokens.Theme.lineWidth
    clip: true

    HoverHandler { id: hover }
    TapHandler {
        onTapped: row.expanded = !row.expanded
    }

    Rectangle {
        width: 3
        height: row.baseHeight - 16
        x: 0
        y: 8
        radius: 2
        visible: row.watched
        color: Tokens.Theme.statsAccent
    }

    RowLayout {
        id: line
        x: Tokens.Theme.spaceSm
        width: parent.width - Tokens.Theme.spaceSm - Tokens.Theme.spaceXs
        height: row.baseHeight
        spacing: Tokens.Theme.spaceSm

        Rectangle {
            Layout.preferredWidth: codeLabel.implicitWidth + 14
            Layout.preferredHeight: 24
            radius: 6
            color: Tokens.Theme.surfaceElevated
            border.width: Tokens.Theme.lineWidth
            border.color: Tokens.Theme.border
            Label {
                id: codeLabel
                anchors.centerIn: parent
                text: row.code
                color: Tokens.Theme.textSecondary
                font.pixelSize: Tokens.Theme.textSmall
                font.family: "monospace"
                font.weight: Tokens.Theme.weightMedium
            }
        }
        // Name and air date on the first line; the summary fills the rest of
        // the row's width on the second, up to the rating column.
        ColumnLayout {
            Layout.fillWidth: true
            Layout.minimumWidth: 80
            Layout.alignment: Qt.AlignVCenter
            spacing: 2
            RowLayout {
                Layout.fillWidth: true
                spacing: Tokens.Theme.spaceXs
                TextMetrics {
                    id: nameMetrics
                    font: nameLabel.font
                    text: nameLabel.text
                }
                Label {
                    id: nameLabel
                    // Full title width, shrinking (with an ellipsis) only when the
                    // row is too narrow for it.
                    Layout.maximumWidth: Math.ceil(nameMetrics.advanceWidth) + 2
                    Layout.fillWidth: true
                    text: row.name
                    color: row.aired ? Tokens.Theme.textPrimary : Tokens.Theme.textSecondary
                    font.pixelSize: Tokens.Theme.textBody
                    font.weight: Tokens.Theme.weightDemiBold
                    elide: Text.ElideRight
                }
                Label {
                    objectName: "episodeDate"
                    text: "·  " + (row.date || (i18n.revision, i18n.t("episode.no_date")))
                    color: Tokens.Theme.textMuted
                    font.pixelSize: Tokens.Theme.textSmall
                }
                Rectangle {
                    visible: !row.aired
                    Layout.preferredWidth: notAiredLabel.implicitWidth + 12
                    Layout.preferredHeight: 18
                    radius: 9
                    color: Tokens.Theme.warningSurface
                    Label {
                        id: notAiredLabel
                        anchors.centerIn: parent
                        text: (i18n.revision, i18n.t("episode.not_aired"))
                        color: Tokens.Theme.warning
                        font.pixelSize: Tokens.Theme.textSmall - 1
                        font.weight: Tokens.Theme.weightMedium
                    }
                }
                Item { Layout.fillWidth: true }
            }
            Label {
                objectName: "episodeOverviewLine"
                Layout.fillWidth: true
                visible: !row.expanded && row.overview.length > 0
                text: row.overview.replace(/\s+/g, " ")
                color: Tokens.Theme.textSecondary
                font.pixelSize: Tokens.Theme.textSmall
                maximumLineCount: 1
                elide: Text.ElideRight
            }
        }
        Item {
            // Fixed column so ratings line up even when an episode has none.
            Layout.preferredWidth: 58
            Layout.preferredHeight: 24
            Rectangle {
                objectName: "episodeRating"
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                visible: row.votes > 0 && row.rating > 0
                width: ratingLabel.implicitWidth + 12
                height: 22
                radius: 6
                color: Tokens.Theme.statsAccent
                Label {
                    id: ratingLabel
                    anchors.centerIn: parent
                    text: "★ " + row.rating.toFixed(1)
                    color: Tokens.Theme.statsAccentText
                    font.pixelSize: Tokens.Theme.textSmall
                    font.weight: Tokens.Theme.weightDemiBold
                }
                Hint {
                    shown: ratingHover.hovered
                    text: (i18n.revision, i18n.t("episode.rating_tip")).replace("{votes}", row.votes)
                }
                HoverHandler { id: ratingHover }
            }
        }
        Label {
            Layout.preferredWidth: 50
            horizontalAlignment: Text.AlignRight
            text: row.runtime > 0
                  ? (i18n.revision, i18n.t("episode.minutes")).replace("{n}", row.runtime) : ""
            color: Tokens.Theme.textMuted
            font.pixelSize: Tokens.Theme.textSmall
        }
        AbstractButton {
            id: heart
            objectName: "episodeFavorite"
            Layout.preferredWidth: 32
            Layout.preferredHeight: 32
            enabled: row.actionsEnabled
            hoverEnabled: true
            focusPolicy: Qt.StrongFocus
            Accessible.role: Accessible.CheckBox
            Accessible.checkable: true
            Accessible.checked: row.favorite
            Accessible.name: row.name + " · " + (row.favorite
                             ? (i18n.revision, i18n.t("episode.favorite_remove"))
                             : (i18n.revision, i18n.t("episode.favorite_add")))
            Hint {
                shown: parent.hovered
                delay: 400
                text: row.favorite ? (i18n.revision, i18n.t("episode.favorite_remove"))
                                   : (i18n.revision, i18n.t("episode.favorite_add"))
            }
            onClicked: row.favoriteToggled(!row.favorite)
            background: Rectangle {
                radius: width / 2
                color: heart.hovered ? Tokens.Theme.surfaceElevated : "transparent"
                border.width: heart.activeFocus ? Tokens.Theme.focusWidth : 0
                border.color: Tokens.Theme.accent
            }
            contentItem: Text {
                text: row.favorite ? "♥" : "♡"
                color: row.favorite ? Tokens.Theme.danger
                     : heart.hovered ? Tokens.Theme.textPrimary : Tokens.Theme.textMuted
                font.pixelSize: 17
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                opacity: heart.enabled ? 1 : 0.5
            }
        }
        EpisodeCheck {
            objectName: "episodeWatched"
            episodeName: row.name
            checked: row.watched
            enabled: row.actionsEnabled
            onClicked: row.watchedToggled(!row.watched)
        }
    }
    Label {
        id: overviewLabel
        visible: row.expanded
        x: Tokens.Theme.spaceSm + codeLabel.implicitWidth + 14 + Tokens.Theme.spaceSm
        y: row.baseHeight - 4
        width: row.width - x - Tokens.Theme.spaceMd
        text: row.overview || (i18n.revision, i18n.t("episode.no_overview"))
        color: Tokens.Theme.textSecondary
        font.pixelSize: Tokens.Theme.textSmall
        wrapMode: Text.WordWrap
    }
}
