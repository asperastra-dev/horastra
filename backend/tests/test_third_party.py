from importlib import metadata

import pytest

import third_party


class FakePackage:
    """An installed package with these fields and no license file."""

    version = "1.0"
    files: list = []

    def __init__(self, name, **fields):
        self.metadata = _to_message({"Name": name, **fields})


def _to_message(fields):
    from email.message import Message

    message = Message()
    for name, value in fields.items():
        message[name.replace("_", "-")] = value
    return message


def test_packed_files_lead_to_their_packages():
    import fastapi

    names = [dist.metadata["Name"] for dist in third_party.find_packages([fastapi.__file__, "desktop.py"])]
    assert names == ["fastapi"]
    assert "Permission is hereby granted" in third_party._read_package(metadata.distribution("fastapi"))


def test_gpl_stops_the_build():
    with pytest.raises(RuntimeError, match="GPL"):
        third_party._read_package(FakePackage("some-library", License_Expression="LGPL-3.0-only"))


def test_missing_text_stops_the_build():
    with pytest.raises(RuntimeError, match="no license text"):
        third_party._read_package(FakePackage("some-library", License="MIT"))
    assert "Werkzeug" in third_party._read_package(FakePackage("proxy_tools", License="MIT"))


def test_rust_libraries_may_offer_a_choice():
    def crate(kind):
        return {"name": "crate", "licenses": [{"expression": kind}]}

    assert third_party._get_crate_license(crate("MIT OR LGPL-2.1-or-later"))
    with pytest.raises(RuntimeError):
        third_party._get_crate_license(crate("LGPL-2.1-or-later"))
