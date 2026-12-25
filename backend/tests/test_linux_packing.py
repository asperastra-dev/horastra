import pytest

import linux_packing
import third_party

QT_LIB = "PySide6/Qt/lib/"
NEEDED = {
    "QtWebEngineWidgets": ["libQt6WebEngineCore.so.6", "libc.so.6"],
    "libQt6WebEngineCore.so.6": ["libnss3.so", "libX11.so.6"],
}


@pytest.fixture(autouse=True)
def needed(monkeypatch):
    """What the files ask for. Here the source of a file is the start of its name."""
    result = dict(NEEDED)
    monkeypatch.setattr(linux_packing, "_get_needed", lambda source: result.get(source, []))
    return result


def item(name, kind="BINARY"):
    file = name.split("/")[-1]
    return name, file.removesuffix(".abi3.so"), kind


FILES = [
    item("PySide6/QtWebEngineWidgets.abi3.so", "EXTENSION"), item("PySide6/QtCharts.abi3.so", "EXTENSION"),
    item(QT_LIB + "libQt6WebEngineCore.so.6"), item(QT_LIB + "libQt6Charts.so.6"),
    item("libnss3.so"), item("libX11.so.6"), item("libgtk-3.so.0"), item("libpython3.12.so.1.0"),
    item("PySide6/Qt/plugins/platforms/libqxcb.so"), item("PySide6/Qt/plugins/platformthemes/libqgtk3.so"),
    item("PySide6/Qt/qml/QtQuick/qmldir", "DATA"), item("frontend/index.html", "DATA"),
]


def test_only_what_the_window_needs_is_packed():
    links = [
        ("libQt6WebEngineCore.so.6", QT_LIB + "libQt6WebEngineCore.so.6", "SYMLINK"),
        ("libQt6Charts.so.6", QT_LIB + "libQt6Charts.so.6", "SYMLINK"),
    ]
    names = {name for name, _, _ in linux_packing.choose_files([*FILES, *links])}
    assert names == {
        "PySide6/QtWebEngineWidgets.abi3.so", QT_LIB + "libQt6WebEngineCore.so.6", "libnss3.so",
        "libpython3.12.so.1.0", "PySide6/Qt/plugins/platforms/libqxcb.so", "frontend/index.html",
        "libQt6WebEngineCore.so.6",
    }


def test_missing_library_stops_the_build(needed):
    needed["libqxcb.so"] = ["libxcb-cursor.so.0"]
    with pytest.raises(RuntimeError, match="libxcb-cursor.so.0"):
        linux_packing.choose_files(FILES)


def test_gpl_parts_of_qt_stop_the_build(needed):
    needed["libqxcb.so"] = ["libQt6Charts.so.6"]
    with pytest.raises(RuntimeError, match="GPL"):
        linux_packing.choose_files(FILES)


def test_unknown_ubuntu_package_stops_the_build(monkeypatch):
    monkeypatch.setattr(third_party, "find_ubuntu_package", lambda file: "libreadline8")
    with pytest.raises(RuntimeError, match="libreadline8"):
        third_party._read_ubuntu_packages(["/usr/lib/x86_64-linux-gnu/libreadline.so.8"])
