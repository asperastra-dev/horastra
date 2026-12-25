"""
Chooses what of Qt and of the build computer goes into the Linux app, for desktop.spec.

PyInstaller takes nearly all of Qt, 670 MB. The window needs a third of that, and some of the
rest is only under the GPL, such as the virtual keyboard and the charts.
"""
import re
import subprocess
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Iterable

QT = "PySide6/"
QT_MODULES = {
    "QtCore", "QtDBus", "QtGui", "QtNetwork", "QtPrintSupport", "QtWebChannel", "QtWebEngineCore",
    "QtWebEngineWidgets", "QtWidgets",
}
QT_PLUGINS = {
    "imageformats/libqico.so", "imageformats/libqjpeg.so", "imageformats/libqsvg.so",
    "platforminputcontexts/libcomposeplatforminputcontextplugin.so",
    "platforminputcontexts/libibusplatforminputcontextplugin.so",
    "platforms/libqoffscreen.so", "platforms/libqwayland.so", "platforms/libqxcb.so",
    "platformthemes/libqxdgdesktopportal.so",
}
QT_PLUGIN_FOLDERS = (
    "wayland-decoration-client/", "wayland-graphics-integration-client/", "wayland-shell-integration/",
    "xcbglintegrations/",
)
QT_DATA = re.compile(
    r"Qt/libexec/.*|Qt/resources/(?!qtwebengine_devtools).*|Qt/translations/qtwebengine_locales/en-US\.pak"
)
# Parts of Qt that no kind of the LGPL covers. The names are those of the files, without "libQt6"
GPL_QT = re.compile(r"(Charts|DataVisualization|Graphs|VirtualKeyboard|WaylandCompositor|Quick3D|Quick3DPhysics|QuickTimeline)")
# Nothing lists these as needed: the starter of the app loads Python, and NSS loads its own parts
LOADED_LATER = re.compile(r"libpython3.*|libsoftokn3\.so|libfreebl3\.so|libfreeblpriv3\.so")
# Every Linux desktop has these. They belong to its drivers and settings, and ours could be too old for those
HOST_LIBRARY = re.compile(
    r"(ld-linux-x86-64|libc|libm|libdl|librt|libpthread|libresolv|libutil|libstdc\+\+|libgcc_s"
    r"|libX11|libX11-xcb|libxcb|libICE|libSM"
    r"|libEGL|libGL|libGLX|libOpenGL|libdrm|libgbm|libxcb-dri3|libasound|libudev|libvulkan"
    r"|libwayland-(client|cursor|egl|server)|libfontconfig|libfreetype|libexpat|libz"
    r"|libglib-2\.0|libgthread-2\.0|libgobject-2\.0|libgio-2\.0|libdbus-1|libsystemd"
    r"|libgssapi_krb5|libkrb5|libk5crypto|libkrb5support|libcom_err|libkeyutils"
    r")\.so(\.\d+)*"
)


def _is_wanted_qt(name: str) -> bool:
    """Whether the window needs this file itself. Libraries are left to the files that need them."""
    path = name.removeprefix(QT)
    if path.startswith("Qt/plugins/"):
        plugin = path.removeprefix("Qt/plugins/")
        return plugin in QT_PLUGINS or plugin.startswith(QT_PLUGIN_FOLDERS)
    if path.startswith("Qt/"):
        return bool(QT_DATA.fullmatch(path))
    return path.split(".")[0] in QT_MODULES


def _is_library(name: str) -> bool:
    """A shared library, and not a module of Python or a plugin."""
    path = PurePosixPath(name)
    return ".so" in path.name and (
        len(path.parts) == 1 or name.startswith(QT + "Qt/lib/") or path.name.startswith(("libpyside6", "libshiboken6"))
    )


@lru_cache(maxsize=None)
def _get_needed(source: str) -> list[str]:
    """The names of the libraries that this file asks for itself."""
    output = subprocess.run(["objdump", "-p", source], capture_output=True, text=True).stdout
    return re.findall(r"^\s+NEEDED\s+(\S+)$", output, re.MULTILINE)


def choose_files(items: Iterable[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    """Takes and gives what PyInstaller has found: the name in the app, the source and the kind."""
    items = list(items)
    links = [item for item in items if item[2] == "SYMLINK"]
    files = [item for item in items if item[2] != "SYMLINK"]
    libraries = {PurePosixPath(item[0]).name: item for item in files if _is_library(item[0])}

    chosen = {
        item[0]: item for item in files
        if not _is_library(item[0]) and (not item[0].startswith(QT) or _is_wanted_qt(item[0]))
    }
    waiting = [item for item in chosen.values() if item[2] != "DATA"]
    waiting += [item for name, item in libraries.items() if LOADED_LATER.fullmatch(name)]
    chosen.update({item[0]: item for item in waiting})
    missing = set()
    while waiting:
        for name in _get_needed(waiting.pop()[1]):
            if HOST_LIBRARY.fullmatch(name):
                continue
            item = libraries.get(name)
            if item is None:
                missing.add(name)
            elif item[0] not in chosen:
                chosen[item[0]] = item
                waiting.append(item)
    if missing:
        raise RuntimeError(f"Install these libraries on this computer first: {', '.join(sorted(missing))}")

    forbidden = [name for name in chosen if name.startswith(QT) and GPL_QT.search(name)]
    if forbidden:
        raise RuntimeError(f"These parts of Qt are only under the GPL: {', '.join(forbidden)}")
    # A link has the target as its source, seen from its own folder
    chosen_links = [
        link for link in links if str(PurePosixPath(link[0]).parent / link[1]) in chosen
    ]
    return [*chosen.values(), *chosen_links]
