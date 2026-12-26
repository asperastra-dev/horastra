"""
Desktop app: the API, the built frontend and a window in one process.

From source: run `npm run build` in frontend, then `python desktop.py`.

--hidden starts without a window, only with the icon next to the clock (Windows).
--replace closes a copy that is already running, for the start after an update.
--quit only closes it, and --delete-keys forgets the saved API keys. The installer uses both.
"""
import json
import logging
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Callable

from app.system_env import CLEAN_ENV

APP_NAME = "Horastra"
HOST = "127.0.0.1"
# Always the same: a second launch finds the first one by it, and the page keeps its
# settings by address. It is below the range systems use for outgoing connections.
# Linux has its own, because Windows sees the ports of WSL and would take that copy for its own.
PORT = 27821 if sys.platform == "win32" else 27822
BACKEND_DIR = Path(__file__).resolve().parent
START_TIMEOUT = 60
STOP_TIMEOUT = 3
REPLACE_TIMEOUT = 15
ANSWER_TIMEOUT = 15
REMINDER_PERIOD = 15
# A web page cannot send this header to us, so only another copy of the app can give commands
COMMAND_HEADER = "X-Horastra-Command"
IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
IS_PACKED = getattr(sys, "frozen", False)


def get_data_dir() -> Path:
    if custom := os.getenv("SCHEDULER_DATA_DIR"):
        return Path(custom)
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / APP_NAME
    base = os.getenv("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(base) / "horastra"


def get_frontend_dir() -> Path:
    if IS_PACKED:
        return BACKEND_DIR / "frontend"
    return BACKEND_DIR.parent / "frontend" / "dist"


def prepare_data_dir() -> Path:
    data_dir = get_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    env_file = data_dir / ".env"
    if not env_file.exists():
        shutil.copyfile(BACKEND_DIR / ".env.example", env_file)
    # The app package reads this on import
    os.environ["SCHEDULER_DATA_DIR"] = str(data_dir)
    os.environ["SCHEDULER_DESKTOP"] = "1"
    return data_dir


def start_logging(data_dir: Path) -> None:
    logging.basicConfig(
        filename=data_dir / "app.log",
        filemode="w",
        encoding="utf-8",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def is_ours(port: int) -> bool:
    try:
        # A copy that is just starting takes the call at once, but answers a few seconds later
        with urllib.request.urlopen(
            f"http://{HOST}:{port}/api/health", timeout=ANSWER_TIMEOUT
        ) as response:
            return json.load(response).get("app") == "horastra"
    except (OSError, ValueError):
        return False


def send_command(command: str) -> bool:
    """Tell the copy that is already running to "show" its window or to "quit"."""
    if IS_WINDOWS:
        from windows_desktop import allow_others_to_come_forward

        allow_others_to_come_forward()
    request = urllib.request.Request(
        f"http://{HOST}:{PORT}/api/desktop/{command}", method="POST", headers={COMMAND_HEADER: "1"}
    )
    try:
        with urllib.request.urlopen(request, timeout=5):
            return True
    except OSError:
        return False  # An older version, or it has just closed


def close_running() -> bool:
    """Right after its start the other copy takes no commands yet, so ask until it is gone."""
    deadline = time.monotonic() + REPLACE_TIMEOUT
    while time.monotonic() < deadline:
        if not is_ours(PORT):
            return True
        send_command("quit")
        time.sleep(0.3)
    return False


def show_running() -> bool:
    """Right after its start the other copy has no window yet, so ask until it has."""
    deadline = time.monotonic() + ANSWER_TIMEOUT
    while time.monotonic() < deadline:
        if send_command("show"):
            return True
        time.sleep(0.3)
    return False


def open_socket(port: int) -> socket.socket | None:
    """None if the port is taken. Only one of two copies that start at once can get it."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name == "posix":
        # Right after closing the app the port counts as taken for a while. Windows has no
        # such pause, and there this option would let two programs share the port.
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind((HOST, port))
        sock.listen()  # From now on a second launch sees that this one is starting
    except OSError:
        sock.close()
        return None
    return sock


def start_server(sock: socket.socket, commands: dict[str, Callable[[], None]]):
    """Returns the running server and its thread. Commands may be added later."""
    import uvicorn
    from fastapi import HTTPException, Request
    from fastapi.staticfiles import StaticFiles
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    from app.main import app

    class Page(StaticFiles):
        async def get_response(self, path, scope):
            response = await super().get_response(path, scope)
            # Else the window may show the page of the last version from its cache
            response.headers["Cache-Control"] = "no-cache"
            return response

    # Web pages must not reach the app through a domain of theirs that points to this computer
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST, "localhost"])

    @app.post("/api/desktop/{command}", status_code=204, include_in_schema=False)
    def run_command(command: str, request: Request) -> None:
        if COMMAND_HEADER not in request.headers or command not in commands:
            raise HTTPException(status_code=404)
        commands[command]()

    app.mount("/", Page(directory=get_frontend_dir(), html=True))
    # Without a console there is no stdout, which uvicorn's own log setup needs
    config = uvicorn.Config(app, log_config=None, timeout_graceful_shutdown=STOP_TIMEOUT - 1)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()

    deadline = time.monotonic() + START_TIMEOUT
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("The server did not start in time")
        time.sleep(0.05)
    return server, thread


def show_message(text: str) -> None:
    import webview

    html = f"<body style='font: 16px sans-serif; padding: 24px'>{text}</body>"
    webview.create_window(APP_NAME, html=html, width=460, height=200)
    webview.start()


def watch_reminders(notify: Callable[[str, str], None]) -> None:
    from app.db.database import SessionLocal
    from app.services.reminders import ReminderClock

    clock = ReminderClock()
    while True:
        try:
            with SessionLocal() as db:
                for reminder in clock.look(db, datetime.now()):
                    notify(reminder.title, reminder.text)
        except Exception:
            logging.exception("Cannot check the reminders")
        time.sleep(REMINDER_PERIOD)


def notify_on_linux(title: str, text: str) -> None:
    # Everything after -- is text, even if a task starts with a dash
    command = ["notify-send", "--app-name", APP_NAME, "--", title, text]
    result = subprocess.run(command, capture_output=True, text=True, timeout=10, env=CLEAN_ENV)
    if result.returncode:
        logging.error("Cannot show a reminder: %s", result.stderr.strip())


def create_tray(window):
    from app.db.database import SessionLocal
    from app.models.settings import Settings
    from windows_desktop import Tray

    def should_stay() -> bool:
        with SessionLocal() as db:
            settings = db.query(Settings).first()
            return settings is None or settings.stays_in_tray is not False

    def explain_once() -> None:
        with SessionLocal() as db:
            settings = db.query(Settings).first()
            if settings and not settings.knows_tray:
                settings.knows_tray = True
                db.commit()
                tray.notify(
                    f"{APP_NAME} is still running",
                    "It reminds you of your tasks. To quit, right-click its icon next to the clock.",
                )

    tray = Tray(window, APP_NAME, should_stay, explain_once)
    return tray


def delete_keys() -> None:
    prepare_data_dir()
    from app.services import api_keys, llm

    for provider in llm.PROVIDERS.values():
        if provider.key_env:
            api_keys.delete(provider.key_env)


def get_update_functions() -> list[Callable]:
    """What the page needs for updates. Only the packed app can update itself."""
    from app.services import updates

    updates.delete_downloads()
    appimage = None
    if IS_LINUX and IS_PACKED:
        from linux_desktop import get_appimage

        appimage = get_appimage()
    can_update = bool(updates.RELEASES_URL and (appimage or IS_WINDOWS and IS_PACKED))
    found: updates.Update | None = None

    def get_version() -> dict:
        return {
            "version": updates.VERSION,
            "can_update": can_update,
            "license_url": updates.get_license_url(updates.VERSION),
        }

    def find_update() -> dict | None:
        nonlocal found
        found = updates.find_update() if can_update else None
        return found and {
            "version": found.version,
            "current": updates.VERSION,
            "notes": found.notes,
            "license_url": updates.get_license_url(found.version),
            "has_new_license": found.has_new_license,
        }

    def install_update() -> None:
        if found and appimage:
            from linux_desktop import restart

            updates.replace_file(appimage, updates.download(found))
            restart(appimage)
        elif found:
            setup = updates.download(found)
            # It closes this app, see installer.iss
            try:
                subprocess.Popen([setup, "/SILENT", "/NORESTART", "/RELAUNCH=1"], env=CLEAN_ENV)
            except OSError as exc:
                logging.exception("Cannot start %s", setup)
                raise updates.UpdateError("Windows did not let the update start.") from exc

    return [get_version, find_update, install_update]


def main() -> None:
    if IS_LINUX and IS_PACKED:
        import linux_desktop

        linux_desktop.prepare(APP_NAME)
    if "--quit" in sys.argv:
        close_running()
        return
    if "--delete-keys" in sys.argv:
        delete_keys()
        return

    data_dir = prepare_data_dir()
    is_hidden = IS_WINDOWS and "--hidden" in sys.argv
    while not (sock := open_socket(PORT)) and is_ours(PORT):
        if "--replace" in sys.argv:
            is_done = close_running()
        else:
            is_done = is_hidden or show_running()
            if is_done:
                return
        if not is_done:
            show_message(f"{APP_NAME} is already open. Close it and start it again.")
            return

    if IS_WINDOWS:
        from windows_desktop import mark_as_running

        mark_as_running(APP_NAME)

    start_logging(data_dir)
    try:
        sock = sock or open_socket(0)  # Another program has our port, any free one will do
        commands: dict[str, Callable[[], None]] = {}
        server, server_thread = start_server(sock, commands)
    except Exception:
        logging.exception("Cannot start")
        show_message(f"{APP_NAME} could not start. Details are in {data_dir / 'app.log'}")
        return

    if IS_WINDOWS:
        from windows_desktop import use_own_identity

        use_own_identity(APP_NAME)

    import webview

    from app.version import VERSION

    webview.settings["ALLOW_DOWNLOADS"] = True  # Export saves a file
    window = webview.create_window(
        APP_NAME,
        # The version is for pages that were cached without the header above
        f"http://{HOST}:{sock.getsockname()[1]}/?v={VERSION}",
        width=1200,  # The size after leaving the maximized state
        height=720,
        min_size=(900, 600),
        maximized=True,
        hidden=is_hidden,
        screen=webview.screens[0],  # Centers the window; otherwise that size can stick out
        text_select=True,
    )

    is_fullscreen = False
    was_maximized = False

    def toggle_fullscreen() -> None:
        nonlocal is_fullscreen, was_maximized
        if not is_fullscreen:
            if IS_WINDOWS:
                was_maximized = str(window.native.WindowState) == "Maximized"
            else:
                was_maximized = getattr(window.native, "isMaximized", bool)()  # Only Qt has it
            if was_maximized and IS_WINDOWS:
                # Leaving full screen brings back a normal window with the bounds from now
                window.restore()
        window.toggle_fullscreen()
        if is_fullscreen and was_maximized:
            window.maximize()
        is_fullscreen = not is_fullscreen

    def pick_file(extension: str) -> str:
        """Ask for a file; empty if the user cancels."""
        files = window.create_file_dialog(
            webview.FileDialog.OPEN, file_types=(f"{extension.upper()} files (*.{extension})",)
        )
        return files[0] if files else ""

    def get_autostart() -> bool | None:
        """None where the app has no autostart and tray."""
        if not IS_WINDOWS:
            return None
        from windows_desktop import is_autostart_on

        return is_autostart_on(APP_NAME)

    def set_autostart(is_on: bool) -> None:
        from windows_desktop import set_autostart as save

        save(APP_NAME, is_on)

    def stop_server() -> None:
        server.should_exit = True

    # The page calls these from its buttons
    window.expose(toggle_fullscreen, pick_file, get_autostart, set_autostart)
    window.expose(*get_update_functions())
    # Free the port as soon as the window is gone, so that the app can be opened again
    window.events.closed += stop_server
    if IS_WINDOWS:
        tray = create_tray(window)
        commands.update(show=tray.show_window, quit=tray.quit)
        notify = tray.notify
    else:
        commands.update(show=window.show, quit=window.destroy)
        notify = notify_on_linux if IS_LINUX and shutil.which("notify-send") else None
    if notify:
        threading.Thread(target=watch_reminders, args=(notify,), daemon=True).start()
    # Keep the theme and other view settings, which the page saves in the browser storage
    webview.start(
        private_mode=False,
        storage_path=str(data_dir / "webview"),
        # The exe has its own and ignores this. GTK cannot read our .ico
        icon=str(BACKEND_DIR / "assets" / ("icon.ico" if IS_WINDOWS else "icon.png")),
    )

    from app.services.llama_server import llama_server

    llama_server.stop()
    stop_server()
    server_thread.join(STOP_TIMEOUT)
    logging.shutdown()
    # A normal exit waits for idle worker threads and for AI requests nobody needs any more
    os._exit(0)


if __name__ == "__main__":
    main()
