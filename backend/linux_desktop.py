"""What the packed app needs on Linux, where every system keeps its files in other places."""
import logging
import os
import subprocess
import sys
import webbrowser
from pathlib import Path

from app.system_env import CLEAN_ENV

# Debian and Ubuntu, Fedora, openSUSE, Arch
CERTIFICATES = (
    "/etc/ssl/certs/ca-certificates.crt",
    "/etc/pki/tls/certs/ca-bundle.crt",
    "/etc/ssl/ca-bundle.pem",
    "/etc/ca-certificates/extracted/tls-ca-bundle.pem",
)


class _SystemBrowser(webbrowser.BaseBrowser):
    """Opens links with the program that the user has chosen for them."""

    def open(self, url: str, new: int = 0, autoraise: bool = True) -> bool:
        try:
            subprocess.Popen(
                ["xdg-open", url], env=CLEAN_ENV, start_new_session=True,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except OSError:
            logging.exception("Cannot open a link")
            return False
        return True


def _can_use_sandbox() -> bool:
    """Whether the system lets the window lock its page in. Ubuntu allows that only to programs it knows."""
    if os.geteuid() == 0:
        return False
    child = os.fork()
    if child == 0:
        try:
            os.unshare(os.CLONE_NEWUSER)
            # Ubuntu allows the first step to everyone, but then nothing more
            os.unshare(os.CLONE_NEWPID | os.CLONE_NEWNET)
        except OSError:
            os._exit(1)
        os._exit(0)
    return os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]) == 0


def prepare(name: str) -> None:
    """Call it at the start, before there are other threads."""
    # Qt names the app after its file, and desktops show that name in their lists of windows
    sys.argv[0] = name
    # Only Qt is in the app. Else pywebview looks for GTK first
    os.environ["PYWEBVIEW_GUI"] = "qt"
    webbrowser.register("system", None, _SystemBrowser(), preferred=True)
    # OpenSSL knows only where the computer that built the app has them
    if "SSL_CERT_FILE" not in os.environ:
        if found := next(filter(os.path.exists, CERTIFICATES), None):
            os.environ["SSL_CERT_FILE"] = found
    if not _can_use_sandbox():
        # Else the window does not open at all. It only shows our own page, and links open in the browser
        os.environ["QTWEBENGINE_DISABLE_SANDBOX"] = "1"


def get_appimage() -> Path | None:
    """The file that the user has started, if the app is one."""
    path = os.getenv("APPIMAGE")
    return Path(path) if path else None


def restart(appimage: Path) -> None:
    """Start the file again. The new copy closes this one."""
    subprocess.Popen([appimage, "--replace"], env=CLEAN_ENV, start_new_session=True)
