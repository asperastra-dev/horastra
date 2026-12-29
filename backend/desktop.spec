# PyInstaller recipe. Build the frontend first, then run: pyinstaller desktop.spec
import re
import runpy
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

sys.path.insert(0, SPECPATH)
from third_party import make_notices

NAME = "Horastra"
VERSION = runpy.run_path("app/version.py")["VERSION"]
IS_WINDOWS = sys.platform == "win32"


def make_file_details():
    """Shown in the properties of the exe."""
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
    )

    numbers = (*map(int, VERSION.split(".")), 0)
    english, unicode = 0x409, 1200
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            StringFileInfo([StringTable(f"{english:04x}{unicode:04x}", [
                StringStruct("CompanyName", "Asperastra"),
                StringStruct("FileDescription", NAME),
                StringStruct("FileVersion", VERSION),
                StringStruct("ProductName", NAME),
                StringStruct("ProductVersion", VERSION),
            ])]),
            VarFileInfo([VarStruct("Translation", [english, unicode])]),
        ],
    )


datas = [("../frontend/dist", "frontend"), (".env.example", ".")]
hiddenimports = collect_submodules("app")
# Only optional imports ask for setuptools, and it brings an LGPL library along
excludes = ["pytest", "tkinter", "setuptools", "_distutils_hack", "pkg_resources"]
if IS_WINDOWS:
    datas.append(("assets/tray-*.ico", "assets"))
else:
    datas.append(("assets/icon.png", "assets"))
    hiddenimports.append("webview.platforms.qt")
    # The app has Qt instead of GTK. readline is for a console and under the GPL
    excludes += ["gi", "readline"]

analysis = Analysis(["desktop.py"], datas=datas, hiddenimports=hiddenimports, excludes=excludes)
analysis.datas = [item for item in analysis.datas if Path(item[0]).name != "pywebview-android.jar"]
if IS_WINDOWS:
    # Windows 10 and newer has these itself. PyInstaller takes them from any program in PATH
    SYSTEM_DLL = re.compile(r"(api-ms-win-.*|ucrtbase)\.dll", re.IGNORECASE)
    analysis.binaries = [item for item in analysis.binaries if not SYSTEM_DLL.fullmatch(Path(item[0]).name)]
else:
    from linux_packing import choose_files

    chosen = choose_files([*analysis.binaries, *analysis.datas])
    analysis.binaries = [item for item in chosen if item[2] != "DATA"]
    analysis.datas = [item for item in chosen if item[2] == "DATA"]
exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name=NAME,
    icon="assets/icon.ico" if IS_WINDOWS else None,
    console=False,
    version=make_file_details() if IS_WINDOWS else None,
)
# A folder and not a single file: that one unpacks itself on every start
COLLECT(exe, analysis.binaries, analysis.datas, name=NAME)

packed = [*analysis.scripts, *analysis.pure, *analysis.binaries, *analysis.datas]
app_dir = Path(DISTPATH) / NAME
notices = make_notices(source for _, source, kind in packed if kind != "SYMLINK")
(app_dir / "THIRD-PARTY-LICENSES.txt").write_text(notices, encoding="utf-8")
(app_dir / "LICENSE.txt").write_text(Path("../LICENSE").read_text(encoding="utf-8"), encoding="utf-8")
