import QtQuick
import Dafri.Kit

// 盘前清单(shell/checklist_store,条目在 shell/checklist_rules):逐条过一遍的核对项,勾选只记今天(美东日期)。
// 只看、只勾:不问引擎,不挡单、不发单。
Column {
    id: root
    property var store: null
    readonly property var m: store ? store.model : ({})
    width: parent ? parent.width : 400
    Component.onCompleted: if (store) store.refresh()
    // 摆着过了美东午夜:换成新的一天
    Timer { interval: 60000; repeat: true; running: !!root.store; onTriggered: root.store.refresh() }

    // 头一行:日期与进度,右边「清空」
    Item {
        width: parent.width
        height: Math.max(headRow.implicitHeight, resetBtn.height) + 8
        Row {
            id: headRow
            x: 2
            spacing: 8
            anchors.verticalCenter: resetBtn.verticalCenter
            Label { text: root.m.dateText || ""; size: 11; weight: Theme.weightSemibold; color: Theme.labelSecondary }
            Label { text: root.m.progress || ""; size: 11; color: Theme.labelSecondary; tnum: true }
        }
        Button { id: resetBtn; anchors.right: parent.right; kind: "text"; small: true; text: "清空今天的勾选"; enabled: (root.m.done || 0) > 0; onClicked: if (root.store) root.store.reset() }
    }

    Repeater {
        model: root.m.sections || []
        Column {
            id: sec
            required property var modelData
            width: root.width
            bottomPadding: 12
            spacing: 7
            Row {
                x: 2
                spacing: 6
                Label { text: sec.modelData.title || ""; size: 12.5; weight: Theme.weightSemibold }
                Label { text: sec.modelData.progress || ""; size: 11; color: Theme.labelSecondary; tnum: true; anchors.verticalCenter: parent.verticalCenter }
            }
            Repeater {
                model: sec.modelData.items || []
                // 一条:左边勾选框,右边可折行的字;点整行都算
                Item {
                    id: line
                    required property var modelData
                    x: 2
                    width: sec.width - 4
                    height: Math.max(16, lineText.implicitHeight)
                    Rectangle {
                        id: box
                        y: 1
                        width: 16; height: 16; radius: 4
                        color: line.modelData.done ? Theme.blue : Theme.bgControl
                        border.width: line.modelData.done ? 0 : 1
                        border.color: Theme.separatorOpaque
                        Text { anchors.centerIn: parent; visible: !!line.modelData.done; text: "✓"; color: "#ffffff"; font.pixelSize: 11; font.weight: Theme.weightHeavy }
                    }
                    Label {
                        id: lineText
                        x: 24
                        width: line.width - 24
                        wrap: true
                        text: line.modelData.text || ""
                        size: 12
                        css: 1.5
                        color: line.modelData.done ? Theme.labelSecondary : Theme.label
                    }
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: if (root.store) root.store.toggle(line.modelData.id, !line.modelData.done) }
                }
            }
        }
    }
    Hint { width: parent.width; topPadding: 0; text: root.m.scope || "" }
}
