import pytest

import windows_desktop


@pytest.mark.parametrize("value, name", [(0, "tray-dark.ico"), (1, "tray-light.ico"), (None, "tray-dark.ico")])
def test_tray_icon_suits_the_taskbar(monkeypatch, value, name):
    monkeypatch.setattr(windows_desktop, "_read_value", lambda *_: value)
    icon = windows_desktop.get_tray_icon()
    assert icon.name == name and icon.is_file()
