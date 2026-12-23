import base64
import hashlib
import json
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app


BOARD = "home-assistant-voice-pe"
PREFIX = f"/firmware/{BOARD}"
MANIFEST = f"{PREFIX}/manifest.json"
IMAGE = b"\xe9\x00test image"
DIGEST = hashlib.sha256(IMAGE).hexdigest()
DOWNLOAD = f"{PREFIX}/{DIGEST}.bin"
client = TestClient(app)


def make_manifest(**changes):
    payload = {
        "schema": 1,
        "board": BOARD,
        "chip": "esp32s3",
        "layout": "v2-16m",
        "version": "2.2.8",
        "size": len(IMAGE),
        "sha256": DIGEST,
    }
    payload.update(changes)
    return {
        "payload": base64.b64encode(json.dumps(payload).encode()).decode(),
        # DER-shaped test data. Only the device authenticates the signature.
        "signature": base64.b64encode(bytes.fromhex("3006020101020101")).decode(),
    }


@pytest.fixture
def package(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DEFAULT_CONFIG_PATH", tmp_path / "devices.yaml")
    directory = tmp_path / "firmware" / BOARD
    directory.mkdir(parents=True)
    (directory / f"{DIGEST}.bin").write_bytes(IMAGE)
    (directory / "manifest.json").write_text(json.dumps(make_manifest()), encoding="utf-8")
    return directory


def test_download_returns_exact_manifest_and_image(package):
    for url, body, media_type in [
        (MANIFEST, (package / "manifest.json").read_bytes(), "application/json"),
        (DOWNLOAD, IMAGE, "application/octet-stream"),
    ]:
        response = client.get(url)
        assert response.status_code == 200
        assert response.content == body
        assert response.headers["content-type"] == media_type
        assert int(response.headers["content-length"]) == len(body)
        assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("name", ["manifest.json", f"{DIGEST}.bin"])
def test_missing_file_is_not_advertised_or_served(package, name):
    (package / name).rename(package / "absent")
    assert client.get(MANIFEST).status_code == 404
    assert client.get(DOWNLOAD).status_code == 404


@pytest.mark.parametrize("image", [IMAGE[:-1], IMAGE + b"x", b"x" + IMAGE[1:]])
def test_incomplete_or_replaced_image_is_rejected(package, image):
    (package / f"{DIGEST}.bin").write_bytes(image)
    assert client.get(MANIFEST).status_code == 503
    assert client.get(DOWNLOAD).status_code == 503


@pytest.mark.parametrize("changes", [
    {"schema": True}, {"schema": 2}, {"board": "esp-box-3"}, {"chip": "esp32"},
    {"layout": "v1"}, {"version": "1.2"}, {"version": "1.2.3-beta"},
    {"version": "2.02.8"}, {"version": "2.2.65536"},
    {"size": 0}, {"size": 0x3F0001}, {"size": str(len(IMAGE))},
    {"sha256": DIGEST.upper()}, {"sha256": "../devices.yaml"}, {"url": "file:///"},
])
def test_invalid_payload_is_rejected(package, changes):
    (package / "manifest.json").write_text(json.dumps(make_manifest(**changes)), encoding="utf-8")
    assert client.get(MANIFEST).status_code == 503
    assert client.get(DOWNLOAD).status_code == 503


@pytest.mark.parametrize("body", [
    b"not json", b"{}", b"\xff",
    json.dumps(make_manifest() | {"signature": "!"}).encode(),
    json.dumps(make_manifest() | {"signature": "YWJj"}).encode(),
    json.dumps(make_manifest() | {"payload": "!"}).encode(),
    json.dumps(make_manifest() | {"payload": "/w=="}).encode(),
    json.dumps(make_manifest()).encode().ljust(4097),
])
def test_invalid_envelope_is_rejected(package, body):
    (package / "manifest.json").write_bytes(body)
    assert client.get(MANIFEST).status_code == 503


def test_only_current_image_can_be_downloaded(package):
    assert client.get(DOWNLOAD).status_code == 200
    image = IMAGE + b"new"
    digest = hashlib.sha256(image).hexdigest()
    (package / f"{digest}.bin").write_bytes(image)
    new = make_manifest(version="2.2.9", sha256=digest, size=len(image))
    (package / "manifest.json").write_text(json.dumps(new), encoding="utf-8")
    assert client.get(DOWNLOAD).status_code == 404
    assert client.get(f"{PREFIX}/{digest}.bin").content == image


@pytest.mark.parametrize("name", ["manifest.json", f"{DIGEST}.bin"])
def test_symlink_outside_package_is_rejected(package, name, monkeypatch):
    target = package / name
    external = package.parent.parent / "external"
    if sys.platform == "win32":
        # Windows file symlinks require extra privileges. Simulate the redirected
        # file here and exercise a real directory junction separately below.
        resolve = Path.resolve
        monkeypatch.setattr(
            Path, "resolve",
            lambda path, **kwargs: external if path == target else resolve(path, **kwargs),
        )
    else:
        target.rename(external)
        target.symlink_to(external)
    assert client.get(MANIFEST).status_code == 404
    assert client.get(DOWNLOAD).status_code == 404


def test_redirected_board_directory_is_rejected(package):
    external = package.parent.parent / "external"
    package.rename(external)
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(external), str(package))
    else:
        package.symlink_to(external, target_is_directory=True)
    assert client.get(MANIFEST).status_code == 404
    assert client.get(DOWNLOAD).status_code == 404


def test_read_only_fixed_paths(package):
    for name in ["merged-binary.bin", f"{DIGEST.upper()}.bin", "..%2Fdevices.yaml", "..%5Csecret.bin"]:
        assert client.get(f"{PREFIX}/{name}").status_code == 404
    assert client.get("/firmware/esp-box-3/manifest.json").status_code == 404
    assert client.post(MANIFEST).status_code == 405
    assert client.put(DOWNLOAD, content=b"new").status_code == 405
