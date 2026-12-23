import base64
import hashlib
import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app import config


BOARD = "home-assistant-voice-pe"
SHA256 = r"[0-9a-f]{64}"
router = APIRouter(prefix=f"/firmware/{BOARD}")


class Envelope(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    payload: str
    signature: str


class Firmware(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    schema_version: int = Field(alias="schema", ge=1, le=1)
    board: Literal[BOARD]
    chip: Literal["esp32s3"]
    layout: Literal["v2-16m"]
    version: str = Field(pattern=r"^(0|[1-9][0-9]{0,4})(\.(0|[1-9][0-9]{0,4})){2}$")
    size: int = Field(gt=0, le=0x3F0000)
    sha256: str = Field(pattern=f"^{SHA256}$")

    @field_validator("version")
    @classmethod
    def check_version(cls, value: str) -> str:
        if any(int(part) > 65535 for part in value.split(".")):
            raise ValueError("Version component out of range")
        return value


def _read_file(name: str, limit: int) -> bytes:
    try:
        root = config.DEFAULT_CONFIG_PATH.parent.resolve()
        path = root / "firmware" / BOARD / name
        if path.resolve(strict=True) != path or not path.is_file():
            raise HTTPException(404, "Firmware file not found")
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Firmware file not found") from exc
    except (OSError, RuntimeError) as exc:
        raise HTTPException(503, "Firmware file unavailable") from exc
    if len(data) > limit:
        raise HTTPException(503, "Firmware file exceeds size limit")
    return data


def _read_package(requested_digest: str | None = None) -> tuple[bytes, bytes]:
    manifest = _read_file("manifest.json", 4096)
    try:
        envelope = Envelope.model_validate_json(manifest)
        signature = base64.b64decode(envelope.signature, validate=True)
        # Only the device authenticates the signed payload with its trusted public key.
        if not 8 <= len(signature) <= 72 or signature[:2] != bytes([0x30, len(signature) - 2]):
            raise ValueError("Invalid DER signature envelope")
        payload = base64.b64decode(envelope.payload, validate=True)
        firmware = Firmware.model_validate_json(payload)
    except ValueError as exc:
        raise HTTPException(503, "Invalid firmware manifest") from exc

    if requested_digest is not None and requested_digest != firmware.sha256:
        raise HTTPException(404, "Firmware version not found")
    # Serve exactly the bounded bytes verified here, even if a release changes on disk.
    image = _read_file(f"{firmware.sha256}.bin", firmware.size)
    if len(image) != firmware.size or hashlib.sha256(image).hexdigest() != firmware.sha256:
        raise HTTPException(503, "Firmware image does not match manifest")
    return manifest, image


@router.get("/manifest.json")
def firmware_manifest() -> Response:
    manifest, _ = _read_package()
    return Response(manifest, media_type="application/json", headers={"Cache-Control": "no-store"})


@router.get("/{digest}.bin")
def firmware_image(digest: str) -> Response:
    if not re.fullmatch(SHA256, digest):
        raise HTTPException(404, "Firmware version not found")
    _, image = _read_package(digest)
    return Response(image, media_type="application/octet-stream", headers={"Cache-Control": "no-store"})
