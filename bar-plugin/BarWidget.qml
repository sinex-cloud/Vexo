import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Ui

// Shows what the Vexo voice assistant is doing. Vexo writes its state to
// $XDG_RUNTIME_DIR/vexo/state.json and removes the file when it stops.
BarWidget {
  id: root
  moduleName: "sinex-cloud.vexo"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight
  visible: mode !== "off"

  property string mode: "off"
  property real until: 0
  property real now: Date.now() / 1000
  readonly property real remaining: Math.max(0, until - now)
  readonly property bool counting: mode === "listening" || mode === "asking"
  readonly property bool ending: mode === "listening" && remaining <= 5

  function apply(raw) {
    try {
      var data = JSON.parse(raw)
      root.until = Number(data.until) || 0
      root.now = Date.now() / 1000
      root.mode = String(data.mode)
    } catch (e) {
      root.mode = "off"
    }
  }

  function describe() {
    var key = mode === "listening" && ending ? "listeningEnding" : mode
    return strings.t(key).arg(Math.ceil(remaining))
  }

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  FileView {
    path: (Quickshell.env("XDG_RUNTIME_DIR") || "") + "/vexo/state.json"
    watchChanges: true
    printErrors: false
    onLoaded: root.apply(text())
    onLoadFailed: root.mode = "off"
    onFileChanged: reload()
  }

  // Ticks only while the countdown is on screen.
  Timer {
    interval: 1000
    repeat: true
    running: root.counting && root.visible
    onTriggered: root.now = Date.now() / 1000
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.mode === "working" ? "󰔟" : root.mode === "asking" ? "󰋗" : root.mode === "muted" ? "󰍭" : "󰍬"
    active: root.mode === "asking"
    dimmed: root.mode === "sleeping" || root.mode === "muted" || root.mode === "starting" || root.ending
    tooltipText: root.describe()
  }
}
