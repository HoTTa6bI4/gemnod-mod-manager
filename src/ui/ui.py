# -*- coding: utf-8 -*-
import os
from enum import Enum
from math import pi as PI, sin, cos
from typing import Dict, Optional
from pathlib import Path

import src.generated.fonts_rcc
import src.generated.textures_rcc

from PyQt6 import QtGui
from PyQt6.QtCore import *
from PyQt6.QtWidgets import *

from src.ui.qt_mods_manager import QModManager, ModsTableModel, VersionsDelegate, ModRole

import sys
from pathlib import Path

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))


def qssFromFile(path):
    qss_file = QFile(path)
    if qss_file.open(QIODevice.OpenModeFlag.ReadOnly | QIODevice.OpenModeFlag.Text):
        return bytes(qss_file.readAll()).decode("utf-8")
    else:
        raise FileNotFoundError("Error opening style sheet file")


""" Class specified for qss design """


class AzureGroupBox(QGroupBox):
    pass


class PathBrowser(AzureGroupBox):
    pathChanged = pyqtSignal(str, name="")

    def __init__(self, parent, filters=""):
        # parent_layout = parent.layout()
        super().__init__(parent)
        self.path = ""
        self.pathEdit = QLineEdit(self)
        self.pathBrowseButton = QPushButton(self)
        self.contentsLayout = QHBoxLayout(self)
        self.browseDialog = QFileDialog(self, filter=filters)

    def setupUI(self, browseFileMode, options=None):
        # Path line edit is supposed to take as much width, as possible
        # and no more height
        self.pathEdit.setSizePolicy(QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed))

        self.browseDialog.setFileMode(browseFileMode)
        if options is not None:
            self.browseDialog.setOptions(options)
        self.browseDialog.setModal(False)
        self.browseDialog.setLabelText(QFileDialog.DialogLabel.Accept, "Browse")
        self.browseDialog.setWindowTitle("Browse Heroes V game folder")

        self.pathBrowseButton.setText("Browse")

        self.contentsLayout.addWidget(self.pathEdit)
        self.contentsLayout.addWidget(self.pathBrowseButton)
        self.setLayout(self.contentsLayout)

        # Synchronize elements
        self.pathEdit.textChanged.connect(self.setPath)
        self.pathBrowseButton.clicked.connect(self.browseDialog.show)
        self.browseDialog.fileSelected.connect(self.pathEdit.setText)

    def setPath(self, path):
        self.path = path
        self.pathChanged.emit(path)

    def getPath(self):
        return self.path


class HexagonJogDial(QWidget):
    class HexagonVertex(Enum):
        right = 0
        topRight = PI / 3
        topLeft = 2 * PI / 3
        left = PI
        bottomLeft = 4 * PI / 3
        bottomRight = 5 * PI / 3

    def __init__(self, parent, smallestRadius, biggestRadius, innerDistance, borderThickness):
        super().__init__(parent)
        self.r = smallestRadius  # the smallest button radius (side buttons)
        self.alpha = borderThickness / self.r  # border width / r
        self.beta = innerDistance / self.r  # distance between side buttons and center / r
        self.gamma = biggestRadius / self.r  # central button radius / r

        # Side buttons...
        self.sideButtons: Dict[HexagonJogDial.HexagonVertex, Optional[QAbstractButton]] = {
            HexagonJogDial.HexagonVertex.right: None,
            HexagonJogDial.HexagonVertex.topRight: None,
            HexagonJogDial.HexagonVertex.topLeft: None,
            HexagonJogDial.HexagonVertex.left: None,
            HexagonJogDial.HexagonVertex.bottomLeft: None,
            HexagonJogDial.HexagonVertex.bottomRight: None
        }
        # ...surrounding central button
        self.centralButton = None

    def setCentralButton(self, button: QAbstractButton):
        self.centralButton = button
        self.centralButton.setParent(self)

    def getCentralButton(self):
        return self.centralButton

    def setSideButton(self, pos: HexagonVertex, button: QAbstractButton):
        self.sideButtons[pos] = button
        self.sideButtons[pos].setParent(self)

    def getSideButton(self, pos: HexagonVertex):
        return self.sideButtons[pos]

    def placeButtons(self):

        b = self.r * self.alpha
        d = self.r * self.beta
        R = self.r * self.gamma

        # print(f'> Placing buttons (r={self.r}, R={R}, d={d}) inside rect {self.width()} x {self.height()}')

        # Hexagon center computation (center of central button)
        C_x = self.width()//2  # - d + self.r + b
        C_y = self.height()//2  # - d * sin(PI / 3) + self.r + b
        # left corner of central button
        x = C_x - R
        y = C_y - R
        # print(f"> Central button center: ({C_x}, {C_y}), top left: ({x}, {y})")
        if self.centralButton:
            self.centralButton.setGeometry(round(x), round(y), round(2 * R), round(2 * R))

        for pos_angle, button in self.sideButtons.items():
            # Center of button coordinates
            c_x = C_x + d * cos(-pos_angle.value)
            c_y = C_y + d * sin(-pos_angle.value)
            # Top left corner of button
            x = c_x - self.r
            y = c_y - self.r
            # print(f">> {pos_angle} button center: ({c_x}, {c_y}), top left: ({x}, {y})")
            if button:
                button.setGeometry(int(x), int(y), int(2 * self.r), int(2 * self.r))
                # print(f'>> Button {pos_angle} placed in {button.geometry().x()},{button.geometry().y()}')

    def setupUI(self):
        # print(f'Setting up JogDialSize: {self.sizeHint().width()} x {self.sizeHint().height()}')
        self.setAutoFillBackground(True)
        self.placeButtons()

    def sizeHint(self) -> QSize:
        w = 2 * self.r * (self.alpha + self.beta + 1)
        h = 2 * self.r * (self.alpha + self.beta*sin(PI/3) + 1)
        # print(f"> Recommended size: {int(round(w))} x {int(round(h))}")
        return QSize(int(round(w)), int(round(h)))

    def resizeEvent(self, event: Optional[QtGui.QResizeEvent]):
        super().resizeEvent(event)
        if not event:
            return
        wh = (self.beta+self.alpha+1)/(self.beta*sin(PI/3)+self.alpha+1)
        width = event.size().width()
        height = event.size().height()
        # print(f'Resizing JogDialSize to: {width} x {height}')
        # print(f"width/height coeff: {float(width)/float(height)} (ideal: {wh})")
        if width > round(wh * height):
            self.r = height/((self.alpha+self.beta*sin(PI/3)+1)*2)
        elif width <= round(wh * height):
            self.r = width/((self.alpha+self.beta+1)*2)
        self.placeButtons()

    def showEvent(self, event: Optional[QtGui.QShowEvent]):
        super().showEvent(event)
        self.setupUI()

    def paintEvent(self, event: Optional[QtGui.QPaintEvent]) -> None:
        opt = QStyleOption()
        opt.initFrom(self)
        p = QStylePainter(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, p, self)
        # super().paintEvent(event)


class GemnodWidget(AzureGroupBox):
    filters_list = [
        {'type': "AdvMapStaticShared", 'enabled': True},
        {'type': "AdvMapBuildingShared", 'enabled': True},
        {'type': "AdvMapDwellingShared", 'enabled': False},
        {'type': "AdvMapHeroShared", 'enabled': False},
        {'type': "AdvMapStandShared", 'enabled': True},
    ]

    def __init__(self, parent):
        super().__init__(parent)
        # Create widgets and inheritors
        self.contentsLayout = QVBoxLayout(self)
        self.contentsSplitter = QSplitter(self)
        self.mapBrowser = PathBrowser(self, filters="H5 maps (*.h5m)")
        self.log = QTextEdit(self)
        self.patchMap = QPushButton("Patch", self)
        self.logNbrowseSectionWidget = QWidget(self.contentsSplitter)
        self.logNbrowseLayout = QGridLayout(self.logNbrowseSectionWidget)

        # Customize gemnod object filters
        self.filtersBox = QGroupBox(self)
        self.filtersLayout = QVBoxLayout(self.filtersBox)
        self.filtersCheckBoxes = []
        for filter in self.filters_list:
            checkBox = QCheckBox(filter['type'], self)
            checkBox.setChecked(filter['enabled'])
            checkBox.setEnabled(filter['enabled'])
            self.filtersCheckBoxes.append(checkBox)

        # Setup map browser
        self.mapBrowser.setupUI(QFileDialog.FileMode.ExistingFile)

        # Customize contained widgets
        self.contentsLayout.setContentsMargins(8, 8, 8, 8)
        self.contentsSplitter.setOrientation(Qt.Orientation.Horizontal)
        # self.contentsSplitter.setChildrenCollapsible(False)
        # self.contentsSplitter.setStretchFactor(0, 10)
        # self.contentsSplitter.setStretchFactor(1, 1)
        self.contentsSplitter.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding
        )

        # self.log.setReadOnly(True)
        self.log.setFrameStyle(QFrame.Shape.NoFrame)
        self.logNbrowseLayout.setContentsMargins(0, 0, 0, 0)
        self.logNbrowseLayout.setSpacing(0)
        # self.logNbrowseSectionWidget.setSizePolicy(
        #     QSizePolicy.Policy.Minimum,
        #     QSizePolicy.Policy.Expanding
        # )

        self.filtersBox.setTitle("AdvMap objects filters")
        self.filtersBox.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.filtersBox.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Expanding)
        self.setStyleSheet(qssFromFile(str(ROOT / "heroes-gemnod-section.qss")))

        self.mapBrowser.pathChanged.connect(lambda s: self.messageToLog("Map chosen: " + s))

        # Place widgets on layouts
        self.logNbrowseLayout.addWidget(self.mapBrowser, 0, 0)
        self.logNbrowseLayout.addWidget(self.patchMap, 0, 1)
        self.logNbrowseLayout.addWidget(self.log, 1, 0, -1, 2)
        for checkBox in self.filtersCheckBoxes:
            self.filtersLayout.addWidget(checkBox)
        self.filtersLayout.addStretch(0)
        self.contentsLayout.addWidget(self.contentsSplitter)
        self.contentsSplitter.addWidget(self.logNbrowseSectionWidget)
        self.contentsSplitter.addWidget(self.filtersBox)

    def messageToLog(self, message):
        self.log.append(f"> {message}")


MODS_DB_URL = "https://202.71.13.177:8080/modsDB.xml"


class ProgressWindow(QDialog):
    """Progress of a background operation. Closing it only asks to cancel."""

    canceled = pyqtSignal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Please wait")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.label = QLabel(self)
        self.bar = QProgressBar(self)
        cancel = QPushButton("Cancel", self)
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.label)
        layout.addWidget(self.bar)
        layout.addWidget(cancel, alignment=Qt.AlignmentFlag.AlignRight)
        self.setFixedSize(360, self.sizeHint().height())
        # short operations finish before the window appears
        self.delay = QTimer(self, singleShot=True, interval=300)
        self.delay.timeout.connect(self.show)

    def setBusy(self, busy):
        if busy:
            self.label.setText("Working...")
            self.bar.setValue(0)
            self.delay.start()
        else:
            self.delay.stop()
            self.hide()

    def setProgress(self, progress):
        self.label.setText(progress.desc)
        self.bar.setValue(int(progress.percent()))

    def reject(self):
        # Esc, the close button and Cancel: the window hides when the operation stops
        self.label.setText("Canceling...")
        self.canceled.emit()


class GemnodModManager(object):

    def __init__(self, window):
        # Window central maintaining widget - scroll area (so the contents would be accessible at any
        # window size
        #
        self.parent = window

        # All contents may be scrolled
        self.scrollArea = QScrollArea(self.parent)

        # Splitter for all widgets that will be added to mainScrollAreaWidget
        self.sectionsSplitter = QSplitter(self.scrollArea)

        # Text edit with file mode to choose Heroes V root (installation) folder
        self.gameRootBrowser = PathBrowser(self.sectionsSplitter)

        self.modsContainer = QWidget(self.sectionsSplitter)
        self.modsContainerLayout = QVBoxLayout(self.modsContainer)
        self.modsAndJogDialSplitter = QSplitter(self.modsContainer)

        # Main table of managed mods and components
        self.manager = QModManager(MODS_DB_URL, parent=window)
        self.modsModel = ModsTableModel(self.manager, window)
        self.modsProxy = QSortFilterProxyModel(window)
        self.modsProxy.setSourceModel(self.modsModel)
        self.modsTable = QTableView(self.modsAndJogDialSplitter)

        # Jog dial for operations on mods from table
        self.jogDialContainer = QWidget(self.modsAndJogDialSplitter)
        self.jogDialLayout = QVBoxLayout(self.jogDialContainer)
        self.modsJogDial = HexagonJogDial(self.jogDialContainer,
                                          smallestRadius=28.,
                                          biggestRadius=40.,
                                          innerDistance=77.,
                                          borderThickness=5.)
        self.modsJogDial.setObjectName('jogDial')
        self.downloadInstallButton = QPushButton(self.modsJogDial)
        self.uninstallButton = QPushButton(self.modsJogDial)
        self.updateModButton = QPushButton(self.modsJogDial)
        self.enableModButton = QPushButton(self.modsJogDial)
        self.disableModButton = QPushButton(self.modsJogDial)
        self.modInfoButton = QPushButton(self.modsJogDial)

        # self.managementProgress = QProgressDialog(self.parent)

        self.gemnodSection = GemnodWidget(self.sectionsSplitter)

        self.menubar = QMenuBar(window)
        self.statusbar = QStatusBar(window)

    def setupGameRootBrowser(self):
        # Setup area of browsing game folder
        self.gameRootBrowser.setupUI(QFileDialog.FileMode.Directory,
                                     QFileDialog.Option.ShowDirsOnly)
        self.gameRootBrowser.setSizePolicy(QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed))
        self.gameRootBrowser.setTitle("Heroes V game folder")
        self.gameRootBrowser.pathChanged.connect(self.gemnodSection.mapBrowser.browseDialog.setDirectory)

    def setupModsTable(self):
        # Setup installed mods table
        # self.componentsTable.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents)
        self.modsTable.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.modsTable.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.modsTable.setShowGrid(False)
        self.modsTable.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.modsTable.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)

        self.modsTable.setModel(self.modsProxy)
        self.modsTable.setItemDelegateForColumn(1, VersionsDelegate(self.modsTable))
        self.modsTable.setSortingEnabled(True)
        self.modsTable.sortByColumn(0, Qt.SortOrder.AscendingOrder)

        self.modsTable.verticalHeader().setVisible(False)
        self.modsTable.verticalHeader().setStretchLastSection(False)
        self.modsTable.horizontalHeader().setVisible(True)
        header = self.modsTable.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
            self.modsTable.setColumnWidth(column, 180)
        self.modsTable.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def setupModsJogDial(self):

        self.jogDialLayout.setContentsMargins(0, 0, 0, 0)
        self.jogDialLayout.setSpacing(0)
        self.jogDialLayout.addWidget(self.modsJogDial)
        self.jogDialLayout.addStretch(1)

        self.downloadInstallButton.setObjectName('downloadInstall_button')

        self.uninstallButton.setObjectName('uninstall_button')

        self.updateModButton.setObjectName('update_button')

        self.enableModButton.setObjectName('enable_button')

        self.disableModButton.setObjectName('disable_button')

        self.modInfoButton.setObjectName('info_button')

        self.modsJogDial.setCentralButton(self.downloadInstallButton)
        self.modsJogDial.setSideButton(HexagonJogDial.HexagonVertex.topLeft,
                                       self.updateModButton)
        self.modsJogDial.setSideButton(HexagonJogDial.HexagonVertex.topRight,
                                       self.enableModButton)
        self.modsJogDial.setSideButton(HexagonJogDial.HexagonVertex.right,
                                       self.modInfoButton)
        self.modsJogDial.setSideButton(HexagonJogDial.HexagonVertex.bottomLeft,
                                       self.uninstallButton)
        self.modsJogDial.setSideButton(HexagonJogDial.HexagonVertex.bottomRight,
                                       self.disableModButton)

    def setupModsSection(self):
        # Setup mods + buttons container
        self.modsContainerLayout.setContentsMargins(0, 0, 0, 0)
        self.modsContainerLayout.addWidget(self.modsAndJogDialSplitter)

        self.setupModsTable()
        self.setupModsJogDial()

        # Setup splitter between buttons group and mods table
        self.modsAndJogDialSplitter.setOrientation(Qt.Orientation.Horizontal)
        self.modsAndJogDialSplitter.setChildrenCollapsible(True)
        self.modsAndJogDialSplitter.addWidget(self.modsTable)
        self.modsAndJogDialSplitter.addWidget(self.jogDialContainer)
        # self.modsAndJogDialSplitter.setSizes([self.parent.width(), 220])

        self.jogDialContainer.setFixedWidth(220)  # self.modsJogDial.sizeHint().width())

    def selectedMod(self):
        rows = self.modsTable.selectionModel().selectedRows()
        return rows[0].data(ModRole) if rows else None

    def updateButtons(self):
        mod = self.selectedMod()
        ready = mod is not None and not self.manager.busy and bool(self.manager.game_mods_folder)
        installed = mod.getInstalledVersion() if ready else None
        chosen = self.modsModel.chosenVersion(mod) if ready else None
        self.downloadInstallButton.setEnabled(chosen is not None and chosen is not installed)
        self.updateModButton.setEnabled(installed is not None and installed is not mod.getLatestVersion())
        self.uninstallButton.setEnabled(installed is not None)
        self.enableModButton.setEnabled(installed is not None and not installed.isEnabled())
        self.disableModButton.setEnabled(installed is not None and installed.isEnabled())
        self.modInfoButton.setEnabled(mod is not None and bool(mod.home_page))

    def setModsFolder(self, path):
        if os.path.isdir(path) and not self.manager.busy:
            self.manager.setModsFolder(path)
            self.settings.setValue("game_folder", path)

    def restoreModsFolder(self):
        path = self.settings.value("game_folder", "", type=str)
        if os.path.isdir(path):
            # textChanged passes it on to every subscriber of pathChanged
            self.gameRootBrowser.pathEdit.setText(path)
            self.gameRootBrowser.browseDialog.setDirectory(path)

    def setupToolTips(self):
        for button, text in ((self.downloadInstallButton, "Download and install the selected version"),
                             (self.uninstallButton, "Uninstall the mod"),
                             (self.updateModButton, "Update to the latest version"),
                             (self.enableModButton, "Enable the mod"),
                             (self.disableModButton, "Disable the mod"),
                             (self.modInfoButton, "Open the mod's home page")):
            button.setToolTip(text)

    def onBusyChanged(self, busy):
        # a folder may have been chosen while an operation was running
        path = self.gameRootBrowser.getPath()
        if not busy and path != self.manager.game_mods_folder:
            self.setModsFolder(path)
        self.updateButtons()

    def showError(self, text):
        self.statusbar.showMessage("Operation failed (F5 reloads the mods list)")
        QMessageBox.warning(self.parent, "Error", text)

    def setupConnections(self):
        manager = self.manager
        self.progressWindow = ProgressWindow(self.parent)
        manager.busyChanged.connect(self.progressWindow.setBusy)
        manager.progressChanged.connect(self.progressWindow.setProgress)
        self.progressWindow.canceled.connect(manager.cancel)
        self.downloadInstallButton.clicked.connect(
            lambda: manager.install(self.selectedMod(), self.modsModel.chosenVersion(self.selectedMod())))
        self.updateModButton.clicked.connect(lambda: manager.update(self.selectedMod()))
        self.uninstallButton.clicked.connect(lambda: manager.uninstall(self.selectedMod()))
        self.enableModButton.clicked.connect(lambda: manager.enable(self.selectedMod()))
        self.disableModButton.clicked.connect(lambda: manager.disable(self.selectedMod()))
        self.modInfoButton.clicked.connect(
            lambda: QtGui.QDesktopServices.openUrl(QUrl(self.selectedMod().home_page)))

        self.modsTable.selectionModel().selectionChanged.connect(lambda *_: self.updateButtons())
        self.modsModel.dataChanged.connect(lambda *_: self.updateButtons())
        self.modsModel.modelReset.connect(self.updateButtons)

        manager.busyChanged.connect(self.onBusyChanged)
        manager.progressChanged.connect(
            lambda p: self.statusbar.showMessage(f"{p.desc}: {p.percent():.0f}%"))
        manager.failed.connect(self.showError)
        reload = QtGui.QShortcut(QtGui.QKeySequence(Qt.Key.Key_F5), self.parent)
        reload.activated.connect(manager.load)
        self.gameRootBrowser.pathChanged.connect(self.setModsFolder)

        cancel = QtGui.QShortcut(QtGui.QKeySequence(Qt.Key.Key_Escape), self.parent)
        cancel.activated.connect(manager.cancel)

    def setupUi(self):
        # Setup Main Window
        #
        self.parent.resize(1200, 600)

        # Setup contents scroll area
        self.scrollArea.setFrameShape(QFrame.Shape.NoFrame)
        self.scrollArea.setWidgetResizable(True)

        # Setup area of gemnod map patcher
        self.gemnodSection.setTitle("GEMNOD effects creator")
        self.gemnodSection.hide()

        # Setup contents splitter in scroll area
        self.sectionsSplitter.setOrientation(Qt.Orientation.Vertical)
        self.sectionsSplitter.setChildrenCollapsible(True)
        self.sectionsSplitter.setSizePolicy(QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding))

        self.setupGameRootBrowser()
        self.setupModsSection()
        # print(self.modsContainer.width())
        # total_width = self.modsContainer.minimumSizeHint().width()
        # jogDial_width = self.modsButtonsGroup.sizeHint().width()
        # self.modsAndButtonsSplitter.setSizes([total_width-jogDial_width, jogDial_width])

        # Add scroll area parts and relate scroll area with its central widget
        # note: QSplitter self.ComponentsSplitter automatically lays its children inside
        self.scrollArea.setWidget(self.sectionsSplitter)

        # Setup parent widget
        self.parent.setCentralWidget(self.scrollArea)
        self.parent.setMenuBar(self.menubar)
        self.parent.setStatusBar(self.statusbar)
        self.parent.setWindowIcon(QtGui.QIcon(str(ROOT / "textures" / "Icon.ico")))

        self.parent.setStyleSheet(qssFromFile(str(ROOT / "heroes-main.qss")))
        self.retranslateUi()
        self.setupConnections()
        self.setupToolTips()
        # %APPDATA%/GEMNOD.ModManager/settings.ini on Windows
        self.settings = QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                                  "GEMNOD.ModManager", "settings")
        self.restoreModsFolder()
        self.updateButtons()
        self.manager.load()
        if not self.manager.game_mods_folder:
            self.gameRootBrowser.pathEdit.setPlaceholderText("Choose the game folder to manage mods")



    def retranslateUi(self):
        _translate = QCoreApplication.translate
        self.parent.setWindowTitle("GEMNOD mod manager")


if __name__ == "__main__":
    import sys

    app = QApplication(sys.argv)
    MainWindow = QMainWindow()
    MainWindow.setObjectName("MainWindow")
    QtGui.QFontDatabase.addApplicationFont(":/common/fonts/fonts/Monotype-Corsiva-Bold.ttf")
    ui = GemnodModManager(MainWindow)
    ui.setupUi()
    MainWindow.show()
    sys.exit(app.exec())
