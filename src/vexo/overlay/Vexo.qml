import QtQuick
import QtQuick.Shapes
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons

// The Vexo voice assistant, drawn as a V of seven sound bars just under the bar.
// Vexo writes $XDG_RUNTIME_DIR/vexo/state.json (about 12 times a second while it
// listens) and deletes it when it stops; this reads it and draws. Nothing here
// takes input: clicks go straight through to whatever is below.
Item {
  id: root

  property string mode: "off"
  property real until: 0
  property real span: 0
  property real level: 0
  property string text: ""
  property string step: ""
  property string by: ""
  property string textBy: ""
  property real textUntil: 0

  property real now: Date.now() / 1000
  property real phase: 0
  property real smooth: 0

  readonly property bool awake: mode === "listening" || mode === "asking"
  readonly property bool textShown: text !== "" && now < textUntil
  readonly property bool local: textShown && textBy === "Vexo" && mode === "sleeping"  // Vexo ran a command itself: teal, not the AI's amber
  // The AI has answered and its reply is on screen: green "CLAUDE · DONE", not amber "WORKING" any more.
  readonly property bool aiDone: textShown && textBy !== "" && textBy !== "Vexo" && mode !== "asking"
  readonly property string face: aiDone ? "done" : mode  // what colours and words show; mode still drives the motion
  readonly property bool animating: mode !== "off" && (awake || mode === "working" || mode === "starting" || textShown)
  // Asleep it vanishes; waking, a reply or an error brings it back.
  readonly property bool wanted: mode !== "off" && (mode !== "sleeping" || textShown)
  readonly property real remaining: Math.max(0, until - now)

  readonly property int bars: 7
  readonly property int barWidth: Style.space(5)
  readonly property int barStep: Style.space(8)
  readonly property int dot: Style.space(5)
  readonly property int tallest: Style.space(24)
  readonly property int vDepth: Style.space(5)  // how far each bar sits above the one nearer the middle
  readonly property int pad: Style.space(12)
  readonly property int maxTextWidth: Style.space(420)

  // Left, middle, right of the V for each state. A listening V is cyan to violet to coral.
  readonly property var palette: ({
    "listening": ["#35e0d0", "#8a6bff", "#ff6f91"],
    "asking": ["#ff9a62", "#ff6f91", "#c85bff"],
    "working": ["#ffd166", "#ffb347", "#ff7a45"],
    "done": ["#a6e84f", "#6fe08a", "#43d675"],
    "starting": ["#8a6bff", "#8a6bff", "#8a6bff"],
    "sleeping": ["#35e0d0", "#8a6bff", "#ff6f91"],
    "muted": ["#8b8b98", "#8b8b98", "#8b8b98"]
  })

  function mix(a, b, t) {
    var x = Qt.color(a), y = Qt.color(b)
    return Qt.rgba(x.r + (y.r - x.r) * t, x.g + (y.g - x.g) * t, x.b + (y.b - x.b) * t, 1)
  }

  function colorOf(i, m) {
    var stops = palette[m] || palette["sleeping"]
    var t = i / (bars - 1)
    return t < 0.5 ? mix(stops[0], stops[1], t * 2) : mix(stops[1], stops[2], (t - 0.5) * 2)
  }

  function lengthOf(i) {
    var t = phase
    if (mode === "listening") {
      var voice = smooth * (0.55 + 0.45 * Math.abs(Math.sin(t * 9 + i * 1.7)))
      return dot + Style.space(3) + Style.space(2) * Math.sin(t * 2 + i * 0.8) + (tallest - dot) * voice
    }
    if (mode === "working" || mode === "starting") return dot + Style.space(12) * (0.5 + 0.5 * Math.sin(t * 6 - i * 0.9))
    if (mode === "asking") return dot + Style.space(7) * (0.5 + 0.5 * Math.sin(t * 2.4))
    return dot
  }

  function apply(raw) {
    try {
      var data = JSON.parse(raw)
      root.now = Date.now() / 1000
      root.until = Number(data.until) || 0
      root.span = Number(data.span) || 0
      root.level = Number(data.level) || 0
      root.text = String(data.text || "")
      root.step = String(data.step || "")
      root.by = String(data.by || "")
      root.textBy = String(data.text_by || "")
      root.textUntil = Number(data.text_until) || 0
      root.mode = String(data.mode)
    } catch (e) {
      root.mode = "off"
    }
  }

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  // Where the AI is about to click: tools.click writes marker.json (screenshot coordinates on one monitor)
  // just before the pointer jumps there, and a ring shrinks onto the spot for a moment.
  property real markerX: 0
  property real markerY: 0
  property string markerMonitor: ""
  property real markerAt: 0
  property real markerAge: 99
  property bool markerSeen: false
  readonly property bool markerShown: markerAge < 1.1

  FileView {
    id: markerView
    path: (Quickshell.env("XDG_RUNTIME_DIR") || "") + "/vexo/marker.json"
    watchChanges: true
    printErrors: false
    onLoaded: {
      try {
        var d = JSON.parse(text())
        root.markerSeen = true
        root.markerX = Number(d.x) || 0
        root.markerY = Number(d.y) || 0
        root.markerMonitor = String(d.monitor || "")
        root.markerAt = Number(d.at) || 0
        root.markerAge = Date.now() / 1000 - root.markerAt
      } catch (e) {
        root.markerAge = 99
      }
    }
    onFileChanged: reload()
    onLoadFailed: root.markerSeen = false
  }

  // Vexo may start after the shell: until the marker file exists, look for it every two seconds.
  Timer {
    interval: 2000
    repeat: true
    running: !root.markerSeen
    onTriggered: markerView.reload()
  }

  Timer {
    interval: 16
    repeat: true
    running: root.markerShown
    onTriggered: root.markerAge = Date.now() / 1000 - root.markerAt
  }

  Variants {
    model: Quickshell.screens

    PanelWindow {
      required property var modelData
      screen: modelData
      visible: root.markerShown && (root.markerMonitor === "" || modelData.name === root.markerMonitor)
      anchors { top: true; bottom: true; left: true; right: true }
      exclusionMode: ExclusionMode.Ignore
      color: "transparent"
      mask: Region {}  // clicks go through
      WlrLayershell.layer: WlrLayer.Overlay
      WlrLayershell.namespace: "vexo-marker"
      WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

      // A cursor arrow glides in from the upper left onto the spot, presses once and fades.
      // Its tip is exactly the point that is about to be clicked.
      Item {
        id: spot
        readonly property real age: root.markerAge
        readonly property real flight: Math.min(1, age / 0.24)
        readonly property real eased: 1 - Math.pow(1 - flight, 3)
        readonly property real press: Math.max(0, Math.min(1, (age - 0.24) / 0.18))
        x: root.markerX - 56 * (1 - eased)
        y: root.markerY - 40 * (1 - eased)
        opacity: Math.min(1, age / 0.1) * (age < 0.65 ? 1 : Math.max(0, 1 - (age - 0.65) / 0.4))

        Repeater {
          model: [{ "dx": 2, "dy": 3, "fill": "#59000000", "line": "#00000000" },
                  { "dx": 0, "dy": 0, "fill": "#8a6bff", "line": "#ffffff" }]
          Shape {
            required property var modelData
            x: modelData.dx
            y: modelData.dy
            scale: Style.space(1.7) * (1 - 0.16 * Math.sin(Math.PI * spot.press))
            transformOrigin: Item.TopLeft
            preferredRendererType: Shape.CurveRenderer

            ShapePath {
              fillColor: modelData.fill
              strokeColor: modelData.line
              strokeWidth: 1.4
              joinStyle: ShapePath.RoundJoin
              fillGradient: modelData.line === "#00000000" ? null : cursorGradient
              PathSvg { path: "M0,0 L0,17 L4.4,13 L7.4,20 L10.2,18.8 L7.3,12 L12.6,12 Z" }
            }
          }
        }

        LinearGradient {
          id: cursorGradient
          x1: 0
          y1: 0
          x2: 13
          y2: 20
          GradientStop { position: 0; color: "#35e0d0" }
          GradientStop { position: 0.55; color: "#8a6bff" }
          GradientStop { position: 1; color: "#ff6f91" }
        }
      }
    }
  }

  FileView {
    path: (Quickshell.env("XDG_RUNTIME_DIR") || "") + "/vexo/state.json"
    watchChanges: true
    printErrors: false
    onLoaded: root.apply(text())
    onLoadFailed: root.mode = "off"
    onFileChanged: reload()
  }

  // Runs only while something moves; a sleeping V costs nothing.
  Timer {
    interval: 33
    repeat: true
    running: root.animating
    onTriggered: {
      root.now = Date.now() / 1000
      root.phase += 0.033
      root.smooth += (root.awake ? root.level : 0) > root.smooth
        ? (root.level - root.smooth) * 0.6
        : ((root.awake ? root.level : 0) - root.smooth) * 0.25
    }
  }

  PanelWindow {
    visible: root.mode !== "off" && (root.wanted || pill.opacity > 0)
    anchors.top: true
    exclusionMode: ExclusionMode.Normal
    exclusiveZone: 0  // sit below the bar, never push windows around
    implicitWidth: Style.space(640)
    implicitHeight: Style.space(130)
    color: "transparent"
    mask: Region {}  // clicks go through
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "vexo-overlay"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

    Rectangle {
      id: pill
      readonly property bool wordy: header.text !== "" || body.text !== ""
      readonly property color tint: root.local ? "#35e0d0" : root.colorOf(3, root.face)
      anchors.horizontalCenter: parent.horizontalCenter
      anchors.top: parent.top
      anchors.topMargin: Style.space(8)
      width: root.pad * 2 + vee.width + (wordy ? Style.space(14) + words.width : 0)
      height: Math.max(Style.space(46), words.height + root.pad * 1.5)
      radius: Math.min(height / 2, Style.space(20))
      color: Util.alpha(Commons.Color.background, 0.92)
      border.width: 1
      border.color: Util.alpha(tint, root.mode === "sleeping" && !root.local && !root.aiDone ? 0.25 : 0.7)
      opacity: root.wanted ? 1 : 0

      Behavior on width { NumberAnimation { duration: Style.duration(180); easing.type: Easing.OutCubic } }
      Behavior on height { NumberAnimation { duration: Style.duration(180); easing.type: Easing.OutCubic } }
      Behavior on opacity { NumberAnimation { duration: Style.duration(180); easing.type: Easing.OutCubic } }
      Behavior on border.color { ColorAnimation { duration: Style.duration(180) } }

      // The V: seven bars whose middles sit on a V, so it is a V even at rest and it
      // stretches and shivers when you talk.
      Item {
        id: vee
        x: root.pad
        anchors.verticalCenter: parent.verticalCenter
        width: (root.bars - 1) * root.barStep + root.barWidth
        height: Style.space(34)

        Repeater {
          model: root.bars
          Rectangle {
            required property int index
            readonly property real len: root.lengthOf(index)
            width: root.barWidth
            height: len
            radius: width / 2
            x: index * root.barStep
            y: vee.height / 2 + (1.5 - Math.abs(index - 3) + 1.5) * root.vDepth - height / 2
            color: root.colorOf(index, root.face)
            Behavior on height { NumberAnimation { duration: Style.duration(70) } }
            Behavior on color { ColorAnimation { duration: Style.duration(200) } }
          }
        }
      }

      Column {
        id: words
        x: root.pad + vee.width + Style.space(14)
        anchors.verticalCenter: parent.verticalCenter
        spacing: Style.space(2)
        width: Math.min(root.maxTextWidth, Math.max(headerMetrics.advanceWidth, bodyMetrics.advanceWidth))

        Text {
          id: header
          textFormat: Text.PlainText
          width: parent.width
          visible: text !== ""
          // Who is doing it: "CLAUDE · WORKING" while the AI works, "CLAUDE · DONE" once it has answered, "VEXO" for a
          // command Vexo ran itself.
          text: root.aiDone ? root.textBy + " · " + strings.t("done")
              : root.mode === "working" && root.by !== "" ? root.by + " · " + strings.t("working")
              : (root.textShown && root.textBy !== "" && root.mode !== "asking") ? root.textBy
              : ["starting", "listening", "working", "asking", "muted"].indexOf(root.mode) >= 0 ? strings.t(root.mode) : ""
          color: pill.tint
          font.family: Style.font.family
          font.pixelSize: Style.font.caption
          font.bold: true
          font.letterSpacing: 1
          font.capitalization: Font.AllUppercase
        }
        Text {
          id: body
          textFormat: Text.PlainText
          width: parent.width
          visible: text !== ""
          text: root.mode === "working" && root.step !== "" && !root.aiDone ? root.step : (root.textShown ? root.text : "")
          color: Commons.Color.popups.text
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          wrapMode: Text.WordWrap
          maximumLineCount: 4
          elide: Text.ElideRight
        }
      }

      // Time left before it falls asleep: a hairline that drains.
      Rectangle {
        visible: root.awake && root.span > 0
        x: pill.radius
        y: pill.height - Style.space(4)
        height: Math.max(1, Style.space(2))
        radius: height / 2
        width: Math.max(0, (pill.width - pill.radius * 2) * Math.min(1, root.remaining / Math.max(1, root.span)))
        color: Util.alpha(pill.tint, root.remaining <= 5 ? 0.9 : 0.45)
      }
    }

    TextMetrics {
      id: headerMetrics
      font.family: Style.font.family
      font.pixelSize: Style.font.caption
      font.bold: true
      font.letterSpacing: 1
      font.capitalization: Font.AllUppercase
      text: header.text
    }
    TextMetrics {
      id: bodyMetrics
      font.family: Style.font.family
      font.pixelSize: Style.font.body
      text: body.text
    }
  }
}
