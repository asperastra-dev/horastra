import hashlib
import io
import json

import pytest

from app.services import updates

FILE = b"installer" * 1000
SHA = hashlib.sha256(FILE).hexdigest()


LICENSE_SHA = hashlib.sha256(b"Terms\n").hexdigest()


def release(tag, digest=f"sha256:{SHA}", **fields):
    names = [f"Horastra-Setup-{tag.removeprefix('v')}.exe", "Horastra-x86_64.AppImage"]
    assets = [
        {"name": name, "digest": digest, "browser_download_url": f"https://example.invalid/{name}"}
        for name in names
    ]
    assets.append({"name": "LICENSE", "digest": f"sha256:{LICENSE_SHA}", "browser_download_url": ""})
    return {"tag_name": tag, "draft": False, "prerelease": False, "body": "New", "assets": assets, **fields}


@pytest.fixture
def web(monkeypatch, tmp_path):
    """Replaces the internet: the list of releases, and one file for every other address."""
    state = {"releases": [], "file": FILE}

    def fake(url, accept):
        is_list = url == "list"
        return io.BytesIO(json.dumps(state["releases"]).encode() if is_list else state["file"])

    monkeypatch.setattr(updates, "_open", fake)
    monkeypatch.setattr(updates, "RELEASES_URL", "list")
    monkeypatch.setattr(updates, "VERSION", "0.9.0")
    monkeypatch.setattr(updates, "DOWNLOAD_DIR", tmp_path / "updates")
    return state


def test_newest_version_is_found(web):
    web["releases"] = [release("v0.9.1"), release("v0.10.0"), release("v0.8.0")]
    assert updates.find_update().version == "0.10.0"


@pytest.mark.parametrize("is_windows, ending", [(True, "-Setup-1.0.0.exe"), (False, "-x86_64.AppImage")])
def test_every_system_gets_its_own_file(web, monkeypatch, is_windows, ending):
    monkeypatch.setattr(updates, "IS_WINDOWS", is_windows)
    web["releases"] = [release("v1.0.0")]
    assert updates.find_update().url.endswith(ending)
    del web["releases"][0]["assets"][0 if is_windows else 1]
    assert updates.find_update() is None


@pytest.mark.parametrize("own", [b"Terms\n", b"Terms\r\n"])
def test_user_is_asked_only_about_a_new_license(web, monkeypatch, tmp_path, own):
    monkeypatch.setattr(updates.sys, "frozen", True, raising=False)
    monkeypatch.setattr(updates.sys, "executable", str(tmp_path / "Horastra"))
    web["releases"] = [release("v1.0.0")]
    assert updates.find_update().has_new_license  # This copy has lost its own

    (tmp_path / "LICENSE.txt").write_bytes(own)
    assert not updates.find_update().has_new_license
    web["releases"][0]["assets"][-1]["digest"] = "sha256:" + "0" * 64
    assert updates.find_update().has_new_license
    del web["releases"][0]["assets"][-1]
    assert updates.find_update().has_new_license


def test_license_from_source_is_found():
    assert updates._get_license_checksum()


def test_new_file_takes_the_place_of_the_old_one(tmp_path):
    old, new = tmp_path / "Horastra.AppImage", tmp_path / "new"
    old.write_bytes(b"old")
    new.write_bytes(b"new")
    updates.replace_file(old, new)
    assert old.read_bytes() == b"new"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["Horastra.AppImage", "new"]
    if not updates.IS_WINDOWS:
        assert old.stat().st_mode & 0o100


def test_failed_replacement_keeps_the_old_file(tmp_path):
    old = tmp_path / "Horastra.AppImage"
    old.write_bytes(b"old")
    with pytest.raises(updates.UpdateError, match="Cannot write"):
        updates.replace_file(old, tmp_path / "missing")
    assert [path.name for path in tmp_path.iterdir()] == ["Horastra.AppImage"]
    assert old.read_bytes() == b"old"


def test_nothing_newer(web):
    web["releases"] = [release("v0.9.0"), release("v0.8.0"), release("nightly")]
    assert updates.find_update() is None


def test_releases_that_cannot_be_checked_are_skipped(web):
    web["releases"] = [
        release("v0.9.4", assets=[]), release("v0.9.3", digest=None),
        release("v0.9.2", draft=True), release("v0.9.1"),
    ]
    assert updates.find_update().version == "0.9.1"


def test_trial_versions_are_offered_only_before_the_first_stable_one(web, monkeypatch):
    web["releases"] = [release("v1.1.0", prerelease=True)]
    assert updates.find_update().version == "1.1.0"
    monkeypatch.setattr(updates, "VERSION", "1.0.0")
    assert updates.find_update() is None


def test_download_is_checked(web):
    web["releases"] = [release("v1.0.0")]
    update = updates.find_update()
    path = updates.download(update)
    assert path.read_bytes() == FILE
    updates.delete_downloads()
    assert not path.exists()

    web["file"] = FILE + b"x"
    with pytest.raises(updates.UpdateError, match="damaged"):
        updates.download(update)
    assert not path.exists()


def test_no_internet_is_explained(web, monkeypatch):
    def fail(url, accept):
        raise OSError("no route")

    monkeypatch.setattr(updates, "_open", fail)
    with pytest.raises(updates.UpdateError, match="internet"):
        updates.find_update()
