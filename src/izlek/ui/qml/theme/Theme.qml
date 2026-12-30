pragma Singleton
import QtQuick

QtObject {
    property string mode: "dark"
    readonly property bool isLight: mode === "light"
    // What the appearance settings replace; empty in the components gallery.
    property var chosen: ({})
    readonly property bool backed: chosen.backed === true
    readonly property real veil: chosen.veil || 0
    readonly property real corners: chosen.corners === undefined ? 1 : chosen.corners
    readonly property int lineWidth: chosen.lineWidth === undefined ? 1 : chosen.lineWidth
    readonly property int focusWidth: lineWidth > 1 ? lineWidth + 1 : 2

    // Dark palette: Refined midnight blue — dusk surfaces with the brand teal accent.
    readonly property color background: chosen.background || (isLight ? "#EEF1F5" : "#0C1018")
    readonly property color surface: chosen.surface || (isLight ? "#FFFFFF" : "#151B28")
    readonly property color surfaceElevated: chosen.elevated || (isLight ? "#F4F7FB" : "#1C2435")
    // Pages let a chosen background through; panels on them do so in part.
    readonly property color page: backed ? "transparent" : background
    readonly property color panel: seen(surface)
    readonly property color panelElevated: seen(surfaceElevated)
    readonly property color panelSidebar: seen(sidebar)
    readonly property color border: chosen.border || (isLight ? "#D0D8E2" : "#2A3448")
    readonly property color textPrimary: chosen.text || (isLight ? "#15202B" : "#F0F3FA")
    readonly property color textSecondary: chosen.textSoft || (isLight ? "#4A5A6D" : "#A3B0C4")
    readonly property color textMuted: chosen.textMuted || (isLight ? "#748396" : "#7A879C")
    readonly property color accent: chosen.accent || (isLight ? "#1A8F7A" : "#62C7B4")
    readonly property color success: isLight ? "#2F9B6A" : "#78C59B"
    readonly property color warning: isLight ? "#C4881C" : "#E5B869"
    readonly property color danger: isLight ? "#C24B55" : "#F0353C"
    readonly property color accentText: chosen.accentText || (isLight ? "#F4FFFB" : "#0C1018")
    readonly property color accentSurface: chosen.accentSurface || (isLight ? "#D7F0EA" : "#163330")
    readonly property color successSurface: isLight ? "#DCF0E5" : "#1E2E28"
    readonly property color warningSurface: isLight ? "#F7ECD4" : "#2E2818"
    readonly property color dangerSurface: isLight ? "#F5DDE0" : "#2E1E22"
    readonly property color sidebar: chosen.sidebar || (isLight ? "#E6EBF1" : "#10151F")
    readonly property color hoverSurface: chosen.hover || (isLight ? "#E4EAF1" : "#1E2636")
    readonly property color skeleton: chosen.skeleton || (isLight ? "#D8DFE8" : "#222B3C")
    readonly property color scrim: Qt.rgba(background.r, background.g, background.b, 0xB8 / 0xFF)
    readonly property color statsAccent: isLight ? "#C99712" : "#FFCC45"
    readonly property color statsAccentText: isLight ? "#FFF8E8" : "#241D0C"
    readonly property color chartBlue: isLight ? "#3F6FBF" : "#6B8FC4"

    readonly property int spaceXs: 6
    readonly property int spaceSm: 10
    readonly property int spaceMd: 16
    readonly property int spaceLg: 24
    readonly property int spaceXl: 32
    readonly property int space2xl: 40
    readonly property int radiusSm: rounded(8)
    readonly property int radiusMd: rounded(12)
    readonly property int radiusLg: rounded(20)
    readonly property int textSmall: 12
    readonly property int textBody: 14
    readonly property int textEmpty: 18
    readonly property int textBrand: 20
    readonly property int textHeading: 24
    readonly property int textStat: 28
    readonly property int weightMedium: Font.Medium
    readonly property int weightDemiBold: Font.DemiBold
    readonly property int animationFast: 120
    readonly property int animationNormal: 180
    readonly property int sidebarExpanded: 228
    readonly property int sidebarCompact: 76
    readonly property int cardWidth: 164
    readonly property int cardCompactWidth: 142
    readonly property int posterHeight: 246
    readonly property int cardTitleHeight: 40
    readonly property int cardInfoHeight: 90
    readonly property int cardHeight: posterHeight + cardInfoHeight
    readonly property int gridGap: 14
    readonly property int scrollGutter: 14
    readonly property int controlHeight: 42
    readonly property int navItemSize: 48
    readonly property int posterProgressHeight: 4

    // The line icons are light; the light theme has the same ones in dark.
    function icon(source) {
        return isLight ? String(source).replace("/icons/", "/icons/light/") : source
    }
    function seen(color) {
        return backed ? Qt.rgba(color.r, color.g, color.b, chosen.panelOpacity) : color
    }
    function rounded(radius) {
        return Math.min(chosen.largestRadius || radius, Math.round(radius * corners))
    }
}
