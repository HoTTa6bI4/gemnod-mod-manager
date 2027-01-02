import threading

from PyQt6.QtCore import *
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


class ModsTableModel(QAbstractTableModel):
    """A row is a SupportedMod; the only own state is the version chosen by the user."""

    HEADERS = ("Modpack", "Version", "Latest version")

    def __init__(self, manager: QModManager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.mods: list[SupportedMod] = []
        self.chosen: dict[str, str] = {}
        manager.modsChanged.connect(self.refresh)

    def refresh(self):
        mods = list(self.manager.getAllMods().values())
        if mods != self.mods:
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
        if role not in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return None

        column = index.column()
        if column == 0:
            return mod.name
        if column == 2:
            return mod.versions[0].name if mod.versions else "-"
        chosen = self.chosenVersion(mod)
        if role == Qt.ItemDataRole.EditRole:
            return chosen.name if chosen else ""
        installed = mod.getInstalledVersion()
        if installed is None:
            return chosen.name if chosen else "-"
        if chosen is not installed:
            return f"⇄ {chosen.name}"  # another version is installed
        return f"✓ {installed.name}" if installed.isEnabled() else f"✓ {installed.name} (disabled)"

    def flags(self, index):
        flags = super().flags(index)
        if index.column() == 1 and not self.manager.busy:
            flags |= Qt.ItemFlag.ItemIsEditable
        return flags

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if role != Qt.ItemDataRole.EditRole or index.column() != 1 or not value:
            return False
        self.chosen[self.mods[index.row()].name] = value
        self.dataChanged.emit(index, index)
        return True


class VersionsDelegate(QStyledItemDelegate):
    """Combo box with the versions of the mod in the edited row."""

    def createEditor(self, parent, option, index):
        combo = QComboBox(parent)
        combo.addItems(index.data(VersionsRole))
        combo.activated.connect(lambda _: self._finish(combo))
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
