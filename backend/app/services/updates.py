"""New versions of the packed app, taken from its GitHub releases."""
import hashlib
import http.client
import json
import logging
import re
import shutil
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.paths import DATA_DIR
from app.version import RELEASES_URL, REPOSITORY_URL, VERSION

logger = logging.getLogger(__name__)

DOWNLOAD_DIR = DATA_DIR / "updates"
TIMEOUT = 20  # Without any data, not for the whole file
CHUNK = 1024 * 1024
IS_WINDOWS = sys.platform == "win32"
LICENSE_NAME = "LICENSE"  # Every release has it as a file, see desktop-app.yml
TAG = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")


class UpdateError(Exception):
    """Worded for the user."""


@dataclass(frozen=True)
class Update:
    version: str
    notes: str
    url: str
    sha256: str
    has_new_license: bool


def _parse_version(tag: str) -> Optional[tuple[int, ...]]:
    match = TAG.fullmatch(tag)
    return tuple(map(int, match.groups())) if match else None


def get_license_url(version: str) -> str:
    return f"{REPOSITORY_URL}/blob/v{version}/LICENSE"


def _get_license_checksum() -> Optional[str]:
    """Of the license that came with this copy."""
    if getattr(sys, "frozen", False):
        path = Path(sys.executable).parent / "LICENSE.txt"
    else:
        path = Path(__file__).resolve().parents[3] / "LICENSE"
    try:
        text = path.read_text(encoding="utf-8")  # On Windows the file has other line ends
    except (OSError, ValueError) as exc:
        logger.warning("Cannot read the license: %s", exc)
        return None
    return hashlib.sha256(text.encode()).hexdigest()


def _get_checksum(asset: dict) -> Optional[str]:
    kind, _, checksum = (asset.get("digest") or "").partition(":")
    return checksum.lower() if kind == "sha256" and checksum else None


def _open(url: str, accept: str):
    request = urllib.request.Request(
        url, headers={"Accept": accept, "User-Agent": f"Horastra/{VERSION}"}
    )
    return urllib.request.urlopen(request, timeout=TIMEOUT)


def _read_release(release: dict, version: tuple[int, ...]) -> Optional[Update]:
    """None if the release has no file for this system, or no checksum to check it with."""
    name = ".".join(map(str, version))
    # The name for Linux has no version, because an update keeps the name of the file
    ending = f"-Setup-{name}.exe" if IS_WINDOWS else "-x86_64.AppImage"
    checksums = {asset["name"]: _get_checksum(asset) for asset in release["assets"]}
    # Without the file nobody knows, so it counts as new and the user is asked
    new_license = checksums.get(LICENSE_NAME)
    has_new_license = new_license is None or new_license != _get_license_checksum()
    for asset in release["assets"]:
        if asset["name"].endswith(ending) and (checksum := checksums[asset["name"]]):
            return Update(
                name, release.get("body") or "", asset["browser_download_url"], checksum, has_new_license
            )
    return None


def find_update() -> Optional[Update]:
    """The newest version, if it is newer than this one."""
    try:
        with _open(RELEASES_URL, "application/vnd.github+json") as response:
            releases = json.load(response)
    except (OSError, http.client.HTTPException, ValueError) as exc:
        logger.warning("Cannot look for updates: %s", exc)
        raise UpdateError("Cannot look for updates. Check your internet connection.") from exc

    current = _parse_version(VERSION)
    newest, update = current, None
    for release in releases:
        version = _parse_version(release["tag_name"])
        # Until 1.0 every version may be a trial one
        is_wanted = not release["draft"] and (not release["prerelease"] or current < (1, 0, 0))
        if version and version > newest and is_wanted and (found := _read_release(release, version)):
            newest, update = version, found
    return update


def download(update: Update) -> Path:
    """Get the new version and make sure that it is the published one."""
    path = DOWNLOAD_DIR / f"Setup-{update.version}{'.exe' if IS_WINDOWS else ''}"
    checksum = hashlib.sha256()
    try:
        DOWNLOAD_DIR.mkdir(exist_ok=True)
        with _open(update.url, "application/octet-stream") as response, open(path, "wb") as file:
            while chunk := response.read(CHUNK):
                checksum.update(chunk)
                file.write(chunk)
    except (OSError, http.client.HTTPException) as exc:
        logger.warning("Cannot download %s: %s", update.url, exc)
        raise UpdateError("Cannot download the update. Try again later.") from exc
    if checksum.hexdigest() != update.sha256:
        logger.error("Wrong checksum of %s", update.url)
        delete_downloads()
        raise UpdateError("The downloaded update is damaged, so it was not installed. Try again later.")
    return path


def replace_file(path: Path, new: Path) -> None:
    """Put the new version in the place of the running one, which can go on until it is closed."""
    # First next to it: only there the change happens in one step, so a failure leaves the old file whole
    copy = path.with_name(f".{path.name}.new")
    try:
        shutil.copyfile(new, copy)
        copy.chmod(path.stat().st_mode | 0o100)
        copy.replace(path)
    except OSError as exc:
        logger.warning("Cannot replace %s: %s", path, exc)
        copy.unlink(missing_ok=True)
        raise UpdateError(f"Cannot write to {path.parent}. Move the app to a folder of yours and try again.") from exc


def delete_downloads() -> None:
    shutil.rmtree(DOWNLOAD_DIR, ignore_errors=True)
