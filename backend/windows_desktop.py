"""The parts of the desktop app that only Windows has: tray icon, notifications, autostart."""
import ctypes
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

BACKEND_DIR = Path(__file__).resolve().parent
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
# Windows keeps here what the user switched off in Task Manager
APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
THEME_KEY = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
HIDDEN_FLAG = "--hidden"
SW_RESTORE = 9
NOTICE_MS = 10_000
# Longer texts are an error in Windows
MAX_TITLE = 63
MAX_TEXT = 255


def _get_start_command() -> str:
    if getattr(sys, "frozen", False):
        return subprocess.list2cmdline([sys.executable, HIDDEN_FLAG])
    # pythonw has no console window
    windowless = Path(sys.executable).with_name("pythonw.exe")
    python = windowless if windowless.exists() else Path(sys.executable)
    return subprocess.list2cmdline([str(python), str(BACKEND_DIR / "desktop.py"), HIDDEN_FLAG])


def _read_value(key_path: str, name: str):
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            return winreg.QueryValueEx(key, name)[0]
    except FileNotFoundError:
        return None


def _delete_value(key_path: str, name: str) -> None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, name)
    except FileNotFoundError:
        pass


def has_autostart(name: str) -> bool:
    """Whether Windows starts any copy of the app."""
    approval = _read_value(APPROVED_KEY, name)
    is_switched_off = bool(approval) and approval[0] % 2 == 1
    return _read_value(RUN_KEY, name) is not None and not is_switched_off


def is_autostart_on(name: str) -> bool:
    """Whether Windows starts this very copy of the app."""
    return has_autostart(name) and _read_value(RUN_KEY, name) == _get_start_command()


def set_autostart(name: str, is_on: bool) -> None:
    import winreg

    _delete_value(APPROVED_KEY, name)
    if is_on:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, _get_start_command())
    else:
        _delete_value(RUN_KEY, name)


def get_tray_icon() -> Path:
    """The drawing has no background, so its colors have to suit the taskbar."""
    # The apps have a theme of their own. Without the value the taskbar is dark
    theme = "light" if _read_value(THEME_KEY, "SystemUsesLightTheme") else "dark"
    return BACKEND_DIR / "assets" / f"tray-{theme}.ico"


def use_own_identity(name: str) -> None:
    """Without this, notifications and the taskbar button are those of Python."""
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(name)


def mark_as_running(name: str) -> None:
    """The installer waits until this mark is gone. Windows removes it when the app ends."""
    ctypes.windll.kernel32.CreateMutexW(None, False, name)


def allow_others_to_come_forward() -> None:
    """Windows lets the program the user just started pass on the right to show a window."""
    ctypes.windll.user32.AllowSetForegroundWindow(-1)


class Tray:
    """The icon next to the clock. Closing the window can leave the app running behind it."""

    def __init__(self, window, name: str, should_stay: Callable[[], bool], on_hidden: Callable[[], None]):
        """should_stay tells on every close if the app stays; on_hidden runs after it did."""
        self.window = window
        self.name = name
        self.should_stay = should_stay
        self.on_hidden = on_hidden
        self.icon = None
        self.icon_path = None
        self.is_quitting = False
        self.is_ready = threading.Event()
        window.events.before_show += lambda: self._invoke(self._attach)

    def _invoke(self, action: Callable[[], None]) -> None:
        """Windows allows changes to the window and the icon only in their own thread."""
        from System import Action

        def run() -> None:
            # An error in a window that is closing shows a message of .NET, which keeps the app from ending
            if not self.is_quitting:
                action()

        self.window.native.BeginInvoke(Action(run))

    def _invoke_when_ready(self, action: Callable[[], None]) -> None:
        self.is_ready.wait()
        self._invoke(action)

    def _attach(self) -> None:
        import clr

        clr.AddReference("System.Windows.Forms")
        clr.AddReference("System.Drawing")
        from Microsoft.Win32 import SystemEvents
        from System.Windows.Forms import ContextMenuStrip, MouseButtons, NotifyIcon

        menu = ContextMenuStrip()
        menu.Items.Add("Open").Click += lambda *_: self._show()
        menu.Items.Add("Quit").Click += lambda *_: self._quit()

        self.icon = NotifyIcon()
        self.icon.Text = self.name
        self._update_icon()
        self.icon.ContextMenuStrip = menu
        self.icon.MouseClick += lambda _, args: self._show() if args.Button == MouseButtons.Left else None
        self.icon.BalloonTipClicked += lambda *_: self._show()
        self.icon.Visible = True

        SystemEvents.UserPreferenceChanged += self._on_preferences_changed
        self.window.native.FormClosing += self._on_closing
        self.window.native.FormClosed += self._on_closed
        self.is_ready.set()

    def _update_icon(self) -> None:
        from System.Drawing import Icon
        from System.Windows.Forms import SystemInformation

        path = get_tray_icon()
        if path != self.icon_path:
            self.icon.Icon = Icon(str(path), SystemInformation.SmallIconSize)
            self.icon_path = path

    def _on_preferences_changed(self, *_) -> None:
        self._invoke(self._update_icon)

    def _on_closed(self, *_) -> None:
        from Microsoft.Win32 import SystemEvents

        SystemEvents.UserPreferenceChanged -= self._on_preferences_changed
        self.icon.Dispose()  # Else it stays until the mouse passes

    def _on_closing(self, _, args) -> None:
        from System.Windows.Forms import CloseReason

        # Never hold up the shutdown of Windows
        if self.is_quitting or args.CloseReason != CloseReason.UserClosing:
            return
        if not self.should_stay():
            self.is_quitting = True
            return
        args.Cancel = True
        self.window.native.Hide()
        self.on_hidden()

    def _show(self) -> None:
        form = self.window.native
        if not form.Visible:
            # Hiding the form does not reach the page, so tell it that it is seen again
            form.browser.webview.ExecuteScriptAsync("document.dispatchEvent(new Event('visibilitychange'))")
        form.Show()
        handle = form.Handle.ToInt64()
        if ctypes.windll.user32.IsIconic(ctypes.c_void_p(handle)):
            ctypes.windll.user32.ShowWindow(ctypes.c_void_p(handle), SW_RESTORE)
        form.Activate()

    def _quit(self) -> None:
        self.is_quitting = True
        self.window.native.Close()

    def show_window(self) -> None:
        self._invoke_when_ready(self._show)

    def quit(self) -> None:
        self._invoke_when_ready(self._quit)

    def notify(self, title: str, text: str) -> None:
        def show_notice() -> None:
            from System.Windows.Forms import ToolTipIcon

            self.icon.ShowBalloonTip(NOTICE_MS, title[:MAX_TITLE], text[:MAX_TEXT], getattr(ToolTipIcon, "None"))

        self._invoke_when_ready(show_notice)
