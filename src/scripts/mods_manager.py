import tempfile
import xml.etree.ElementTree
from dataclasses import dataclass
from enum import IntFlag
import queue
import requests
import os
from pathlib import Path
import shutil
from hashlib import sha256
from zipfile import ZipFile, BadZipfile
# from src.scripts.heroes_v_file_seeker import filehash
from xml.etree import ElementTree as ET
from typing import Optional, Dict
from urllib.parse import urljoin
from hashlib import sha256
from src.scripts.downloaders import DownloadManager


# As will be used below, a return value that is indicating artificial internal
# progress of any task
@dataclass
class Progress:
    passed: int
    total: int
    desc: str = 'Work'

    def percent(self):
        if self.total == 0:
            return 100.0
        return round(self.passed / self.total * 100, 2)


def filehash(filepath):
    if os.path.exists(filepath) and os.path.isfile(filepath):
        with open(filepath, 'rb') as file:
            return sha256(file.read()).hexdigest()
    else:
        raise FileNotFoundError(f"{filepath} is not a file")


class ManagementError(Exception):
    pass


DB_CONNECTION_ERROR = "Connection to mods database failed. Check network or try again later"
DOWNLOAD_ERROR = "Failed to download the mod. Check network or try again later"


class ModState(IntFlag):
    MISSING = 0
    DOWNLOADED = 1
    ENABLED = 2
    INSTALLED = 4


class ModVersion:

    def __init__(self, version_name: str, download_url: str,
                 source_hash: str,
                 manifest: dict[str, str],
                 download_folder="./",
                 temporary_storage="./",
                 installation_folder="./"):
        if download_url is None:
            raise ManagementError("Donwload URL missed") from ValueError
        self.name = version_name
        self.download_url = download_url
        self.download_folder = download_folder
        self.temporary_storage = temporary_storage
        self.installation_folder = installation_folder
        self.source_hash = (source_hash or '').lower()
        self.contents_manifest = {path.replace('\\', '/'): (value or '').lower()
                                  for path, value in manifest.items()}
        self.package_path = os.path.join(self.download_folder, self.name + '.zip')
        self.package_namelist = list(self.contents_manifest.keys())
        self.__package_size = None
        self.state = ModState.MISSING

    def __eq__(self, other):
        if not isinstance(other, ModVersion):
            return NotImplemented
        if self.name != other.name:
            return False
        if self.download_url != other.download_url:
            return False
        for file, hash in self.contents_manifest.items():
            if other.contents_manifest.get(file) != hash:
                return False
        return True

    def __ne__(self, other):
        return not self.__eq__(other)

    def isDownloaded(self):
        return ModState.DOWNLOADED in self.state

    def isInstalled(self):
        return ModState.INSTALLED in self.state

    def isEnabled(self):
        return ModState.ENABLED in self.state

    def consistencyInFolder(self, folder):
        if len(self.contents_manifest.keys()) == 0:
            return 0
        matches = 0
        entries = len(self.contents_manifest)
        for rel_path, standard_hash in self.contents_manifest.items():
            abs_path = os.path.join(folder, rel_path)
            if os.path.exists(abs_path):
                # Only files are counted
                # print(f"Real {filehash(abs_path)} | Iconic {standard_hash}")
                if filehash(abs_path) == standard_hash:
                    matches += 1
        if entries == 0:
            return 0
        else:
            return matches / entries

    def updateState(self):
        """Recompute the state from what is actually on disk."""
        state = ModState.MISSING
        if os.path.isfile(self.package_path) and filehash(self.package_path) == self.source_hash:
            state |= ModState.DOWNLOADED
        if self.consistencyInFolder(self.installation_folder) == 1:
            state |= ModState.INSTALLED | ModState.ENABLED
        # todo: add 'installed but modified' state of mod version
        elif self.consistencyInFolder(self.temporary_storage) == 1:
            state |= ModState.INSTALLED
        self.state = state
        return state

    def download(self):
        self.updateState()
        if not self.isDownloaded():
            try:
                download_url = DownloadManager().resolve(self.download_url)

                response = requests.get(
                    download_url,
                    timeout=10,
                    stream=True
                )
            except requests.RequestException as err:
                print(f"Download failed: {err}")
                raise ManagementError(DOWNLOAD_ERROR) from err
            else:
                if response.status_code == 200:

                    # Get file name from response metadata (HTTP headers)
                    # if 'content-disposition' in response.headers.keys():
                    #     content_disposition = response.headers.get('content-disposition')
                    #     if 'attachment' in content_disposition or 'inline' in content_disposition:
                    #         if 'filename=' in content_disposition:
                    #             temporary_file_name = content_disposition.split('filename=')[1].strip('\'\"')
                    # elif 'application/' in response.headers.get('content-type'):
                    #     temporary_file_name = self.download_url.split('/')[-1]

                    # Save downloaded file to local
                    print(f"Downloading to '{self.package_path}'")

                    file_size = int(response.headers.get('content-length', 0))
                    written = 0
                    yield Progress(written, file_size, 'Downloading')

                    partial = self.package_path + '.part'
                    try:
                        with open(partial, 'wb') as temporary_file:
                            for chunk in response.iter_content(chunk_size=262144):  # iter by 256 kb
                                written += len(chunk)
                                temporary_file.write(chunk)
                                yield Progress(written, file_size, 'Downloading')
                        if filehash(partial) != self.source_hash:
                            raise ManagementError("Downloaded file does not match sha256 from the mods list: "
                                                  + self.download_url)
                        os.replace(partial, self.package_path)
                        self.state |= ModState.DOWNLOADED
                    except requests.RequestException as err:
                        print(f"Download interrupted: {err}")
                        raise ManagementError(DOWNLOAD_ERROR) from err
                    finally:
                        # left only after an error or cancellation
                        if os.path.exists(partial):
                            os.remove(partial)
                else:
                    print(f"Download of {self.download_url} failed with status {response.status_code}")
                    raise ManagementError(DOWNLOAD_ERROR)

    def install(self):
        self.updateState()
        if self.isInstalled():
            yield from self.enable()
            return
        # If no package downloaded, download it
        yield from self.download()
        file_size = os.path.getsize(self.package_path)
        yield Progress(0, file_size, 'Unpacking')
        try:
            with ZipFile(self.package_path, 'r') as installed_package:
                # checked before extraction, so a wrong package leaves the game folder untouched
                self._verifyPackage(installed_package)
                installed_package.extractall(self.installation_folder)
        except BadZipfile as er:
            raise ManagementError("Invalid package provided : " + self.package_path) from er
        self.state |= ModState.INSTALLED | ModState.ENABLED
        yield Progress(file_size, file_size, 'Unpacked')

    def _verifyPackage(self, package):
        names = set(package.namelist())
        problems = []
        for rel_path, expected in self.contents_manifest.items():
            if rel_path not in names:
                problems.append(f"missing: {rel_path}")
            elif sha256(package.read(rel_path)).hexdigest() != expected:
                problems.append(f"sha256 differs: {rel_path}")
        if problems:
            print("Archive contents:", *sorted(names), sep="\n  ")
            print("Problems:", *problems, sep="\n  ")
            raise ManagementError(f"The package does not match the mods list "
                                  f"({len(problems)} of {len(self.contents_manifest)} files).\n"
                                  + "\n".join(problems[:5]))

    def _movePackages(self, src, dst):

        print(f"Asked to move ALL from {src} to {dst}")

        objects_total = len(self.package_namelist)
        objects_moved = 0
        moved_packages = []
        old_path = ""

        try:
            for rel_path in self.package_namelist:
                old_path = os.path.join(src, rel_path)
                new_path = os.path.join(dst, rel_path)
                os.makedirs(os.path.dirname(new_path), exist_ok=True)
                # shutil.move, unlike os.replace, works across drives
                shutil.move(old_path, new_path)
                moved_packages.append((old_path, new_path))
                objects_moved += 1
                yield Progress(objects_moved, objects_total, 'Moving packages')
        except BaseException as exc:  # GeneratorExit (cancellation) included
            for old, new in reversed(moved_packages):
                shutil.move(new, old)
            if isinstance(exc, OSError):
                raise ManagementError(f"Failed to move '{old_path}'. "
                                      f"Close all applications that might use this file") from exc
            raise

        for rel_path in reversed(self.package_namelist):
            curr_dir = os.path.dirname(str(os.path.join(src, rel_path)))
            while (os.path.normpath(curr_dir) != os.path.normpath(src)
                   and os.path.isdir(curr_dir) and not os.listdir(curr_dir)):
                os.rmdir(curr_dir)
                curr_dir = os.path.dirname(curr_dir)
                yield Progress(0, 0, 'Cleaning up')

    def disable(self):
        if self.isEnabled():
            yield from self._movePackages(self.installation_folder, self.temporary_storage)
            self.state &= ~ModState.ENABLED

    def enable(self):
        if self.isInstalled() and not self.isEnabled():
            yield from self._movePackages(self.temporary_storage, self.installation_folder)
            self.state |= ModState.ENABLED

    def uninstall(self):
        self.updateState()
        if self.isInstalled():
            objects_total = len(self.package_namelist) + 1
            objects_removed = 0
            cleaned_dir = self.temporary_storage if not self.isEnabled() else self.installation_folder
            for rel_path in reversed(self.package_namelist):
                abs_path = os.path.join(cleaned_dir, rel_path)
                objects_removed += 1
                yield Progress(objects_removed, objects_total, 'Uninstalling')
                # If any file deleted someway, it doesn't matter for uninstallation
                if not os.path.exists(abs_path):
                    continue
                if os.path.isfile(abs_path):
                    os.remove(abs_path)
                else:
                    shutil.rmtree(abs_path, ignore_errors=True)
            if os.path.exists(self.package_path):
                os.remove(self.package_path)
            self.state = ModState.MISSING
            yield Progress(objects_total, objects_total, 'Uninstalling')


class SupportedMod:

    def __init__(self, versions: list[ModVersion], categories: list[str],
                 authors: list[tuple], thumbnail_images: list[str],
                 name: str = '', description: str = '', homepage: str = ''):
        self.versions = versions
        self.name = name
        self.desc = description
        self.home_page = homepage
        # shown in the table and the card; all optional, so an old modsDB.xml still loads
        self.categories = categories
        self.authors = authors  # ((name, url), ...), url may be empty
        self.thumbnail_images = thumbnail_images  # absolute URLs, may be empty

    def getAllVersions(self):
        return self.versions

    def getVersion(self, version: str | int):
        index = None
        if type(version) is int:
            index = version
        elif type(version) is str:
            for i, elem in enumerate(self.versions):
                if elem.name == version:
                    index = i
                    break
        else:
            err_msg = f"Invalid object type '{type(version)}. 'int' index, or 'str' version name expected"
            raise ManagementError(err_msg) from \
                TypeError(err_msg)
        return self.versions[index]

    def addVersion(self, version: ModVersion):
        self.versions.append(version)

    def removeVersion(self, version: ModVersion | str | int):
        if type(version) is ModVersion:
            version = version.name
        self.versions.remove(self.getVersion(version))

    def getInstalledVersion(self):
        for version in self.versions:
            if version.isInstalled():
                return version
        return None

    def getLatestVersion(self):
        return self.versions[0]

    def install(self, version: Optional[ModVersion] = None):
        if version is None:
            version = self.getLatestVersion()
        current = self.getInstalledVersion()
        if current is version:
            yield Progress(0, 0, 'Installed already')
            return
        elif current is not None:
            for progress in current.uninstall():
                yield progress

        for progress in version.install():
            yield progress

    def uninstall(self):
        installed = self.getInstalledVersion()
        if installed is None:
            raise ManagementError('Uninstallation impossible: mod is not installed')
        else:
            for progress in installed.uninstall():
                yield progress

    def enable(self):
        installed = self.getInstalledVersion()
        if installed is None:
            raise ManagementError('Enabling is impossible: mod is not installed')
        elif installed is not None:
            for progress in installed.enable():
                yield progress

    def disable(self):
        installed = self.getInstalledVersion()
        if installed is None:
            raise ManagementError('Disabling is impossible: mod is not installed')
        elif installed is not None:
            for progress in installed.disable():
                yield progress

    def update(self):
        latest = self.getLatestVersion()
        current = self.getInstalledVersion()
        if current is None:
            for progress in latest.install():
                yield progress
        elif latest != current:
            for progress in current.uninstall():
                yield progress
            for progress in latest.install():
                yield progress

    def updateTo(self, version: ModVersion | str | int):
        if type(version) is ModVersion:
            target = version
        else:
            target = self.getVersion(version)
        current = self.getInstalledVersion()
        if current is not None:
            for progress in current.uninstall():
                yield progress
        for progress in target.install():
            yield progress


class ModManager:

    def __init__(self, mod_db_url, mods_folder: str = ''):
        self.url = mod_db_url
        self.mods: Dict[str, SupportedMod] = {}
        self.download_folder = str(Path.home() / "Downloads/")
        self.game_mods_folder = mods_folder
        self.temporary_folder = os.path.join(tempfile.gettempdir(), "ModsManager/")
        if not os.path.exists(self.temporary_folder):
            os.mkdir(self.temporary_folder)

    def getAllMods(self):
        return self.mods

    def getMod(self, mod_name: str):
        return self.mods.get(mod_name)

    def addMod(self, mod: SupportedMod):
        if mod.name in self.mods.keys():
            raise ManagementError(f"Mod '{mod.name}' already exists!")
        self.mods[mod.name] = mod

    def removeMod(self, mod: SupportedMod | str):
        if type(mod) is str:
            name = mod
        elif type(mod) is SupportedMod:
            name = mod.name
        else:
            err_msg = (f"Invalid object type '{type(version)}. 'str' object name or 'SupportedMod' instance"
                       f" expected")
            raise ManagementError(err_msg) from \
                TypeError(err_msg)
        return self.mods.pop(name)

    # I suppose different possible ways to store mods DB.
    # Currently, XML is enough
    def parseModDB(self):
        try:
            CA_FILE = str(Path(__file__).resolve().with_name("ca.pem"))
            response = requests.get(self.url, verify=CA_FILE, timeout=10, allow_redirects=False)
        except requests.RequestException as err:
            print(f"Mods DB request failed: {err}")
            raise ManagementError(DB_CONNECTION_ERROR) from err
        else:
            if response.status_code == 200:
                try:
                    db_root = ET.fromstring(response.content)
                except xml.etree.ElementTree.ParseError as err:
                    raise ManagementError(str(err)) from err
                else:
                    for mod_info in db_root.findall("ModInfo"):

                        name = mod_info.attrib.get('name')
                        desc = mod_info.find('DetailedDesc').text
                        home_page = mod_info.find('HomePage').attrib.get('url')
                        categories = []
                        authors = []
                        thumbnail_images = []
                        for category in mod_info.findall('Categories/Item'):
                            categories.append(category.text)
                        for author in mod_info.findall('Authors/Item'):
                            authors.append((author.text, author.get('url', '')))
                        for image in mod_info.findall('ThumbnailImages/Item'):
                            url = image.get('url', '')
                            if not "://" in url:
                                url = urljoin(self.url, url)
                            thumbnail_images.append(url)

                        mod = SupportedMod(versions=[], categories=categories, authors=authors,
                                           thumbnail_images=thumbnail_images, name=name, description=desc, homepage=home_page)
                        for version in mod_info.findall("Versions/Version"):
                            vname = version.attrib.get("v")
                            download_url = version.find("Download").attrib.get("url")
                            archive_hash = version.find("Download").attrib.get("sha256")
                            manifest = {}
                            for item in version.findall("Manifest/Item"):
                                file_rel_path = item.attrib.get('ref')
                                file_hash = item.attrib.get('sha256')
                                manifest[file_rel_path] = file_hash
                            mod.addVersion(
                                ModVersion(vname, download_url, archive_hash, manifest,
                                           download_folder=self.download_folder,
                                           temporary_storage=self.temporary_folder,
                                           installation_folder=self.game_mods_folder)
                            )
                        self.addMod(mod)

            else:
                print(f"Mods DB request failed with status {response.status_code}")
                raise ManagementError(DB_CONNECTION_ERROR)
        return self


if __name__ == "__main__":
    """manager = ModManager("http://localhost:8080/Gems.xml", "C:/Users/ashtents/HTTP Server/Temporary")
    manager.parseModDB()
    for mod in manager.getAllMods().values():
        print(f"| {mod.name}")
        print(f"| {mod.desc}")
        print(f"|{mod.home_page}")
        print(f"+{'-' * 50}")
    gemnod = manager.getMod("Gemnod")
    for progress in gemnod.install():
        print(f"{progress.desc:<12}", "------", f"{int(progress.percent()):>5}")
    print(f"+{'-' * 50}")
    for progress in gemnod.disable():
        print(f"{progress.desc:<12}", "------", f"{int(progress.percent()):>5}")
    print(f"+{'-' * 50}")
    for progress in gemnod.enable():
        print(f"{progress.desc:<12}", "------", f"{int(progress.percent()):>5}")"""
    print(filehash("C:/Users/ashtents/Downloads/Wood-wall-icon.tga"))
