"""
Collects the licenses of everything packed into the app, for desktop.spec.

Most of them only ask that their text comes with every copy. The build stops when a text is
missing, or when a library has a GPL-like license: those can forbid selling the app or
keeping our own license, so somebody has to look first.
"""
import json
import re
import sys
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


def make_notices(files: Iterable[str]) -> str:
    """One text with all licenses. The files are those that PyInstaller has packed."""
    packages = find_packages(files)
    # Its starter is in every packed app, but not among the files
    if "pyinstaller" not in map(_name, packages):
        packages.append(metadata.distribution("pyinstaller"))
    # The Python for Windows has it here, with the licenses of OpenSSL, SQLite and others in it
    python_text = (Path(sys.base_prefix) / "LICENSE.txt").read_text(encoding="utf-8", errors="replace")
    webview_text = (OWN_TEXTS_DIR / "webview2.txt").read_text(encoding="utf-8")
    parts = [
        "Horastra contains the software below. Each part keeps its own license,\n"
        "and the license of Horastra does not change it.\n",
        _format(f"Python {sys.version.split()[0]}", "PSF-2.0 and others", [python_text]),
        _format("Microsoft Edge WebView2 SDK", "BSD-3-Clause", [webview_text]),
        *map(_read_package, packages),
        *_read_npm_packages(),
    ]
    return "\n".join(parts)
