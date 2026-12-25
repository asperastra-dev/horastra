import hashlib
import io
import json

import pytest

from app.services import updates

FILE = b"installer" * 1000
SHA = hashlib.sha256(FILE).hexdigest()


def release(tag, digest=f"sha256:{SHA}", **fields):
    name = f"Horastra-Setup-{tag.removeprefix('v')}.exe"
    asset = {"name": name, "digest": digest, "browser_download_url": f"https://example.invalid/{name}"}
    return {"tag_name": tag, "draft": False, "prerelease": False, "body": "New", "assets": [asset], **fields}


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
