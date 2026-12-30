import QtQuick
import QtQuick.Templates as T
import "../theme" as Tokens

T.BusyIndicator {
    id: control
    implicitWidth: 40
    implicitHeight: 40
    padding: 2

    contentItem: Item {
        id: ring
        readonly property real size: Math.min(width, height)
        opacity: control.running ? 1 : 0
        RotationAnimation on rotation {
            running: control.running && control.visible
            loops: Animation.Infinite
            from: 0
            to: 360
            duration: 1100
        }
        Repeater {
            model: 8
            Rectangle {
                required property int index
                readonly property real angle: index * Math.PI / 4
                width: Math.max(3, ring.size * 0.14)
                height: width
                radius: width / 2
                x: ring.width / 2 + Math.cos(angle) * (ring.size - width) / 2 - width / 2
                y: ring.height / 2 + Math.sin(angle) * (ring.size - width) / 2 - height / 2
                color: Tokens.Theme.accent
                opacity: 0.15 + 0.85 * index / 7
            }
        }
    }
}
