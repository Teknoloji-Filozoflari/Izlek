import QtQuick
import QtQuick.Controls
import "../theme" as Tokens

// Themed dialog header. Without it native styles (Windows) draw their own
// light title bar that does not match the dark theme.
Label {
    color: Tokens.Theme.textPrimary
    font.pixelSize: Tokens.Theme.textEmpty
    font.weight: Tokens.Theme.weightDemiBold
    elide: Text.ElideRight
    padding: Tokens.Theme.spaceLg
    bottomPadding: 0
    background: Item {}
}
