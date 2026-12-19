import QtQuick

// Settles a poster grid on a row boundary after the user scrolls, so the top
// row shows whole cards. The end of the content is a resting place too: the
// last row then sits at the bottom of the view instead of leaving an empty
// band below it (a bottom margin that forced every stop onto a row did that).
NumberAnimation {
    id: snap
    property var view: null
    target: view
    property: "contentY"
    duration: 160
    easing.type: Easing.OutCubic

    function settle() {
        if (!view || view.cellHeight <= 0)
            return
        var top = view.originY
        var end = top + Math.max(0, view.contentHeight - view.height)
        var y = view.contentY
        var row = top + Math.round((y - top) / view.cellHeight) * view.cellHeight
        var target = Math.max(top, Math.min(row, end))
        if (Math.abs(end - y) < Math.abs(target - y))
            target = end
        if (Math.abs(target - y) < 0.5)
            return
        stop()
        from = y
        to = target
        start()
    }

    property Connections _viewEvents: Connections {
        target: snap.view
        function onMovementStarted() { snap.stop() }
        function onMovementEnded() { snap.settle() }
    }
}
