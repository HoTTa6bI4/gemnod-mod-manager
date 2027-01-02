import threading
from pathlib import Path
from urllib.parse import urljoin

import requests
from PyQt6.QtCore import *
from PyQt6.QtGui import *
from PyQt6.QtWidgets import *

from src.scripts.mods_manager import ModManager, SupportedMod, Progress

ModRole = Qt.ItemDataRole.UserRole
VersionsRole = Qt.ItemDataRole.UserRole + 1


class QModManager(QObject, ModManager):
    """ModManager whose long operations run in a background thread, one at a time."""

    progressChanged = pyqtSignal(object)
    failed = pyqtSignal(str)
    busyChanged = pyqtSignal(bool)
    modsChanged = pyqtSignal()
    _stopped = pyqtSignal()

    def __init__(self, mod_db_url, mods_folder='', parent=None):
        # PyQt calls ModManager.__init__ itself and passes it the keyword arguments
        super().__init__(parent, mod_db_url=mod_db_url, mods_folder=mods_folder)
        self.busy = False
        self._cancel = threading.Event()
        self._stopped.connect(self._onStopped)

    def load(self):
        self._run(self._loadSteps())

    def install(self, mod: SupportedMod, version=None):
        self._run(mod.install(version))

    def uninstall(self, mod: SupportedMod):
        self._run(mod.uninstall())

    def enable(self, mod: SupportedMod):
        self._run(mod.enable())

    def disable(self, mod: SupportedMod):
        self._run(mod.disable())

    def update(self, mod: SupportedMod):
        self._run(mod.update())

    def cancel(self):
        self._cancel.set()

    def setModsFolder(self, folder):
        self.game_mods_folder = folder
        for mod in self.mods.values():
            for version in mod.versions:
                version.installation_folder = folder
        self.refresh()

    def refresh(self):
        # without a folder, relative paths would point to the working directory
        if self.game_mods_folder:
            try:
                for mod in self.mods.values():
                    for version in mod.versions:
                        version.updateState()
            except OSError as exc:
                self.failed.emit(str(exc))
        self.modsChanged.emit()

    def _loadSteps(self):
        yield Progress(0, 1, 'Loading mods list')
        self.mods = {}
        self.parseModDB()
        yield Progress(1, 1, 'Mods list loaded')

    def _run(self, steps):
        if self.busy:
            return
        self.busy = True
        self._cancel.clear()
        self.busyChanged.emit(True)
        # signals emitted from this thread are delivered to the GUI thread
        threading.Thread(target=self._consume, args=(steps,)).start()

    def _consume(self, steps):
        try:
            for progress in steps:
                self.progressChanged.emit(progress)
                if self._cancel.is_set():
                    steps.close()  # rollbacks run here
                    self.progressChanged.emit(Progress(0, 1, 'Canceled'))
                    break
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self._stopped.emit()

    def _onStopped(self):
        self.busy = False
        self.refresh()
        self.busyChanged.emit(False)


CA_FILE = str(Path(__file__).resolve().parents[1] / "scripts" / "ca.pem")


class ThumbnailLoader(QObject):
    """Downloads images in background threads; the table and the card share its cache."""

    loaded = pyqtSignal(str)
    _received = pyqtSignal(str, bytes)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cache: dict[str, QPixmap | None] = {}
        self._received.connect(self._store)

    def get(self, url):
        """The picture, or None while it is not loaded (loaded is emitted when it is)."""
        if url not in self.cache:
            self.cache[url] = None  # requested once until the list is reloaded
            threading.Thread(target=self._download, args=(url,), daemon=True).start()
        return self.cache[url]

    def _download(self, url):
        try:
            response = requests.get(url, verify=CA_FILE, timeout=10, allow_redirects=False)
        except requests.RequestException as err:
            print(f"Image request failed: {err}")
            return
        if response.status_code == 200:
            self._received.emit(url, response.content)
        else:
            print(f"Image request failed: {response.status_code} {url}")

    def _store(self, url, data):
        # QPixmap may be created only in the GUI thread
        pixmap = QPixmap()
        if pixmap.loadFromData(data):
            self.cache[url] = pixmap
            self.loaded.emit(url)


class ModsTableModel(QAbstractTableModel):
    """A row is a SupportedMod; the only own state is the version chosen by the user."""

    HEADERS = ("Modpack", "Version", "Status")

    def __init__(self, manager: QModManager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.mods: list[SupportedMod] = []
        self.chosen: dict[str, str] = {}
        manager.modsChanged.connect(self.refresh)
        self.thumbnails = ThumbnailLoader(self)
        self.thumbnails.loaded.connect(self._onThumbnail)
        self.default_thumbnail = urljoin(manager.url, "previews/ModDefault.png")

    def _onThumbnail(self, url):
        if self.mods:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.mods) - 1, 0))

    def tableThumbnail(self, mod):
        pixmap = self.thumbnails.get(mod.thumbnail_images[0]) if mod.thumbnail_images else None
        return pixmap or self.thumbnails.get(self.default_thumbnail)

    def refresh(self):
        mods = list(self.manager.getAllMods().values())
        if mods != self.mods:
            self.thumbnails.cache.clear()  # reload also refreshes the pictures
            self.beginResetModel()
            self.mods = mods
            self.chosen.clear()
            self.endResetModel()
        elif mods:
            self.chosen.clear()
            self.dataChanged.emit(self.index(0, 0), self.index(len(mods) - 1, len(self.HEADERS) - 1))

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.mods)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.HEADERS[section]
        return None

    def chosenVersion(self, mod: SupportedMod):
        if mod.name in self.chosen:
            return mod.getVersion(self.chosen[mod.name])
        return mod.getInstalledVersion() or (mod.versions[0] if mod.versions else None)

    def statusText(self, mod):
        installed = mod.getInstalledVersion()
        if installed is None:
            return ""
        elif self.chosenVersion(mod) is not installed:
            return f"Installed: {installed.name}"
        elif not installed.isEnabled():
            return "Disabled"
        elif installed is not mod.getLatestVersion():
            return f"⇄ Update: {mod.getLatestVersion().name}"
        else:
            return "✓ Up to date"

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        mod = self.mods[index.row()]
        if role == ModRole:
            return mod
        if role == VersionsRole:
            return [version.name for version in mod.versions]
        if role == Qt.ItemDataRole.ToolTipRole:
            return mod.desc
        column = index.column()
        if role == Qt.ItemDataRole.DecorationRole and column == 0:
            return self.tableThumbnail(mod)
        if role not in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return None

        if column == 0:
            return mod.name
        elif column == 1:
            chosen = self.chosenVersion(mod)
            if chosen:
                return chosen.name
            else:
                return "" if role == Qt.ItemDataRole.EditRole else "-"
        elif column == 2:
            return self.statusText(mod)
        else:
            return None

    def flags(self, index):
        flags = super().flags(index)
        if index.column() == 1 and not self.manager.busy:
            flags |= Qt.ItemFlag.ItemIsEditable
        return flags

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if role != Qt.ItemDataRole.EditRole or index.column() != 1 or not value:
            return False
        self.chosen[self.mods[index.row()].name] = value
        # dataChanged signal tells a rectangle area changed
        # first parameter is top left corner, second - bottom right
        # so
        self.dataChanged.emit(index, index.siblingAtColumn(2))  # Status depends on it
        return True


class ModNameDelegate(QStyledItemDelegate):
    """Thumbnail, mod name and a smaller category under it."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.thumb = QSize(80, 45)
        self.pad = 6

    def paint(self, painter, option, index):
        option = QStyleOptionViewItem(option)
        self.initStyleOption(option, index)
        option.text = ""
        option.icon = QIcon()
        option.features &= ~QStyleOptionViewItem.ViewItemFeature.HasDecoration
        # background and selection are still drawn by the style (QSS)
        style = option.widget.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, option, painter, option.widget)

        mod = index.data(ModRole)
        rect = option.rect.adjusted(self.pad, 0, -self.pad, 0)
        painter.save()
        painter.setClipRect(option.rect)

        pixmap = index.data(Qt.ItemDataRole.DecorationRole)
        if pixmap is not None:
            target = QRect(QPoint(), pixmap.size().scaled(self.thumb, Qt.AspectRatioMode.KeepAspectRatio))
            target.moveCenter(QPoint(rect.left() + self.thumb.width() // 2, rect.center().y()))
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(target, pixmap)
        # the text starts at the same x with or without a picture
        rect.setLeft(rect.left() + self.thumb.width() + self.pad)

        top, bottom = QRect(rect), QRect(rect)
        categories = " ".join(filter(None, mod.categories))  # the list from XML as one line
        if categories:
            top.setBottom(rect.center().y())
            bottom.setTop(rect.center().y() + 1)

        painter.setFont(option.font)
        painter.setPen(QColor("#f6ead2"))
        align = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        painter.drawText(top, align, mod.name)

        if categories:
            small = QFont(option.font)
            if small.pixelSize() > 0:  # the size was set in px in QSS
                small.setPixelSize(round(small.pixelSize() * 0.8))
            else:
                small.setPointSizeF(small.pointSizeF() * 0.8)
            painter.setFont(small)
            painter.setPen(QColor("#cfbf9d"))
            painter.drawText(bottom, align, categories)
        painter.restore()

    def sizeHint(self, option, index):
        height = max(self.thumb.height(), 2 * option.fontMetrics.height()) + self.pad
        return QSize(super().sizeHint(option, index).width(), height)


class VersionsDelegate(QStyledItemDelegate):
    """Combo box with the versions of the mod in the edited row."""

    ARROW = "\u25be "

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        # the arrow tells that the version can be chosen before the editor is open
        if index.flags() & Qt.ItemFlag.ItemIsEditable:
            painter.save()
            painter.setPen(QColor("#ffd84a"))
            painter.drawText(option.rect, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.ARROW)
            painter.restore()

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        # room for the arrow, so ResizeToContents does not overlap it with the text
        size.setWidth(size.width() + 2 * option.fontMetrics.horizontalAdvance(self.ARROW))
        return size

    def createEditor(self, parent, option, index):
        combo = QComboBox(parent)
        combo.addItems(index.data(VersionsRole))
        combo.activated.connect(lambda _: self._finish(combo))
        QTimer.singleShot(0, combo.showPopup)  # one click opens the list
        return combo

    def setEditorData(self, editor, index):
        editor.setCurrentText(index.data(Qt.ItemDataRole.EditRole))

    def setModelData(self, editor, model, index):
        model.setData(index, editor.currentText())

    def updateEditorGeometry(self, editor, option, index):
        rect = QRect(option.rect)
        height = max(rect.height(), editor.sizeHint().height())
        rect.translate(0, -(height - rect.height()) // 2)
        rect.setHeight(height)
        editor.setGeometry(rect)

    def _finish(self, combo):
        self.commitData.emit(combo)
        self.closeEditor.emit(combo)