import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts

ApplicationWindow {
    id: window
    objectName: "omadesktopWindow"
    visible: true
    readonly property int compactWidth: Math.min(850, Screen.width > 0 ? Screen.width - 32 : 850)
    readonly property int compactHeight: Math.min(560, Screen.height > 0 ? Screen.height - 80 : 560)
    width: compactWidth
    height: compactHeight
    minimumWidth: compactWidth
    maximumWidth: compactWidth
    minimumHeight: compactHeight
    maximumHeight: compactHeight
    title: "Omadesktop"
    color: theme.background
    Material.theme: theme.dark ? Material.Dark : Material.Light
    Material.accent: theme.accent
    Material.roundedScale: theme.radius
    palette.windowText: theme.foreground
    palette.text: theme.foreground

    property int selectedIndex: 0
    readonly property var selected: backend.layouts[selectedIndex] || null
    property string pendingName: ""
    property int pendingDesktop: 0
    property bool layoutSaved: false
    property int appliedDesktop: 0
    readonly property var currentLocale: Qt.locale(translator.localeName)
    readonly property string status: layoutSaved ? qsTr("Layout saved.")
        : appliedDesktop > 0 ? qsTr("Layout applied to desktop %1.").arg(appliedDesktop.toLocaleString(currentLocale))
        : ""
    property bool capturing: captureDelay.running || (!visible && backend.busy)
    readonly property bool idle: !backend.busy && !capturing

    function openSave() {
        layoutSaved = false
        appliedDesktop = 0
        nameField.text = pendingName
        saveDialog.open()
    }

    function saveSelection() {
        const name = nameField.text.trim()
        if (!name.length)
            return
        pendingName = name
        saveDialog.close()
        backend.prepareCapture()
    }

    function applySelection() {
        if (!idle || !selected)
            return
        layoutSaved = false
        appliedDesktop = 0
        destination.focus = false
        backend.apply(selected.id, destination.value)
    }

    Component.onCompleted: backend.refresh()
    onClosing: close => {
        close.accepted = idle
        if (close.accepted)
            Qt.quit()
    }

    Timer {
        id: captureDelay
        // Let the compositor unmap this window and settle the underlying tiles.
        interval: 260
        onTriggered: backend.capture(window.pendingName, window.pendingDesktop)
    }

    Connections {
        target: backend
        function onCaptureReady(desktop) {
            window.pendingDesktop = desktop
            window.hide()
            captureDelay.start()
        }

        function onCaptureFinished(success) {
            if (success) {
                window.selectedIndex = 0
                window.layoutSaved = true
                window.pendingName = ""
            }
            window.show()
            window.requestActivate()
        }

        function onApplied() {
            window.appliedDesktop = destination.value
        }
    }

    Shortcut {
        sequences: [StandardKey.Save]
        context: Qt.ApplicationShortcut
        enabled: window.idle && !saveDialog.visible && !helpDialog.visible
        onActivated: window.openSave()
    }

    Shortcut {
        sequence: "Space"
        context: Qt.ApplicationShortcut
        enabled: window.idle && !!window.selected && !saveDialog.visible
                 && !helpDialog.visible && !destination.activeFocus
        onActivated: window.applySelection()
    }

    Shortcut {
        sequence: "Q"
        context: Qt.ApplicationShortcut
        enabled: window.idle && !saveDialog.visible && !helpDialog.visible
        onActivated: Qt.quit()
    }

    Shortcut {
        sequence: "?"
        context: Qt.ApplicationShortcut
        enabled: window.idle && !saveDialog.visible
        onActivated: helpDialog.open()
    }

    component ActionButton: Button {
        id: control
        property bool emphasized: false
        topPadding: 9
        bottomPadding: 9
        topInset: 0
        bottomInset: 0
        leftPadding: 15
        rightPadding: 15
        hoverEnabled: true
        font.pixelSize: 13
        font.weight: Font.Medium
        contentItem: Text {
            text: control.text
            font: control.font
            color: control.emphasized && control.enabled
                ? theme.accentForeground
                : theme.foreground
            opacity: control.enabled ? 1 : 0.45
            verticalAlignment: Text.AlignVCenter
            horizontalAlignment: Text.AlignHCenter
        }
        background: Rectangle {
            radius: theme.radius
            border.width: 1
            border.color: control.activeFocus || control.emphasized && control.enabled
                ? theme.accent : theme.border
            color: control.emphasized && control.enabled
                ? (control.down ? Qt.darker(theme.accent, 1.15) : theme.accent)
                : (control.hovered || control.down ? theme.panel : "transparent")
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 25
        spacing: 17
        LayoutMirroring.enabled: Qt.application.layoutDirection === Qt.RightToLeft
        LayoutMirroring.childrenInherit: true

        RowLayout {
            Layout.fillWidth: true
            Label {
                text: "Omadesktop"
                color: theme.foreground
                font.pixelSize: 23
                font.weight: Font.DemiBold
                horizontalAlignment: Text.AlignLeft
                Layout.fillWidth: true
            }
            ActionButton {
                objectName: "saveSelectionButton"
                text: qsTr("Save selection")
                enabled: window.idle
                onClicked: window.openSave()
            }
        }

        Rectangle {
            Layout.fillWidth: true
            height: 1
            color: theme.border
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 16

            ColumnLayout {
                Layout.preferredWidth: Math.min(202, Math.round(window.width * 0.28))
                Layout.fillWidth: false
                Layout.fillHeight: true
                spacing: 10
                Label {
                    text: qsTr("Saved layouts")
                    color: theme.muted
                    font.pixelSize: 13
                }
                ListView {
                    id: layoutList
                    objectName: "layoutList"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: backend.layouts
                    currentIndex: window.selectedIndex
                    keyNavigationEnabled: true
                    onCurrentIndexChanged: {
                        if (currentIndex >= 0 && currentIndex < count)
                            window.selectedIndex = currentIndex
                    }
                    ScrollBar.vertical: ScrollBar {}
                    delegate: ItemDelegate {
                        id: row
                        required property var modelData
                        required property int index
                        width: ListView.view.width - 8
                        height: 52
                        padding: 10
                        highlighted: index === window.selectedIndex
                        onClicked: window.selectedIndex = index
                        background: Rectangle {
                            radius: theme.radius
                            color: row.highlighted || row.hovered ? theme.panel : "transparent"
                            border.color: row.highlighted ? theme.accent : "transparent"
                        }
                        contentItem: Column {
                            spacing: 3
                            Text {
                                width: parent.width
                                text: row.modelData.name
                                elide: Text.ElideRight
                                color: theme.foreground
                                font.pixelSize: 14
                            }
                            Text {
                                text: qsTr("Windows (%1)").arg(row.modelData.apps.toLocaleString(window.currentLocale))
                                color: theme.muted
                                font.pixelSize: 11
                            }
                        }
                    }
                }
            }

            Rectangle {
                Layout.preferredWidth: 1
                Layout.fillWidth: true
                Layout.fillHeight: true
                color: theme.panel
                border.width: 1
                border.color: theme.border
                radius: theme.radius

                Image {
                    anchors.fill: parent
                    anchors.margins: 10
                    source: window.selected ? window.selected.preview : ""
                    asynchronous: true
                    fillMode: Image.PreserveAspectFit
                    smooth: true
                    Accessible.name: window.selected
                        ? qsTr("Screenshot of %1").arg(window.selected.name) : ""
                }

                Label {
                    anchors.centerIn: parent
                    visible: !window.selected && !backend.busy
                    text: qsTr("No saved layouts")
                    color: theme.muted
                    font.pixelSize: 15
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 10

            Label {
                Layout.fillWidth: true
                text: backend.busy ? qsTr("Working…") : (backend.error || window.status)
                color: theme.foreground
                wrapMode: Text.Wrap
                maximumLineCount: 3
                elide: Text.ElideRight
                font.pixelSize: 12
                Accessible.role: Accessible.StaticText
                ToolTip.visible: statusHover.hovered && backend.error.length > 0
                ToolTip.text: backend.error
                HoverHandler { id: statusHover }
            }
            Label {
                text: qsTr("Desktop")
                color: theme.foreground
                enabled: !!window.selected && window.idle
            }
            SpinBox {
                id: destination
                objectName: "destination"
                Layout.preferredWidth: 116
                Layout.preferredHeight: 44
                from: 1
                to: 9999
                value: 1
                locale: window.currentLocale
                editable: true
                enabled: !!window.selected && window.idle
                Accessible.name: qsTr("Destination desktop")
                Material.roundedScale: theme.radius
            }
            ActionButton {
                objectName: "applyButton"
                text: qsTr("Apply")
                emphasized: true
                enabled: !!window.selected && window.idle
                onClicked: window.applySelection()
            }
        }
    }

    Dialog {
        id: saveDialog
        title: qsTr("Save selection")
        modal: true
        anchors.centerIn: parent
        width: 360
        Material.roundedScale: theme.radius
        onOpened: {
            nameField.forceActiveFocus()
            nameField.selectAll()
        }

        ColumnLayout {
            width: parent.width
            spacing: 14
            LayoutMirroring.enabled: Qt.application.layoutDirection === Qt.RightToLeft
            LayoutMirroring.childrenInherit: true
            TextField {
                id: nameField
                objectName: "layoutName"
                Layout.fillWidth: true
                placeholderText: qsTr("Layout name")
                maximumLength: 80
                onAccepted: window.saveSelection()
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                ActionButton {
                    text: qsTr("Cancel")
                    onClicked: saveDialog.close()
                }
                ActionButton {
                    text: qsTr("Save")
                    emphasized: true
                    enabled: nameField.text.trim().length > 0
                    onClicked: window.saveSelection()
                }
            }
        }
    }

    Dialog {
        id: helpDialog
        title: qsTr("Keyboard shortcuts")
        modal: true
        anchors.centerIn: parent
        Material.roundedScale: theme.radius
        footer: DialogButtonBox {
            ActionButton {
                text: qsTr("Close")
                DialogButtonBox.buttonRole: DialogButtonBox.RejectRole
            }
        }

        GridLayout {
            columns: 2
            rowSpacing: 8
            columnSpacing: 22
            LayoutMirroring.enabled: Qt.application.layoutDirection === Qt.RightToLeft
            LayoutMirroring.childrenInherit: true
            Label { text: "Ctrl+S" }
            Label { text: qsTr("Save selection") }
            Label { text: qsTr("Space") }
            Label { text: qsTr("Apply") }
            Label { text: "Q" }
            Label { text: qsTr("Quit") }
        }
    }
}
