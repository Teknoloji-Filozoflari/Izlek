import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Tokens

Rectangle {
    id: page
    property string pageTitle: (i18n.revision, i18n.t("page.statistics"))
    property var statisticsModelController
    property var yearModelController
    signal yearReviewRequested()
    color: Tokens.Theme.page
    function refreshDashboard() {
        statisticsModelController.refresh()
        if (yearModelController)
            yearModelController.refresh()
    }
    Component.onCompleted: refreshDashboard()
    onVisibleChanged: { if (visible) refreshDashboard() }
    AppScrollView {
        anchors.fill: parent
        anchors.margins: Tokens.Theme.spaceLg
        // The bar runs in the margin, beside the content.
        anchors.rightMargin: Tokens.Theme.spaceLg - Tokens.Theme.scrollGutter
        rightPadding: Tokens.Theme.scrollGutter
        contentWidth: availableWidth
        clip: true
        ColumnLayout {
            width: parent.width
            spacing: Tokens.Theme.spaceLg
            Label { text: page.pageTitle; color: Tokens.Theme.textPrimary; font.pixelSize: Tokens.Theme.textHeading; font.weight: Tokens.Theme.weightDemiBold }
            Rectangle {
                id: yearBanner
                objectName: "yearReviewBanner"
                readonly property var banner: page.yearModelController ? page.yearModelController.banner : ({})
                visible: !!banner.visible
                Layout.fillWidth: true
                implicitHeight: bannerRow.implicitHeight + 2 * Tokens.Theme.spaceMd
                radius: Tokens.Theme.radiusMd
                border.color: Tokens.Theme.accent
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: Tokens.Theme.accentSurface }
                    GradientStop { position: 1; color: Tokens.Theme.panelElevated }
                }
                RowLayout {
                    id: bannerRow
                    anchors.fill: parent
                    anchors.margins: Tokens.Theme.spaceMd
                    spacing: Tokens.Theme.spaceMd
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Label { Layout.fillWidth: true; text: yearBanner.banner.title || ""; color: Tokens.Theme.textPrimary; font.pixelSize: Tokens.Theme.textBody + 2; font.weight: Tokens.Theme.weightDemiBold; elide: Text.ElideRight }
                        Label { Layout.fillWidth: true; text: yearBanner.banner.detail || ""; color: Tokens.Theme.textSecondary; elide: Text.ElideRight }
                    }
                    IzlekButton {
                        objectName: "yearReviewOpen"
                        text: (i18n.revision, i18n.t("year_review.banner_open"))
                        onClicked: page.yearReviewRequested()
                    }
                }
            }
            AppBusyIndicator { visible: statisticsModelController.busy; running: visible }
            Label { visible: !!statisticsModelController.error; text: statisticsModelController.error; color: Tokens.Theme.textSecondary }
            StatisticsPanel {
                objectName: "dashboardStats"
                Layout.fillWidth: true
                stats: statisticsModelController.stats
            }
        }
    }
}
