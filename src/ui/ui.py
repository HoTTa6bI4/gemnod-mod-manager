# -*- coding: utf-8 -*-
import os
from html import escape
from enum import Enum
from math import pi as PI, sin, cos
from typing import Dict, Optional
from pathlib import Path

import src.generated.fonts_rcc
import src.generated.textures_rcc

from PyQt6 import QtGui
from PyQt6.QtCore import *
from PyQt6.QtWidgets import *

from src.ui.qt_mods_manager import QModManager, ModsTableModel, VersionsDelegate, ModNameDelegate, ModRole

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


class SectionTabs(QTabWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTabPosition(QTabWidget.TabPosition.West)
        self.setObjectName("sectionTabs")


class ThumbnailSlideshow(QWidget):
    """Shows the pictures one after another with a cross-fade, proportions kept."""

    INTERVAL_MS = 6000  # time between changes
    FADE_MS = 4000

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pixmaps = []
        self.current = 0
        self.previous = None  # the picture fading out
        # goes from 0 to 1 while the next picture appears
        self.fade = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=self.FADE_MS)
        self.fade.valueChanged.connect(lambda _: self.update())
        self.fade.finished.connect(self._endFade)
        self.timer = QTimer(self, interval=self.INTERVAL_MS)
        self.timer.timeout.connect(self._next)

    def setPixmaps(self, pixmaps):
        # the same list again (another image was loaded) must not restart the show
        if [p.cacheKey() for p in pixmaps] == [p.cacheKey() for p in self.pixmaps]:
            return
        self.fade.stop()
        self.pixmaps = pixmaps
        self.current, self.previous = 0, None
        if len(pixmaps) > 1:
            self.timer.start()
        else:
            self.timer.stop()
        self.update()

    def _next(self):
        if not self.isVisible():
            return
        self.previous = self.pixmaps[self.current]
        self.current = (self.current + 1) % len(self.pixmaps)
        self.fade.start()

    def _endFade(self):
        self.previous = None
        self.update()

    def _draw(self, painter, pixmap, opacity):
        target = QRect(QPoint(), pixmap.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio))
        target.moveCenter(self.rect().center())
        painter.setOpacity(opacity)
        painter.drawPixmap(target, pixmap)

    def paintEvent(self, event):
        if not self.pixmaps:
            return
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        progress = 1.0
        if self.previous is not None:
            progress = float(self.fade.currentValue() or 0.0)
            self._draw(painter, self.previous, 1.0 - progress)
        self._draw(painter, self.pixmaps[self.current], progress)


class ModCard(AzureGroupBox):
    """Pictures, authors, categories and description of the selected mod."""

    def __init__(self, thumbnails, parent=None):
        super().__init__(parent)

        self.thumbnails = thumbnails  # ThumbnailLoader
        self.mod = None
        self.slideshow = ThumbnailSlideshow(self)
        self.byline = QLabel(self)
        self.description = QTextEdit(self)

        layout = QHBoxLayout(self)
        info = QVBoxLayout()

        self.byline.setTextFormat(Qt.TextFormat.RichText)
        self.byline.setOpenExternalLinks(True)  # authors are clickable
        self.byline.setWordWrap(True)

        # plain text on the card: no frame, no selection, no text cursor
        self.description.setReadOnly(True)
        self.description.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.description.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        self.description.setFrameShape(QFrame.Shape.NoFrame)
        self.description.setStyleSheet("QTextEdit { background: transparent; border: none; }")
        self.description.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)

        info.addWidget(self.byline)  # authors and category
        info.addWidget(self.description, 1)
        layout.addWidget(self.slideshow, 1)  # left half
        layout.addLayout(info, 1)  # right half

        thumbnails.loaded.connect(lambda _: self.showMod(self.mod))

        self.description.setMinimumHeight(0)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)

        height = 12 * self.fontMetrics().height()
        self.slideshow.setFixedSize(height * 16 // 9, height)  # 16:9
        layout.setAlignment(self.slideshow, Qt.AlignmentFlag.AlignTop)
        self.showMod()  # after the slideshow has its size

    # override
    def hasHeightForWidth(self):
        # otherwise the wrapped byline makes the card lower than its preview
        return False

    def sizeHint(self):
        # the description's size policy ignores its hint, but its minimum height must count
        return super().sizeHint().expandedTo(self.minimumSizeHint())

    def showMod(self, mod=None):
        self.mod = mod
        self.setTitle(mod.name if mod else "No mod selected")
        self.byline.setText(self.bylineText(mod) if mod else "")
        urls = mod.thumbnail_images if mod else []
        # only loaded pictures take part; without any the slideshow is not shown at all
        pixmaps = [p for p in map(self.thumbnails.get, urls) if p is not None]
        self.slideshow.setPixmaps(pixmaps)
        self.slideshow.setVisible(bool(pixmaps))
        # without pictures the text takes their height, so the card does not collapse
        lines = 3 * self.fontMetrics().height()
        rest = self.slideshow.height() - self.byline.sizeHint().height() - self.layout().spacing()
        self.description.setMinimumHeight(lines if pixmaps else max(lines, rest))
        self.layout().activate()  # recompute now, then tell the side panel
        self.updateGeometry()
        # plain text: the server's description is never treated as markup
        text = (mod.desc or "") if mod else ""
        if text != self.description.toPlainText():
            self.description.setPlainText(text)  # unchanged text keeps the scroll position

    @staticmethod
    def bylineText(mod):
        # everything from the server is escaped, only web links are clickable
        authors = []
        for name, url in mod.authors:
            name = escape(name or "")  # an empty XML item has no text
            if url.startswith(("https://", "http://")):
                authors.append(f'<a href="{escape(url)}" style="color: #ffd84a">{name}</a>')
            else:
                authors.append(name)
        # authors separated by commas, categories by spaces on a new line
        lines = ["by " + ", ".join(authors) if authors else "",
                 escape(" ".join(filter(None, mod.categories)))]
        return "<br>".join(filter(None, lines))


MODS_DB_URL = "https://202.71.13.177:8080/modsDB.xml"


class ProgressWindow(QDialog):
    """Progress of a background operation. Closing it only asks to cancel."""

    canceled = pyqtSignal()  # member of class, not instance

    def __init__(self, parent):
        super().__init__(parent)
        self.label = QLabel(self)
        self.bar = QProgressBar(self)

        layout = QVBoxLayout(self)
        cancel = QPushButton("Cancel", self)

        # Setting up progress window
        self.setWindowTitle("Please wait")
        self.setWindowModality(Qt.WindowModality.WindowModal)

        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)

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

        # Below the game folder: tabbed tools on the left, mod card and jog dial on the right
        self.mainSplitter = QSplitter(self.sectionsSplitter)
        self.toolTabs = SectionTabs(self.mainSplitter)

        # Main table of managed mods and components
        self.manager = QModManager(MODS_DB_URL, parent=window)
        self.modsModel = ModsTableModel(self.manager, window)
        self.modsProxy = QSortFilterProxyModel(window)
        self.modsProxy.setSourceModel(self.modsModel)
        self.modsTable = QTableView()

        # Jog dial for operations on mods from table
        self.sidePanel = QWidget(self.mainSplitter)
        self.sideLayout = QVBoxLayout(self.sidePanel)
        self.modCard = ModCard(self.modsModel.thumbnails, self.sidePanel)
        self.modsJogDial = HexagonJogDial(self.sidePanel,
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
        self.reloadButton = QPushButton(self.modsJogDial)  # fills the empty left slot

        # self.managementProgress = QProgressDialog(self.parent)

        self.gemnodSection = GemnodWidget(None)  # becomes a page of toolTabs

        self.menubar = QMenuBar(window)
        self.statusbar = QStatusBar(window)
        self.settings = QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                                  "GEMNOD.ModManager", "settings")

    def setupGameRootBrowser(self):
        # Setup area of browsing game folder
        self.gameRootBrowser.setObjectName("game_root_browser")
        self.gameRootBrowser.setupUI(QFileDialog.FileMode.Directory,
                                     QFileDialog.Option.ShowDirsOnly)
        self.gameRootBrowser.setSizePolicy(QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed))
        self.gameRootBrowser.contentsLayout.setContentsMargins(8, 0, 0, 0)
        self.gameRootBrowser.pathEdit.setReadOnly(True)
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
        self.modsTable.setItemDelegateForColumn(0, ModNameDelegate(self.modsTable))
        self.modsTable.setIconSize(QSize(80, 45))  # thumbnails
        # rows follow the two-line names and the thumbnails
        self.modsTable.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        # open the version list by a single click
        self.modsTable.clicked.connect(lambda i: self.modsTable.edit(i) if i.column() == 1 else None)
        self.modsTable.setSortingEnabled(True)
        self.modsTable.sortByColumn(0, Qt.SortOrder.AscendingOrder)

        self.modsTable.verticalHeader().setVisible(False)
        self.modsTable.verticalHeader().setStretchLastSection(False)
        self.modsTable.horizontalHeader().setVisible(True)
        header = self.modsTable.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2):
            # no pixel widths: the column is as wide as its text
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.modsTable.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def setupModsJogDial(self):

        # the dial takes exactly its sizeHint; this replaces setFixedWidth(220)
        self.modsJogDial.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        # qss purposes
        self.downloadInstallButton.setObjectName('downloadInstall_button')
        self.uninstallButton.setObjectName('uninstall_button')
        self.updateModButton.setObjectName('update_button')
        self.enableModButton.setObjectName('enable_button')
        self.disableModButton.setObjectName('disable_button')
        self.modInfoButton.setObjectName('info_button')
        self.reloadButton.setObjectName('reload_button')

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
        self.modsJogDial.setSideButton(HexagonJogDial.HexagonVertex.left,
                                       self.reloadButton)

        self.modsJogDial.setFixedSize(self.modsJogDial.sizeHint())

    def setupToolTabs(self):
        self.setupModsTable()
        settings = QLabel(text="No settings yet", alignment=Qt.AlignmentFlag.AlignCenter)
        # The patcher is tall. Every page counts in the minimum height of the tabs,
        # so without its own scroll area it would stretch the Mods page too
        toolsPage = QScrollArea()
        toolsPage.setFrameShape(QFrame.Shape.NoFrame)
        toolsPage.setWidgetResizable(True)
        toolsPage.setWidget(self.gemnodSection)
        toolsPage.viewport().setAutoFillBackground(False)
        self.gemnodSection.setAutoFillBackground(False)

        for title, page in (("", self.modsTable), ("", toolsPage), ("", settings)):
            self.toolTabs.addTab(page, title)
        # the card and the dial belong to mods only
        self.toolTabs.currentChanged.connect(lambda number: self.sidePanel.setVisible(number == 0))

    def setupSidePanel(self):
        self.setupModsJogDial()
        # the stretch pushes the dial into the right corner
        dialRow = QHBoxLayout()
        dialRow.addStretch(1)
        dialRow.addWidget(self.modsJogDial)
        self.sideLayout.setContentsMargins(0, 0, 0, 0)

        self.sideLayout.addWidget(self.modCard)
        self.sideLayout.addStretch(1)
        self.sideLayout.addLayout(dialRow)

    def setupMainSection(self):
        self.setupToolTabs()
        self.setupSidePanel()
        self.mainSplitter.addWidget(self.toolTabs)
        self.mainSplitter.addWidget(self.sidePanel)
        self.mainSplitter.setChildrenCollapsible(False)
        # equal shares of extra width
        # self.mainSplitter.setStretchFactor(0, 1)
        # self.mainSplitter.setStretchFactor(1, 1)
        self.mainSplitter.setStretchFactor(0, 2)
        self.mainSplitter.setStretchFactor(1, 5)
        # self.mainSplitter.setSizes([2000, 3000])

    def selectedMod(self):
        rows = self.modsTable.selectionModel().selectedRows()
        return rows[0].data(ModRole) if rows else None

    def updateButtons(self):
        mod = self.selectedMod()
        self.modCard.showMod(mod)
        self.reloadButton.setEnabled(not self.manager.busy)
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
                             (self.modInfoButton, "Open the mod's home page"),
                             (self.reloadButton, "Reload the mods list (F5)")):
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
        self.reloadButton.clicked.connect(manager.load)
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
        # self.parent.resize(1200, 600)

        # Setup contents scroll area
        self.scrollArea.setFrameShape(QFrame.Shape.NoFrame)
        self.scrollArea.setWidgetResizable(True)

        # Setup area of gemnod map patcher
        self.gemnodSection.setTitle("GEMNOD effects creator")

        # Setup contents splitter in scroll area
        self.sectionsSplitter.setOrientation(Qt.Orientation.Vertical)
        self.sectionsSplitter.setChildrenCollapsible(True)
        self.sectionsSplitter.setSizePolicy(QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding))

        self.setupGameRootBrowser()
        self.setupMainSection()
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
    MainWindow.showMaximized()
    sys.exit(app.exec())
