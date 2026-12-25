# PyInstaller recipe. Build the frontend first, then run: pyinstaller desktop.spec
import re
import runpy
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

sys.path.insert(0, SPECPATH)
from third_party import make_notices

NAME = "Horastra"
VERSION = runpy.run_path("app/version.py")["VERSION"]
numbers = (*map(int, VERSION.split(".")), 0)
ENGLISH, UNICODE = 0x409, 1200

analysis = Analysis(
    ["desktop.py"],
    datas=[("../frontend/dist", "frontend"), (".env.example", ".")],
    hiddenimports=collect_submodules("app"),
    # Only optional imports ask for setuptools, and it brings an LGPL library along
    excludes=["pytest", "tkinter", "setuptools", "_distutils_hack", "pkg_resources"],
)
# Windows 10 and newer has these itself. PyInstaller takes them from any program in PATH
SYSTEM_DLL = re.compile(r"(api-ms-win-.*|ucrtbase)\.dll", re.IGNORECASE)
analysis.binaries = [item for item in analysis.binaries if not SYSTEM_DLL.fullmatch(Path(item[0]).name)]
analysis.datas = [item for item in analysis.datas if Path(item[0]).name != "pywebview-android.jar"]
exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name=NAME,
    icon="assets/icon.ico",
    console=False,
    # Shown in the properties of the file
    version=VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            StringFileInfo([StringTable(f"{ENGLISH:04x}{UNICODE:04x}", [
                StringStruct("CompanyName", "Asperastra"),
                StringStruct("FileDescription", NAME),
                StringStruct("FileVersion", VERSION),
                StringStruct("ProductName", NAME),
                StringStruct("ProductVersion", VERSION),
            ])]),
            VarFileInfo([VarStruct("Translation", [ENGLISH, UNICODE])]),
        ],
    ),
)
# A folder and not a single file: that one unpacks itself on every start
COLLECT(exe, analysis.binaries, analysis.datas, name=NAME)

packed = [*analysis.scripts, *analysis.pure, *analysis.binaries, *analysis.datas]
app_dir = Path(DISTPATH) / NAME
notices = make_notices(source for _, source, _ in packed)
(app_dir / "THIRD-PARTY-LICENSES.txt").write_text(notices, encoding="utf-8")
(app_dir / "LICENSE.txt").write_text(Path("../LICENSE").read_text(encoding="utf-8"), encoding="utf-8")
