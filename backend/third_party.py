"""
Collects the licenses of everything packed into the app, for desktop.spec.

Most of them only ask that their text comes with every copy. The build stops when a text is
missing, or when a library has a GPL-like license: those can forbid selling the app or
keeping our own license, so somebody has to look first.
"""
import json
import re
import subprocess
import sys
import sysconfig
from importlib import metadata
from pathlib import Path
from typing import Iterable

BACKEND_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BACKEND_DIR.parent / "frontend"
# Texts for what comes without one. A file named like a package is used for that package
OWN_TEXTS_DIR = BACKEND_DIR / "licenses"
LICENSE_FILE = re.compile(r"(licen[sc]e|copying|notice)", re.IGNORECASE)
COPYLEFT = re.compile(r"GPL|General Public License", re.IGNORECASE)
# Its exception allows to pack any program: https://pyinstaller.org/en/stable/license.html
PACKERS = {"pyinstaller", "pyinstaller-hooks-contrib"}
# Its styles are part of the built page, although npm lists it as a tool
BUNDLED_TOOLS = {"node_modules/tailwindcss"}
# Under the LGPL, which licenses/qt.txt takes care of
QT_PACKAGES = {
    "pyside6", "pyside6-addons", "pyside6-essentials", "pyside6-pdf", "pyside6-webengine", "shiboken6",
}
# Ubuntu packages with libraries that may be in the app for Linux, without the number at the end.
# Look at the license of a new one before adding it: GPL-like ones are not for this list
UBUNTU_PACKAGES = re.compile(
    r"libbrotli|libbz2-|libffi|liblzma|libnspr|libnss|libsqlite3-|libssl|libuuid|libxcb-[a-z-]+"
    r"|libxcomposite|libxdamage|libxext|libxfixes|libxi|libxkbcommon(-x11-)?|libxkbfile|libxrandr|libxrender|libxtst|libzstd"
)
LINE = "=" * 80


def _name(dist: metadata.Distribution) -> str:
    return re.sub(r"[-_.]+", "-", dist.metadata["Name"]).lower()


def find_packages(files: Iterable[str]) -> list[metadata.Distribution]:
    """The installed packages that these files belong to."""
    wanted = {Path(file).resolve() for file in files if file}
    return sorted(
        (
            dist for dist in metadata.distributions()
            if any(Path(dist.locate_file(file)).resolve() in wanted for file in dist.files or [])
        ),
        key=_name,
    )


def _get_license(dist: metadata.Distribution) -> str:
    info = dist.metadata
    if expression := info.get("License-Expression"):
        return expression
    classifiers = [
        value.split(" :: ")[-1] for value in info.get_all("Classifier", [])
        if value.startswith("License :: ")
    ]
    # Some packages put the whole text into this field
    first_line = (info.get("License") or "").strip().split("\n")[0].strip()
    return ", ".join(dict.fromkeys(filter(None, [first_line, *classifiers]))) or "see below"


def _read_package(dist: metadata.Distribution) -> str:
    name = _name(dist)
    kind = _get_license(dist)
    if name not in PACKERS and COPYLEFT.search(kind):
        raise RuntimeError(f"{name} has the license {kind}. Check whether the app may contain it.")

    info_files = [file for file in dist.files or [] if ".dist-info" in str(file)]
    texts = [
        file.locate().read_text(encoding="utf-8", errors="replace")
        for file in info_files if LICENSE_FILE.search(file.name)
    ]
    own_text = OWN_TEXTS_DIR / f"{name}.txt"
    if not texts and own_text.exists():
        texts = [own_text.read_text(encoding="utf-8")]
    if not texts:
        raise RuntimeError(f"{name} has no license text. Add it as {own_text}")

    # Compiled packages list the Rust libraries inside them
    crates = {
        (crate["name"], crate.get("version", ""), _get_crate_license(crate))
        for file in info_files if file.name.endswith(".cyclonedx.json")
        for crate in json.loads(file.locate().read_text(encoding="utf-8")).get("components", [])
    }
    if crates:
        lines = [f"- {crate} {version}: {license}" for crate, version, license in sorted(crates)]
        texts.append(
            "It contains these Rust libraries. Their texts are at https://crates.io\n\n" + "\n".join(lines)
        )
    return _format(f"{dist.metadata['Name']} {dist.version}", kind, texts)


def _get_crate_license(crate: dict) -> str:
    kinds = []
    for item in crate.get("licenses", []):
        license = item.get("license", {})
        kinds.append(item.get("expression") or license.get("id") or license.get("name") or "")
    kind = ", ".join(filter(None, kinds)) or "unknown"
    # "MIT OR LGPL" leaves the choice to us
    if COPYLEFT.search(kind) and " OR " not in kind:
        raise RuntimeError(f"{crate['name']} has the license {kind}. Check whether the app may contain it.")
    return kind


def _read_npm_packages() -> list[str]:
    lock = json.loads((FRONTEND_DIR / "package-lock.json").read_text(encoding="utf-8"))
    result = []
    for path, package in sorted(lock["packages"].items()):
        if not path or (package.get("dev") and path not in BUNDLED_TOOLS):
            continue
        name = path.removeprefix("node_modules/")
        kind = package.get("license", "see below")
        if COPYLEFT.search(kind):
            raise RuntimeError(f"{name} has the license {kind}. Check whether the app may contain it.")
        texts = [
            file.read_text(encoding="utf-8") for file in sorted((FRONTEND_DIR / path).iterdir())
            if file.is_file() and LICENSE_FILE.search(file.name)
        ]
        if not texts:
            raise RuntimeError(f"{name} has no license text")
        result.append(_format(f"{name} {package['version']}", kind, texts))
    return result


def _format(title: str, kind: str, texts: list[str]) -> str:
    body = "\n\n".join(text.replace("\r\n", "\n").strip() for text in texts)
    return f"{LINE}\n{title}\nLicense: {kind}\n{LINE}\n\n{body}\n"


def _read_text(name: str) -> str:
    return (OWN_TEXTS_DIR / name).read_text(encoding="utf-8")


def _read_qt(version: str) -> str:
    texts = [_read_text("qt.txt").replace("{version}", version), _read_text("lgpl-3.0.txt"), _read_text("gpl-3.0.txt")]
    return _format("Qt and PySide6", "LGPL-3.0-only", texts)


def find_ubuntu_package(file: Path) -> str:
    """The package that has put this library on the computer."""
    # Ubuntu has joined /lib with /usr/lib, but its list of files may have either of them
    path = str(file)
    other = path.removeprefix("/usr") if path.startswith("/usr/") else f"/usr{path}"
    for name in (path, other):
        result = subprocess.run(["dpkg-query", "--search", name], capture_output=True, text=True)
        if result.returncode == 0:
            return result.stdout.split(":")[0]
    raise RuntimeError(f"No package of Ubuntu has {file}, so its license is unknown")


def _read_ubuntu_packages(files: Iterable[str]) -> list[str]:
    """The licenses of the libraries that the Linux app takes from the computer that builds it."""
    own_dirs = [Path(sys.prefix).resolve(), BACKEND_DIR.parent]
    if sys.base_prefix != "/usr":
        own_dirs.append(Path(sys.base_prefix).resolve())
    packages = set()
    for file in {Path(file) for file in files if file}:
        # The license of Python covers its own modules
        if file.is_absolute() and ".so" in file.name and "python3" not in str(file):
            if not any(file.resolve().is_relative_to(folder) for folder in own_dirs):
                packages.add(find_ubuntu_package(file))
    result = []
    for name in sorted(packages):
        if not re.fullmatch(rf"({UBUNTU_PACKAGES.pattern})[\d.]*(t64)?", name):
            raise RuntimeError(f"Check whether the app may contain {name}, then add it to UBUNTU_PACKAGES")
        text = Path(f"/usr/share/doc/{name}/copyright").read_text(encoding="utf-8", errors="replace")
        result.append(_format(f"{name} from Ubuntu", "see below", [text]))
    return result


def _read_python_license() -> str:
    # The Python for Windows has it here, with the licenses of OpenSSL, SQLite and others in it
    path = Path(sys.base_prefix) / "LICENSE.txt"
    if sys.platform != "win32":
        path = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    return path.read_text(encoding="utf-8", errors="replace")


def make_notices(files: Iterable[str]) -> str:
    """One text with all licenses. The files are those that PyInstaller has packed."""
    files = list(files)
    packages = find_packages(files)
    # Its starter is in every packed app, but not among the files
    if "pyinstaller" not in map(_name, packages):
        packages.append(metadata.distribution("pyinstaller"))
    if sys.platform == "win32":
        system_parts = [_format("Microsoft Edge WebView2 SDK", "BSD-3-Clause", [_read_text("webview2.txt")])]
    else:
        system_parts = [
            _format("AppImage runtime", "MIT and others", [_read_text("appimage-runtime.txt")]),
            _read_qt(metadata.version("pyside6")),
            *_read_ubuntu_packages(files),
        ]
    parts = [
        "Horastra contains the software below. Each part keeps its own license,\n"
        "and the license of Horastra does not change it.\n",
        _format(f"Python {sys.version.split()[0]}", "PSF-2.0 and others", [_read_python_license()]),
        *system_parts,
        *(_read_package(package) for package in packages if _name(package) not in QT_PACKAGES),
        *_read_npm_packages(),
    ]
    return "\n".join(parts)
